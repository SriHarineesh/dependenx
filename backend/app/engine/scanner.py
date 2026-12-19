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
# Source code in other languages is read as text (regular expressions, never executed).
SOURCE_EXT = {
    ".go": "go", ".js": "javascript", ".mjs": "javascript", ".cjs": "javascript", ".jsx": "javascript", ".ts": "typescript",
    ".tsx": "typescript", ".cs": "csharp", ".fs": "fsharp", ".vb": "visualbasic", ".java": "java", ".kt": "kotlin", ".kts": "kotlin",
    ".scala": "scala", ".groovy": "groovy", ".clj": "clojure", ".rb": "ruby", ".php": "php", ".rs": "rust", ".ex": "elixir",
    ".exs": "elixir", ".erl": "erlang", ".c": "c", ".h": "c", ".cc": "cpp", ".cpp": "cpp", ".cxx": "cpp", ".hpp": "cpp",
    ".swift": "swift", ".m": "objective-c", ".dart": "dart", ".lua": "lua", ".pl": "perl", ".pm": "perl", ".r": "r",
    ".jl": "julia", ".hs": "haskell", ".ml": "ocaml", ".zig": "zig", ".nim": "nim", ".cr": "crystal", ".v": "v",
}
LANG_NAMES = {"python": "Python", "go": "Go", "javascript": "JavaScript", "typescript": "TypeScript", "csharp": "C#", "fsharp": "F#",
              "visualbasic": "Visual Basic", "java": "Java", "kotlin": "Kotlin", "scala": "Scala", "groovy": "Groovy", "clojure": "Clojure",
              "ruby": "Ruby", "php": "PHP", "rust": "Rust", "elixir": "Elixir", "erlang": "Erlang", "c": "C", "cpp": "C++", "swift": "Swift",
              "objective-c": "Objective-C", "dart": "Dart", "lua": "Lua", "perl": "Perl", "r": "R", "julia": "Julia", "haskell": "Haskell",
              "ocaml": "OCaml", "zig": "Zig", "nim": "Nim", "crystal": "Crystal", "v": "V", "image": "Container image"}
# Files that mark a folder as something that is built and deployed on its own.
BUILD_FILES = {"dockerfile", "containerfile", "pom.xml", "build.gradle", "build.gradle.kts", "package.json", "go.mod", "cargo.toml",
               "gemfile", "composer.json", "mix.exs", "rebar.config", "requirements.txt", "pyproject.toml", "setup.py", "pipfile",
               "cmakelists.txt", "makefile", "pubspec.yaml", "project.clj", "deps.edn", "build.sbt", "package.swift", "stack.yaml",
               "deno.json", "app.yaml", "procfile"}
BUILD_SUFFIXES = (".csproj", ".fsproj", ".vbproj")
NOT_SERVICE_DIRS = {"docker", "docs", "doc", "scripts", "script", "test", "tests", "e2e", "k8s", "kubernetes", "helm", "charts", "chart",
                    "deploy", "deployment", "deployments", "infra", "infrastructure", "ops", "tools", "examples", "example", "vendor",
                    "third_party", "static", "public", "assets", "config", "configs", "hack", "dcos", "openshift", "swarm", "terraform",
                    "migrations", "fixtures", "samples", "benchmarks", "ci", "build", "bin", "lib", "libs", "pkg", "internal", "proto", "protos"}
GENERATED = re.compile(r"(^|/)(genproto|generated)/|\.pb\.go$|_pb2(_grpc)?\.py$|\.pb\.(js|ts)$|Grpc\.java$")


def is_generated(rel: str) -> bool:
    return bool(GENERATED.search(rel))


