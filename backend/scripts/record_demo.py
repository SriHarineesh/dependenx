"""Record real engine results for the static demo page (frontend/src/demo/recorded.json).

Runs the four Online Boutique scenarios through the real API in-process and stores every response the
demo page needs, so the live page replays genuine output. Usage, from backend/:

    python scripts/record_demo.py
"""
from __future__ import annotations

import itertools
import json
import os
import sys
import tempfile
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND))
os.environ["DEPENDENX_DATA_DIR"] = tempfile.mkdtemp(prefix="dependenx-record-")
os.environ["DEPENDENX_DATABASE_URL"] = ""
os.environ["DEPENDENX_GITHUB_TOKEN"] = ""
for k in ("GITHUB_TOKEN", "GEMINI_API_KEY", "DATABASE_URL"):
    os.environ.pop(k, None)

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

OUT = BACKEND.parent / "frontend" / "src" / "demo" / "recorded.json"


def wait(c: TestClient, aid: str) -> dict:
    for _ in range(600):
        a = c.get(f"/api/analyses/{aid}").json()
        if a["status"] in ("completed", "failed"):
            return a
        time.sleep(0.05)
    raise RuntimeError(f"{aid} did not finish")


def main() -> None:
    with TestClient(app) as c:
        samples = c.get("/api/samples").json()
        project = c.post("/api/samples/install").json()
        pid = project["id"]
        runs: dict[str, str] = {}
        analyses: dict[str, dict] = {}
        diffs: dict[str, str] = {}
        for sc in samples["scenarios"]:
            br = sc["branch"]
            diffs[br] = c.get("/api/samples/diff", params={"branch": br}).json()["diff"]
            a = c.post(f"/api/projects/{pid}/analyze", json={"mode": "branches", "base_ref": "main", "head_ref": br, "title": sc["title"]}).json()
            a = wait(c, a["id"])
            assert a["status"] == "completed", a
            runs[br] = a["id"]
            analyses[a["id"]] = {"analysis": a, "report": c.get(f"/api/analyses/{a['id']}/report").json(), "graph": c.get(f"/api/analyses/{a['id']}/graph").json()}
            time.sleep(1.1)  # distinct timestamps so history sorts in run order
        ids = list(analyses)
        comparisons = {f"{x}|{y}": c.get("/api/history/compare", params={"a": x, "b": y}).json() for x, y in itertools.permutations(ids, 2)}
        data = {
            "samples": samples,
            "scenario_runs": runs,
            "analyses": analyses,
            "health": c.get("/api/health").json(),
            "dashboard": c.get("/api/dashboard").json(),
            "projects": c.get("/api/projects").json(),
            "project": c.get(f"/api/projects/{pid}").json(),
            "project_analyses": c.get(f"/api/projects/{pid}/analyses").json(),
            "recent": c.get("/api/analyses").json(),
            "history": c.get("/api/history").json()["analyses"],
            "comparisons": comparisons,
            "sample_graph": c.get("/api/samples/graph").json(),
            "diffs": diffs,
            "github_status": c.get("/api/github/status").json(),
        }
    OUT.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} KB):", {br: analyses[i]["analysis"]["risk_level"] for br, i in runs.items()})


if __name__ == "__main__":
    main()
