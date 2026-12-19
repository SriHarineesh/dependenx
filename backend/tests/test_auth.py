"""Google sign-in: token checks, session cookie, /me, logout and the optional login gate."""
import time

import pytest

from app.config import get_settings
from app.services import auth

CLIENT_ID = "1234-test.apps.googleusercontent.com"


def claims(**over):
    c = {"aud": CLIENT_ID, "iss": "https://accounts.google.com", "exp": str(int(time.time()) + 600), "email_verified": "true",
         "sub": "1100", "email": "dev@example.com", "name": "Dev Tester", "picture": "https://example.com/p.png"}
    c.update(over)
    return c


def test_claims_checks():
    ident = auth.identity_from_claims(claims(), CLIENT_ID)
    assert ident.sub == "1100" and ident.email == "dev@example.com"
    for bad in (dict(aud="other"), dict(iss="evil.example"), dict(exp="1"), dict(email_verified="false")):
        with pytest.raises(auth.AuthError):
            auth.identity_from_claims(claims(**bad), CLIENT_ID)
    with pytest.raises(auth.AuthError):
        auth.verify_google_token("x", "")


@pytest.fixture
def google_on(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "google_client_id", CLIENT_ID)
    monkeypatch.setattr(auth, "verify_google_token", lambda cred, cid: auth.identity_from_claims(claims(), cid) if cred == "good" else (_ for _ in ()).throw(auth.AuthError("bad token")))
    return s


def test_google_login_flow(client, google_on):
    cfg = client.get("/api/auth/config").json()
    assert cfg == {"google_client_id": CLIENT_ID, "google_enabled": True, "require_login": False}
    assert client.post("/api/auth/google", json={"credential": "bad"}).status_code == 401
    r = client.post("/api/auth/google", json={"credential": "good"})
    assert r.status_code == 200 and r.json()["user"]["email"] == "dev@example.com"
    assert "httponly" in r.headers["set-cookie"].lower()
    assert client.get("/api/auth/me").json()["user"]["name"] == "Dev Tester"
    assert client.post("/api/auth/logout").status_code == 204
    client.cookies.clear()
    assert client.get("/api/auth/me").json()["user"] is None


def test_tampered_cookie_rejected(client, google_on):
    client.post("/api/auth/google", json={"credential": "good"})
    value = client.cookies.get(auth.COOKIE)
    uid, exp, sig = value.split(".")
    client.cookies.clear()
    client.cookies.set(auth.COOKIE, f"{uid}.{int(exp) + 999}.{sig}")
    assert client.get("/api/auth/me").json()["user"] is None
    client.cookies.clear()


def test_require_login_gate(client, google_on, monkeypatch):
    monkeypatch.setattr(google_on, "require_login", True)
    client.cookies.clear()
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/auth/config").status_code == 200
    assert client.get("/api/projects").status_code == 401
    client.post("/api/auth/google", json={"credential": "good"})
    assert client.get("/api/projects").status_code == 200
    client.cookies.clear()
