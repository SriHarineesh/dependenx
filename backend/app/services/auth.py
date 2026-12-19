"""Google sign-in and signed session cookies.

The browser gets a Google ID token from Google Identity Services and posts it to
``/api/auth/google``. We check it with Google's tokeninfo endpoint (signature, expiry and
audience are checked by Google; we re-check audience, issuer and expiry here), then set our own
HttpOnly session cookie. The cookie value is ``user_id.expiry.hmac`` signed with a server-side key,
so nothing secret is ever sent to the frontend. No Google client secret is needed.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time
from dataclasses import dataclass
from typing import Any, Optional

import httpx
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import AppSetting, User, now

COOKIE = "dx_session"
TOKENINFO = "https://oauth2.googleapis.com/tokeninfo"
ISSUERS = {"accounts.google.com", "https://accounts.google.com"}

_secret_cache: Optional[bytes] = None


class AuthError(Exception):
    pass


def session_secret(db: Session) -> bytes:
    """The key that signs session cookies: SECRET_KEY if set, else one generated and kept in the DB."""
    global _secret_cache
    s = get_settings()
    if s.secret_key:
        return s.secret_key.encode()
    if _secret_cache:
        return _secret_cache
    row = db.get(AppSetting, "session_secret")
    if row is None:
        row = AppSetting(key="session_secret", value=secrets.token_urlsafe(48))
        db.add(row)
        db.commit()
    _secret_cache = row.value.encode()
    return _secret_cache


def _sig(secret: bytes, msg: str) -> str:
    mac = hmac.new(secret, msg.encode(), hashlib.sha256).digest()
    return base64.urlsafe_b64encode(mac).decode().rstrip("=")


def make_session(db: Session, user_id: int) -> tuple[str, int]:
    max_age = get_settings().session_days * 86400
    msg = f"{user_id}.{int(time.time()) + max_age}"
    return f"{msg}.{_sig(session_secret(db), msg)}", max_age


def read_session(db: Session, value: Optional[str]) -> Optional[User]:
    if not value or value.count(".") != 2:
        return None
    uid, exp, sig = value.split(".")
    msg = f"{uid}.{exp}"
    if not hmac.compare_digest(sig, _sig(session_secret(db), msg)):
        return None
    try:
        if int(exp) < time.time():
            return None
        return db.get(User, int(uid))
    except ValueError:
        return None


@dataclass
class GoogleIdentity:
    sub: str
    email: str
    name: str
    picture: str


def verify_google_token(credential: str, client_id: str) -> GoogleIdentity:
    """Check a Google ID token. Raises AuthError when it is not valid for this app."""
    if not client_id:
        raise AuthError("Google sign-in is not configured on this server.")
    if not credential or len(credential) > 8192:
        raise AuthError("Missing Google credential.")
    try:
        r = httpx.get(TOKENINFO, params={"id_token": credential}, timeout=10)
    except httpx.HTTPError as exc:
        raise AuthError("Could not reach Google to check the sign-in.") from exc
    if r.status_code != 200:
        raise AuthError("Google did not accept this sign-in token.")
    claims: dict[str, Any] = r.json()
    return identity_from_claims(claims, client_id)


def identity_from_claims(claims: dict[str, Any], client_id: str) -> GoogleIdentity:
    if claims.get("aud") != client_id:
        raise AuthError("This sign-in token was issued for another app.")
    if claims.get("iss") not in ISSUERS:
        raise AuthError("This sign-in token was not issued by Google.")
    try:
        if int(claims.get("exp", 0)) < time.time():
            raise AuthError("This sign-in token has expired.")
    except (TypeError, ValueError) as exc:
        raise AuthError("This sign-in token has no valid expiry.") from exc
    if str(claims.get("email_verified", "")).lower() not in ("true", "1"):
        raise AuthError("Your Google email address is not verified.")
    return GoogleIdentity(sub=str(claims["sub"]), email=claims.get("email", ""), name=claims.get("name", "") or claims.get("email", ""),
                          picture=claims.get("picture", ""))


def upsert_user(db: Session, ident: GoogleIdentity) -> User:
    user = db.query(User).filter(User.google_sub == ident.sub).one_or_none()
    if user is None:
        user = User(google_sub=ident.sub)
        db.add(user)
    user.email, user.name, user.picture = ident.email, ident.name, ident.picture
    user.last_login_at = now()
    db.commit()
    db.refresh(user)
    return user


def public_user(u: User) -> dict[str, Any]:
    return {"id": u.id, "email": u.email, "name": u.name, "picture": u.picture}
