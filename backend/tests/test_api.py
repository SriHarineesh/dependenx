import io
import time
import zipfile

import pytest


def wait(client, aid, timeout=20):
    t = time.time()
    while time.time() - t < timeout:
        a = client.get(f"/api/analyses/{aid}").json()
        if a["status"] in ("completed", "failed"):
            return a
        time.sleep(0.1)
    raise AssertionError("analysis did not finish")


@pytest.fixture(scope="module")
def sample(client):
    return client.post("/api/samples/install").json()


def test_health(client):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.json()["status"] == "ok"


def test_sample_project_and_branches(client, sample):
    assert sample["service_count"] == 5 and sample["dependency_count"] > 0
    assert "feature/rename-user-id" in sample["branches"] and "main" in sample["branches"]
    assert client.get(f"/api/projects/{sample['id']}").status_code == 200


@pytest.mark.parametrize("branch,level", [
    ("feature/rename-user-id", "HIGH"),
    ("feature/add-phone-field", "LOW"),
    ("feature/rename-payment-amount", "MEDIUM"),
    ("feature/rename-user-id-with-consumer-fix", "LOW"),
])
def test_branch_analysis_end_to_end(client, sample, branch, level):
    r = client.post(f"/api/projects/{sample['id']}/analyze", json={"mode": "branches", "base_ref": "main", "head_ref": branch})
    assert r.status_code == 202
    a = wait(client, r.json()["id"])
    assert a["status"] == "completed", a["error"]
    assert a["risk_level"] == level
    assert all(s["status"] == "done" for s in a["steps"])
    graph = client.get(f"/api/analyses/{a['id']}/graph").json()
    assert {n["id"] for n in graph["nodes"]} >= {"user-service", "inventory-service"}
    rep = client.get(f"/api/analyses/{a['id']}/report").json()
    assert rep["meta"]["analysis_id"] == a["id"]
    pdf = client.get(f"/api/analyses/{a['id']}/report?format=pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")


def test_diff_mode(client, sample):
    diff = client.get("/api/samples/diff", params={"branch": "feature/rename-user-id"}).json()["diff"]
    r = client.post(f"/api/projects/{sample['id']}/analyze", json={"mode": "diff", "diff": diff})
    a = wait(client, r.json()["id"])
    assert a["status"] == "completed" and a["risk_level"] == "HIGH"
    bad = client.post(f"/api/projects/{sample['id']}/analyze", json={"mode": "diff", "diff": "--- a/../../etc/passwd\n+++ b/../../etc/passwd\n@@ -1 +1 @@\n-a\n+b\n"})
    a = wait(client, bad.json()["id"])
    assert a["status"] == "failed" and "Unsafe path" in a["error"]


def test_validation_errors(client, sample):
    assert client.post("/api/projects", json={"name": "  "}).status_code == 422
    assert client.post(f"/api/projects/{sample['id']}/analyze", json={"mode": "branches", "base_ref": "main"}).status_code == 422
    assert client.get("/api/analyses/AN-NOPE").status_code == 404
    assert client.get("/api/projects/99999").status_code == 404


def _zip(entries: dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for k, v in entries.items():
            z.writestr(k, v)
    return buf.getvalue()


def test_zip_upload_scan_and_diff(client):
    from conftest import SAMPLES
    files = {}
    for p in (SAMPLES / "base").rglob("*"):
        if p.is_file():
            files["shoplite-main/" + p.relative_to(SAMPLES / "base").as_posix()] = p.read_text()
    pid = client.post("/api/projects", json={"name": "Uploaded ShopLite"}).json()["id"]
    r = client.post(f"/api/projects/{pid}/upload", files={"file": ("shop.zip", _zip(files), "application/zip")})
    assert r.status_code == 200, r.text
    assert r.json()["service_count"] == 5 and not r.json()["is_git"]
    diff = client.get("/api/samples/diff", params={"branch": "feature/rename-payment-amount"}).json()["diff"]
    a = wait(client, client.post(f"/api/projects/{pid}/analyze", json={"mode": "diff", "diff": diff}).json()["id"])
    assert a["status"] == "completed" and a["summary"]["direct"] == ["Notification Service"]
    assert client.delete(f"/api/projects/{pid}").status_code == 204
    assert client.get(f"/api/projects/{pid}").status_code == 404


def test_zip_security(client):
    pid = client.post("/api/projects", json={"name": "Evil"}).json()["id"]
    r = client.post(f"/api/projects/{pid}/upload", files={"file": ("evil.zip", _zip({"../../escape.txt": "x"}), "application/zip")})
    assert r.status_code == 400 and "escapes" in r.json()["detail"]
    r = client.post(f"/api/projects/{pid}/upload", files={"file": ("x.zip", b"not a zip", "application/zip")})
    assert r.status_code == 400
    r = client.post(f"/api/projects/{pid}/upload", files={"file": ("x.txt", b"hello", "text/plain")})
    assert r.status_code == 400


def test_dashboard_counts_are_real(client, sample):
    d = client.get("/api/dashboard").json()
    projects = client.get("/api/projects").json()
    assert d["projects"] == len(projects)
    assert d["services"] == sum(p["service_count"] for p in projects)
    assert d["high_risk"] == sum(1 for a in client.get("/api/analyses?limit=200").json() if a["risk_level"] == "HIGH")
