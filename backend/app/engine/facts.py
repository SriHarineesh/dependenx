"""Plain data structures shared by the analysis engine."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Optional

# A "channel" is something one service exposes and another consumes:
#   ("http", provider_key, METHOD, "/normalised/{}/path")
#   ("event", event_name)
#   ("db", table_name)
Channel = tuple


def norm_path(path: str) -> str:
    """'/users/{user_id}' and '/users/{id}' both become '/users/{}'."""
    import re

    path = path.split("?", 1)[0]
    path = re.sub(r"\{[^}]*\}", "{}", path)
    if len(path) > 1 and path.endswith("/"):
        path = path[:-1]
    return path or "/"


# Original (un-normalised) paths for display, filled while parsing contracts and code.
DISPLAY_PATHS: dict[tuple, str] = {}


def remember_path(ch: Channel, path: str) -> None:
    DISPLAY_PATHS.setdefault(tuple(ch), path)


def channel_label(ch: Channel) -> str:
    if ch and ch[0] == "db":
        return f"table {ch[1]}"
    if ch and ch[0] == "http":
        return f"{ch[2]} {DISPLAY_PATHS.get(tuple(ch), ch[3])}"
    if ch and ch[0] == "event":
        return f"event {ch[1]}"
    if ch and ch[0] == "code":
        return f"'{ch[2]}' in {ch[1]}"
    if ch and ch[0] == "grpc":
        return f"gRPC {ch[1]}" + (f".{ch[2]}" if len(ch) > 2 and ch[2] else "")
    return str(ch)


@dataclass
class Evidence:
    file: str
    line: Optional[int]
    snippet: str = ""
    kind: str = "code"  # code | openapi | event-schema | manifest | config | diff | sql
    side: str = ""  # "before" / "after" for contract evidence taken from one version

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class ServiceInfo:
    key: str
    name: str
    path: str  # directory relative to repo root
    criticality: str = "medium"
    owner: str = ""
    description: str = ""
    openapi_file: Optional[str] = None
    manifest_file: Optional[str] = None
    declared_deps: list[dict[str, str]] = field(default_factory=list)
    publishes: list[str] = field(default_factory=list)
    consumes: list[str] = field(default_factory=list)
    python_files: list[str] = field(default_factory=list)
    source_files: list[str] = field(default_factory=list)  # non-Python code (Go, JS, C#, Java), read as text
    test_files: list[str] = field(default_factory=list)
    sql_files: list[str] = field(default_factory=list)
    db_owns: list[str] = field(default_factory=list)
    db_reads: list[dict[str, Any]] = field(default_factory=list)  # [{"table": t, "columns": [...]}]
    language: str = "python"
    aliases: list[str] = field(default_factory=list)  # other names: compose service, folder without the shared prefix

    def tokens(self) -> set[str]:
        """Names other code may use to refer to this service (env vars, hosts)."""
        import re

        base = {self.key, self.name, self.path.rstrip("/").split("/")[-1], *self.aliases}
        out: set[str] = set()
        for b in base:
            t = re.sub(r"[^a-z0-9]+", "_", b.lower()).strip("_")
            if not t:
                continue
            out.add(t)
            out.add(t.replace("_", ""))
            short = re.sub(r"_?(service|svc|api)$", "", t).strip("_")
            if short:
                out.add(short)
        return out

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d.pop("python_files", None)
        d.pop("test_files", None)
        d.pop("source_files", None)
        d["source_file_count"] = len(self.source_files)
        d["python_file_count"] = len(self.python_files)
        d["test_file_count"] = len(self.test_files)
        return d


@dataclass
class HttpCall:
    service: str
    provider: str
    method: str
    path: str  # as written, with {param} placeholders
    file: str
    line: int
    function: str
    snippet: str = ""

    @property
    def channel(self) -> Channel:
        return ("http", self.provider, self.method.upper(), norm_path(self.path))


@dataclass
class FieldRead:
    service: str
    channel: Channel
    field: str
    file: str
    line: int
    snippet: str = ""
    via: str = ""  # variable or function that carried the payload


@dataclass
class Propagation:
    """Service copies a consumed field into something it outputs."""

    service: str
    source_channel: Channel
    source_field: str
    out_channel: Channel  # ("http", self, METHOD, path) or ("event", name)
    out_key: str
    file: str
    line: int
    snippet: str = ""


@dataclass
class EventUse:
    service: str
    event: str
    role: str  # producer | consumer
    file: str
    line: int
    keys: list[str] = field(default_factory=list)
    key_lines: dict[str, int] = field(default_factory=dict)


@dataclass
class RouteHandler:
    service: str
    method: str
    path: str
    function: str
    file: str
    line: int
    returned_keys: dict[str, int] = field(default_factory=dict)  # key -> line


@dataclass
class SharedImport:
    service: str
    module: str
    names: list[str]
    file: str
    line: int


@dataclass
class Dependency:
    consumer: str
    provider: str
    type: str  # http | event | declared | config | shared_model | database
    confidence: str  # confirmed | inferred | declared
    score: float
    description: str
    evidence: list[Evidence] = field(default_factory=list)
    channel: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.provider,
            "target": self.consumer,
            "consumer": self.consumer,
            "provider": self.provider,
            "type": self.type,
            "confidence": self.confidence,
            "confidence_score": self.score,
            "description": self.description,
            "channel": self.channel,
            "evidence": [e.to_dict() for e in self.evidence],
        }
