"""Repository scanner: finds services, contracts, events, shared code and config.

The scanner only *reads* files. Nothing in the scanned repository is imported or
executed.
"""
from __future__ import annotations

import logging
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

import yaml

from .facts import ServiceInfo
from .yamlines import load_with_lines

log = logging.getLogger("dependenx.scanner")

SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", ".mypy_cache", ".pytest_cache", "dist", "build", ".tox"}
MAX_FILE_BYTES = 1_000_000
MAX_FILES = 20_000
OPENAPI_NAMES = ("openapi.yaml", "openapi.yml", "openapi.json", "swagger.yaml", "swagger.yml", "swagger.json")
MANIFEST_NAMES = ("dependenx.yaml", "dependenx.yml", "service.yaml", "service.yml")
CRITICALITY = ("low", "medium", "high", "critical")


@dataclass
class EventDef:
    name: str
    file: str
    producer: Optional[str]
    consumers: list[str]
    schema: dict[str, Any]
    lines: dict[tuple, int]


@dataclass
class RepoScan:
    root: str
    services: dict[str, ServiceInfo] = field(default_factory=dict)
    events: dict[str, EventDef] = field(default_factory=dict)
    shared_python: list[str] = field(default_factory=list)
    compose_files: list[str] = field(default_factory=list)
    json_yaml_files: list[str] = field(default_factory=list)
    python_files: list[str] = field(default_factory=list)
    sql_files: list[str] = field(default_factory=list)
    file_count: int = 0
    warnings: list[str] = field(default_factory=list)

    def read(self, rel: str) -> str:
        p = Path(self.root, rel)
        if not p.is_file() or p.stat().st_size > MAX_FILE_BYTES:
            return ""
        return p.read_text(encoding="utf-8", errors="replace")

    def service_of(self, rel_path: str) -> Optional[str]:
        best: Optional[ServiceInfo] = None
        for svc in self.services.values():
            prefix = svc.path.rstrip("/") + "/"
            if svc.path in ("", ".") or rel_path.startswith(prefix):
                if best is None or len(svc.path) > len(best.path):
                    best = svc
        return best.key if best else None

    def resolve_service_ref(self, ref: str) -> Optional[str]:
        """Map a manifest reference / env var / hostname onto a service key."""
        if not ref:
            return None
        token = re.sub(r"[^a-z0-9]+", "_", ref.lower()).strip("_")
        token = re.sub(r"_(url|uri|host|base_url|endpoint|addr|address)$", "", token)
        candidates = {token, token.replace("_", ""), re.sub(r"_?(service|svc|api)$", "", token).strip("_")}
        for svc in self.services.values():
            if svc.tokens() & candidates:
                return svc.key
        return None


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def _walk(root: Path):
    count = 0
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith("."))
        for fn in sorted(filenames):
            p = Path(dirpath, fn)
            if p.is_symlink():
                continue
            count += 1
            if count > MAX_FILES:
                return
            yield p


