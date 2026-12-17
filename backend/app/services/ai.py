"""Optional AI explanation layer (Gemini).

The analysis engine already writes a rule-based explanation (``report["ai"]``). When a Gemini
key is configured on the server, this module sends the engine's structured evidence (service
names, change descriptions, file:line evidence, recommended tests; never the token or whole
files) and asks the model to rephrase it. The answer is checked: it must be valid JSON and may
only name services that the engine reported. Anything else falls back to the rule-based text.
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

import httpx

from ..config import get_settings
from ..engine.explain import llm_input

log = logging.getLogger("dependenx.ai")
ENDPOINT = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

PROMPT = """You explain the result of a static change-impact analysis of a microservice repository.
Use ONLY the JSON evidence below. Do not add services, dependencies, files, numbers or causes that are not in it.
Say "may be affected" rather than "will break". "No impact detected" never means safe.
Return JSON with exactly these keys:
  "summary": 2-3 sentences for a developer,
  "impact_explanation": list of one sentence per affected service, naming the service and the evidence,
  "potential_failures": list of short sentences on what could go wrong at runtime.
Evidence:
"""


def _names_ok(text: str, allowed: set[str]) -> bool:
    for m in re.finditer(r"\b([A-Z][A-Za-z]+) Service\b", text):
        if f"{m.group(1)} Service" not in allowed:
            return False
    return True


def enhance(report: dict[str, Any]) -> dict[str, Any]:
    base = dict(report.get("ai") or {})
    s = get_settings()
    if not s.gemini_api_key or not base:
        return base
    allowed = {svc["name"] for svc in report.get("services", [])}
    evidence = llm_input(report)
    try:
        r = httpx.post(
            ENDPOINT.format(model=s.gemini_model),
            headers={"x-goog-api-key": s.gemini_api_key, "content-type": "application/json"},
            json={"contents": [{"parts": [{"text": PROMPT + json.dumps(evidence, indent=1)}]}],
                  "generationConfig": {"temperature": 0.2, "responseMimeType": "application/json"}},
            timeout=25,
        )
        r.raise_for_status()
        text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
        out = json.loads(text)
        summary = str(out["summary"]).strip()
        impact = [str(x) for x in out.get("impact_explanation") or []][:10]
        failures = [str(x) for x in out.get("potential_failures") or []][:10]
        if not summary or not all(_names_ok(t, allowed) for t in [summary, *impact, *failures]):
            raise ValueError("the answer named a service the analysis did not report")
    except Exception as exc:  # noqa: BLE001 - any failure falls back to the rule-based text
        log.warning("Gemini explanation skipped: %s", exc)
        base["note"] = "The AI service could not be used for this analysis, so this explanation is rule-based."
        return base
    base.update({"source": "gemini", "model": s.gemini_model, "summary": summary,
                 "impact_explanation": impact or base.get("impact_explanation", []),
                 "potential_failures": failures or base.get("potential_failures", []),
                 "rule_based_summary": report["ai"].get("summary")})
    return base
