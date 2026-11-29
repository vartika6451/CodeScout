"""GitHub OAuth login (state + PKCE), logout and current-user routes."""

from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse

from app.auth.deps import client_ip, get_current_user
from app.auth.oauth import OAuthStateError, begin_authorization, complete_authorization
from app.auth.service import runtime, utcnow
from app.auth.sessions import (
    OAUTH_STATE_COOKIE,
    SESSION_COOKIE,
    cookie_kwargs,
    hash_session_id,
    new_session_id,
    session_expiry,
)

router = APIRouter(prefix="/auth")

GITHUB_AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
GITHUB_TOKEN_URL = "https://github.com/login/oauth/access_token"
GITHUB_USER_URL = "https://api.github.com/user"


@router.get("/github/login")
async def github_login():
    cfg = runtime.config
    if cfg.auth_disabled:
        return RedirectResponse(cfg.frontend_url)
    if not cfg.github_client_id or not cfg.oauth_redirect_uri:
        raise HTTPException(status_code=503, detail="GitHub login is not configured")

    start = begin_authorization(runtime.store, utcnow())
    query = urlencode(
        {
            "client_id": cfg.github_client_id,
            "redirect_uri": cfg.oauth_redirect_uri,
            "scope": "read:user",
            "state": start.state,
            "code_challenge": start.code_challenge,
            "code_challenge_method": "S256",
        }
    )
    response = RedirectResponse(f"{GITHUB_AUTHORIZE_URL}?{query}")
    response.set_cookie(
        **cookie_kwargs(OAUTH_STATE_COOKIE, start.state, 600, cfg.cookie_secure)
    )
    return response


@router.get("/github/callback")
async def github_callback(
    request: Request, code: str = "", state: str = "", error: str = ""
):
    cfg = runtime.config
    store = runtime.store
    ip = client_ip(request)

    try:
        if error or not code:
            raise OAuthStateError("authorization denied")
        verifier = complete_authorization(
            store, state, request.cookies.get(OAUTH_STATE_COOKIE), utcnow()
        )
    except OAuthStateError:
        store.record_audit("login_failed", ip=ip)
        raise HTTPException(status_code=400, detail="Login failed")

    async with httpx.AsyncClient(timeout=15) as client:
        token_resp = await client.post(
            GITHUB_TOKEN_URL,
            headers={"Accept": "application/json"},
            data={
                "client_id": cfg.github_client_id,
                "client_secret": cfg.github_client_secret,
                "code": code,
                "redirect_uri": cfg.oauth_redirect_uri,
                "code_verifier": verifier,
            },
        )
        access_token = token_resp.json().get("access_token") if token_resp.status_code == 200 else None
        if not access_token:
            store.record_audit("login_failed", ip=ip)
            raise HTTPException(status_code=400, detail="Login failed")
        user_resp = await client.get(
            GITHUB_USER_URL,
            headers={"Authorization": f"Bearer {access_token}", "Accept": "application/json"},
        )
    if user_resp.status_code != 200:
        store.record_audit("login_failed", ip=ip)
        raise HTTPException(status_code=400, detail="Login failed")
    gh = user_resp.json()

    # Fails closed (CipherError) if encryption is not configured.
    encrypted = runtime.cipher.encrypt(access_token)
    user = store.upsert_user(
        gh["id"], gh["login"], gh.get("name"), gh.get("avatar_url"), encrypted
    )

    session_id = new_session_id()
    now = utcnow()
    store.create_session(
        user["id"], hash_session_id(session_id), session_expiry(now, cfg.session_ttl_seconds)
    )
    store.record_audit("login", user_id=user["id"], ip=ip)

    response = RedirectResponse(cfg.frontend_url)
    response.set_cookie(
        **cookie_kwargs(SESSION_COOKIE, session_id, cfg.session_ttl_seconds, cfg.cookie_secure)
    )
    response.delete_cookie(OAUTH_STATE_COOKIE, path="/")
    return response


@router.post("/logout")
async def logout(request: Request, user=Depends(get_current_user)):
    cookie = request.cookies.get(SESSION_COOKIE)
    if cookie:
        runtime.store.revoke_session(hash_session_id(cookie), utcnow())
    runtime.store.record_audit("logout", user_id=user["id"], ip=client_ip(request))
    response = JSONResponse({"message": "Logged out"})
    response.delete_cookie(SESSION_COOKIE, path="/")
    return response


@router.get("/me")
async def me(user=Depends(get_current_user)):
    return {
        "login": user["login"],
        "name": user["name"],
        "avatar_url": user["avatar_url"],
    }
