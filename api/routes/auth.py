"""Telegram Login with server-side JWT verification and browser-bound nonce."""

import base64
import hashlib
import httpx
from urllib.parse import urlencode

import hmac
import secrets
import time

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from jwt import InvalidTokenError, PyJWKClientConnectionError, PyJWKClientError
from pydantic import BaseModel, ConfigDict, Field, model_validator
from starlette.concurrency import run_in_threadpool

from api.templates_env import templates
from db.session import get_sessionmaker
from shared.access import authorize
from shared.config import get_settings
from shared.telegram_auth import (
    LOGIN_MAX_AGE_SECONDS,
    verify_telegram_id_token,
    verify_telegram_legacy_login,
)

router = APIRouter(tags=["auth"])


class TelegramLegacyProfile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: int = Field(gt=0, lt=2**63)
    auth_date: int
    hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    first_name: str = Field(max_length=200)
    last_name: str | None = Field(default=None, max_length=200)
    username: str | None = Field(default=None, max_length=100)
    photo_url: str | None = Field(default=None, max_length=2048)


class TelegramLoginPayload(BaseModel):
    id_token: str | None = Field(default=None, min_length=20, max_length=16384)
    legacy_auth: TelegramLegacyProfile | None = None
    login_nonce: str | None = Field(default=None, max_length=128)

    @model_validator(mode="after")
    def exactly_one_format(self):
        if (self.id_token is None) == (self.legacy_auth is None):
            raise ValueError("Exactly one Telegram authentication format is required")
        return self


@router.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    if any(key in request.query_params for key in ("code", "error", "state")):
        return await telegram_server_callback(request)
    from api.deps import get_current_user, local_admin_login_enabled

    if local_admin_login_enabled(request) and await get_current_user(request):
        return RedirectResponse("/links", 303)
    client_id = get_settings().telegram_login_client_id
    nonce = secrets.token_urlsafe(32)
    request.session["telegram_login"] = {"nonce": nonce, "created_at": time.time()}
    response = templates.TemplateResponse(
        request,
        "login.html",
        {
            "telegram_login": {
                "client_id": client_id,
                "nonce": nonce,
                "server_flow": bool(get_settings().telegram_client_secret),
            },
            "test_mode": get_settings().is_test,
        },
    )
    response.headers["Cache-Control"] = "no-store"
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin-allow-popups"
    return response


@router.post("/login/callback")
async def login_callback(request: Request, payload: TelegramLoginPayload):
    client_id = get_settings().telegram_login_client_id
    if not client_id:
        return JSONResponse({"error": "Telegram login is not configured."}, status_code=503)
    challenge = request.session.pop("telegram_login", None)
    if (
        not isinstance(challenge, dict)
        or not isinstance(challenge.get("nonce"), str)
        or not isinstance(challenge.get("created_at"), (int, float))
        or not 0 <= time.time() - challenge["created_at"] <= LOGIN_MAX_AGE_SECONDS
    ):
        return JSONResponse({"error": "Login expired. Reload the page and try again."}, 401)
    try:
        if payload.id_token is not None:
            claims = await run_in_threadpool(
                verify_telegram_id_token, payload.id_token, client_id, challenge["nonce"]
            )
        else:
            if not payload.login_nonce or not hmac.compare_digest(
                payload.login_nonce.encode(), challenge["nonce"].encode()
            ):
                raise InvalidTokenError("Invalid browser nonce")
            claims = verify_telegram_legacy_login(
                payload.legacy_auth.model_dump(exclude_none=True), get_settings().bot_token
            )
    except PyJWKClientConnectionError:
        return JSONResponse(
            {"error": "Telegram is temporarily unavailable. Reload and try again."}, 503
        )
    except (InvalidTokenError, PyJWKClientError):
        return JSONResponse({"error": "Login verification failed. Reload and try again."}, 401)

    return await finish_login(request, claims)


async def finish_login(request, claims):
    telegram_id = int(claims["id"])
    sessionmaker = get_sessionmaker()
    async with sessionmaker() as session:
        user = await authorize(session, telegram_id)
        if user is None:
            return JSONResponse({"error": "Access denied."}, status_code=403)
        username = claims.get("preferred_username")
        user.username = username[:100] if isinstance(username, str) else None
        name = claims.get("name")
        user.full_name = name[:200] if isinstance(name, str) else None
        picture = claims.get("picture")
        user.avatar_url = (
            picture if isinstance(picture, str) and picture.startswith("https://") else None
        )
        await session.commit()
        await session.refresh(user)
        user_id = user.id

    request.session.clear()
    request.session["user_id"] = user_id
    request.session["display_name"] = user.full_name or user.username or str(user.telegram_id)
    request.session["avatar_url"] = user.avatar_url
    return JSONResponse({"redirect_url": "/"}, headers={"Cache-Control": "no-store"})


@router.post("/logout")
async def logout(request: Request):
    request.session.clear()
    return RedirectResponse("/", status_code=303)


@router.get("/login/telegram")
async def telegram_server_start(request: Request):
    settings = get_settings()
    if not settings.telegram_client_secret:
        return JSONResponse({"error": "Telegram server login is not configured"}, 503)
    verifier = secrets.token_urlsafe(48)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    )
    state, nonce = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    # Keep the registered /login redirect URL used by the existing widget.
    redirect_uri = settings.dashboard_url.rstrip("/") + "/login"
    request.session["telegram_oidc"] = dict(
        state=state,
        nonce=nonce,
        verifier=verifier,
        created_at=time.time(),
        redirect_uri=redirect_uri,
    )
    params = dict(
        client_id=settings.telegram_login_client_id,
        redirect_uri=redirect_uri,
        response_type="code",
        scope="openid profile",
        state=state,
        nonce=nonce,
        code_challenge=challenge,
        code_challenge_method="S256",
    )
    return RedirectResponse(
        "https://oauth.telegram.org/auth?" + urlencode(params),
        303,
        headers={"Cache-Control": "no-store"},
    )


async def telegram_server_callback(request: Request):
    challenge = request.session.pop("telegram_oidc", None)
    state = request.query_params.get("state", "")
    if (
        not isinstance(challenge, dict)
        or not state
        or not hmac.compare_digest(state, challenge.get("state", ""))
        or not 0 <= time.time() - challenge.get("created_at", 0) <= LOGIN_MAX_AGE_SECONDS
    ):
        return JSONResponse({"error": "Login expired or invalid. Open /login and try again."}, 401)
    code = request.query_params.get("code")
    if not code or request.query_params.get("error"):
        return JSONResponse({"error": "Telegram login was declined. Open /login to retry."}, 401)
    settings = get_settings()
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                "https://oauth.telegram.org/token",
                auth=(settings.telegram_login_client_id, settings.telegram_client_secret),
                data=dict(
                    grant_type="authorization_code",
                    code=code,
                    redirect_uri=challenge["redirect_uri"],
                    client_id=settings.telegram_login_client_id,
                    code_verifier=challenge["verifier"],
                ),
            )
            response.raise_for_status()
            token = response.json()["id_token"]
        claims = await run_in_threadpool(
            verify_telegram_id_token, token, settings.telegram_login_client_id, challenge["nonce"]
        )
    except (httpx.HTTPError, KeyError, ValueError, InvalidTokenError, PyJWKClientError):
        return JSONResponse({"error": "Telegram verification failed. Open /login to retry."}, 401)
    result = await finish_login(request, claims)
    return RedirectResponse("/posts", 303) if result.status_code == 200 else result
