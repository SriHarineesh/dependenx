"""Test recommendations (unit, integration, contract) and suggested code changes.

Everything here is derived from detected changes and impact evidence; nothing is invented.
"""
from __future__ import annotations

from typing import Any

from .contracts import ContractChange
from .database import DB_KINDS
from .facts import channel_label
from .impact import ImpactResult

FIELD_KINDS = {"renamed_response_field", "removed_response_field", "changed_field_type", "response_field_now_optional",
               "renamed_proto_field", "removed_proto_field", "changed_proto_field_type", "changed_proto_field_number"}
EVENT_KINDS = {"renamed_event_field", "removed_event_field", "changed_event_field_type", "removed_event"}
MODEL_KINDS = {"removed_shared_model", "removed_model_field", "renamed_model_field", "changed_model_field_type"}
CATEGORIES = ("unit", "integration", "contract")


def _first_evidence(impact: ImpactResult, svc: str, change_id: str) -> str:
    for r in impact.services[svc].reasons:
        if r["change_id"] == change_id and r["evidence"]:
            e = r["evidence"][0]
            return f"{e['file']}:{e['line']}" if e.get("line") else e["file"]
    return ""


def recommend_tests(changes: list[ContractChange], impact: ImpactResult, services: dict) -> list[dict[str, Any]]:
    recs: list[dict[str, Any]] = []
    seen: set[tuple] = set()

    def name(k: str) -> str:
        return services[k].name if k in services else k

    def add(title: str, kind: str, target: str, priority: str, reason: str, change_id: str | None, label: str = "") -> None:
        assert kind in CATEGORIES
        key = (title, target)
        if key in seen:
            return
        seen.add(key)
        recs.append({"title": title, "kind": kind, "label": label or f"{kind.title()} test", "service": target, "service_name": name(target),
                     "priority": priority, "reason": reason, "change_id": change_id})

    for c in changes:
        b = impact.per_change.get(c.id, {})
        direct, indirect, possible, checked = b.get("direct", []), b.get("indirect", []), b.get("potential", []), b.get("checked", [])
        ch = channel_label(c.channel) if c.channel else c.element
        p = name(c.service)
        if c.kind in FIELD_KINDS:
            add(f"Provider contract test: {p} {ch} still serves the fields consumers read", "contract", c.service, "high" if direct else "medium",
                f"The change {c.description[0].lower() + c.description[1:]} Pin the response shape (or a versioned alias for '{c.field}') until consumers migrate.", c.id)
            for s in direct:
                loc = _first_evidence(impact, s, c.id)
                add(f"Consumer contract test: {name(s)} ↔ {p} {ch}", "contract", s, "high",
                    f"{name(s)} reads '{c.field}'{f' at {loc}' if loc else ''}. A consumer-driven contract test (e.g. Pact) pins the fields it relies on.", c.id)
                add(f"Integration test: {name(s)} → {p} {ch}", "integration", s, "high",
                    f"Runs {name(s)}'s real request flow against the changed {p} build to catch the failure before merge.", c.id)
                if c.kind.endswith("proto_field") or c.kind == "changed_proto_field_number":
                    add(f"Unit test: {name(s)} reads '{c.new or c.field}' from {c.channel[1] if c.channel else 'the message'}", "unit", s, "high",
                        f"Build {name(s)} against code generated from the new proto and test the code that uses the field{f' ({loc})' if loc else ''}.", c.id)
                else:
                    add(f"Unit test: {name(s)} response parser handles '{c.new or c.field}'", "unit", s, "high",
                        f"Feed {name(s)}'s parsing code{f' ({loc})' if loc else ''} a payload in the new shape and assert it still finds the value.", c.id)
            for s in possible:
                add(f"Integration test: {name(s)} → {p} {ch}", "integration", s, "medium",
                    f"{name(s)} calls the changed operation but no reference to '{c.field}' was found. A quick integration run confirms it is unaffected.", c.id)
            for s in indirect:
                path = next(iter(impact.services[s].paths), [c.service, s])
                add(f"End-to-end test: {' → '.join(name(x) for x in path)}", "integration", s, "medium",
                    f"{name(s)} receives data derived from '{c.field}' through another service; test the whole chain.", c.id)
        elif c.kind in ("removed_rpc", "changed_rpc_signature", "removed_grpc_service"):
            add(f"Provider contract test: {p} still answers {ch}", "contract", c.service, "high" if direct else "medium",
                f"{c.description} Keep the rpc (or a deprecated stub) until every caller has moved.", c.id)
            for s in direct:
                loc = _first_evidence(impact, s, c.id)
                add(f"Integration test: {name(s)} → {p} {ch}", "integration", s, "high",
                    f"{name(s)} calls it{f' at {loc}' if loc else ''}. Run that flow against the changed {p} build.", c.id)
        elif c.kind in ("removed_endpoint", "incompatible_request"):
            add(f"Provider contract test: {p} {ch}", "contract", c.service, "high",
                f"The change {'removes' if c.kind == 'removed_endpoint' else 'changes the request of'} {ch}; record the supported contract.", c.id)
            for s in direct + possible:
                add(f"Integration test: {name(s)} → {p} {ch}", "integration", s, "high",
                    f"{name(s)} calls {ch}; confirm its request still succeeds after the change.", c.id)
        elif c.kind in EVENT_KINDS:
            ev = c.channel[1] if c.channel else c.element
            add(f"Event schema contract test: {ev}", "contract", c.service, "high" if direct else "medium",
                "Validate new events against the previous schema (backward compatibility) before publishing.", c.id)
            for s in direct:
                add(f"Producer-consumer contract test: {ev} ({p} → {name(s)})", "contract", s, "high",
                    f"{name(s)} handles '{ev}' and reads '{c.field}', which the change affects.", c.id)
                add(f"Unit test: {name(s)} handler for {ev}", "unit", s, "high", f"Call {name(s)}'s handler with an event in the new shape.", c.id)
        elif c.kind in MODEL_KINDS:
            for s in direct:
                add(f"Unit test: {name(s)} with the changed {c.model}", "unit", s, "high", f"{name(s)} imports {c.model}, which this change modifies.", c.id)
                add(f"Unit test: serialization round-trip of {c.model} in {name(s)}", "unit", s, "medium", "Catches renamed or retyped fields.", c.id)
        elif c.kind in DB_KINDS and c.breaking:
            table = c.channel[1] if c.channel else c.element
            add(f"Schema compatibility test: {table} migration vs. its readers", "contract", c.service, "high",
                f"Apply the migration to a test database and run every known query against {table} ({', '.join(name(x) for x in direct + possible) or 'no other readers found'}).",
                c.id, "Schema compatibility test")
            for s in direct:
                loc = _first_evidence(impact, s, c.id)
                add(f"Integration test: {name(s)} queries against the migrated {table}", "integration", s, "high",
                    f"{name(s)} names '{c.field}'{f' at {loc}' if loc else ''}; run its data-access code against the new schema.", c.id)
                add(f"Unit test: {name(s)} row mapping for {table}", "unit", s, "medium",
                    f"Check {name(s)} maps the row correctly once '{c.field}' becomes '{c.new}'." if c.new else f"Check {name(s)} copes without '{c.field}'.", c.id)
            for s in possible:
                add(f"Integration test: {name(s)} reads {table} after the migration", "integration", s, "medium",
                    f"{name(s)} reads the table without naming columns (or only declares access), so verify it against the new schema.", c.id)
        elif c.kind in ("added_response_field", "added_event_field", "added_endpoint"):
            add(f"Provider contract test: {p} {ch} documents '{c.field or c.element}'", "contract", c.service, "low",
                "Additive changes are backward compatible; the provider test records the new optional field.", c.id)
            g = impact.graph
            readers = sorted({s for s in checked} | {k for k, v in impact.services.items()
                                                    if v.state == "unaffected" and c.service in g and k in g and g.has_edge(c.service, k)})
            for s in readers:
                add(f"Regression test: {name(s)} still parses {ch}", "integration", s, "low",
                    f"{name(s)} uses {ch}; a regression run confirms it ignores the extra field.", c.id)
        elif c.kind in ("added_db_column", "added_db_table"):
            add(f"Schema compatibility test: {c.element}", "contract", c.service, "low",
                "Check inserts from other services still succeed (new columns should be nullable or have a default).", c.id, "Schema compatibility test")

    if impact.changed_services:
        for s in impact.changed_services:
            add(f"Unit tests: {name(s)} own test suite", "unit", s, "medium" if recs else "low",
                "Run the changed service's own tests; update any that assert on the old names.", None)
    order = {"high": 0, "medium": 1, "low": 2}
    return sorted(recs, key=lambda r: (order[r["priority"]], CATEGORIES.index(r["kind"])))


