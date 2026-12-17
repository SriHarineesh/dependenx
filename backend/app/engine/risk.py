"""Transparent 0-100 risk score.

Five weighted factors, as in the project blueprint:

    Breaking API change            30
    Number of affected dependents  20
    Schema incompatibility         20
    Critical service dependency    15
    Missing tests                  15

Levels: LOW 0-29, MEDIUM 30-59, HIGH 60-100. The score is a review-priority signal,
not a probability of production failure. Weights live in RISK_WEIGHTS and can be
overridden with a JSON file pointed to by DEPENDENX_RISK_WEIGHTS.
"""
from __future__ import annotations

import json
import os
import re
from copy import deepcopy
from pathlib import Path
from typing import Any, Optional

from .contracts import BREAKING_KINDS, POTENTIALLY_BREAKING, ContractChange
from .database import DB_BREAKING, DB_KINDS
from .impact import ImpactResult

SCHEMA_KINDS = DB_BREAKING | {"removed_shared_model", "removed_model_field", "renamed_model_field", "changed_model_field_type"}

RISK_WEIGHTS: dict[str, Any] = {
    "breaking_api": {"max": 30, "possible_only": 0.5, "unconsumed": 0.35, "potentially_breaking": 10, "additive": 2},
    "dependents": {"max": 20, "confirmed": 10, "indirect": 6, "possible": 5},
    "schema": {"max": 20, "possible_only": 0.5, "unconsumed": 0.35, "additive": 2},
    "criticality": {"max": 15, "levels": {"critical": 15, "high": 10, "medium": 5, "low": 0}},
    "missing_tests": {"max": 15, "confirmed": 7.5, "indirect": 5, "possible": 4},
    "levels": {"low": [0, 29], "medium": [30, 59], "high": [60, 100]},
}


def load_weights() -> dict[str, Any]:
    weights = deepcopy(RISK_WEIGHTS)
    path = os.getenv("DEPENDENX_RISK_WEIGHTS")
    if path and os.path.isfile(path):
        with open(path, encoding="utf-8") as fh:
            override = json.load(fh)
        for k, v in override.items():
            if isinstance(v, dict) and isinstance(weights.get(k), dict):
                weights[k].update(v)
            else:
                weights[k] = v
    return weights


def level_for(score: float, weights: dict[str, Any] | None = None) -> str:
    levels = (weights or RISK_WEIGHTS)["levels"]
    s = int(round(score))
    for name, (lo, hi) in levels.items():
        if lo <= s <= hi:
            return name.upper()
    return "HIGH"


def _flag(impact: ImpactResult, state: str) -> list[str]:
    return [k for k, v in impact.services.items() if v.state == state]


def _consumption(impact: ImpactResult, kinds: set[str], changes: list[ContractChange]) -> str:
    """'confirmed' if a consumer's code uses a changed element, 'possible' if only possibly, else 'none'."""
    best = "none"
    for c in changes:
        if c.kind not in kinds:
            continue
        b = impact.per_change.get(c.id, {})
        if b.get("direct") or b.get("indirect"):
            return "confirmed"
        if b.get("potential"):
            best = "possible"
    return best


def _element_terms(changes: list[ContractChange]) -> set[str]:
    terms: set[str] = set()
    for c in changes:
        if not (c.breaking or c.kind in POTENTIALLY_BREAKING):
            continue
        for t in (c.field, c.previous, c.model):
            if t and len(str(t)) > 2:
                terms.add(str(t))
        if c.channel and c.channel[0] == "http":
            terms.add(str(c.channel[3]).split("{")[0].rstrip("/") or "/")
        if c.channel and c.channel[0] in ("event", "db"):
            terms.add(str(c.channel[1]))
    return terms


def test_coverage(services: dict, root: Optional[Path], keys: list[str], changes: list[ContractChange]) -> dict[str, dict[str, Any]]:
    """For each service: does it have tests, and does any test name the changed element?"""
    terms = _element_terms(changes)
    out: dict[str, dict[str, Any]] = {}
    for k in keys:
        svc = services.get(k)
        files = list(getattr(svc, "test_files", []) or []) if svc else []
        covering: list[str] = []
        if root is not None and terms:
            for rel in files:
                p = root / rel
                try:
                    text = p.read_text(encoding="utf-8", errors="replace") if p.is_file() and p.stat().st_size < 400_000 else ""
                except OSError:
                    text = ""
                if any(re.search(r"(?<![A-Za-z0-9_])" + re.escape(t) + r"(?![A-Za-z0-9_])", text) for t in terms):
                    covering.append(rel)
        out[k] = {"test_files": files, "covering": covering}
    return out


