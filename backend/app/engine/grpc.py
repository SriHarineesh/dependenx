"""gRPC / Protocol Buffers contracts, read as text.

* ``.proto`` files are parsed with small regular expressions (messages, fields with their
  numbers, services, rpcs). Nothing is compiled or generated.
* Which service *serves* a gRPC service and which service is a *client* of it is found by
  searching the services' source code (Go, Python, Node.js, C#, Java) for the usual
  registration and client-constructor names, e.g. ``pb.RegisterCartServiceServer`` or
  ``demo_pb2_grpc.ProductCatalogServiceStub``. Generated code is skipped.
* Kubernetes manifests add configuration edges (``CART_SERVICE_ADDR`` and similar).
* A change to a message field or an rpc is traced to the services whose code uses it, with the
  file and line as evidence. Field accessors are matched by their generated names in each
  language (``GetPriceUsd()``, ``.price_usd``, ``priceUsd``, ``getPriceUsd()``).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

import yaml

from .contracts import ChangeCollector, ContractChange
from .facts import Dependency, Evidence
from .scanner import RepoScan

GRPC_BREAKING = {"renamed_proto_field", "removed_proto_field", "changed_proto_field_type", "changed_proto_field_number",
                 "removed_rpc", "changed_rpc_signature", "removed_proto_message", "removed_grpc_service"}
GRPC_KINDS = GRPC_BREAKING | {"added_proto_field", "added_rpc", "added_proto_message"}
GENERIC_FIELDS = {"id", "name", "type", "value", "status", "items", "data", "code", "message", "description", "query", "results"}


@dataclass
class ProtoField:
    name: str
    type: str
    number: int
    label: str
    file: str
    line: int


@dataclass
class ProtoMessage:
    name: str
    file: str
    line: int
    fields: dict[str, ProtoField] = field(default_factory=dict)


@dataclass
class Rpc:
    name: str
    request: str
    response: str
    file: str
    line: int


@dataclass
class ProtoService:
    name: str
    file: str
    line: int
    rpcs: dict[str, Rpc] = field(default_factory=dict)


@dataclass
class ProtoFile:
    package: str = ""
    messages: dict[str, ProtoMessage] = field(default_factory=dict)
    services: dict[str, ProtoService] = field(default_factory=dict)


@dataclass
class CodeRef:
    service: str
    target: str  # gRPC service name
    file: str
    line: int
    snippet: str


@dataclass
class GrpcFacts:
    files: dict[str, ProtoFile] = field(default_factory=dict)
    messages: dict[str, ProtoMessage] = field(default_factory=dict)
    services: dict[str, ProtoService] = field(default_factory=dict)
    servers: dict[str, CodeRef] = field(default_factory=dict)  # gRPC service -> who serves it
    clients: list[CodeRef] = field(default_factory=list)
    config: list[tuple[str, str, str, str, int]] = field(default_factory=list)  # consumer, provider, var, file, line

    def provider_of(self, grpc_service: str) -> Optional[str]:
        ref = self.servers.get(grpc_service)
        return ref.service if ref else None


# ---------------------------------------------------------------- parsing

_FIELD = re.compile(r"^\s*(repeated\s+|optional\s+|required\s+)?(map\s*<[^>]+>|[A-Za-z_][\w.]*)\s+([A-Za-z_]\w*)\s*=\s*(\d+)")
_RPC = re.compile(r"rpc\s+(\w+)\s*\(\s*(?:stream\s+)?([\w.]+)\s*\)\s*returns\s*\(\s*(?:stream\s+)?([\w.]+)\s*\)")


def _strip_comments(text: str) -> str:
    text = re.sub(r"//[^\n]*", lambda m: " " * len(m.group(0)), text)
    return re.sub(r"/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m.group(0)), text, flags=re.S)


def _blocks(text: str, keyword: str):
    """(name, body, start_line, body_start_offset) for top-level ``keyword Name { ... }`` blocks."""
    for m in re.finditer(r"(?m)^\s*" + keyword + r"\s+(\w+)\s*\{", text):
        depth, i = 1, m.end()
        while i < len(text) and depth:
            depth += {"{": 1, "}": -1}.get(text[i], 0)
            i += 1
        yield m.group(1), text[m.end():i - 1], text.count("\n", 0, m.start(1)) + 1, m.end()


def parse_proto(text: str, file: str) -> ProtoFile:
    clean = _strip_comments(text)
    out = ProtoFile()
    pm = re.search(r"^\s*package\s+([\w.]+)\s*;", clean, re.M)
    out.package = pm.group(1) if pm else ""
    for name, body, line, off in _blocks(clean, "message"):
        msg = ProtoMessage(name, file, line)
        depth = 0
        for i, ln in enumerate(body.split("\n")):
            if depth == 0 and not re.match(r"^\s*(message|enum|oneof|reserved|option)\b", ln):
                fm = _FIELD.match(ln)
                if fm:
                    label = (fm.group(1) or "").strip()
                    ftype = re.sub(r"\s+", "", fm.group(2))
                    msg.fields[fm.group(3)] = ProtoField(fm.group(3), ftype, int(fm.group(4)), label, file,
                                                         clean.count("\n", 0, off) + 1 + i)
            if re.match(r"^\s*oneof\b", ln):  # oneof members are ordinary fields of the message
                continue
            depth += ln.count("{") - ln.count("}")
            depth = max(depth, 0)
        out.messages[name] = msg
    for name, body, line, off in _blocks(clean, "service"):
        svc = ProtoService(name, file, line)
        for rm in _RPC.finditer(body):
            svc.rpcs[rm.group(1)] = Rpc(rm.group(1), rm.group(2).split(".")[-1], rm.group(3).split(".")[-1], file,
                                        clean.count("\n", 0, off + rm.start()) + 1)
        out.services[name] = svc
    return out


def _pascal(snake: str) -> str:
    return "".join(p[:1].upper() + p[1:] for p in snake.split("_") if p)


def _camel(snake: str) -> str:
    p = _pascal(snake)
    return p[:1].lower() + p[1:]


def _line_of(text: str, pos: int) -> int:
    return text.count("\n", 0, pos) + 1


def _snippet(lines: list[str], line: int) -> str:
    return lines[line - 1].strip()[:200] if 0 < line <= len(lines) else ""


def server_patterns(s: str) -> list[str]:
    e = re.escape(s)
    return [rf"Register{e}Server\s*\(", rf"add_{e}Servicer_to_server", rf"\b{e}Servicer\b", rf"\b{e}\.service\b",
            rf"\b{e}\.{e}Base\b", rf"\b{e}ImplBase\b", rf"MapGrpcService<\s*{e}\s*>"]


def client_patterns(s: str) -> list[str]:
    e = re.escape(s)
    return [rf"New{e}Client\s*\(", rf"\b{e}Stub\s*\(", rf"new\s+(?:[\w.]+\.)?{e}Client\s*\(", rf"\b{e}Grpc\.new\w*Stub\s*\(",
            rf"new\s+[\w.]+\.{e}\s*\("]


def scan_grpc(scan: RepoScan) -> GrpcFacts:
    facts = GrpcFacts()
    # Shortest path first, so the canonical protos/ copy wins over per-service copies.
    for rel in sorted(scan.proto_files, key=lambda r: (r.count("/"), r)):
        pf = parse_proto(scan.read(rel), rel)
        if pf.package.startswith("grpc."):  # health checks and other library protos
            continue
        facts.files[rel] = pf
        for k, v in pf.messages.items():
            facts.messages.setdefault(k, v)
        for k, v in pf.services.items():
            facts.services.setdefault(k, v)
    if not facts.services:
        return facts
    texts = {key: {f: scan.read(f) for f in svc.source_files + svc.python_files} for key, svc in scan.services.items()}
    for gname in facts.services:
        spats = [re.compile(p) for p in server_patterns(gname)]
        cpats = [re.compile(p) for p in client_patterns(gname)]
        for key, files in texts.items():
            for rel, text in files.items():
                if gname not in text:
                    continue
                lines = text.splitlines()
                if gname not in facts.servers:
                    for p in spats:
                        m = p.search(text)
                        if m:
                            ln = _line_of(text, m.start())
                            facts.servers[gname] = CodeRef(key, gname, rel, ln, _snippet(lines, ln))
                            break
                for p in cpats:
                    for m in p.finditer(text):
                        ln = _line_of(text, m.start())
                        facts.clients.append(CodeRef(key, gname, rel, ln, _snippet(lines, ln)))
        if gname not in facts.servers:  # fall back to the folder name (cartservice serves CartService)
            key = scan.resolve_service_ref(gname)
            if key:
                facts.servers[gname] = CodeRef(key, gname, scan.services[key].manifest_file or scan.services[key].path, None, "")  # type: ignore[arg-type]
    # A server's own test client is not a consumer.
    facts.clients = [c for c in facts.clients if facts.provider_of(c.target) != c.service]
    facts.config = k8s_config(scan)
    return facts


def k8s_config(scan: RepoScan) -> list[tuple[str, str, str, str, int]]:
    """(consumer, provider, ENV_VAR, file, line) from Kubernetes Deployment env vars."""
    out = []
    for rel in scan.k8s_files:
        text = scan.read(rel)
        try:
            docs = list(yaml.safe_load_all(text))
        except yaml.YAMLError:
            continue
        lines = text.splitlines()
        for doc in docs:
            if not isinstance(doc, dict) or doc.get("kind") not in ("Deployment", "StatefulSet", "DaemonSet"):
                continue
            consumer = scan.resolve_service_ref(str((doc.get("metadata") or {}).get("name", "")))
            if not consumer:
                continue
            for c in (((doc.get("spec") or {}).get("template") or {}).get("spec") or {}).get("containers") or []:
                for env in c.get("env") or []:
                    var, value = str(env.get("name", "")), str(env.get("value", ""))
                    if not re.search(r"_(ADDR|ADDRESS|HOST|URL|ENDPOINT)$", var):
                        continue
                    prov = scan.resolve_service_ref(var) or scan.resolve_service_ref(value.split(":", 1)[0])
                    if prov and prov != consumer:
                        ln = next((i + 1 for i, l in enumerate(lines) if re.search(rf"name:\s*{re.escape(var)}\b", l)), 0)
                        out.append((consumer, prov, f"{var}={value}", rel, ln))
    return out


def grpc_dependencies(scan: RepoScan, facts: GrpcFacts) -> list[Dependency]:
    deps: dict[tuple[str, str, str], Dependency] = {}

    def add(consumer: str, provider: str, dtype: str, conf: str, desc: str, ev: Evidence, channel: str) -> None:
        if consumer == provider or consumer not in scan.services or provider not in scan.services:
            return
        k = (consumer, provider, channel)
        if k not in deps:
            deps[k] = Dependency(consumer, provider, dtype, conf, 0.95 if conf == "confirmed" else 0.6, desc, [], channel)
        if not any(e.file == ev.file and e.line == ev.line for e in deps[k].evidence) and len(deps[k].evidence) < 6:
            deps[k].evidence.append(ev)

    for c in facts.clients:
        prov = facts.provider_of(c.target)
        if prov:
            add(c.service, prov, "grpc", "confirmed",
                f"{scan.services[c.service].name} creates a {c.target} client; {scan.services[prov].name} serves {c.target}.",
                Evidence(c.file, c.line, c.snippet, "code"), f"gRPC {c.target}")
    for consumer, prov, var, rel, ln in facts.config:
        add(consumer, prov, "config", "inferred", f"{scan.services[consumer].name} is configured with {var}.",
            Evidence(rel, ln or None, var.replace("=", ": "), "config"), f"env {var.split('=')[0]}")
    return list(deps.values())


# ---------------------------------------------------------------- diff

def diff_grpc(base_scan: RepoScan, head_scan: RepoScan, touched: set[str], base: GrpcFacts, head: GrpcFacts, col: ChangeCollector) -> None:
    """Compare every touched .proto file. The same change in several copies of a proto is reported once."""
    found: dict[tuple[str, str], dict[str, Any]] = {}

    def note(kind: str, element: str, **kw: Any) -> None:
        ev = kw.pop("evidence")
        if (kind, element) in found:
            for e in ev:
                if len(found[(kind, element)]["evidence"]) < 4:
                    found[(kind, element)]["evidence"].append(e)
            return
        found[(kind, element)] = dict(kind=kind, element=element, evidence=list(ev), **kw)

    for rel in sorted(f for f in touched if f.endswith(".proto")):
        b = parse_proto(base_scan.read(rel), rel) if rel in base_scan.proto_files else ProtoFile()
        h = parse_proto(head_scan.read(rel), rel) if rel in head_scan.proto_files else ProtoFile()
        if (b.package or h.package).startswith("grpc."):
            continue
        for mname in sorted(set(b.messages) | set(h.messages)):
            bm, hm = b.messages.get(mname), h.messages.get(mname)
            owner = message_owner(head if hm else base, mname)
            if bm and not hm:
                note("removed_proto_message", f"message {mname}", service=owner, channel=("grpc", mname, None), field=None, previous=mname,
                     new=None, confidence="high", description=f"Protobuf message {mname} was removed.",
                     evidence=[Evidence(rel, bm.line, f"message {mname} {{", "proto", "before")])
                continue
            if hm and not bm:
                note("added_proto_message", f"message {mname}", service=owner, channel=("grpc", mname, None), field=None, previous=None,
                     new=mname, confidence="high", description=f"Protobuf message {mname} was added.",
                     evidence=[Evidence(rel, hm.line, f"message {mname} {{", "proto", "after")])
                continue
            assert bm and hm
            by_num_b = {f.number: f for f in bm.fields.values()}
            by_num_h = {f.number: f for f in hm.fields.values()}
            for num in sorted(set(by_num_b) | set(by_num_h)):
                fb, fh = by_num_b.get(num), by_num_h.get(num)
                fdesc = lambda f: f"{(f.label + ' ') if f.label else ''}{f.type} {f.name} = {f.number};"  # noqa: E731
                if fb and fh and fb.name != fh.name and fb.type == fh.type and fh.name not in bm.fields:
                    note("renamed_proto_field", f"{mname}.{fb.name}", service=owner, channel=("grpc", mname, fb.name), field=fb.name,
                         previous=fb.name, new=fh.name, confidence="high",
                         description=(f"Field {mname}.{fb.name} was renamed to {fh.name} (field number {num} kept). The wire format stays the same, "
                                      f"but code generated from the new proto no longer has the old accessor."),
                         evidence=[Evidence(rel, fb.line, fdesc(fb), "proto", "before"), Evidence(rel, fh.line, fdesc(fh), "proto", "after")])
                elif fb and fh and fb.name == fh.name and (fb.type != fh.type or fb.label != fh.label):
                    note("changed_proto_field_type", f"{mname}.{fb.name}", service=owner, channel=("grpc", mname, fb.name), field=fb.name,
                         previous=f"{fb.label} {fb.type}".strip(), new=f"{fh.label} {fh.type}".strip(), confidence="high",
                         description=f"Field {mname}.{fb.name} changed type from {fb.type} to {fh.type}.",
                         evidence=[Evidence(rel, fb.line, fdesc(fb), "proto", "before"), Evidence(rel, fh.line, fdesc(fh), "proto", "after")])
                elif fb and not fh:
                    moved = hm.fields.get(fb.name)
                    if moved:
                        note("changed_proto_field_number", f"{mname}.{fb.name}", service=owner, channel=("grpc", mname, fb.name), field=fb.name,
                             previous=str(fb.number), new=str(moved.number), confidence="high",
                             description=f"Field {mname}.{fb.name} moved from number {fb.number} to {moved.number}, which changes the wire format.",
                             evidence=[Evidence(rel, fb.line, fdesc(fb), "proto", "before"), Evidence(rel, moved.line, fdesc(moved), "proto", "after")])
                    else:
                        note("removed_proto_field", f"{mname}.{fb.name}", service=owner, channel=("grpc", mname, fb.name), field=fb.name,
                             previous=fb.name, new=None, confidence="high",
                             description=(f"Field {mname}.{fb.name} was removed. Services built from the old proto keep running but read "
                                          f"its default value (empty or zero)."),
                             evidence=[Evidence(rel, fb.line, fdesc(fb), "proto", "before")])
                elif fh and not fb and fh.name not in bm.fields:
                    note("added_proto_field", f"{mname}.{fh.name}", service=owner, channel=("grpc", mname, fh.name), field=fh.name,
                         previous=None, new=fh.name, confidence="high",
                         description=f"Field {mname}.{fh.name} ({fh.type}, number {num}) was added. Older clients ignore unknown fields, so this is backward compatible.",
                         evidence=[Evidence(rel, fh.line, fdesc(fh), "proto", "after")])
        for sname in sorted(set(b.services) | set(h.services)):
            bs, hs = b.services.get(sname), h.services.get(sname)
            owner = (head.provider_of(sname) or base.provider_of(sname) or "unknown")
            if bs and not hs:
                note("removed_grpc_service", f"service {sname}", service=owner, channel=("grpc", sname, None), field=None, previous=sname,
                     new=None, confidence="high", description=f"gRPC service {sname} was removed.",
                     evidence=[Evidence(rel, bs.line, f"service {sname} {{", "proto", "before")])
                continue
            if not bs or not hs:
                continue
            for rname in sorted(set(bs.rpcs) | set(hs.rpcs)):
                rb, rh = bs.rpcs.get(rname), hs.rpcs.get(rname)
                sig = lambda r: f"rpc {r.name}({r.request}) returns ({r.response})"  # noqa: E731
                if rb and not rh:
                    note("removed_rpc", f"{sname}.{rname}", service=owner, channel=("grpc", sname, rname), field=rname, previous=rname,
                         new=None, confidence="high", description=f"rpc {sname}.{rname} was removed. Callers get UNIMPLEMENTED at runtime.",
                         evidence=[Evidence(rel, rb.line, sig(rb), "proto", "before")])
                elif rh and not rb:
                    note("added_rpc", f"{sname}.{rname}", service=owner, channel=("grpc", sname, rname), field=rname, previous=None,
                         new=rname, confidence="high", description=f"rpc {sname}.{rname} was added. Existing callers are not affected.",
                         evidence=[Evidence(rel, rh.line, sig(rh), "proto", "after")])
                elif rb and rh and (rb.request, rb.response) != (rh.request, rh.response):
                    note("changed_rpc_signature", f"{sname}.{rname}", service=owner, channel=("grpc", sname, rname), field=rname,
                         previous=sig(rb), new=sig(rh), confidence="high", description=f"rpc {sname}.{rname} changed from {sig(rb)} to {sig(rh)}.",
                         evidence=[Evidence(rel, rb.line, sig(rb), "proto", "before"), Evidence(rel, rh.line, sig(rh), "proto", "after")])
    for d in found.values():
        d["breaking"] = d["kind"] in GRPC_BREAKING
        col.add(**d)


def _closure(facts: GrpcFacts, start: str) -> set[str]:
    seen, stack = set(), [start]
    while stack:
        m = stack.pop()
        if m in seen or m not in facts.messages:
            continue
        seen.add(m)
        for f in facts.messages[m].fields.values():
            stack.append(f.type.split(".")[-1].split(",")[-1].rstrip(">"))
    return seen


def services_using(facts: GrpcFacts, message: str) -> list[tuple[str, bool]]:
    """gRPC services whose rpcs carry ``message`` (directly or nested), with 'direct response' first."""
    out: list[tuple[str, bool]] = []
    for s in facts.services.values():
        direct = any(r.response == message for r in s.rpcs.values())
        carried = direct or any(message in _closure(facts, r.response) or message in _closure(facts, r.request) for r in s.rpcs.values())
        if carried:
            out.append((s.name, direct))
    return sorted(out, key=lambda x: not x[1])


def message_owner(facts: GrpcFacts, message: str) -> str:
    for sname, _ in services_using(facts, message):
        p = facts.provider_of(sname)
        if p:
            return p
    return "unknown"


# ---------------------------------------------------------------- trace

def _field_patterns(fname: str) -> list[re.Pattern]:
    p, c = _pascal(fname), _camel(fname)
    pats = [rf"\bGet{p}\s*\(", rf"\bget{p}\s*\(", rf"\bhas{p}\s*\("]
    if fname not in GENERIC_FIELDS:
        pats += [rf"\.{re.escape(fname)}\b", rf"\.{p}\b", rf"\.{c}\b", rf"\[\s*['\"]({re.escape(fname)}|{c})['\"]\s*\]", rf"\b{c}\s*:"]
    return [re.compile(x) for x in pats]


def _rpc_patterns(rpc: str) -> list[re.Pattern]:
    return [re.compile(rf"\.{re.escape(rpc)}\s*\("), re.compile(rf"\.{re.escape(rpc[:1].lower() + rpc[1:])}\s*\(")]


def _search(scan: RepoScan, svc: str, pats: list[re.Pattern], limit: int = 5) -> list[Evidence]:
    out: list[Evidence] = []
    info = scan.services[svc]
    for rel in info.source_files + info.python_files:
        text = scan.read(rel)
        lines = text.splitlines()
        for i, ln in enumerate(lines, 1):
            s = ln.strip()
            if s.startswith(("//", "#", "*", "/*")):
                continue
            if any(p.search(ln) for p in pats):
                out.append(Evidence(rel, i, s[:200], "code"))
                if len(out) >= limit:
                    return out
    return out


def trace_grpc_change(c: ContractChange, scan: RepoScan, facts: GrpcFacts, impacts: dict, bucket: dict[str, list[str]],
                      name: Callable[[str], str], record_path: Callable[..., None]) -> None:
    """DIRECT when a consumer's code uses the changed field or rpc; services that talk to the provider but never touch it are 'checked'."""
    provider = c.service
    target = c.channel[1]
    member = c.channel[2] if len(c.channel) > 2 else None
    is_rpc = c.kind in ("removed_rpc", "changed_rpc_signature")
    if c.kind == "removed_grpc_service":
        grpc_services = [target]
    elif is_rpc:
        grpc_services = [target]
    else:
        grpc_services = [s for s, _ in services_using(facts, target)]
    talkers: dict[str, list[CodeRef]] = {}
    for ref in facts.clients:
        if ref.target in grpc_services:
            talkers.setdefault(ref.service, []).append(ref)
    for s in grpc_services:  # servers of other services that build or read the message
        p = facts.provider_of(s)
        if p and p != provider and not is_rpc and c.kind != "removed_grpc_service":
            talkers.setdefault(p, [])

    if c.kind in ("removed_grpc_service",):
        pats = None
    elif is_rpc:
        pats = _rpc_patterns(member or "")
    elif c.kind == "removed_proto_message":
        pats = [re.compile(rf"\b(pb|demo_pb2|hipstershop|Hipstershop|proto)\.{re.escape(target)}\b"), re.compile(rf"new\s+{re.escape(target)}\s*[({{]")]
    else:
        pats = _field_patterns(member or "")

    for svc in sorted(talkers):
        if svc == provider or svc not in impacts:
            continue
        refs = talkers[svc]
        if pats is None:
            evs = [Evidence(r.file, r.line, r.snippet, "code") for r in refs[:3]]
        elif is_rpc:
            files = {r.file for r in refs}
            evs = [e for e in _search(scan, svc, pats) if e.file in files] or []
        else:
            evs = _search(scan, svc, pats)
        if evs:
            what = {"renamed_proto_field": f"reads {target}.{member}, which the change renames to '{c.new}'. Once it regenerates its gRPC code from the new proto, this code no longer compiles",
                    "removed_proto_field": f"reads {target}.{member}, which the change removes. Built from the old proto it would silently read the default (empty or zero) value",
                    "changed_proto_field_type": f"reads {target}.{member}, whose type changes from {c.previous} to {c.new}",
                    "changed_proto_field_number": f"reads {target}.{member}, whose field number changes, so old and new builds no longer agree on the wire",
                    "removed_rpc": f"calls {target}.{member}, which the change removes. The call would fail with UNIMPLEMENTED",
                    "changed_rpc_signature": f"calls {target}.{member}, whose request or response type changes",
                    "removed_proto_message": f"uses message {target}, which the change removes",
                    "removed_grpc_service": f"is a client of {target}, which the change removes"}.get(c.kind, c.description)
            e0 = evs[0]
            explanation = f"{name(svc)} {what} ({e0.file}:{e0.line})."
            impacts[svc].bump("direct", "confirmed")
            if not any(r["explanation"] == explanation for r in impacts[svc].reasons):
                impacts[svc].reasons.append({"change_id": c.id, "type": "direct", "confidence": "confirmed", "explanation": explanation,
                                             "evidence": [e.to_dict() for e in evs], "path": [provider, svc]})
            if svc not in bucket["direct"]:
                bucket["direct"].append(svc)
            record_path([provider, svc], c, "direct", [{"from": provider, "to": svc, "field": member or target, "evidence": [e.to_dict() for e in evs]}])
        else:
            via = ", ".join(sorted({r.target for r in refs})) or "the same messages"
            note = (f"Talks to {via} but no use of {target}.{member} was found in its code." if member and not is_rpc
                    else f"Uses {via} but never calls {member}." if is_rpc else f"Uses {via} but not {target}.")
            if note not in impacts[svc].notes:
                impacts[svc].notes.append(note)
            if svc not in bucket["checked"]:
                bucket["checked"].append(svc)


def grpc_summary(facts: GrpcFacts) -> dict[str, Any]:
    return {
        "services": [{"name": s.name, "file": s.file, "line": s.line, "served_by": facts.provider_of(s.name),
                      "rpcs": [{"name": r.name, "request": r.request, "response": r.response, "line": r.line} for r in s.rpcs.values()]}
                     for s in facts.services.values()],
        "messages": len(facts.messages),
    }
