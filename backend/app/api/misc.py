from __future__ import annotations

import yaml
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..engine.github import GitHubClient
from ..engine.sources import SourceError, diff_refs
from ..models import Analysis, DependencyRecord, Project, ServiceRecord
from ..services.projects import SAMPLES_DIR, ensure_sample_project
from .analyses import analysis_out
from .projects import project_detail

router = APIRouter(tags=["meta"])


@router.get("/api/health")
def health(db: Session = Depends(get_db)):
    db.execute(select(1))
    s = get_settings()
    return {"status": "ok", "database": s.db_url.split(":", 1)[0], "github_token_configured": bool(s.github_token),
            "ai": "gemini" if s.gemini_api_key else "rule-based", "google_sign_in": bool(s.google_client_id), "version": "2.1.0"}


@router.get("/api/dashboard")
def dashboard(db: Session = Depends(get_db)):
    completed = select(Analysis).where(Analysis.status == "completed")
    dist = {lvl: db.scalar(select(func.count()).select_from(Analysis).where(Analysis.risk_level == lvl)) or 0 for lvl in ("LOW", "MEDIUM", "HIGH")}
    recent = db.scalars(select(Analysis).order_by(Analysis.created_at.desc()).limit(8)).all()
    timeline = [{"id": a.id, "created_at": a.created_at.isoformat(), "risk_score": a.risk_score, "risk_level": a.risk_level, "title": a.title}
                for a in db.scalars(completed.order_by(Analysis.created_at.asc()).limit(50))]
    return {
        "projects": db.scalar(select(func.count()).select_from(Project)) or 0,
        "services": db.scalar(select(func.count()).select_from(ServiceRecord)) or 0,
        "dependencies": db.scalar(select(func.count()).select_from(DependencyRecord)) or 0,
        "analyses": db.scalar(select(func.count()).select_from(Analysis)) or 0,
        "completed_analyses": db.scalar(select(func.count()).select_from(Analysis).where(Analysis.status == "completed")) or 0,
        "high_risk": dist["HIGH"],
        "changes_detected": sum((a.summary or {}).get("changed_files", 0) for a in db.scalars(completed)),
        "affected_services": sum(len((a.summary or {}).get("direct", [])) + len((a.summary or {}).get("indirect", [])) + len((a.summary or {}).get("potential", []))
                                 for a in db.scalars(completed)),
        "risk_distribution": [{"level": k, "count": v} for k, v in dist.items()],
        "recent": [analysis_out(a).model_dump(mode="json") for a in recent],
        "timeline": timeline,
    }


@router.get("/api/samples")
def samples():
    meta = yaml.safe_load((SAMPLES_DIR / "scenarios.yaml").read_text())
    return meta


@router.post("/api/samples/install")
def install_sample(db: Session = Depends(get_db)):
    p = ensure_sample_project(db)
    return project_detail(db, p)


@router.get("/api/samples/graph")
def sample_graph(db: Session = Depends(get_db)):
    p = ensure_sample_project(db)
    return (p.architecture or {}).get("graph") or {"nodes": [], "edges": []}


@router.get("/api/samples/diff")
def sample_diff(branch: str, db: Session = Depends(get_db)):
    """The unified diff of a sample scenario branch, to try the paste-a-diff flow."""
    p = ensure_sample_project(db)
    meta = yaml.safe_load((SAMPLES_DIR / "scenarios.yaml").read_text())
    if branch not in {s["branch"] for s in meta["scenarios"]}:
        raise HTTPException(404, "Unknown sample scenario")
    from pathlib import Path

    _, text = diff_refs(Path(p.repo_path), "main", branch)
    return {"branch": branch, "diff": text}


@router.get("/api/github/status")
def github_status():
    s = get_settings()
    return {"token_configured": bool(s.github_token), "api": s.github_api,
            "note": "Public repositories work without a token (60 requests/hour). Set DEPENDENX_GITHUB_TOKEN on the server for private repositories."}


@router.get("/api/github/{owner}/{name}/pulls")
def github_pulls(owner: str, name: str):
    s = get_settings()
    try:
        gh = GitHubClient(s.github_token, s.github_api)
        return {"pulls": gh.pulls(owner, name), "branches": gh.branches(owner, name)}
    except SourceError as exc:
        raise HTTPException(400, str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - network problems
        raise HTTPException(502, f"Could not reach GitHub: {exc}") from exc
