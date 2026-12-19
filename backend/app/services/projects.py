"""Project-level operations: creating the sample, storing uploads, scanning architecture."""
from __future__ import annotations

import logging
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import BACKEND_DIR, get_settings
from ..engine.analyzer import scan_summary
from ..engine.github import GitHubClient, parse_repo
from ..engine.sources import (
    SourceError, archive_ref, create_sample_repo, is_git_repo, list_refs, new_workdir, safe_extract_zip, sanitize_git_dir,
)
from ..models import DependencyRecord, Project, ServiceRecord

log = logging.getLogger("dependenx.projects")
SAMPLES_DIR = BACKEND_DIR / "samples" / (get_settings().sample or "online-boutique")


def _sample_meta() -> dict:
    import yaml

    return yaml.safe_load((SAMPLES_DIR / "scenarios.yaml").read_text()).get("project") or {}


SAMPLE_NAME = str(_sample_meta().get("name", "Sample project"))


def project_dir(project: Project) -> Path:
    return get_settings().repos_dir / f"project-{project.id}"


def rescan(db: Session, project: Project) -> None:
    """Scan the project's default snapshot and store services + dependencies."""
    if not project.repo_path or not Path(project.repo_path).exists():
        return
    repo = Path(project.repo_path)
    tmp: Optional[Path] = None
    try:
        if project.is_git:
            refs = list_refs(repo)
            ref = project.default_branch or refs["default"] or (refs["branches"][0] if refs["branches"] else None)
            if not ref:
                raise SourceError("The repository has no commits")
            tmp = new_workdir(get_settings().work_dir, "scan-")
            archive_ref(repo, ref, tmp)
            root = tmp
        else:
            root = repo
        summary = scan_summary(root)
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)
    project.services.clear()
    project.dependencies.clear()
    db.flush()
    for s in summary["services"]:
        project.services.append(ServiceRecord(key=s["key"], name=s["name"], path=s["path"], criticality=s["criticality"],
                                              owner=s["owner"], description=s["description"], openapi_file=s["openapi_file"]))
    for d in summary["dependencies"]:
        project.dependencies.append(DependencyRecord(provider=d["provider"], consumer=d["consumer"], type=d["type"],
                                                     confidence=d["confidence"], confidence_score=d["confidence_score"],
                                                     description=d["description"], channel=d["channel"], evidence=d["evidence"]))
    project.file_count = summary["file_count"]
    project.scan_warnings = summary["warnings"]
    project.architecture = {"graph": summary["graph"], "events": summary["events"], "cycles": summary["cycles"]}
    project.scanned_at = datetime.now(timezone.utc)
    db.commit()


def install_sample(db: Session, project: Project) -> Project:
    dest = project_dir(project)
    meta = create_sample_repo(SAMPLES_DIR, dest)
    project.source_type = "sample"
    project.repo_path = str(dest)
    project.is_git = True
    project.default_branch = meta["project"]["default_branch"]
    if not project.description:
        project.description = meta["project"]["description"]
    db.commit()
    rescan(db, project)
    _marker(project).write_text(str(_sample_version()))
    return project


def _sample_version() -> int:
    import yaml

    return int((yaml.safe_load((SAMPLES_DIR / "scenarios.yaml").read_text()).get("project") or {}).get("version", 1))


def _marker(project: Project) -> Path:
    d = project_dir(project)
    return d.parent / f"{d.name}.sample-version"


def ensure_sample_project(db: Session) -> Project:
    existing = db.scalars(select(Project).where(Project.source_type == "sample")).first()
    if existing and existing.repo_path and Path(existing.repo_path).exists():
        m = _marker(existing)
        if m.exists() and m.read_text().strip() == str(_sample_version()):
            return existing
        # The bundled sample changed: rebuild its repository. Analyses of a different sample are removed,
        # because their reports describe services that are no longer in the project.
        if existing.name != SAMPLE_NAME:
            from ..models import Analysis

            for a in db.scalars(select(Analysis).where(Analysis.project_id == existing.id)).all():
                db.delete(a)
        existing.name = SAMPLE_NAME
        existing.description = ""
    if existing is None:
        existing = Project(name=SAMPLE_NAME, description="", source_type="sample")
        db.add(existing)
        db.commit()
    return install_sample(db, existing)


def store_zip(db: Session, project: Project, zip_path: Path) -> Project:
    s = get_settings()
    staging = new_workdir(s.work_dir, "upload-")
    try:
        safe_extract_zip(zip_path, staging, max_bytes=s.max_extract_mb * 1024 * 1024, max_files=s.max_extract_files)
        dest = project_dir(project)
        if dest.exists():
            shutil.rmtree(dest)
        shutil.move(str(staging), dest)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    sanitize_git_dir(dest)
    project.repo_path = str(dest)
    project.is_git = is_git_repo(dest)
    project.source_type = "zip"
    project.default_branch = list_refs(dest)["default"] if project.is_git else None
    db.commit()
    rescan(db, project)
    return project


def connect_github(db: Session, project: Project, repo_text: str) -> Project:
    s = get_settings()
    owner, name = parse_repo(repo_text)
    gh = GitHubClient(s.github_token, s.github_api)
    info = gh.repo(owner, name)
    dest = project_dir(project)
    if dest.exists():
        shutil.rmtree(dest)
    gh.download(owner, name, info["default_branch"], dest, s.max_extract_mb * 1024 * 1024)
    project.github_repo = f"{owner}/{name}"
    project.default_branch = info["default_branch"]
    project.repo_path = str(dest)
    project.is_git = False
    project.source_type = "github"
    db.commit()
    rescan(db, project)
    return project


def branches_for(project: Project) -> list[str]:
    if project.is_git and project.repo_path and Path(project.repo_path).exists():
        return list_refs(Path(project.repo_path))["branches"]
    return []


def delete_project_files(project: Project) -> None:
    d = project_dir(project)
    if d.exists():
        shutil.rmtree(d, ignore_errors=True)