def corrective_actions(changes: list[ContractChange], impact: ImpactResult, services: dict) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []

    def name(k: str) -> str:
        return services[k].name if k in services else k

    for c in changes:
        b = impact.per_change.get(c.id, {})
        direct, possible = b.get("direct", []), b.get("potential", [])
        if not c.breaking or not (direct or b.get("indirect") or possible):
            continue
        if c.kind in ("renamed_response_field", "renamed_event_field", "renamed_model_field"):
            out.append({"change_id": c.id, "action": f"Keep '{c.previous}' as a deprecated alias next to '{c.new}' until consumers migrate.",
                        "why": "Preserves compatibility so the change can merge without breaking current consumers.",
                        "code": f'"{c.new}": value,\n"{c.previous}": value,  # deprecated alias, remove after consumers migrate'})
        if c.kind == "renamed_proto_field":
            msg = c.channel[1] if c.channel else ""
            out.append({"change_id": c.id, "action": f"Add '{c.new}' as a new field number and keep '{c.previous}' (marked deprecated) until consumers regenerate and switch.",
                        "why": "Consumers' generated code still uses the old accessor.",
                        "code": _proto_alias(c, msg)})
        if c.kind in ("removed_proto_field", "removed_rpc", "removed_proto_message", "removed_grpc_service"):
            out.append({"change_id": c.id, "action": f"Deprecate {c.element} first (and add `reserved` for the field number) instead of removing it now.",
                        "why": "Services listed below still use it.", "code": None})
        if c.kind == "renamed_db_column":
            table = c.channel[1] if c.channel else ""
            out.append({"change_id": c.id, "action": f"Use an expand-and-contract migration: add '{c.new}', backfill it, keep '{c.previous}' until readers move, then drop it.",
                        "why": "Other services query the old column directly.",
                        "code": f"ALTER TABLE {table} ADD COLUMN {c.new} TEXT;\nUPDATE {table} SET {c.new} = {c.previous};\n-- drop {c.previous} in a later release"})
        if c.kind in ("removed_response_field", "removed_event_field", "removed_endpoint", "removed_event", "removed_db_column", "removed_db_table"):
            out.append({"change_id": c.id, "action": f"Deprecate {c.element} first and announce a removal date instead of removing it now.",
                        "why": "Services listed below still use it.", "code": None})
        if c.kind in ("changed_field_type", "changed_event_field_type", "incompatible_request", "changed_db_column_type"):
            out.append({"change_id": c.id, "action": "Version the contract (e.g. /v2) or accept both shapes during a migration window.",
                        "why": "Existing callers send or parse the old shape.", "code": None})
        for s in direct:
            loc = _first_evidence(impact, s, c.id)
            new = f" to use '{c.new}'" if c.new and (c.kind.startswith("renamed")) else ""
            code = None
            if c.new and c.kind in ("renamed_response_field", "renamed_event_field"):
                code = f'- value = payload["{c.previous}"]\n+ value = payload["{c.new}"]'
            elif c.new and c.kind == "renamed_db_column":
                code = f"- SELECT ..., {c.previous} FROM ...\n+ SELECT ..., {c.new} FROM ..."
            out.append({"change_id": c.id, "action": f"Update {name(s)}{f' at {loc}' if loc else ''}{new}, ideally in the same pull request.",
                        "why": f"{name(s)} is a confirmed consumer of {c.element}.", "code": code})
        for s in possible:
            out.append({"change_id": c.id, "action": f"Review {name(s)}: it depends on {c.element.split('.')[0] if c.channel and c.channel[0] == 'db' else 'the changed API'} but DependenX found no direct reference.",
                        "why": "Possible impact only; a quick integration run settles it.", "code": None})
    seen: set[str] = set()
    unique = []
    for a in out:  # the same rename on two operations gives the same advice once
        if a["action"] not in seen:
            seen.add(a["action"])
            unique.append(a)
    return unique


def _proto_alias(c: ContractChange, msg: str) -> str:
    before = next((e.snippet for e in c.evidence if e.side == "before"), f"{c.previous} = N;")
    kept = before.rstrip(";").strip() + " [deprecated = true];"
    ftype = before.split()[0] if len(before.split()) > 3 else "<type>"
    return f"message {msg} {{\n  {kept}\n  {ftype} {c.new} = <next free number>;\n}}"


def grouped(recs: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    return {k: [r for r in recs if r["kind"] == k] for k in CATEGORIES}
