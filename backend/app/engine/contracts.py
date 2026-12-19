"""Contract extraction and deterministic breaking-change rules.

Compares the old (base) and new (head) versions of:
  * OpenAPI operations, request bodies and response bodies
  * event schemas (``name`` + ``schema`` YAML/JSON definitions)
  * keys returned by route handlers in code (catches changes not mirrored in the spec)
  * shared Python models (annotated class attributes)
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

from .facts import Channel, Evidence, channel_label, norm_path, remember_path


def _before(*a) -> Evidence:
    return Evidence(*a, side="before")


def _after(*a) -> Evidence:
    return Evidence(*a, side="after")
from .yamlines import load_with_lines

HTTP_VERBS = ("get", "post", "put", "patch", "delete")

# Change kinds. "breaking" kinds can break an existing consumer.
BREAKING_KINDS = {
    "removed_endpoint", "renamed_response_field", "removed_response_field", "changed_field_type",
    "incompatible_request", "removed_shared_model", "removed_event", "renamed_event_field",
    "removed_event_field", "changed_event_field_type", "removed_model_field", "renamed_model_field",
    "changed_model_field_type",
    # database schema (detected in database.py)
    "renamed_db_column", "removed_db_column", "changed_db_column_type", "removed_db_table",
    # gRPC / protobuf (detected in grpc.py)
    "renamed_proto_field", "removed_proto_field", "changed_proto_field_type", "changed_proto_field_number",
    "removed_rpc", "changed_rpc_signature", "removed_proto_message", "removed_grpc_service",
    # any language, inferred from changed lines (polyglot.py)
    "renamed_code_field", "removed_code_field", "removed_route",
}
POTENTIALLY_BREAKING = {"response_field_now_optional", "config_changed", "config_removed"}


@dataclass
class FieldSpec:
    type: str
    required: bool
    line: Optional[int]
    schema: str  # component name or "inline"


@dataclass
class Operation:
    service: str
    method: str
    path: str
    file: str
    line: Optional[int]
    response: dict[str, FieldSpec] = field(default_factory=dict)
    response_schema: Optional[str] = None
    request: dict[str, FieldSpec] = field(default_factory=dict)
    request_schema: Optional[str] = None

    @property
    def channel(self) -> Channel:
        return ("http", self.service, self.method, norm_path(self.path))


@dataclass
class ContractChange:
    id: str
    kind: str
    service: str
    channel: Optional[Channel]
    element: str
    field: Optional[str]
    previous: Optional[str]
    new: Optional[str]
    breaking: bool
    confidence: str  # high | medium | low
    description: str
    evidence: list[Evidence] = field(default_factory=list)
    model: Optional[str] = None  # for shared models

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "service": self.service,
            "channel": channel_label(self.channel) if self.channel else None,
            "element": self.element,
            "field": self.field,
            "previous": self.previous,
            "new": self.new,
            "breaking": self.breaking,
            "confidence": self.confidence,
            "description": self.description,
            "evidence": [e.to_dict() for e in self.evidence],
            "model": self.model,
        }


# ----------------------------------------------------------------- OpenAPI
def _resolve(spec: dict, schema: Any) -> tuple[dict, Optional[str]]:
    if isinstance(schema, dict) and "$ref" in schema:
        ref = str(schema["$ref"])
        if ref.startswith("#/components/schemas/"):
            name = ref.rsplit("/", 1)[-1]
            return (spec.get("components", {}).get("schemas", {}).get(name) or {}), name
        if ref.startswith("#/definitions/"):  # Swagger 2
            name = ref.rsplit("/", 1)[-1]
            return (spec.get("definitions", {}).get(name) or {}), name
    return (schema if isinstance(schema, dict) else {}), None


def _type_of(spec: dict, schema: Any) -> str:
    s, name = _resolve(spec, schema)
    if name:
        return name
    t = s.get("type", "object" if "properties" in s else "any")
    if t == "array":
        return f"array<{_type_of(spec, s.get('items', {}))}>"
    if s.get("format"):
        return f"{t}({s['format']})"
    return str(t)


def _flatten(spec: dict, lines: dict, schema: Any, prefix: str = "", depth: int = 0) -> tuple[dict[str, FieldSpec], Optional[str]]:
    s, name = _resolve(spec, schema)
    out: dict[str, FieldSpec] = {}
    if depth > 4:
        return out, name
    if s.get("type") == "array" and "items" in s:
        inner, _ = _flatten(spec, lines, s["items"], prefix + "[]." if prefix else "[].", depth + 1)
        return inner, name
    required = set(s.get("required") or [])
    for prop, sub in (s.get("properties") or {}).items():
        line = lines.get(("components", "schemas", name, "properties", prop)) if name else None
        key = f"{prefix}{prop}"
        out[key] = FieldSpec(_type_of(spec, sub), prop in required, line, name or "inline")
        sub_s, _ = _resolve(spec, sub)
        if sub_s.get("properties") or (sub_s.get("type") == "array"):
            nested, _ = _flatten(spec, lines, sub, key + ".", depth + 1)
            out.update(nested)
    return out, name


def parse_openapi(service: str, file: str, text: str) -> tuple[dict[tuple, Operation], dict[str, Any], dict]:
    spec, lines = load_with_lines(text)
    if not isinstance(spec, dict):
        return {}, {}, {}
    ops: dict[tuple, Operation] = {}
    for path, item in (spec.get("paths") or {}).items():
        if not isinstance(item, dict):
            continue
        for verb in HTTP_VERBS:
            op = item.get(verb)
            if not isinstance(op, dict):
                continue
            o = Operation(service, verb.upper(), str(path), file, lines.get(("paths", path, verb)))
            responses = op.get("responses") or {}
            for code in sorted(responses, key=str):
                if str(code).startswith("2"):
                    content = (responses[code] or {}).get("content") or {}
                    schema = (content.get("application/json") or {}).get("schema") or (responses[code] or {}).get("schema")
                    if schema:
                        o.response, o.response_schema = _flatten(spec, lines, schema)
                    break
            body = ((op.get("requestBody") or {}).get("content") or {}).get("application/json", {}).get("schema")
            if body:
                o.request, o.request_schema = _flatten(spec, lines, body)
            ops[(o.method, norm_path(o.path))] = o
            remember_path(o.channel, o.path)
    schemas = (spec.get("components") or {}).get("schemas") or spec.get("definitions") or {}
    return ops, schemas, lines


class ChangeCollector:
    def __init__(self) -> None:
        self.changes: list[ContractChange] = []

    def add(self, **kw: Any) -> ContractChange:
        kw.setdefault("evidence", [])
        kind = kw["kind"]
        kw.setdefault("breaking", kind in BREAKING_KINDS)
        c = ContractChange(id=f"C{len(self.changes) + 1}", **kw)
        self.changes.append(c)
        return c


def _similar(a: str, b: str) -> bool:
    """Names plausibly refer to the same thing: user_id/id, amount/amount_paid, userId/user_id."""
    import difflib

    la, lb = a.lower().rsplit(".", 1)[-1], b.lower().rsplit(".", 1)[-1]
    na, nb = la.replace("_", ""), lb.replace("_", "")
    if na == nb or na in nb or nb in na:
        return True
    if set(la.split("_")) & set(lb.split("_")):
        return True
    return difflib.SequenceMatcher(None, la, lb).ratio() >= 0.6


def _pair_renames(removed: dict[str, FieldSpec], added: dict[str, FieldSpec]) -> list[tuple[str, str]]:
    """Pair removed/added fields of the same type in the same schema as renames.

    Only unambiguous 1:1 pairs with similar names are treated as renames; anything else is
    reported as a removal plus an addition.
    """
    pairs: list[tuple[str, str]] = []
    by_type_r: dict[tuple, list[str]] = {}
    by_type_a: dict[tuple, list[str]] = {}
    for k, f in removed.items():
        by_type_r.setdefault((f.type, f.schema, k.rsplit(".", 1)[0] if "." in k else ""), []).append(k)
    for k, f in added.items():
        by_type_a.setdefault((f.type, f.schema, k.rsplit(".", 1)[0] if "." in k else ""), []).append(k)
    for t, rs in by_type_r.items():
        as_ = by_type_a.get(t, [])
        if len(rs) == 1 and len(as_) == 1 and _similar(rs[0], as_[0]):
            pairs.append((rs[0], as_[0]))
    return pairs


def diff_openapi(service: str, base: Optional[tuple[str, str]], head: Optional[tuple[str, str]], col: ChangeCollector) -> None:
    """base/head are (file, text) or None when the spec is absent on that side."""
    base_ops, base_schemas, _ = parse_openapi(service, *base) if base else ({}, {}, {})
    head_ops, head_schemas, _ = parse_openapi(service, *head) if head else ({}, {}, {})
    head_file = head[0] if head else (base[0] if base else "")
    base_file = base[0] if base else head_file

    for key, old in base_ops.items():
        new = head_ops.get(key)
        label = f"{old.method} {old.path}"
        if new is None:
            col.add(kind="removed_endpoint", service=service, channel=old.channel, element=label, field=None,
                    previous=label, new=None, confidence="high",
                    description=f"Endpoint {label} was removed from {service}'s API contract.",
                    evidence=[_before(base_file, old.line, f"{old.method.lower()}: {old.path}", "openapi")])
            continue
        # ----- response fields
        removed = {k: v for k, v in old.response.items() if k not in new.response}
        added = {k: v for k, v in new.response.items() if k not in old.response}
        for r, a in _pair_renames(removed, added):
            col.add(kind="renamed_response_field", service=service, channel=old.channel, element=f"{label} → response.{r}",
                    field=r, previous=r, new=a, confidence="high",
                    description=f"Response field '{r}' of {label} was renamed to '{a}' (same type {old.response[r].type}, schema {old.response[r].schema}).",
                    evidence=[_before(base_file, old.response[r].line, f"{r}: {old.response[r].type}", "openapi"),
                              _after(head_file, new.response[a].line, f"{a}: {new.response[a].type}", "openapi")])
            removed.pop(r, None)
            added.pop(a, None)
        for r, spec in removed.items():
            col.add(kind="removed_response_field", service=service, channel=old.channel, element=f"{label} → response.{r}",
                    field=r, previous=f"{r}: {spec.type}", new=None, confidence="high",
                    description=f"Response field '{r}' was removed from {label}.",
                    evidence=[_before(base_file, spec.line, f"{r}: {spec.type}", "openapi")])
        for a, spec in added.items():
            col.add(kind="added_response_field", service=service, channel=old.channel, element=f"{label} → response.{a}",
                    field=a, previous=None, new=f"{a}: {spec.type}", confidence="high",
                    description=f"Response field '{a}' was added to {label}. Additive changes are backward compatible.",
                    evidence=[_after(head_file, spec.line, f"{a}: {spec.type}", "openapi")])
        for k in set(old.response) & set(new.response):
            o, n = old.response[k], new.response[k]
            if o.type != n.type:
                col.add(kind="changed_field_type", service=service, channel=old.channel, element=f"{label} → response.{k}",
                        field=k, previous=o.type, new=n.type, confidence="high",
                        description=f"Response field '{k}' of {label} changed type from {o.type} to {n.type}.",
                        evidence=[_before(base_file, o.line, f"{k}: {o.type}", "openapi"), _after(head_file, n.line, f"{k}: {n.type}", "openapi")])
            elif o.required and not n.required:
                col.add(kind="response_field_now_optional", service=service, channel=old.channel, element=f"{label} → response.{k}",
                        field=k, previous="required", new="optional", confidence="medium", breaking=False,
                        description=f"Response field '{k}' of {label} is no longer guaranteed; consumers that assume it is present may break.",
                        evidence=[_after(head_file, n.line, k, "openapi")])
        # ----- request body
        for k, n in new.request.items():
            o = old.request.get(k)
            if n.required and (o is None or not o.required):
                col.add(kind="incompatible_request", service=service, channel=old.channel, element=f"{label} → request.{k}",
                        field=None, previous=("optional" if o else "absent"), new=f"required {k}: {n.type}", confidence="high",
                        description=f"{label} now requires request field '{k}'. Existing callers that do not send it will be rejected.",
                        evidence=[_after(head_file, n.line, f"{k}: {n.type} (required)", "openapi")])
            elif o is not None and o.type != n.type:
                col.add(kind="changed_field_type", service=service, channel=old.channel, element=f"{label} → request.{k}",
                        field=None, previous=o.type, new=n.type, confidence="high",
                        description=f"Request field '{k}' of {label} changed type from {o.type} to {n.type}; callers sending the old type may be rejected.",
                        evidence=[_after(head_file, n.line, f"{k}: {n.type}", "openapi")])
        for k, o in old.request.items():
            if k not in new.request:
                col.add(kind="removed_request_field", service=service, channel=old.channel, element=f"{label} → request.{k}",
                        field=None, previous=f"{k}: {o.type}", new=None, confidence="medium", breaking=False,
                        description=f"Request field '{k}' is no longer part of {label}; callers may still send it but it will be ignored.",
                        evidence=[_before(base_file, o.line, k, "openapi")])

    for key, new in head_ops.items():
        if key not in base_ops:
            label = f"{new.method} {new.path}"
            col.add(kind="added_endpoint", service=service, channel=new.channel, element=label, field=None,
                    previous=None, new=label, confidence="high", description=f"New endpoint {label}.",
                    evidence=[_after(head_file, new.line, label, "openapi")])

    for name in base_schemas:
        if name not in head_schemas:
            col.add(kind="removed_shared_model", service=service, channel=None, element=f"components.schemas.{name}",
                    field=None, previous=name, new=None, confidence="high", model=name,
                    description=f"Schema '{name}' was removed from {service}'s contract.",
                    evidence=[_before(base_file, None, name, "openapi")])


def operations_for(service: str, file: Optional[str], text: str) -> dict[tuple, Operation]:
    if not file or not text:
        return {}
    try:
        return parse_openapi(service, file, text)[0]
    except Exception:  # noqa: BLE001 - unparseable spec, treated as absent
        return {}


# ----------------------------------------------------------------- events
def _event_fields(ev) -> dict[str, FieldSpec]:
    schema = ev.schema or {}
    req = set(schema.get("required") or [])
    out: dict[str, FieldSpec] = {}
    for prop, sub in (schema.get("properties") or {}).items():
        t = (sub or {}).get("type", "any") if isinstance(sub, dict) else str(sub)
        out[prop] = FieldSpec(str(t), prop in req, ev.lines.get(("schema", "properties", prop)), ev.name)
    for prop, t in (schema.get("fields") or {}).items():  # simple {field: type} form
        out[prop] = FieldSpec(str(t), True, ev.lines.get(("schema", "fields", prop)), ev.name)
    return out


def diff_events(base_events: dict, head_events: dict, col: ChangeCollector) -> None:
    for name, old in base_events.items():
        new = head_events.get(name)
        ch: Channel = ("event", name)
        owner = old.producer or "unknown"
        if new is None:
            col.add(kind="removed_event", service=owner, channel=ch, element=f"event {name}", field=None,
                    previous=name, new=None, confidence="high", description=f"Event definition '{name}' was removed.",
                    evidence=[_before(old.file, 1, name, "event-schema")])
            continue
        of, nf = _event_fields(old), _event_fields(new)
        removed = {k: v for k, v in of.items() if k not in nf}
        added = {k: v for k, v in nf.items() if k not in of}
        for r, a in _pair_renames(removed, added):
            col.add(kind="renamed_event_field", service=owner, channel=ch, element=f"event {name} → {r}", field=r,
                    previous=r, new=a, confidence="high",
                    description=f"Field '{r}' of event '{name}' was renamed to '{a}'.",
                    evidence=[_before(old.file, of[r].line, f"{r}: {of[r].type}", "event-schema"), _after(new.file, nf[a].line, f"{a}: {nf[a].type}", "event-schema")])
            removed.pop(r)
            added.pop(a)
        for r, spec in removed.items():
            col.add(kind="removed_event_field", service=owner, channel=ch, element=f"event {name} → {r}", field=r,
                    previous=f"{r}: {spec.type}", new=None, confidence="high",
                    description=f"Field '{r}' was removed from event '{name}'.",
                    evidence=[_before(old.file, spec.line, r, "event-schema")])
        for a, spec in added.items():
            col.add(kind="added_event_field", service=owner, channel=ch, element=f"event {name} → {a}", field=a,
                    previous=None, new=f"{a}: {spec.type}", confidence="high", description=f"Field '{a}' was added to event '{name}'.",
                    evidence=[_after(new.file, spec.line, a, "event-schema")])
        for k in set(of) & set(nf):
            if of[k].type != nf[k].type:
                col.add(kind="changed_event_field_type", service=owner, channel=ch, element=f"event {name} → {k}", field=k,
                        previous=of[k].type, new=nf[k].type, confidence="high",
                        description=f"Field '{k}' of event '{name}' changed type from {of[k].type} to {nf[k].type}.",
                        evidence=[_after(new.file, nf[k].line, k, "event-schema")])


# ----------------------------------------------------------------- code-level checks
def diff_route_keys(service: str, base_routes: list, head_routes: list, col: ChangeCollector, spec_ops: dict[tuple, Operation]) -> None:
    """Keys a handler stops returning. Merged into an existing spec finding when one exists."""
    head_by = {(r.method, norm_path(r.path)): r for r in head_routes}
    for old in base_routes:
        key = (old.method, norm_path(old.path))
        new = head_by.get(key)
        if new is None or not old.returned_keys:
            continue
        gone = [k for k in old.returned_keys if k not in new.returned_keys]
        added = [k for k in new.returned_keys if k not in old.returned_keys]
        ch: Channel = ("http", service, old.method, norm_path(old.path))
        label = f"{old.method} {old.path}"
        for k in gone:
            ev = [_before(old.file, old.returned_keys[k], f'"{k}": ...', "code")]
            match = next((c for c in col.changes if c.channel == ch and c.field == k and c.kind in {"renamed_response_field", "removed_response_field"}), None)
            if match:
                if len(added) >= 1:
                    ev.append(_after(new.file, new.returned_keys[added[0]], f'"{added[0]}": ...', "code"))
                match.evidence.extend(ev)
                match.description += " The handler code changed the same key."
                continue
            if len(gone) == 1 and len(added) == 1:
                col.add(kind="renamed_response_field", service=service, channel=ch, element=f"{label} → response.{k}", field=k,
                        previous=k, new=added[0], confidence="medium",
                        description=f"Handler {old.function} now returns '{added[0]}' instead of '{k}' (detected in code; the API spec does not show this change).",
                        evidence=ev + [_after(new.file, new.returned_keys[added[0]], f'"{added[0]}": ...', "code")])
            else:
                col.add(kind="removed_response_field", service=service, channel=ch, element=f"{label} → response.{k}", field=k,
                        previous=k, new=None, confidence="medium",
                        description=f"Handler {old.function} no longer returns '{k}' (detected in code; the API spec does not show this change).",
                        evidence=ev)


def diff_published_keys(base_uses: list, head_uses: list, col: ChangeCollector) -> None:
    """Event keys a producer stops sending, when the event schema did not record it."""
    head_by = {(u.service, u.event): u for u in head_uses if u.role == "producer"}
    for old in base_uses:
        if old.role != "producer":
            continue
        new = head_by.get((old.service, old.event))
        if not new:
            continue
        ch: Channel = ("event", old.event)
        gone = [k for k in old.keys if k not in new.keys]
        added = [k for k in new.keys if k not in old.keys]
        for k in gone:
            ev = [_before(old.file, old.key_lines.get(k), f'"{k}": ...', "code")]
            if added:
                ev.append(_after(new.file, new.key_lines.get(added[0]), f'"{added[0]}": ...', "code"))
            match = next((c for c in col.changes if c.channel == ch and c.field == k), None)
            if match:
                match.evidence.extend(ev)
                match.description += f" {old.service}'s publishing code changed the same key."
                continue
            kind = "renamed_event_field" if len(gone) == 1 and len(added) == 1 else "removed_event_field"
            col.add(kind=kind, service=old.service, channel=ch, element=f"event {old.event} → {k}", field=k, previous=k,
                    new=added[0] if kind == "renamed_event_field" else None, confidence="medium",
                    description=f"{old.service} no longer publishes '{k}' in '{old.event}' (detected in code; no event schema change).",
                    evidence=ev)


def diff_shared_models(file: str, base: dict, head: dict, col: ChangeCollector) -> None:
    for cls, old_fields in base.items():
        new_fields = head.get(cls)
        if new_fields is None:
            col.add(kind="removed_shared_model", service="shared", channel=None, element=f"{file}:{cls}", field=None,
                    previous=cls, new=None, confidence="high", model=cls,
                    description=f"Shared model {cls} was removed from {file}.", evidence=[Evidence(file, None, f"class {cls}", "code")])
            continue
        removed = {k: FieldSpec(v[0], True, v[1], cls) for k, v in old_fields.items() if k not in new_fields}
        added = {k: FieldSpec(v[0], True, v[1], cls) for k, v in new_fields.items() if k not in old_fields}
        for r, a in _pair_renames(removed, added):
            col.add(kind="renamed_model_field", service="shared", channel=None, element=f"{cls}.{r}", field=r, previous=r, new=a,
                    confidence="high", model=cls, description=f"Shared model {cls}: field '{r}' renamed to '{a}'.",
                    evidence=[_before(file, removed[r].line, f"{r}: {removed[r].type}", "code"), _after(file, added[a].line, f"{a}: {added[a].type}", "code")])
            removed.pop(r)
            added.pop(a)
        for r, spec in removed.items():
            col.add(kind="removed_model_field", service="shared", channel=None, element=f"{cls}.{r}", field=r, previous=r, new=None,
                    confidence="high", model=cls, description=f"Shared model {cls}: field '{r}' removed.",
                    evidence=[_before(file, spec.line, r, "code")])
        for k in set(old_fields) & set(new_fields):
            if old_fields[k][0] != new_fields[k][0]:
                col.add(kind="changed_model_field_type", service="shared", channel=None, element=f"{cls}.{k}", field=k,
                        previous=old_fields[k][0], new=new_fields[k][0], confidence="high", model=cls,
                        description=f"Shared model {cls}: field '{k}' changed type from {old_fields[k][0]} to {new_fields[k][0]}.",
                        evidence=[_after(file, new_fields[k][1], k, "code")])
