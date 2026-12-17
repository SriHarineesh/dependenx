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
    assert sample["service_count"] == 4 and sample["dependency_count"] > 0
    assert "feature/rename-payment-status" in sample["branches"] and "main" in sample["branches"]
    assert client.get(f"/api/projects/{sample['id']}").status_code == 200


@pytest.mark.parametrize("branch,level", [
    ("feature/rename-payment-status", "HIGH"),
    ("feature/add-transaction-description", "LOW"),
    ("feature/rename-customer-phone-column", "HIGH"),
    ("feature/rename-payment-status-with-consumer-fix", "MEDIUM"),
])
def test_branch_analysis_end_to_end(client, sample, branch, level):
    r = client.post(f"/api/projects/{sample['id']}/analyze", json={"mode": "branches", "base_ref": "main", "head_ref": branch})
    assert r.status_code == 202
    a = wait(client, r.json()["id"])
    assert a["status"] == "completed", a["error"]
    assert a["risk_level"] == level
    assert all(s["status"] == "done" for s in a["steps"])
    graph = client.get(f"/api/analyses/{a['id']}/graph").json()
    assert {n["id"] for n in graph["nodes"]} >= {"user-service", "payment-service", "order-service", "notification-service"}
    rep = client.get(f"/api/analyses/{a['id']}/report").json()
    assert rep["meta"]["analysis_id"] == a["id"]
    pdf = client.get(f"/api/analyses/{a['id']}/report?format=pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")


def test_diff_mode(client, sample):
    diff = client.get("/api/samples/diff", params={"branch": "feature/rename-payment-status"}).json()["diff"]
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
    assert r.json()["service_count"] == 4 and not r.json()["is_git"]
    diff = client.get("/api/samples/diff", params={"branch": "feature/rename-customer-phone-column"}).json()["diff"]
    a = wait(client, client.post(f"/api/projects/{pid}/analyze", json={"mode": "diff", "diff": diff}).json()["id"])
    assert a["status"] == "completed" and a["summary"]["direct"] == ["Notification Service"]
    assert a["summary"]["potential"] == ["Order Service"]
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


# ---------------------------------------------------------------- blueprint endpoints
def test_blueprint_endpoints(client, sample):
    h = client.get("/api/health").json()
    assert h["ai"] in ("rule-based", "gemini")
    r = client.post("/api/analysis/start", json={"base_ref": "main", "head_ref": "feature/rename-payment-status"})
    assert r.status_code == 202
    aid = r.json()["analysis_id"]
    wait(client, aid)
    a = client.get(f"/api/analysis/{aid}").json()
    assert a["analysis_id"] == aid and a["changed_service"] == "Payment Service" and a["risk_level"] == "HIGH"
    by_name = {x["name"]: x for x in a["affected_services"]}
    assert by_name["Notification Service"]["impact"] == "DIRECT" and by_name["Notification Service"]["finding"] == "CONFIRMED"
    assert by_name["Order Service"]["impact"] == "DIRECT" and by_name["Order Service"]["finding"] == "POSSIBLE"
    assert by_name["User Service"]["impact"] == "NONE"
    assert a["recommendations"] and a["explanation"]
    deps = client.get(f"/api/dependencies/{aid}").json()
    assert {n["id"]: n["risk"] for n in deps["graph"]["nodes"]}["notification-service"] == "high"
    imp = client.get(f"/api/impact/{aid}").json()
    assert imp["changed_service"] == "Payment Service" and len(imp["services"]) == 4
    pdf = client.get(f"/api/reports/{aid}")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    js = client.get(f"/api/reports/{aid}?format=json")
    assert js.status_code == 200 and js.json()["meta"]["analysis_id"] == aid
    hist = client.get("/api/history").json()["analyses"]
    assert any(x["analysis_id"] == aid and x["changed_services"] == ["Payment Service"] for x in hist)


def test_blueprint_upload_and_compare(client, sample):
    diff = client.get("/api/samples/diff", params={"branch": "feature/rename-payment-status-with-consumer-fix"}).json()["diff"]
    r = client.post("/api/repositories/upload", files={"file": ("fix.diff", diff.encode(), "text/x-diff")},
                    data={"project_id": str(sample["id"]), "source_service": "user-service"})
    assert r.status_code == 201, r.text
    fixed = wait(client, r.json()["analysis_id"])
    assert fixed["risk_level"] == "MEDIUM" and fixed["source_service"] == "user-service"
    rep = client.get(f"/api/analyses/{fixed['id']}/report").json()
    assert any("source service" in w for w in rep["warnings"])
    first = client.post("/api/analysis/start", json={"base_ref": "main", "head_ref": "feature/rename-payment-status"}).json()["analysis_id"]
    wait(client, first)
    cmp_ = client.get("/api/history/compare", params={"a": first, "b": fixed["id"]}).json()
    assert cmp_["risk_delta"] < 0
    notif = next(s for s in cmp_["services"] if s["name"] == "Notification Service")
    assert notif["a"] == "confirmed" and notif["b"] == "changed" and notif["changed"]
    bad = client.post("/api/repositories/upload", files={"file": ("x.exe", b"MZ", "application/octet-stream")})
    assert bad.status_code == 400


def test_blueprint_zip_upload_creates_project(client):
    from conftest import SAMPLES
    files = {"shop/" + p.relative_to(SAMPLES / "base").as_posix(): p.read_text() for p in (SAMPLES / "base").rglob("*") if p.is_file()}
    r = client.post("/api/repositories/upload", files={"file": ("shop.zip", _zip(files), "application/zip")}, data={"name": "Zip via blueprint"})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["kind"] == "repository" and body["project"]["service_count"] == 4
    assert client.delete(f"/api/projects/{body['project_id']}").status_code == 204
