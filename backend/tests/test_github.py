"""GitHub integration against a fake GitHub API (no network, no token)."""
import io
import shutil
import tarfile
import time
from pathlib import Path

import httpx
import pytest

from app.engine import github as gh_mod
from app.engine.github import parse_pr, parse_repo
from app.engine.sources import SourceError

from conftest import SAMPLES


def test_parse_repo_and_pr():
    assert parse_repo("acme/shop") == ("acme", "shop")
    assert parse_repo("https://github.com/acme/shop.git") == ("acme", "shop")
    assert parse_repo("https://github.com/acme/shop/pull/7") == ("acme", "shop")
    assert parse_pr("#7") == 7 and parse_pr("https://github.com/a/b/pull/12") == 12 and parse_pr("") is None
    with pytest.raises(SourceError):
        parse_repo("not a repo")
    with pytest.raises(SourceError):
        parse_pr("seven")


def _tarball(tree: Path) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for p in sorted(tree.rglob("*")):
            if p.is_file():
                tf.add(p, arcname="acme-shop-abc123/" + p.relative_to(tree).as_posix())
    return buf.getvalue()


@pytest.fixture
def fake_github(tmp_path, monkeypatch):
    base = tmp_path / "gh-base"
    head = tmp_path / "gh-head"
    shutil.copytree(SAMPLES / "base", base)
    shutil.copytree(SAMPLES / "base", head)
    shutil.copytree(SAMPLES / "overlays" / "rename-payment-status", head, dirs_exist_ok=True)
    tars = {"main": _tarball(base), "sha-base": _tarball(base), "sha-head": _tarball(head)}
    seen_auth = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen_auth.append(req.headers.get("authorization"))
        p = req.url.path
        if p == "/repos/acme/shop":
            return httpx.Response(200, json={"default_branch": "main"})
        if p == "/repos/acme/shop/pulls/7":
            return httpx.Response(200, json={"title": "Rename payment_status", "base": {"ref": "main", "sha": "sha-base"},
                                             "head": {"ref": "feature/rename", "sha": "sha-head", "repo": {"name": "shop", "owner": {"login": "acme"}}}})
        if p.startswith("/repos/acme/shop/tarball/"):
            ref = p.rsplit("/", 1)[1]
            return httpx.Response(200, content=tars[ref]) if ref in tars else httpx.Response(404)
        if p == "/repos/acme/shop/compare/sha-base...sha-head":
            return httpx.Response(200, json={"files": [
                {"filename": "services/payment_service/openapi.yaml", "status": "modified", "additions": 3, "deletions": 3},
                {"filename": "services/payment_service/app/main.py", "status": "modified", "additions": 2, "deletions": 2},
                {"filename": "services/payment_service/app/gateway.py", "status": "modified", "additions": 2, "deletions": 2}],
                "merge_base_commit": {"sha": "sha-base"}, "commits": [{"sha": "sha-head"}]})
        if p == "/repos/acme/private":
            return httpx.Response(404, json={"message": "Not Found"})
        return httpx.Response(404)

    real_client = httpx.Client
    monkeypatch.setattr(gh_mod.httpx, "Client", lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw))
    return seen_auth


def test_github_pr_analysis_end_to_end(client, fake_github):
    r = client.post("/api/projects", json={"name": "Shop on GitHub", "source": "github", "github_repo": "https://github.com/acme/shop"})
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["github_repo"] == "acme/shop" and p["service_count"] == 4
    a = client.post(f"/api/projects/{p['id']}/analyze", json={"mode": "github", "pr": "https://github.com/acme/shop/pull/7"}).json()
    for _ in range(100):
        a = client.get(f"/api/analyses/{a['id']}").json()
        if a["status"] in ("completed", "failed"):
            break
        time.sleep(0.1)
    assert a["status"] == "completed", a.get("error")
    assert a["risk_level"] == "HIGH" and a["title"].startswith("PR #7")
    report = client.get(f"/api/analyses/{a['id']}/report").json()
    states = {s["service"]: s["state"] for s in report["affected_services"]}
    assert states["notification-service"] == "direct" and states["order-service"] == "potential"
    # No token configured in tests, so no Authorization header was ever sent.
    assert all(h is None for h in fake_github)


def test_github_private_repo_without_token_is_a_clear_error(client, fake_github):
    r = client.post("/api/projects", json={"name": "Private", "source": "github", "github_repo": "acme/private"})
    assert r.status_code == 400
    assert "not found" in r.json()["detail"].lower()