def scan_repository(root: str | Path) -> RepoScan:
    root = Path(root)
    scan = RepoScan(root=str(root))
    files = [p for p in _walk(root)]
    scan.file_count = len(files)
    rels = [p.relative_to(root).as_posix() for p in files]

    # 1. Service directories: a directory holding a manifest or an OpenAPI spec.
    service_dirs: dict[str, dict[str, str]] = {}
    for rel in rels:
        name = rel.rsplit("/", 1)[-1].lower()
        d = rel.rsplit("/", 1)[0] if "/" in rel else ""
        if name in MANIFEST_NAMES:
            service_dirs.setdefault(d, {})["manifest"] = rel
        elif name in OPENAPI_NAMES:
            service_dirs.setdefault(d, {})["openapi"] = rel
    # Fallback convention: services/<name>/ containing Python code.
    for rel in rels:
        m = re.match(r"^(services|apps|microservices)/([^/]+)/.*\.py$", rel)
        if m:
            service_dirs.setdefault(f"{m.group(1)}/{m.group(2)}", {})

    for d, found in sorted(service_dirs.items()):
        manifest: dict[str, Any] = {}
        if "manifest" in found:
            try:
                manifest = yaml.safe_load(scan.read(found["manifest"])) or {}
            except yaml.YAMLError as exc:
                scan.warnings.append(f"Could not parse {found['manifest']}: {exc}")
        title = None
        if "openapi" in found:
            try:
                spec, _ = load_with_lines(scan.read(found["openapi"]))
                title = (spec or {}).get("info", {}).get("title")
            except Exception as exc:  # noqa: BLE001 - report, keep scanning
                scan.warnings.append(f"Could not parse {found['openapi']}: {exc}")
        dir_name = d.rsplit("/", 1)[-1] if d else root.name
        name = manifest.get("name") or title or dir_name.replace("_", " ").replace("-", " ").title()
        key = manifest.get("key") or _slug(dir_name if dir_name else name)
        crit = str(manifest.get("criticality", "medium")).lower()
        svc = ServiceInfo(
            key=key,
            name=str(name),
            path=d,
            criticality=crit if crit in CRITICALITY else "medium",
            owner=str(manifest.get("owner", "")),
            description=str(manifest.get("description", "")),
            openapi_file=found.get("openapi"),
            manifest_file=found.get("manifest"),
            declared_deps=[
                {"service": str(x.get("service")), "reason": str(x.get("reason", ""))} if isinstance(x, dict) else {"service": str(x), "reason": ""}
                for x in (manifest.get("depends_on") or [])
            ],
            publishes=[str(x) for x in (manifest.get("publishes") or [])],
            consumes=[str(x) for x in (manifest.get("consumes") or [])],
            db_owns=[str(x) for x in ((manifest.get("database") or {}).get("owns") or [])],
            db_reads=[
                {"table": str(x.get("table")), "columns": [str(c) for c in (x.get("columns") or [])]} if isinstance(x, dict)
                else {"table": str(x), "columns": []}
                for x in ((manifest.get("database") or {}).get("reads") or [])
            ],
        )
        if key in scan.services:
            scan.warnings.append(f"Duplicate service key {key!r} in {d}; keeping the first one")
            continue
        scan.services[key] = svc

    # 2. Classify the remaining files.
    for rel in rels:
        lower = rel.lower()
        owner = scan.service_of(rel)
        if lower.endswith(".py"):
            base = lower.rsplit("/", 1)[-1]
            is_test = base.startswith("test_") or base.endswith("_test.py") or "/tests/" in "/" + lower or base == "conftest.py"
            if is_test:
                if owner:
                    scan.services[owner].test_files.append(rel)
                continue
            scan.python_files.append(rel)
            if owner:
                scan.services[owner].python_files.append(rel)
            else:
                scan.shared_python.append(rel)
        elif lower.endswith(".sql"):
            scan.sql_files.append(rel)
            if owner:
                scan.services[owner].sql_files.append(rel)
        elif lower.endswith((".yaml", ".yml", ".json")):
            scan.json_yaml_files.append(rel)
            base = lower.rsplit("/", 1)[-1]
            if base.startswith(("docker-compose", "compose")):
                scan.compose_files.append(rel)
            elif base not in MANIFEST_NAMES and base not in OPENAPI_NAMES:
                _maybe_event(scan, rel)
    return scan


def _maybe_event(scan: RepoScan, rel: str) -> None:
    text = scan.read(rel)
    if not text or ("schema" not in text) or ("name" not in text):
        return
    try:
        data, lines = load_with_lines(text)
    except Exception:  # noqa: BLE001 - not every YAML file is ours
        return
    if not isinstance(data, dict) or "name" not in data or "schema" not in data:
        return
    if "producer" not in data and "consumers" not in data:
        return
    producer = scan.resolve_service_ref(str(data.get("producer", ""))) if data.get("producer") else None
    consumers = [c for c in (scan.resolve_service_ref(str(x)) for x in data.get("consumers") or []) if c]
    scan.events[str(data["name"])] = EventDef(
        name=str(data["name"]), file=rel, producer=producer, consumers=consumers,
        schema=data.get("schema") or {}, lines=lines,
    )


def compose_environment(scan: RepoScan) -> dict[str, dict[str, tuple[str, str, int]]]:
    """service key -> {ENV_VAR: (value, file, line)} from docker-compose files."""
    out: dict[str, dict[str, tuple[str, str, int]]] = {}
    for rel in scan.compose_files:
        try:
            data, lines = load_with_lines(scan.read(rel))
        except Exception:  # noqa: BLE001
            continue
        for name, body in ((data or {}).get("services") or {}).items():
            key = scan.resolve_service_ref(name)
            if not key or not isinstance(body, dict):
                continue
            env = body.get("environment") or {}
            if isinstance(env, list):
                env = dict(str(e).split("=", 1) for e in env if "=" in str(e))
            for var, value in env.items():
                line = lines.get(("services", name, "environment", var), lines.get(("services", name), 0))
                out.setdefault(key, {})[str(var)] = (str(value), rel, line)
    return out
