"""BNB Links v2 web application."""

from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from starlette.middleware.sessions import SessionMiddleware

from api.routes import auth
from api.templates_env import templates
from api.ui import router as ui_router
from api.v2 import router
from db.session import get_sessionmaker
from shared.access import authorize
from shared.config import get_settings

app = FastAPI(title="BNB Links v2")
app.mount("/static", StaticFiles(directory="api/static"), name="static")
app.add_middleware(
    SessionMiddleware,
    secret_key=get_settings().session_secret_key,
    https_only=get_settings().env == "production",
    same_site="lax",
)


@app.middleware("http")
async def same_origin_mutations(request: Request, call_next):
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        origin = request.headers.get("origin")
        if origin and urlsplit(origin).netloc != request.url.netloc:
            return JSONResponse({"detail": "Cross-origin request rejected"}, 403)
    return await call_next(request)


@app.exception_handler(HTTPException)
async def errors(request, exc):
    if (
        exc.status_code == 401
        and request.method == "GET"
        and not request.url.path.startswith("/api/")
    ):
        return RedirectResponse("/login", 303)
    return JSONResponse({"detail": exc.detail}, exc.status_code)


@app.get("/health")
async def health():
    async with get_sessionmaker()() as s:
        await s.execute(text("SELECT 1"))
    from redis.asyncio import Redis

    client = Redis.from_url(get_settings().redis_url, socket_timeout=3, socket_connect_timeout=3)
    try:
        await client.ping()
    finally:
        await client.aclose()
    return {"status": "ok", "schema": "v2", "database": "ok", "queue": "ok"}


app.include_router(auth.router)
app.include_router(ui_router)
app.include_router(router)


if get_settings().is_test:

    @app.get("/test", response_class=HTMLResponse, include_in_schema=False)
    async def local_test_page(request: Request):
        return templates.TemplateResponse(request, "v2_test_login.html", {})

    @app.post("/test/login", include_in_schema=False)
    async def local_test_login(request: Request, body: dict):
        """Local test profile only; never registered outside ENV=test."""
        async with get_sessionmaker()() as s:
            user = await authorize(
                s, int(body.get("telegram_id", 0)), full_name=body.get("name", "Test user")
            )
        if user is None:
            raise HTTPException(403, "Access denied")
        request.session.clear()
        request.session["user_id"] = user.id
        return {"id": user.id, "redirect_url": "/posts"}
