"""Impact tracing: which services consume a changed element, directly or through propagation.

Rules (deliberately conservative):
  * DIRECT    - the consumer's code reads the changed field / calls the changed operation
                (evidence: file + line). Confidence = confirmed.
  * INDIRECT  - a directly affected service copies the changed value into its own output
                (evidence: the propagation line) and a further service reads that output key.
                Confidence = inferred, because the failure mode depends on runtime behaviour.
  * POTENTIAL - a dependency is declared/configured, but no code-level use was found, so we
                cannot verify whether the changed element is consumed. Labelled uncertain.
  * UNAFFECTED - reachable in the graph but the changed element is not consumed along the path,
                or no dependency path was detected at all.
A graph edge alone never makes a service "affected".
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any, Optional

import networkx as nx

from .contracts import BREAKING_KINDS, POTENTIALLY_BREAKING, ContractChange
from .database import DB_KINDS, trace_db_change
from .grpc import GRPC_KINDS, trace_grpc_change
from .polyglot import CODE_KINDS, trace_code_change
from .dependencies import SystemModel
from .facts import Channel, Evidence, channel_label
from .graph import build_graph, cycles, dependency_paths, downstream

STATE_RANK = {"changed": 5, "direct": 4, "indirect": 3, "potential": 2, "unaffected": 1}
MAX_DEPTH = 6


@dataclass
class ServiceImpact:
    key: str
    state: str = "unaffected"
    confidence: Optional[str] = None
    reasons: list[dict[str, Any]] = field(default_factory=list)
    paths: list[list[str]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def bump(self, state: str, confidence: Optional[str]) -> None:
        if STATE_RANK[state] > STATE_RANK[self.state]:
            self.state, self.confidence = state, confidence


@dataclass
class ImpactResult:
    services: dict[str, ServiceImpact]
    changed_services: list[str]
    paths: list[dict[str, Any]]
    graph: nx.DiGraph
    cycles: list[list[str]]
    per_change: dict[str, dict[str, list[str]]]


def _channel_outputs(model: SystemModel, service: str, out: Channel) -> list[Channel]:
    """An endpoint's output also reaches every other endpoint sharing its response schema."""
    chans = [out]
    if out[0] != "http":
        return chans
    op = model.operations.get(service, {}).get((out[2], out[3]))
    if op and op.response_schema:
        for other in model.operations.get(service, {}).values():
            if other.response_schema == op.response_schema and other.channel not in chans:
                chans.append(other.channel)
    return chans


