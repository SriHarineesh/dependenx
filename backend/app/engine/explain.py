"""Plain-language explanation of an analysis, built only from engine evidence.

``explain_report`` is deterministic (no network). ``llm_input`` is the structured evidence
that an optional LLM (see app/services/ai.py) may rephrase; the LLM never adds services,
dependencies or claims of its own.
"""
from __future__ import annotations

from typing import Any

KIND_TEXT = {
    "renamed_response_field": "API response field renamed",
    "removed_response_field": "API response field removed",
    "changed_field_type": "API field type changed",
    "response_field_now_optional": "API field made optional",
    "added_response_field": "API response field added",
    "removed_endpoint": "API endpoint removed",
    "added_endpoint": "API endpoint added",
    "incompatible_request": "API request made incompatible",
    "renamed_event_field": "Event field renamed",
    "removed_event_field": "Event field removed",
    "changed_event_field_type": "Event field type changed",
    "added_event_field": "Event field added",
    "removed_event": "Event removed",
    "renamed_db_column": "Database column renamed",
    "removed_db_column": "Database column removed",
    "changed_db_column_type": "Database column type changed",
    "added_db_column": "Database column added",
    "removed_db_table": "Database table removed",
    "added_db_table": "Database table added",
    "config_changed": "Configuration value changed",
    "config_removed": "Configuration value removed",
}


def llm_input(report: dict[str, Any]) -> dict[str, Any]:
    s = report["summary"]
    main = (report.get("breaking_changes") or report.get("changes") or [None])[0]
    return {
        "changed_service": ", ".join(s["changed_services"]) or None,
        "change_type": KIND_TEXT.get(main["kind"], main["kind"]) if main else "No contract change",
        "old_field": main.get("previous") if main else None,
        "new_field": main.get("new") if main else None,
        "risk_level": s["risk_level"],
        "risk_score": s["risk_score"],
        "changes": [{"kind": c["kind"], "description": c["description"], "breaking": c["breaking"]} for c in report["changes"][:12]],
        "affected_services": [
            {"name": r["name"], "impact": r["relation"].upper(), "finding": r["finding"].upper(), "reason": r["reason"],
             "evidence": r.get("evidence")}
            for r in report["impact_table"] if r["finding"] in ("confirmed", "possible")
        ],
        "recommended_tests": {k: [t["title"] for t in v][:6] for k, v in report["tests_by_category"].items()},
        "suggested_changes": [a["action"] for a in report["corrective_actions"][:6]],
    }


def explain_report(report: dict[str, Any]) -> dict[str, Any]:
    s = report["summary"]
    rows = report["impact_table"]
    confirmed = [r for r in rows if r["finding"] == "confirmed"]
    possible = [r for r in rows if r["finding"] == "possible"]
    changes = report["changes"]
    breaking = report["breaking_changes"]

    if not changes:
        summary = "No contract, schema or configuration change was detected in the supported files. Run the changed service's own tests."
    elif not breaking:
        summary = (f"{changes[0]['description']} This is a backward-compatible change"
                   + (", and no consumer was found that it would break." if not confirmed else "."))
    else:
        b = breaking[0]
        who = ", ".join(r["name"] for r in confirmed)
        summary = (f"{b['description']} "
                   + (f"{who} still {'references' if len(confirmed) == 1 else 'reference'} the old {'column' if 'db' in b['kind'] else 'field'}, so "
                      f"{'it' if len(confirmed) == 1 else 'they'} may fail after this change." if confirmed
                      else "No code was found that uses the changed element, but some services depend on it." if possible
                      else "No consumer of the changed element was found."))

    impact_lines = [f"{r['name']}: {r['reason']}" for r in confirmed + possible]
    if not impact_lines:
        impact_lines = ["No other service was flagged. 'No impact detected' is not a guarantee: only supported sources were analysed."]

    evidence = []
    for r in confirmed + possible:
        if r.get("evidence"):
            e = r["evidence"]
            evidence.append({"service": r["name"], "file": e["file"], "line": e.get("line"), "snippet": e.get("snippet", "")})
    for c in breaking[:3]:
        for e in c["evidence"][:2]:
            evidence.append({"service": ", ".join(s["changed_services"]), "file": e["file"], "line": e.get("line"), "snippet": e.get("snippet", "")})

    failures = []
    for r in confirmed:
        if "gRPC code" in r["reason"]:
            failures.append(f"{r['name']} may stop compiling once its gRPC code is regenerated from the new proto, so it cannot be released until it is updated.")
        elif "UNIMPLEMENTED" in r["reason"]:
            failures.append(f"{r['name']}'s call may fail at runtime with an UNIMPLEMENTED error.")
        elif "default (empty or zero)" in r["reason"]:
            failures.append(f"{r['name']} may silently read an empty or zero value instead of the real one.")
        elif "column" in r["reason"] or "table" in r["reason"]:
            failures.append(f"{r['name']}'s query may raise an 'undefined column' error, so its feature stops working.")
        else:
            failures.append(f"{r['name']} may get an empty or missing value (for example a KeyError) when it reads the changed response.")
    for r in possible:
        failures.append(f"{r['name']} is only possibly affected; it depends on the changed element but no direct reference was found.")

    return {
        "source": "rule-based",
        "model": None,
        "summary": summary,
        "impact_explanation": impact_lines,
        "evidence": evidence[:8],
        "potential_failures": failures,
        "recommended_tests": {k: [t["title"] for t in v] for k, v in report["tests_by_category"].items()},
        "remediation": [a["action"] for a in report["corrective_actions"]],
        "disclaimer": "Generated from DependenX's static analysis evidence. It explains detected relationships; it does not invent dependencies.",
    }
