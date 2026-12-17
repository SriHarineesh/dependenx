"""The endpoint set from the project blueprint (section 11), on top of the project API.

    GET  /api/health                 (in misc.py)
    POST /api/repositories/upload    upload a ZIP repository or a git diff
    POST /api/analysis/start         start an analysis
    GET  /api/analysis/{id}          analysis results (blueprint JSON shape)
    GET  /api/dependencies/{id}      dependency graph of an analysis
    GET  /api/impact/{id}            affected services
    GET  /api/reports/{id}           download the report (PDF or JSON)
    GET  /api/history                previous analyses
    GET  /api/history/compare        compare two analyses
"""
from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any, Literal, Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..engine.sources import SourceError
from ..models import Analysis, Project
from ..schemas import AnalyzeRequest
from ..services import projects as svc
from .analyses import analysis_out, get_report
from .projects import analyze, project_detail

router = APIRouter(tags=["blueprint"])
DIFF_SUFFIXES = (".diff", ".patch", ".txt")


class StartRequest(BaseModel):
    project_id: Optional[int] = None  # default: the ShopLite sample project
    mode: Literal["branches", "diff", "github"] = "branches"
    base_ref: Optional[str] = Field(default=None, max_length=200)
    head_ref: Optional[str] = Field(default=None, max_length=200)
    diff: Optional[str] = None
    pr: Optional[str] = Field(default=None, max_length=300)
    github_repo: Optional[str] = Field(default=None, max_length=200)
    source_service: Optional[str] = Field(default=None, max_length=120)
    title: Optional[str] = Field(default=None, max_length=300)


def _project(db: Session, project_id: Optional[int]) -> Project:
    if project_id is None:
        return svc.ensure_sample_project(db)
    p = db.get(Project, project_id)
    if p is None:
        raise HTTPException(404, "Project not found")
    return p


def _analysis(db: Session, analysis_id: str) -> Analysis:
    a = db.get(Analysis, analysis_id)
    if a is None:
        raise HTTPException(404, "Analysis not found")
    return a


@router.post("/api/repositories/upload", status_code=201)
async def upload(background: BackgroundTasks, file: UploadFile = File(...), name: str = Form(""), project_id: Optional[int] = Form(None),
                 source_service: str = Form(""), db: Session = Depends(get_db)):
    """A .zip creates (or refreshes) a project. A .diff/.patch is analysed against a project (the sample by default)."""
    s = get_settings()
    fname = (file.filename or "").lower()
    if not fname.endswith(".zip") and not fname.endswith(DIFF_SUFFIXES):
        raise HTTPException(400, "Upload a .zip repository or a .diff / .patch file")
    limit = (s.max_upload_mb if fname.endswith(".zip") else s.max_diff_kb / 1024) * 1024 * 1024
    data = bytearray()
    while chunk := await file.read(1024 * 1024):
        data += chunk
        if len(data) > limit:
            raise HTTPException(413, "The file is too large")
    if fname.endswith(".zip"):
        if bytes(data[:4]) != b"PK\x03\x04":
            raise HTTPException(400, "The upload is not a ZIP archive")
        p = db.get(Project, project_id) if project_id else None
        if p is None:
            p = Project(name=(name or Path(file.filename or "repository").stem)[:120], description="Uploaded ZIP", source_type="zip")
            db.add(p)
            db.commit()
        with tempfile.NamedTemporaryFile(delete=False, suffix=".zip", dir=s.work_dir) as tmp:
            tmp.write(bytes(data))
            tmp_path = Path(tmp.name)
        try:
            svc.store_zip(db, p, tmp_path)
        except SourceError as exc:
            raise HTTPException(400, str(exc)) from exc
        finally:
            tmp_path.unlink(missing_ok=True)
        d = project_detail(db, p)
        return {"kind": "repository", "project_id": p.id, "project": d.model_dump(mode="json")}
    try:
        text = bytes(data).decode("utf-8")
    except UnicodeDecodeError as exc:
        raise HTTPException(400, "The diff is not UTF-8 text") from exc
    p = _project(db, project_id)
    out = analyze(p.id, AnalyzeRequest(mode="diff", diff=text, title=f"Uploaded diff: {file.filename}", source_service=source_service or None),
                  background, db)
    return {"kind": "analysis", "project_id": p.id, "analysis_id": out.id, "status": out.status}


@router.post("/api/analysis/start", status_code=202)
def start(body: StartRequest, background: BackgroundTasks, db: Session = Depends(get_db)):
    p = _project(db, body.project_id)
    out = analyze(p.id, AnalyzeRequest(**body.model_dump(exclude={"project_id"})), background, db)
    return {"analysis_id": out.id, "project_id": p.id, "status": out.status, "analysis": out.model_dump(mode="json")}