def trace_impact(base: SystemModel, head: SystemModel, changes: list[ContractChange], changed_files: list[str]) -> ImpactResult:
    services = dict(base.scan.services)
    services.update(head.scan.services)
    g = build_graph(services, head.dependencies)
    for d in base.dependencies:  # keep edges that the change itself removed visible
        if d.provider in services and d.consumer in services and not g.has_edge(d.provider, d.consumer):
            g.add_edge(d.provider, d.consumer, deps=[d], confidence=d.confidence, types={d.type})

    impacts = {k: ServiceImpact(k) for k in services}
    changed: list[str] = []
    for f in changed_files:
        owner = head.scan.service_of(f) or base.scan.service_of(f)
        if owner and owner not in changed:
            changed.append(owner)
    for c in changes:
        if c.service in services and c.service not in changed:
            changed.append(c.service)
    for k in changed:
        impacts[k].bump("changed", "confirmed")

    all_reads = [r for facts in head.code.values() for r in facts.reads]
    all_calls = [c for facts in head.code.values() for c in facts.http_calls]
    all_props = [p for facts in head.code.values() for p in facts.propagations]
    impact_paths: list[dict[str, Any]] = []
    seen_paths: set[tuple] = set()
    per_change: dict[str, dict[str, list[str]]] = {}

    def name(k: str) -> str:
        return services[k].name if k in services else k

    def record_path(path: list[str], change: ContractChange, kind: str, chain: list[dict[str, Any]]) -> None:
        key = (tuple(path), change.id, kind)
        if key in seen_paths:
            return
        seen_paths.add(key)
        impact_paths.append({"path": path, "names": [name(p) for p in path], "change_id": change.id, "kind": kind, "steps": chain})
        if path[-1] in impacts and path not in impacts[path[-1]].paths:
            impacts[path[-1]].paths.append(path)

    for c in changes:
        if not (c.breaking or c.kind in POTENTIALLY_BREAKING) or c.channel is None and not c.model:
            continue
        bucket = per_change.setdefault(c.id, {"direct": [], "indirect": [], "potential": [], "checked": []})
        provider = c.service
        if c.kind in DB_KINDS:
            trace_db_change(c, head.db, impacts, bucket, name, record_path)
            continue
        if c.kind in CODE_KINDS:
            trace_code_change(c, head, base, impacts, bucket, name, record_path)
            continue
        if c.kind in GRPC_KINDS:
            model = head if c.kind not in ("removed_rpc", "removed_proto_message", "removed_grpc_service") else base
            trace_grpc_change(c, model.scan, model.grpc, impacts, bucket, name, record_path)
            continue

        # ---------------- direct consumers
        direct_hits: list[tuple[str, list[Evidence], Optional[str]]] = []
        if c.channel and c.field and c.kind not in ("incompatible_request",):
            by_service: dict[str, list[Evidence]] = {}
            for r in all_reads:
                if r.channel == c.channel and r.field == c.field and r.service != provider:
                    by_service.setdefault(r.service, []).append(Evidence(r.file, r.line, r.snippet, "code"))
            for svc, evs in by_service.items():
                direct_hits.append((svc, evs, c.field))
        elif c.channel and c.channel[0] == "http":
            by_service = {}
            for call in all_calls:
                if call.channel == c.channel and call.service != provider:
                    by_service.setdefault(call.service, []).append(Evidence(call.file, call.line, call.snippet, "code"))
            for svc, evs in by_service.items():
                direct_hits.append((svc, evs, None))
        elif c.channel and c.channel[0] == "event":
            for facts in head.code.values():
                for use in facts.events:
                    if use.event == c.channel[1] and use.role == "consumer":
                        direct_hits.append((use.service, [Evidence(use.file, use.line, f"subscribes to {use.event}", "code")], None))
        elif c.model:
            for facts in head.code.values():
                for imp in facts.shared_imports:
                    if c.model in imp.names:
                        direct_hits.append((imp.service, [Evidence(imp.file, imp.line, f"from {imp.module} import {', '.join(imp.names)}", "code")], None))

        what = f"'{c.field}'" if c.field else c.element
        change_txt = {
            "renamed_response_field": f"renames {what} to '{c.new}'",
            "renamed_event_field": f"renames {what} to '{c.new}'",
            "renamed_model_field": f"renames {what} to '{c.new}'",
            "removed_response_field": f"removes {what}",
            "removed_event_field": f"removes {what}",
            "removed_model_field": f"removes {what}",
            "changed_field_type": f"changes the type of {what} from {c.previous} to {c.new}",
            "changed_event_field_type": f"changes the type of {what} from {c.previous} to {c.new}",
            "changed_model_field_type": f"changes the type of {what} from {c.previous} to {c.new}",
            "removed_endpoint": f"removes the endpoint {c.element}",
            "incompatible_request": f"adds a required request field ({c.new}) to {channel_label(c.channel) if c.channel else c.element}",
            "removed_event": f"removes the event {c.element}",
            "removed_shared_model": f"removes the model {c.model}",
            "response_field_now_optional": f"makes {what} optional",
        }.get(c.kind, c.description)

        for svc, evs, fld in direct_hits:
            if svc not in impacts or svc == provider:
                continue
            src = name(provider)
            if fld:
                where = f"the {src} {channel_label(c.channel)}" if c.channel and c.channel[0] == "http" else f"the '{c.channel[1]}' event" if c.channel else src
                explanation = (f"{name(svc)} reads '{fld}' from {where} ({evs[0].file}:{evs[0].line}). The proposed change {change_txt}. "
                               f"Unless {name(svc)} is updated or compatibility is preserved, it may fail to read the expected value.")
            else:
                explanation = (f"{name(svc)} uses {channel_label(c.channel) if c.channel else c.element} of {src} "
                               f"({evs[0].file}:{evs[0].line}). The proposed change {change_txt}.")
            impacts[svc].bump("direct", "confirmed")
            if any(r["explanation"] == explanation for r in impacts[svc].reasons):
                continue
            impacts[svc].reasons.append({"change_id": c.id, "type": "direct", "confidence": "confirmed", "explanation": explanation,
                                         "evidence": [e.to_dict() for e in evs], "path": [provider, svc]})
            bucket["direct"].append(svc)
            record_path([provider, svc], c, "direct", [{"from": provider, "to": svc, "field": fld, "evidence": [e.to_dict() for e in evs]}])

        # ---------------- indirect: follow propagation of the changed field
        queue: deque[tuple[str, Channel, str, list[str], list[dict[str, Any]]]] = deque()
        for svc, evs, fld in direct_hits:
            if fld and c.channel:
                queue.append((svc, c.channel, fld, [provider, svc], [{"from": provider, "to": svc, "field": fld, "evidence": [e.to_dict() for e in evs]}]))
        visited: set[tuple[str, Channel, str]] = set()
        while queue:
            svc, in_ch, fld, path, chain = queue.popleft()
            if (svc, in_ch, fld) in visited or len(path) > MAX_DEPTH:
                continue
            visited.add((svc, in_ch, fld))
            for p in all_props:
                if p.service != svc or p.source_channel != in_ch or p.source_field != fld:
                    continue
                for out in _channel_outputs(head, svc, p.out_channel):
                    for r in all_reads:
                        if r.channel != out or r.field != p.out_key or r.service in path:
                            continue  # r.service in path -> cycle protection
                        nxt = r.service
                        step = {"from": svc, "to": nxt, "field": p.out_key,
                                "propagation": {"file": p.file, "line": p.line, "snippet": p.snippet, "from_field": fld, "to_field": p.out_key,
                                                "channel": channel_label(out)},
                                "evidence": [Evidence(r.file, r.line, r.snippet, "code").to_dict()]}
                        new_chain = chain + [step]
                        new_path = path + [nxt]
                        explanation = (f"{name(nxt)} reads '{p.out_key}' from {name(svc)}'s {channel_label(out)} ({r.file}:{r.line}). "
                                       f"{name(svc)} fills that value from {name(path[-2]) if len(path) >= 2 else ''}'s '{fld}' ({p.file}:{p.line}), "
                                       f"which this change affects. If {name(svc)} fails or sends a different value, {name(nxt)} may be affected.")
                        impacts[nxt].bump("indirect", "inferred")
                        if not any(x["path"] == new_path for x in impacts[nxt].reasons):
                            impacts[nxt].reasons.append({"change_id": c.id, "type": "indirect", "confidence": "inferred", "explanation": explanation,
                                                         "evidence": [Evidence(p.file, p.line, p.snippet, "code").to_dict(), Evidence(r.file, r.line, r.snippet, "code").to_dict()],
                                                         "path": new_path})
                        if nxt not in bucket["indirect"]:
                            bucket["indirect"].append(nxt)
                        record_path(new_path, c, "indirect", new_chain)
                        queue.append((nxt, out, p.out_key, new_path, new_chain))

        # ---------------- potential: declared/configured consumers without code-level evidence
        hit = {s for s, _, _ in direct_hits}
        if c.channel and c.channel[0] == "http":
            callers_of_provider = {call.service for call in all_calls if call.provider == provider}
            for d in head.dependencies:
                if d.provider == provider and d.type in ("declared", "config") and d.consumer not in hit and d.consumer not in callers_of_provider:
                    if impacts[d.consumer].state in ("changed",):
                        continue
                    impacts[d.consumer].bump("potential", "uncertain")
                    impacts[d.consumer].reasons.append({
                        "change_id": c.id, "type": "potential", "confidence": "uncertain",
                        "explanation": (f"{name(d.consumer)} has a {d.type} dependency on {name(provider)}, but no call to it was found in "
                                        f"supported code, so DependenX cannot verify whether it uses {what}. Review it manually."),
                        "evidence": [e.to_dict() for e in d.evidence], "path": [provider, d.consumer]})
                    if d.consumer not in bucket["potential"]:
                        bucket["potential"].append(d.consumer)
            # Callers of the same operation that do not read the field: a possible impact (they depend on
            # the changed API), unless their code already reads the new name, which shows they migrated.
            if c.field:
                for call in all_calls:
                    if call.channel == c.channel and call.service not in hit and call.service != provider:
                        fields = sorted({r.field for r in all_reads if r.service == call.service and r.channel == c.channel})
                        read_txt = ", ".join(repr(f) for f in fields) if fields else "no fields"
                        if c.breaking and not (c.new and c.new in fields) and call.service in impacts and impacts[call.service].state != "changed":
                            impacts[call.service].bump("potential", "uncertain")
                            expl = (f"{name(call.service)} calls the changed operation {channel_label(c.channel)} ({call.file}:{call.line}) and reads "
                                    f"{read_txt}. No reference to '{c.field}' was found, so it is not expected to break, but it depends on the "
                                    f"modified API. Run its integration test before merging.")
                            if not any(r["explanation"] == expl for r in impacts[call.service].reasons):
                                impacts[call.service].reasons.append({"change_id": c.id, "type": "possible", "confidence": "uncertain",
                                                                      "explanation": expl, "evidence": [Evidence(call.file, call.line, call.snippet, "code").to_dict()],
                                                                      "path": [provider, call.service]})
                            if call.service not in bucket["potential"]:
                                bucket["potential"].append(call.service)
                            continue
                        note = (f"Calls {channel_label(c.channel)} ({call.file}:{call.line}) and reads {read_txt}"
                                + (f", including the new name '{c.new}', so it already matches the change." if c.new and c.new in fields else f"; it does not read '{c.field}'."))
                        if note not in impacts[call.service].notes:
                            impacts[call.service].notes.append(note)
                        if call.service not in bucket["checked"]:
                            bucket["checked"].append(call.service)
        elif c.channel and c.channel[0] == "event":
            ev_def = head.scan.events.get(c.channel[1]) or base.scan.events.get(c.channel[1])
            declared = set(ev_def.consumers if ev_def else [])
            declared |= {k for k, s in services.items() if c.channel[1] in s.consumes}
            for cons in declared - hit - {provider}:
                if cons in impacts:
                    impacts[cons].bump("potential", "uncertain")
                    impacts[cons].reasons.append({"change_id": c.id, "type": "potential", "confidence": "uncertain",
                                                  "explanation": f"{name(cons)} is declared as a consumer of '{c.channel[1]}', but no handler reading {what} was found in its code.",
                                                  "evidence": [], "path": [provider, cons]})
                    bucket["potential"].append(cons)
            if c.field:
                # consumers subscribed but not reading the field: checked, not flagged
                readers = {r.service for r in all_reads if r.channel == c.channel and r.field == c.field}
                for facts in head.code.values():
                    for use in facts.events:
                        if use.event == c.channel[1] and use.role == "consumer" and use.service not in readers:
                            fields = sorted({r.field for r in all_reads if r.service == use.service and r.channel == c.channel})
                            note = f"Handles '{use.event}' ({use.file}:{use.line}) but reads only {', '.join(repr(f) for f in fields) or 'no fields'}; it does not read '{c.field}'."
                            if note not in impacts[use.service].notes:
                                impacts[use.service].notes.append(note)

    # ---------------- reachable but not flagged / no path
    flagged = {k for k, v in impacts.items() if v.state in ("direct", "indirect", "potential", "changed")}
    for src in changed:
        reach = downstream(g, src)
        for k, imp in impacts.items():
            if k in flagged:
                continue
            if k in reach:
                ps = dependency_paths(g, src, k)
                if ps and not imp.paths:
                    imp.paths = ps[:3]
                msg = (f"Depends on {name(src)} through {' → '.join(name(x) for x in ps[0])}, but the changed elements are not "
                       f"consumed along that path in the analysed code.") if ps else ""
                if msg and msg not in imp.notes:
                    imp.notes.insert(0, msg)
            elif not imp.notes:
                imp.notes.append(f"No dependency path from {name(src)} was detected in supported sources (code, OpenAPI, events, manifests, config). "
                                 "This means none was detected, not a guarantee that none exists.")
    return ImpactResult(impacts, changed, impact_paths, g, cycles(g), per_change)