def _is_test(rel: str) -> bool:
    lower = rel.lower()
    base = lower.rsplit("/", 1)[-1]
    return (base.startswith("test_") or base.endswith(("_test.py", "_test.go", ".test.js", ".test.ts", ".spec.js", ".spec.ts", "tests.cs", "test.java"))
            or "/tests/" in "/" + lower or "/test/" in "/" + lower or base == "conftest.py")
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
    config_files: list[str] = field(default_factory=list)  # .conf/.properties/.toml/.env and service YAML, searched as text
    other_files: dict[str, int] = field(default_factory=dict)  # extension -> count of files not read
    proto_files: list[str] = field(default_factory=list)
    k8s_files: list[str] = field(default_factory=list)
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
    # Fallback convention: src/<name>/ (or services/<name>/) holding a Dockerfile, as in polyglot repos.
    for rel in rels:
        m = re.match(r"^(src|services|apps|microservices)/([^/]+)/(?:[^/]+/){0,2}Dockerfile$", rel)
        if m and not any(d == f"{m.group(1)}/{m.group(2)}" or d.startswith(f"{m.group(1)}/{m.group(2)}/") for d in service_dirs):
            service_dirs.setdefault(f"{m.group(1)}/{m.group(2)}", {})

    # Polyglot convention: a folder that is built on its own (Dockerfile, pom.xml, package.json, go.mod, Cargo.toml,
    # *.csproj, Gemfile, composer.json, mix.exs ...) and holds source code. The topmost such folder wins.
    compose_dirs, compose_images = _compose_services(scan, root, [r for r in rels if r.rsplit("/", 1)[-1].lower().startswith(("docker-compose", "compose")) and r.lower().endswith((".yml", ".yaml"))])
    code_dirs: set[str] = set()
    for rel in rels:
        ext = "." + rel.rsplit(".", 1)[-1].lower() if "." in rel.rsplit("/", 1)[-1] else ""
        if ext in SOURCE_EXT or ext == ".py":
            parts = rel.split("/")[:-1]
            for i in range(1, len(parts) + 1):
                code_dirs.add("/".join(parts[:i]))
    cands: set[str] = set(d for d in compose_dirs.values() if d and d in code_dirs and not any(p.lower() in NOT_SERVICE_DIRS for p in d.split("/")))
    for rel in rels:
        base = rel.rsplit("/", 1)[-1].lower()
        if "/" not in rel or not (base in BUILD_FILES or base.endswith(BUILD_SUFFIXES)):
            continue
        d = rel.rsplit("/", 1)[0]
        if d.count("/") > 3 or any(p.lower() in NOT_SERVICE_DIRS or p.startswith(".") for p in d.split("/")):
            continue
        if d in code_dirs:
            cands.add(d)
    taken = set(service_dirs)
    for d in sorted(cands, key=lambda x: (x.count("/"), x)):
        if any(d == t or d.startswith(t + "/") or t.startswith(d + "/") for t in taken):
            continue
        taken.add(d)
        service_dirs.setdefault(d, {})
    # A repository that is one application (no service folders): the whole repository is one service.
    if not service_dirs and any(c for c in code_dirs) or (not service_dirs and any(
            ("." + r.rsplit(".", 1)[-1].lower()) in SOURCE_EXT or r.endswith(".py") for r in rels if "/" not in r)):
        service_dirs[""] = {}
    aliases: dict[str, set[str]] = {}
    for name, d in compose_dirs.items():
        owner_dir = next((t for t in service_dirs if d == t or d.startswith(t + "/")), None)
        if owner_dir is not None:
            aliases.setdefault(owner_dir, set()).add(name)
    prefix = _common_prefix([d.rsplit("/", 1)[-1] for d in service_dirs])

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
        dir_name = d.rsplit("/", 1)[-1] if d else (root.name if found else "app")
        short = dir_name[len(prefix):] if prefix and dir_name.startswith(prefix) and len(dir_name) > len(prefix) else dir_name
        name = manifest.get("name") or title or short.replace("_", " ").replace("-", " ").title()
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
        svc.aliases = sorted(aliases.get(d, set()) | ({dir_name[len(prefix):]} if prefix and dir_name.startswith(prefix) and len(dir_name) > len(prefix) else set()))
        if key in scan.services:
            scan.warnings.append(f"Duplicate service key {key!r} in {d}; keeping the first one")
            continue
        scan.services[key] = svc
    # A compose service that runs a pre-built image of one of the folders (customers-service for
    # spring-petclinic-customers-service) becomes another name for that service. Images with no code in
    # the repository (databases, brokers) are left out of the graph.
    for name, (image, file) in compose_images.items():
        token = _slug(name)
        img = _slug(image.rsplit("/", 1)[-1].split(":", 1)[0])
        for svc in scan.services.values():
            folder = _slug(svc.path.rstrip("/").split("/")[-1])
            if folder and (folder == token or folder.endswith("-" + token) or folder == img or img.endswith(folder)):
                if name not in svc.aliases:
                    svc.aliases.append(name)
                break

    # 2. Classify the remaining files.
    for rel in rels:
        lower = rel.lower()
        owner = scan.service_of(rel)
        ext = "." + lower.rsplit(".", 1)[-1] if "." in lower.rsplit("/", 1)[-1] else ""
        if ext in SOURCE_EXT or lower.endswith(".py"):
            if is_generated(rel):
                continue
            if _is_test(rel):
                if owner:
                    scan.services[owner].test_files.append(rel)
                continue
            if ext in SOURCE_EXT:
                if owner:
                    scan.services[owner].source_files.append(rel)
                continue
        if lower.endswith(".proto"):
            scan.proto_files.append(rel)
            continue
        if lower.endswith(".py"):
            scan.python_files.append(rel)
            if owner:
                scan.services[owner].python_files.append(rel)
            else:
                scan.shared_python.append(rel)
        elif lower.endswith((".conf", ".properties", ".toml", ".ini", ".env", ".template", ".tpl", ".xml", ".gradle")) and owner:
            scan.config_files.append(rel)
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
                if lower.endswith((".yaml", ".yml")) and _is_k8s(scan, rel):
                    scan.k8s_files.append(rel)
                else:
                    _maybe_event(scan, rel)
                    if owner and lower.endswith((".yaml", ".yml")):
                        scan.config_files.append(rel)
        else:
            ext = "." + lower.rsplit(".", 1)[-1] if "." in lower.rsplit("/", 1)[-1] else "(none)"
            scan.other_files[ext] = scan.other_files.get(ext, 0) + 1
    for svc in scan.services.values():
        counts: dict[str, int] = {}
        for f in svc.source_files:
            lang = SOURCE_EXT["." + f.rsplit(".", 1)[-1].lower()]
            counts[lang] = counts.get(lang, 0) + 1
        if svc.python_files:
            counts["python"] = counts.get("python", 0) + len(svc.python_files)
        if counts:
            svc.language = max(counts, key=lambda k: counts[k])
    return scan


