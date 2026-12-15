"""Test recommendations and corrective actions, derived only from detected findings."""
from __future__ import annotations

from typing import Any

from .contracts import ContractChange
from .facts import channel_label
from .impact import ImpactResult

FIELD_KINDS = {"renamed_response_field", "removed_response_field", "changed_field_type", "response_field_now_optional"}
EVENT_KINDS = {"renamed_event_field", "removed_event_field", "changed_event_field_type", "removed_event"}
MODEL_KINDS = {"removed_shared_model", "removed_model_field", "renamed_model_field", "changed_model_field_type"}


def recommend_tests(changes: list[ContractChange], impact: ImpactResult, services: dict) -> list[dict[str, Any]]:
    recs: list[dict[str, Any]] = []
    seen: set[tuple] = set()

    def name(k: str) -> str:
        return services[k].name if k in services else k

    def add(title: str, kind: str, target: str, priority: str, reason: str, change_id: str | None) -> None:
        key = (title, target)
        if key in seen:
            return
        seen.add(key)
        recs.append({"title": title, "kind": kind, "service": target, "service_name": name(target), "priority": priority,
                     "reason": reason, "change_id": change_id})

    for c in changes:
        bucket = impact.per_change.get(c.id, {})
        direct, indirect = bucket.get("direct", []), bucket.get("indirect", [])
        ch = channel_label(c.channel) if c.channel else c.element
        if c.kind in FIELD_KINDS:
            for s in direct:
                add(f"Consumer contract test: {name(s)} ↔ {name(c.service)} {ch}", "contract", s, "high",
                    f"{name(s)} reads '{c.field}' from {ch}; the change {c.kind.replace('_', ' ')}s it. A consumer-driven contract test "
                    f"(e.g. Pact) pins the fields {name(s)} relies on.", c.id)
                add(f"API integration test: {name(s)} against the new {name(c.service)} build", "integration", s, "high",
                    f"Runs {name(s)}'s real request flow against the changed provider to catch the failure before merge.", c.id)
            add(f"Consumer compatibility check for {ch}", "compatibility", c.service, "high" if direct else "medium",
                f"Verify the old field '{c.field}' is still served (or versioned) until every consumer has migrated.", c.id)
            for s in indirect:
                add(f"End-to-end path test: {' → '.join(name(x) for x in next((p for p in impact.services[s].paths), [c.service, s]))}", "integration", s, "medium",
                    f"{name(s)} receives data derived from '{c.field}' through another service; test the full chain.", c.id)
        elif c.kind in ("removed_endpoint", "incompatible_request", "added_endpoint"):
            if c.kind == "added_endpoint":
                continue
            for s in direct:
                add(f"API compatibility test: {name(s)} calls {ch}", "compatibility", s, "high",
                    f"{name(s)} calls {ch}, which this change {'removes' if c.kind == 'removed_endpoint' else 'makes incompatible'}.", c.id)
                add(f"Service integration test: {name(s)} ↔ {name(c.service)}", "integration", s, "high",
                    f"Confirms {name(s)}'s request still succeeds after the provider change.", c.id)
        elif c.kind in EVENT_KINDS:
            for s in direct:
                add(f"Producer-consumer contract test: {c.channel[1] if c.channel else ''} ({name(c.service)} → {name(s)})", "contract", s, "high",
                    f"{name(s)} handles '{c.channel[1] if c.channel else ''}' and reads '{c.field}', which the change affects.", c.id)
            add(f"Event compatibility check: {c.channel[1] if c.channel else c.element}", "compatibility", c.service, "high" if direct else "medium",
                "Validate new events against the previous schema (e.g. schema-registry backward compatibility).", c.id)
        elif c.kind in MODEL_KINDS:
            for s in direct:
                add(f"Dependent service tests: {name(s)}", "unit", s, "high", f"{name(s)} imports {c.model}, which this change modifies.", c.id)
                add(f"Serialization test for {c.model} in {name(s)}", "unit", s, "medium", "Round-trip the model to catch renamed or retyped fields.", c.id)
        elif c.kind in ("added_response_field", "added_event_field"):
            add(f"Provider contract test: {name(c.service)} {ch}", "contract", c.service, "low",
                f"'{c.field}' was added. Additive fields are backward compatible; a provider test documents the new field.", c.id)

    if not recs and impact.changed_services:
        for s in impact.changed_services:
            add(f"Unit tests for {name(s)}", "unit", s, "low",
                "No contract-level change detected; run the changed service's own tests.", None)
    order = {"high": 0, "medium": 1, "low": 2}
    return sorted(recs, key=lambda r: order[r["priority"]])


def corrective_actions(changes: list[ContractChange], impact: ImpactResult, services: dict) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []

    def name(k: str) -> str:
        return services[k].name if k in services else k

    for c in changes:
        bucket = impact.per_change.get(c.id, {})
        direct = bucket.get("direct", [])
        if not c.breaking or not (direct or bucket.get("indirect") or bucket.get("potential")):
            continue
        if c.kind in ("renamed_response_field", "renamed_event_field", "renamed_model_field"):
            out.append({"change_id": c.id, "action": f"Keep '{c.previous}' as a deprecated alias next to '{c.new}' until consumers migrate.",
                        "why": "Preserves compatibility so the change can merge without breaking current consumers."})
        if c.kind in ("removed_response_field", "removed_event_field", "removed_endpoint", "removed_event"):
            out.append({"change_id": c.id, "action": f"Deprecate {c.element} first and announce a removal date instead of removing it now.",
                        "why": "Consumers listed below still use it."})
        if c.kind in ("changed_field_type", "changed_event_field_type", "incompatible_request"):
            out.append({"change_id": c.id, "action": "Version the contract (e.g. /v2) or accept both shapes during a migration window.",
                        "why": "Existing callers send or parse the old shape."})
        for s in direct:
            ev = next((r for r in impact.services[s].reasons if r["change_id"] == c.id and r["evidence"]), None)
            loc = f" at {ev['evidence'][0]['file']}:{ev['evidence'][0]['line']}" if ev else ""
            new = f" to use '{c.new}'" if c.new and c.kind.startswith("renamed") else ""
            out.append({"change_id": c.id, "action": f"Update {name(s)}{loc}{new}, ideally in the same pull request.",
                        "why": f"{name(s)} is a confirmed consumer of {c.element}."})
    return out
