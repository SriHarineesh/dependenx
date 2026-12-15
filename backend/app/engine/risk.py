"""Transparent 0-100 risk score.

The score is a weighted sum of explainable factors. It is a review-priority signal,
not a probability of production failure. Weights live in RISK_WEIGHTS and can be
overridden with a JSON file pointed to by DEPENDENX_RISK_WEIGHTS.
"""
from __future__ import annotations

import json
import os
from copy import deepcopy
from typing import Any

from .contracts import BREAKING_KINDS, ContractChange
from .impact import ImpactResult

RISK_WEIGHTS: dict[str, Any] = {
    "severity": {
        "removed_endpoint": 50,
        "renamed_response_field": 45,
        "removed_response_field": 45,
        "removed_event": 45,
        "renamed_event_field": 40,
        "removed_event_field": 40,
        "changed_field_type": 40,
        "changed_event_field_type": 40,
        "incompatible_request": 40,
        "removed_shared_model": 40,
        "removed_model_field": 35,
        "renamed_model_field": 35,
        "changed_model_field_type": 35,
        "response_field_now_optional": 15,
        "removed_request_field": 5,
        "added_response_field": 2,
        "added_event_field": 2,
        "added_endpoint": 2,
    },
    # Breaking change with no detected consumer keeps this share of its severity.
    "unconsumed_factor": 0.35,
    "direct_consumer": {"points": 15, "max": 30},
    "indirect_consumer": {"points": 8, "max": 16},
    "potential_consumer": {"points": 4, "max": 8},
    "criticality": {"critical": 10, "high": 7, "medium": 4, "low": 0},
    "confidence_multiplier": {"confirmed": 0.95, "inferred": 0.6, "uncertain": 0.5, "declared": 0.7},
    "levels": {"low": [0, 34], "medium": [35, 69], "high": [70, 100]},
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


def level_for(score: int, weights: dict[str, Any] | None = None) -> str:
    levels = (weights or RISK_WEIGHTS)["levels"]
    for name, (lo, hi) in levels.items():
        if lo <= score <= hi:
            return name.upper()
    return "HIGH"


def score_risk(changes: list[ContractChange], impact: ImpactResult, services: dict, weights: dict[str, Any] | None = None) -> dict[str, Any]:
    w = weights or load_weights()
    factors: list[dict[str, Any]] = []

    # 1. Breaking change severity (worst change, discounted if nobody consumes it).
    best = 0.0
    best_change = None
    for c in changes:
        sev = w["severity"].get(c.kind, 0)
        consumed = bool(impact.per_change.get(c.id, {}).get("direct"))
        eff = sev if (consumed or c.kind not in BREAKING_KINDS) else sev * w["unconsumed_factor"]
        if eff > best:
            best, best_change = eff, (c, sev, consumed)
    if best_change:
        c, sev, consumed = best_change
        why = (f"{c.kind.replace('_', ' ')} ({c.element}), severity {sev}"
               + ("" if consumed or c.kind not in BREAKING_KINDS else f", no consumer detected so x{w['unconsumed_factor']}"))
        factors.append({"factor": "Breaking change severity", "points": round(best, 1), "detail": why})
    else:
        factors.append({"factor": "Breaking change severity", "points": 0, "detail": "No contract change detected in supported files."})

    def consumer_points(state: str, key: str) -> None:
        cfg = w[key]
        mult = w["confidence_multiplier"]
        items = [(k, v) for k, v in impact.services.items() if v.state == state]
        pts = 0.0
        for _, v in items:
            pts += cfg["points"] * mult.get(v.confidence or "uncertain", 0.5)
        pts = min(pts, cfg["max"])
        label = {"direct": "Confirmed direct consumers", "indirect": "Indirect (propagated) consumers", "potential": "Unverified declared consumers"}[state]
        names = ", ".join(services[k].name for k, _ in items if k in services) or "none"
        factors.append({"factor": label, "points": round(pts, 1),
                        "detail": f"{len(items)} service(s): {names}. {cfg['points']} pts each x evidence confidence, capped at {cfg['max']}."})

    consumer_points("direct", "direct_consumer")
    consumer_points("indirect", "indirect_consumer")
    consumer_points("potential", "potential_consumer")

    affected = [k for k, v in impact.services.items() if v.state in ("direct", "indirect", "potential")]
    if affected:
        crit_key = max(affected, key=lambda k: w["criticality"].get(services[k].criticality, 0))
        crit = services[crit_key].criticality
        pts = w["criticality"].get(crit, 0)
        factors.append({"factor": "Service criticality", "points": pts, "detail": f"Most critical affected service: {services[crit_key].name} ({crit})."})
    else:
        factors.append({"factor": "Service criticality", "points": 0, "detail": "No affected service."})

    score = int(round(min(100.0, sum(f["points"] for f in factors))))
    level = level_for(score, w)
    return {
        "score": score,
        "level": level,
        "factors": factors,
        "explanation": (f"Score {score}/100 ({level}). It adds up the factors above. It ranks how urgently this change needs review "
                        "and testing; it is not a probability that production will fail."),
        "weights": w,
    }