def blueprint_view(a: Analysis) -> dict[str, Any]:
    out: dict[str, Any] = {"analysis_id": a.id, "status": a.status, "title": a.title, "project": a.project.name if a.project else None,
                           "created_at": a.created_at.isoformat() if a.created_at else None, "steps": a.steps, "error": a.error}
    if a.status != "completed" or not a.report:
        return out
    r = a.report
    out.update({
        "changed_service": ", ".join(r["summary"]["changed_services"]) or None,
        "risk_level": r["summary"]["risk_level"],
        "risk_score": r["summary"]["risk_score"],
        "headline": r["summary"]["headline"],
        "affected_services": [
            {"name": row["name"], "impact": row["relation"].upper() if row["relation"] != "none" else "NONE",
             "finding": row["finding"].upper(), "reason": row["reason"]}
            for row in r.get("impact_table", []) if row["relation"] != "changed"
        ],
        "recommendations": [t["title"] for t in r.get("recommended_tests", [])],
        "explanation": (r.get("ai") or {}).get("summary"),
        "report_url": f"/api/reports/{a.id}",
    })
    return out


@router.get("/api/analysis/{analysis_id}")
def get_analysis(analysis_id: str, db: Session = Depends(get_db)):
    return blueprint_view(_analysis(db, analysis_id))


def _completed(a: Analysis) -> dict[str, Any]:
    if a.status != "completed" or not a.report:
        raise HTTPException(409, f"Analysis is {a.status}; results are not available yet")
    return a.report


@router.get("/api/dependencies/{analysis_id}")
def dependencies(analysis_id: str, db: Session = Depends(get_db)):
    a = _analysis(db, analysis_id)
    _completed(a)
    return {"analysis_id": a.id, "graph": a.graph, "dependencies": a.report.get("dependencies", [])}


@router.get("/api/impact/{analysis_id}")
def impact(analysis_id: str, db: Session = Depends(get_db)):
    a = _analysis(db, analysis_id)
    r = _completed(a)
    return {"analysis_id": a.id, "changed_service": ", ".join(r["summary"]["changed_services"]), "risk_level": r["summary"]["risk_level"],
            "services": r.get("impact_table", []), "paths": r.get("dependency_paths", [])}


@router.get("/api/reports/{analysis_id}")
def report(analysis_id: str, format: str = Query("pdf", pattern="^(json|pdf)$"), db: Session = Depends(get_db)):
    return get_report(analysis_id, format=format, download=True, db=db)


def _history_row(a: Analysis) -> dict[str, Any]:
    s = a.summary or {}
    return {"analysis_id": a.id, "title": a.title, "project": a.project.name if a.project else None, "project_id": a.project_id,
            "status": a.status, "mode": a.mode, "created_at": a.created_at.isoformat() if a.created_at else None,
            "changed_services": s.get("changed_services", []), "risk_level": a.risk_level, "risk_score": a.risk_score,
            "affected": len(s.get("direct", [])) + len(s.get("indirect", [])) + len(s.get("potential", [])),
            "breaking_changes": s.get("breaking_changes", 0), "source_service": a.source_service}


@router.get("/api/history")
def history(limit: int = Query(100, ge=1, le=500), db: Session = Depends(get_db)):
    rows = db.scalars(select(Analysis).order_by(Analysis.created_at.desc()).limit(limit)).all()
    return {"analyses": [_history_row(a) for a in rows]}


@router.get("/api/history/compare")
def compare(a: str, b: str, db: Session = Depends(get_db)):
    first, second = _analysis(db, a), _analysis(db, b)
    ra, rb = _completed(first), _completed(second)

    def states(r: dict[str, Any]) -> dict[str, str]:
        return {row["name"]: row["finding"] for row in r.get("impact_table", [])}

    sa, sb = states(ra), states(rb)
    services = sorted(set(sa) | set(sb))
    fa = {f["factor"]: f["points"] for f in ra["risk"]["factors"]}
    fb = {f["factor"]: f["points"] for f in rb["risk"]["factors"]}
    return {
        "a": {**_history_row(first), "headline": ra["summary"]["headline"]},
        "b": {**_history_row(second), "headline": rb["summary"]["headline"]},
        "risk_delta": (second.risk_score or 0) - (first.risk_score or 0),
        "services": [{"name": n, "a": sa.get(n, "absent"), "b": sb.get(n, "absent"), "changed": sa.get(n) != sb.get(n)} for n in services],
        "factors": [{"factor": k, "a": fa.get(k, 0), "b": fb.get(k, 0)} for k in dict.fromkeys([*fa, *fb])],
    }
