"""Sign in with OpenRouter (OAuth PKCE), so nobody has to copy an API key.

    /auth/login     -> openrouter.ai/auth with a code_challenge
    /auth/callback  <- a one-time code, which this server swaps for an API key

The key never reaches the browser. The browser holds a random session id in an
HttpOnly cookie, and this file maps that id to the key. The map is saved in
.sessions.json (owner-only, git-ignored), so a server restart does not ask you
to sign in again and create one more key.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import secrets
import time
from pathlib import Path
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse

OPENROUTER = os.environ.get("OPENROUTER_URL", "https://openrouter.ai").rstrip("/")
COOKIE = "agui_a2ui_demo_session"
LOGIN_COOKIE = "agui_a2ui_demo_login"  # ties a login to the browser that began it
STORE = Path(__file__).parent / ".sessions.json"
LOGIN_TTL = 600  # OpenRouter codes also expire after 10 minutes

router = APIRouter()
_keys: dict[str, str] = json.loads(STORE.read_text()) if STORE.exists() else {}
_logins: dict[str, tuple[str, float]] = {}  # state -> (verifier, started)


def _save() -> None:
    fd = os.open(STORE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(_keys, f)


def key_for(request: Request) -> str | None:
    return _keys.get(request.cookies.get(COOKIE, ""))


@router.get("/auth/login")
def login(request: Request) -> RedirectResponse:
    now = time.time()
    for state in [s for s, (_, t) in _logins.items() if now - t > LOGIN_TTL]:
        del _logins[state]
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    _logins[state] = (verifier, now)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
    query = urlencode({
        "callback_url": str(request.url_for("callback")),
        "code_challenge": challenge.rstrip(b"=").decode(),
        "code_challenge_method": "S256",
        "state": state,
        # Suggestions only. You can change them on the OpenRouter page.
        "key_label": "AG-UI + A2UI demo",
        "limit": "5",
        "expiration": "30-days",
    })
    response = RedirectResponse(f"{OPENROUTER}/auth?{query}", 303)
    # Lax: the cookie is sent when OpenRouter redirects back here.
    response.set_cookie(LOGIN_COOKIE, state, max_age=LOGIN_TTL, httponly=True, samesite="lax")
    return response


@router.get("/auth/callback", name="callback")
async def callback(request: Request, code: str = "", state: str = "") -> RedirectResponse:
    verifier, started = _logins.pop(state, ("", 0.0))
    same_browser = state == request.cookies.get(LOGIN_COOKIE)
    if not (code and verifier and same_browser and time.time() - started < LOGIN_TTL):
        return RedirectResponse("/?login=failed", 303)
    try:
        async with httpx.AsyncClient(timeout=20) as http:
            reply = await http.post(f"{OPENROUTER}/api/v1/auth/keys", json={
                "code": code, "code_verifier": verifier, "code_challenge_method": "S256"})
            reply.raise_for_status()
            key = reply.json()["key"]
    except (httpx.HTTPError, KeyError, ValueError):
        return RedirectResponse("/?login=failed", 303)
    session = secrets.token_urlsafe(32)
    _keys.pop(request.cookies.get(COOKIE, ""), None)
    _keys[session] = key
    _save()
    response = RedirectResponse("/", 303)
    response.set_cookie(COOKIE, session, max_age=30 * 86400, httponly=True, samesite="lax")
    response.delete_cookie(LOGIN_COOKIE)
    return response


@router.post("/auth/logout")
def logout(request: Request) -> dict:
    """Forgets the key here. It stays valid at OpenRouter until you delete it there."""
    if _keys.pop(request.cookies.get(COOKIE, ""), None):
        _save()
    return {"ok": True}


@router.get("/api/me")
async def me(request: Request) -> dict:
    key = key_for(request)
    if not key:
        return {"signedIn": False}
    out = {
        "signedIn": True,
        "keyUrl": f"{OPENROUTER}/keys/{hashlib.sha256(key.encode()).hexdigest()}",
    }
    try:
        async with httpx.AsyncClient(timeout=10) as http:
            reply = await http.get(
                f"{OPENROUTER}/api/v1/key", headers={"Authorization": f"Bearer {key}"})
        if reply.status_code == 401:  # revoked or expired
            logout(request)
            return {"signedIn": False, "expired": True}
        out["creditLeft"] = reply.json()["data"].get("limit_remaining")
    except (httpx.HTTPError, KeyError, ValueError):
        pass  # the balance is a nicety
    return out
