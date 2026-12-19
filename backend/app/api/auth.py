"""Sign-in endpoints: Google ID token in, HttpOnly session cookie out."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..services import auth

router = APIRouter(prefix="/api/auth", tags=["auth"])


class GoogleLogin(BaseModel):
    credential: str


def _secure(request: Request) -> bool:
    proto = request.headers.get("x-forwarded-proto", request.url.scheme)
    return proto.split(",")[0].strip() == "https"


@router.get("/config")
def config():
    s = get_settings()
    return {"google_client_id": s.google_client_id, "google_enabled": bool(s.google_client_id), "require_login": s.require_login}


@router.post("/google")
def google(body: GoogleLogin, request: Request, response: Response, db: Session = Depends(get_db)):
    try:
        ident = auth.verify_google_token(body.credential, get_settings().google_client_id)
    except auth.AuthError as exc:
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    user = auth.upsert_user(db, ident)
    value, max_age = auth.make_session(db, user.id)
    response.set_cookie(auth.COOKIE, value, max_age=max_age, httponly=True, samesite="lax", secure=_secure(request), path="/")
    return {"user": auth.public_user(user)}


@router.get("/me")
def me(request: Request, db: Session = Depends(get_db)):
    user = auth.read_session(db, request.cookies.get(auth.COOKIE))
    return {"user": auth.public_user(user) if user else None}


@router.post("/logout", status_code=204)
def logout():
    resp = Response(status_code=204)
    resp.delete_cookie(auth.COOKIE, path="/")
    return resp
