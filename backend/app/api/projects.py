from __future__ import annotations

import logging
import shutil
import tempfile
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..engine.github import parse_pr
from ..engine.sources import SourceError, list_refs
from ..models import Analysis, DependencyRecord, Project, ServiceRecord
from ..schemas import AnalysisOut, AnalyzeRequest, DependencyOut, ProjectCreate, ProjectDetail, ProjectOut, ServiceOut
from ..services import projects as svc
from ..services.runner import initial_steps, run_analysis
from .analyses import analysis_out

log = logging.getLogger("dependenx.api.projects")
router = APIRouter(prefix="/api/projects", tags=["projects"])


def _get(db: Session, project_id: int) -> Project:
    p = db.get(Project, project_id)
    if p is None:
        raise HTTPException(404, "Project not found")
    return p


def project_out(db: Session, p: Project) -> ProjectOut:
    last = db.scalars(select(Analysis).where(Analysis.project_id == p.id, Analysis.status == "completed").order_by(Analysis.created_at.desc())).first()
    return ProjectOut.model_validate(p).model_copy(update={
        "service_count": db.scalar(select(func.count()).select_from(ServiceRecord).where(ServiceRecord.project_id == p.id)) or 0,
        "dependency_count": db.scalar(select(func.count()).select_from(DependencyRecord).where(DependencyRecord.project_id == p.id)) or 0,
        "analysis_count": db.scalar(select(func.count()).select_from(Analysis).where(Analysis.project_id == p.id)) or 0,
        "last_risk_level": last.risk_level if last else None,
    })


def project_detail(db: Session, p: Project) -> ProjectDetail:
    base = project_out(db, p)
    return ProjectDetail(**base.model_dump(),
                         services=[ServiceOut.model_validate(s) for s in p.services],
                         dependencies=[DependencyOut.model_validate(d) for d in p.dependencies],
                         branches=svc.branches_for(p), scan_warnings=p.scan_warnings or [], architecture=p.architecture)


@router.post("", response_model=ProjectDetail, status_code=201)
def create_project(body: ProjectCreate, db: Session = Depends(get_db)):
    p = Project(name=body.name, description=body.description, source_type="empty")
    db.add(p)
    db.commit()
    try:
        if body.source == "sample":
            svc.install_sample(db, p)
        elif body.source == "github":
            if not body.github_repo:
                raise SourceError("github_repo is required for a GitHub project")
            svc.connect_github(db, p, body.github_repo)
    except SourceError as exc:
        db.delete(p)
        db.commit()
        raise HTTPException(400, str(exc)) from exc
    return project_detail(db, p)


@router.get("", response_model=list[ProjectOut])
def list_projects(db: Session = Depends(get_db)):
    return [project_out(db, p) for p in db.scalars(select(Project).order_by(Project.created_at.desc()))]


@router.get("/{project_id}", response_model=ProjectDetail)
def get_project(project_id: int, db: Session = Depends(get_db)):
    return project_detail(db, _get(db, project_id))


@router.delete("/{project_id}", status_code=204)
def delete_project(project_id: int, db: Session = Depends(get_db)):
    p = _get(db, project_id)
    svc.delete_project_files(p)
    db.delete(p)
    db.commit()


@router.post("/{project_id}/upload", response_model=ProjectDetail)
async def upload_repository(project_id: int, file: UploadFile = File(...), db: Session = Depends(get_db)):
    p = _get(db, project_id)
    settings = get_settings()
    if not (file.filename or "").lower().endswith(".zip"):
        raise HTTPException(400, "Upload a .zip archive of the repository")
    limit = settings.max_upload_mb * 1024 * 1024
    with tempfile.NamedTemporaryFile(delete=False, suffix=".zip", dir=settings.work_dir) as tmp:
        size = 0
        while chunk := await file.read(1024 * 1024):
            size += len(chunk)
            if size > limit:
                tmp.close()
                Path(tmp.name).unlink(missing_ok=True)
                raise HTTPException(413, f"Upload exceeds {settings.max_upload_mb} MB")
            tmp.write(chunk)
        tmp_path = Path(tmp.name)
    try:
        with open(tmp_path, "rb") as fh:
            if fh.read(4) != b"PK\x03\x04":
                raise SourceError("The upload is not a ZIP archive")
        svc.store_zip(db, p, tmp_path)
    except SourceError as exc:
        raise HTTPException(400, str(exc)) from exc
    finally:
        tmp_path.unlink(missing_ok=True)
    log.info("project %s: uploaded %s (%d bytes)", p.id, file.filename, size)
    return project_detail(db, p)


@router.post("/{project_id}/rescan", response_model=ProjectDetail)
def rescan_project(project_id: int, db: Session = Depends(get_db)):
    p = _get(db, project_id)
    try:
        svc.rescan(db, p)
    except SourceError as exc:
        raise HTTPException(400, str(exc)) from exc
    return project_detail(db, p)


@router.get("/{project_id}/refs")
def project_refs(project_id: int, db: Session = Depends(get_db)):
    p = _get(db, project_id)
    if p.is_git and p.repo_path:
        return list_refs(Path(p.repo_path))
    return {"branches": [], "default": p.default_branch}


@router.get("/{project_id}/analyses", response_model=list[AnalysisOut])
def project_analyses(project_id: int, db: Session = Depends(get_db)):
    _get(db, project_id)
    rows = db.scalars(select(Analysis).where(Analysis.project_id == project_id).order_by(Analysis.created_at.desc()))
    return [analysis_out(a) for a in rows]


@router.post("/{project_id}/analyze", response_model=AnalysisOut, status_code=202)
def analyze(project_id: int, body: AnalyzeRequest, background: BackgroundTasks, db: Session = Depends(get_db)):
    p = _get(db, project_id)
    settings = get_settings()
    title = body.title or ""
    pr_number = None
    if body.mode == "branches":
        if not (body.base_ref and body.head_ref):
            raise HTTPException(422, "base_ref and head_ref are required for a branch comparison")
        if body.base_ref == body.head_ref:
            raise HTTPException(422, "Choose two different branches")
        title = title or f"{body.head_ref} → {body.base_ref}"
    elif body.mode == "diff":
        if not body.diff or not body.diff.strip():
            raise HTTPException(422, "Paste a unified diff")
        if len(body.diff.encode()) > settings.max_diff_kb * 1024:
            raise HTTPException(413, f"Diff exceeds {settings.max_diff_kb} KB")
        if not p.repo_path:
            raise HTTPException(422, "This project has no repository yet. Upload a ZIP or use the sample project first.")
        title = title or "Pasted diff"
    elif body.mode == "github":
        if body.github_repo and not p.github_repo:
            p.github_repo = body.github_repo
        if not p.github_repo:
            raise HTTPException(422, "Connect a GitHub repository to this project first")
        try:
            pr_number = parse_pr(body.pr)
        except SourceError as exc:
            raise HTTPException(422, str(exc)) from exc
        if not pr_number and not (body.base_ref and body.head_ref):
            raise HTTPException(422, "Give a pull request number, or base and head branches")
        title = title or (f"PR #{pr_number}" if pr_number else f"{body.head_ref} → {body.base_ref}")
    a = Analysis(project_id=p.id, mode=body.mode, title=title, base_ref=body.base_ref, head_ref=body.head_ref,
                 pr_number=pr_number, diff_text=body.diff if body.mode == "diff" else None, steps=initial_steps(), status="queued",
                 source_service=body.source_service or None)
    db.add(a)
    db.commit()
    background.add_task(run_analysis, a.id)
    return analysis_out(a)