def _common_prefix(names: list[str]) -> str:
    """'spring-petclinic-' for spring-petclinic-customers-service, spring-petclinic-vets-service ..."""
    names = [n for n in names if n]
    if len(names) < 3:
        return ""
    pre = names[0]
    for n in names[1:]:
        while not n.startswith(pre):
            pre = pre[:-1]
    cut = max(pre.rfind("-"), pre.rfind("_"))
    return pre[:cut + 1] if cut > 2 else ""


def _compose_services(scan: RepoScan, root: Path, files: list[str]) -> tuple[dict[str, str], dict[str, tuple[str, str]]]:
    """compose service name -> build folder, and image-only services -> (image, file)."""
    dirs: dict[str, str] = {}
    images: dict[str, tuple[str, str]] = {}
    for rel in files:
        try:
            data = yaml.safe_load(scan.read(rel)) or {}
        except yaml.YAMLError:
            continue
        base = rel.rsplit("/", 1)[0] if "/" in rel else ""
        for name, body in ((data or {}).get("services") or {}).items() if isinstance(data, dict) else []:
            if not isinstance(body, dict):
                continue
            build = body.get("build")
            if build:
                ctx = build if isinstance(build, str) else str(build.get("context", "."))
                dockerfile = None if isinstance(build, str) else build.get("dockerfile")
                folder = os.path.normpath(os.path.join(base, ctx)).replace("\\", "/")
                if dockerfile and folder in (".", ""):
                    folder = os.path.dirname(os.path.normpath(os.path.join(base, ctx, str(dockerfile)))).replace("\\", "/")
                if folder.startswith(".."):
                    continue
                dirs[str(name)] = "" if folder == "." else folder
            elif body.get("image"):
                images.setdefault(str(name), (str(body["image"]), rel))
    return dirs, images


def _is_k8s(scan: RepoScan, rel: str) -> bool:
    text = scan.read(rel)
    return bool(re.search(r"^kind:\s*(Deployment|StatefulSet|DaemonSet|Job|CronJob)\s*$", text, re.M)) and "apiVersion:" in text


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