def score_risk(changes: list[ContractChange], impact: ImpactResult, services: dict, weights: dict[str, Any] | None = None,
               head_root: Optional[Path] = None) -> dict[str, Any]:
    w = weights or load_weights()
    factors: list[dict[str, Any]] = []

    def name(k: str) -> str:
        return services[k].name if k in services else k

    direct, indirect, possible = _flag(impact, "direct"), _flag(impact, "indirect"), _flag(impact, "potential")

    # 1. Breaking API change (HTTP contracts, events).
    cfg = w["breaking_api"]
    api_breaking = [c for c in changes if c.breaking and c.kind not in SCHEMA_KINDS]
    api_soft = [c for c in changes if c.kind in POTENTIALLY_BREAKING and c.kind not in DB_KINDS]
    api_additive = [c for c in changes if not c.breaking and c.kind not in POTENTIALLY_BREAKING and c.kind not in DB_KINDS and c.kind.startswith("added")]
    if api_breaking:
        use = _consumption(impact, {c.kind for c in api_breaking}, api_breaking)
        mult = {"confirmed": 1.0, "possible": cfg["possible_only"], "none": cfg["unconsumed"]}[use]
        pts = cfg["max"] * mult
        detail = (f"{api_breaking[0].description}" + ("" if len(api_breaking) == 1 else f" (+{len(api_breaking) - 1} more)")
                  + {"confirmed": " A consumer's code uses the changed element.",
                     "possible": f" Consumers depend on the API but no reference to the element was found, so x{cfg['possible_only']}.",
                     "none": f" No consumer was found, so x{cfg['unconsumed']}."}[use])
    elif api_soft:
        pts, detail = cfg["potentially_breaking"], f"{api_soft[0].description} This may break consumers that rely on the old behaviour."
    elif api_additive:
        pts, detail = cfg["additive"], f"{api_additive[0].description} Additive changes are backward compatible."
    else:
        pts, detail = 0, "No API contract change detected."
    factors.append({"key": "breaking_api", "factor": "Breaking API change", "points": round(pts, 1), "max": cfg["max"], "detail": detail})

    # 2. Number of affected dependents.
    cfg = w["dependents"]
    pts = min(cfg["max"], cfg["confirmed"] * len(direct) + cfg["indirect"] * len(indirect) + cfg["possible"] * len(possible))
    parts = []
    if direct:
        parts.append(f"{len(direct)} confirmed ({', '.join(name(k) for k in direct)}) x{cfg['confirmed']}")
    if indirect:
        parts.append(f"{len(indirect)} indirect ({', '.join(name(k) for k in indirect)}) x{cfg['indirect']}")
    if possible:
        parts.append(f"{len(possible)} possible ({', '.join(name(k) for k in possible)}) x{cfg['possible']}")
    factors.append({"key": "dependents", "factor": "Affected dependents", "points": round(pts, 1), "max": cfg["max"],
                    "detail": ("; ".join(parts) + f", capped at {cfg['max']}.") if parts else "No dependent service was flagged."})

    # 3. Schema incompatibility (database schema, shared data models).
    cfg = w["schema"]
    schema_breaking = [c for c in changes if c.kind in SCHEMA_KINDS]
    schema_additive = [c for c in changes if c.kind in ("added_db_column", "added_db_table")]
    if schema_breaking:
        use = _consumption(impact, {c.kind for c in schema_breaking}, schema_breaking)
        mult = {"confirmed": 1.0, "possible": cfg["possible_only"], "none": cfg["unconsumed"]}[use]
        pts = cfg["max"] * mult
        detail = schema_breaking[0].description + {"confirmed": " Another service's query or code uses it.",
                                                   "possible": f" Other services may use it (x{cfg['possible_only']}).",
                                                   "none": f" No other service was found using it (x{cfg['unconsumed']})."}[use]
    elif schema_additive:
        pts, detail = cfg["additive"], schema_additive[0].description + " Adding a column is usually compatible."
    else:
        pts, detail = 0, "No database schema or shared model change detected."
    factors.append({"key": "schema", "factor": "Schema incompatibility", "points": round(pts, 1), "max": cfg["max"], "detail": detail})

    # 4. Critical service dependency.
    cfg = w["criticality"]
    involved = direct + indirect + possible
    if involved:
        crit_key = max(involved, key=lambda k: cfg["levels"].get(services[k].criticality, 0) if k in services else 0)
        crit = services[crit_key].criticality if crit_key in services else "medium"
        pts = cfg["levels"].get(crit, 0)
        state = "confirmed" if crit_key in direct else "possibly" if crit_key in possible else "indirectly"
        detail = f"Most critical flagged service: {name(crit_key)} ({crit}, {state} affected)."
    else:
        pts, detail = 0, "No dependent service was flagged."
    factors.append({"key": "criticality", "factor": "Critical service dependency", "points": round(pts, 1), "max": cfg["max"], "detail": detail})

    # 5. Missing tests among flagged services.
    cfg = w["missing_tests"]
    coverage = test_coverage(services, head_root, involved, changes)
    pts, missing = 0.0, []
    for k in involved:
        if coverage.get(k, {}).get("covering"):
            continue
        missing.append(k)
        pts += cfg["confirmed"] if k in direct else cfg["indirect"] if k in indirect else cfg["possible"]
    pts = min(cfg["max"], pts)
    if involved:
        covered = [k for k in involved if k not in missing]
        detail = (f"No test referencing the changed element in: {', '.join(name(k) for k in missing)}." if missing else "")
        if covered:
            detail += f" Covered: {', '.join(name(k) for k in covered)}."
        detail = detail.strip() or "Every flagged service has a test naming the changed element."
    else:
        detail = "No dependent service was flagged."
    factors.append({"key": "missing_tests", "factor": "Missing tests", "points": round(pts, 1), "max": cfg["max"], "detail": detail})

    score = int(round(min(100.0, sum(f["points"] for f in factors))))
    level = level_for(score, w)
    return {
        "score": score,
        "level": level,
        "factors": factors,
        "test_coverage": coverage,
        "bands": w["levels"],
        "explanation": (f"Score {score}/100 ({level}). It adds up the five factors above (LOW 0–29, MEDIUM 30–59, HIGH 60–100). "
                        "It ranks how urgently this change needs review and testing; it is not a probability that production will fail."),
        "weights": w,
    }


def service_risk(state: str, overall: str, breaking: bool) -> str:
    """Per-service colour for the graph: red high, orange medium, green low / none."""
    if state == "changed":
        return overall.lower()
    if state == "direct":
        return "high" if breaking else "medium"
    if state in ("indirect", "potential"):
        return "medium"
    return "low"


__all__ = ["score_risk", "level_for", "load_weights", "RISK_WEIGHTS", "service_risk", "BREAKING_KINDS"]
