"""Executes an analysis and records real step-by-step progress in the database."""
from __future__ import annotations

import logging
import shutil
import traceback
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from ..config import get_settings
from ..db import SessionLocal
from ..engine.analyzer import STEPS, analyze_snapshots
from ..engine.github import GitHubClient, parse_pr, parse_repo
from ..engine.sources import SourceError, apply_diff, archive_ref, diff_refs, new_workdir
from ..models import Analysis

log = logging.getLogger("dependenx.runner")


def initial_steps() -> list[dict]:
    return [{"key": k, "label": label, "status": "pending", "detail": None, "started_at": None, "finished_at": None} for k, label in STEPS]


def _ts() -> str:
    return datetime.now(timezone.utc).isoformat()


def run_analysis(analysis_id: str) -> None:
    db = SessionLocal()
    work: Optional[Path] = None
    try:
        a = db.get(Analysis, analysis_id)
        if a is None:
            return
        project = a.project
        a.status, a.started_at = "running", datetime.now(timezone.utc)
        a.steps = initial_steps()
        db.commit()

        def progress(step: str, status: str, detail: Optional[str] = None) -> None:
            steps = [dict(s) for s in a.steps]
            for s in steps:
                if s["key"] == step:
                    s["status"] = status
                    if detail is not None:
                        s["detail"] = detail
                    if status == "running" and not s["started_at"]:
                        s["started_at"] = _ts()
                    if status in ("done", "failed"):
                        s["finished_at"] = _ts()
            a.steps = steps
            db.commit()

        settings = get_settings()
        work = new_workdir(settings.work_dir, f"{a.id}-")
        base_dir, head_dir = work / "base", work / "head"

        # 1. Repository inspection: build the two snapshots.
        progress("inspect", "running")
        meta = {"project": project.name, "project_id": project.id, "analysis_id": a.id, "mode": a.mode}
        if a.mode == "branches":
            if not (project.is_git and project.repo_path):
                raise SourceError("This project has no git history. Upload a ZIP that includes the .git folder, or paste a diff.")
            repo = Path(project.repo_path)
            archive_ref(repo, a.base_ref, base_dir)
            archive_ref(repo, a.head_ref, head_dir)
            progress("inspect", "done", f"Snapshots of {a.base_ref} and {a.head_ref} extracted with git archive")
            progress("changes", "running")
            changed, _ = diff_refs(repo, a.base_ref, a.head_ref)
        elif a.mode == "diff":
            if not project.repo_path:
                raise SourceError("Upload or select a repository first: the diff is applied on top of it.")
            repo = Path(project.repo_path)
            if project.is_git:
                archive_ref(repo, a.base_ref or project.default_branch or "HEAD", base_dir)
            else:
                shutil.copytree(repo, base_dir, ignore=shutil.ignore_patterns(".git"))
            progress("inspect", "done", f"Base snapshot ready ({a.base_ref or project.default_branch or 'uploaded files'})")
            progress("changes", "running")
            changed = apply_diff(base_dir, a.diff_text or "", head_dir)
        elif a.mode == "github":
            owner, name = parse_repo(project.github_repo or "")
            gh = GitHubClient(settings.github_token, settings.github_api)
            pr = parse_pr(a.pr_number)
            if pr:
                p = gh.pull(owner, name, pr)
                a.base_ref, a.head_ref = p["base"]["ref"], p["head"]["ref"]
                base_sha, head_sha = p["base"]["sha"], p["head"]["sha"]
                head_owner, head_name = p["head"]["repo"]["owner"]["login"], p["head"]["repo"]["name"]
                if not a.title:
                    a.title = f"PR #{pr}: {p['title']}"
            else:
                base_sha, head_sha = a.base_ref, a.head_ref
                head_owner, head_name = owner, name
            limit = settings.max_extract_mb * 1024 * 1024
            gh.download(owner, name, base_sha, base_dir, limit)
            gh.download(head_owner, head_name, head_sha, head_dir, limit)
            progress("inspect", "done", f"Downloaded {owner}/{name} at {str(base_sha)[:10]} and {str(head_sha)[:10]}")
            progress("changes", "running")
            changed, _ = gh.compare(owner, name, base_sha, f"{head_owner}:{a.head_ref}" if head_owner != owner else head_sha)
        else:
            raise SourceError(f"Unknown mode {a.mode}")

        meta["source_service"] = a.source_service
        result = analyze_snapshots(base_dir, head_dir, changed, meta, progress)
        report = result["report"]
        try:
            _finish_report(a, report)
        except Exception as exc:  # noqa: BLE001 - the analysis itself is done; keep it
            log.warning("report finishing step failed for %s: %s", a.id, exc)
            report.setdefault("warnings", []).append("The final touches to this report could not be applied; the results above are complete.")
        a.report, a.graph = report, result["graph"]
        a.summary = report["summary"]
        a.risk_score, a.risk_level = result["risk"]["score"], result["risk"]["level"]
        a.status, a.finished_at = "completed", datetime.now(timezone.utc)
        db.commit()
        log.info("analysis %s completed: %s %s", a.id, a.risk_score, a.risk_level)
    except Exception as exc:  # noqa: BLE001 - recorded on the analysis
        _fail(db, analysis_id, exc)
    finally:
        db.close()
        if work is not None:
            shutil.rmtree(work, ignore_errors=True)


def _finish_report(a: Analysis, report: dict) -> None:
    project = a.project
    if a.source_service:
        keys = {s["key"]: s["name"] for s in report["services"]}
        names = {v: k for k, v in keys.items()}
        chosen = a.source_service if a.source_service in keys else names.get(a.source_service)
        if chosen and chosen not in report["summary"]["changed_service_keys"]:
            report["warnings"].append(
                f"You selected {keys.get(chosen, a.source_service)} as the source service, but the diff changes "
                f"{', '.join(report['summary']['changed_services']) or 'no recognised service'}. Results follow the diff.")
    from .ai import enhance

    report["ai"] = enhance(report)
    report["meta"].update({"title": a.title, "base_ref": a.base_ref, "head_ref": a.head_ref, "pr_number": a.pr_number,
                           "created_at": a.created_at.isoformat() if a.created_at else None, "github_repo": project.github_repo})


def _fail(db, analysis_id: str, exc: Exception) -> None:
    db.rollback()
    a = db.get(Analysis, analysis_id)
    if a is not None:
        steps = [dict(s) for s in (a.steps or initial_steps())]
        for s in steps:
            if s["status"] == "running":
                s["status"], s["finished_at"] = "failed", _ts()
        a.steps = steps
        a.status, a.finished_at = "failed", datetime.now(timezone.utc)
        a.error = str(exc) if isinstance(exc, SourceError) else f"Internal error: {exc}"
        db.commit()
    if not isinstance(exc, SourceError):
        log.error("analysis %s failed\n%s", analysis_id, traceback.format_exc())
