"""Run the web interface locally with empty, read-only data."""

from contextlib import asynccontextmanager
from os import environ
from secrets import token_hex
from types import SimpleNamespace

from starlette.responses import JSONResponse
from sqlalchemy.sql import Select

from shared.config import Settings

# Never read the project .env in preview, even when it points to production.
Settings.model_config["env_file"] = None
environ.update(
    ENV="dev",
    BOT_TOKEN="",
    TELEGRAM_CLIENT_SECRET="",
    OPENAI_API_KEY="",
    DATABASE_URL=Settings.model_fields["database_url"].default,
    REDIS_URL=Settings.model_fields["redis_url"].default,
    SESSION_SECRET_KEY=token_hex(32),
)

from api import deps, ui, v2
from api.main import app
from db.models import User

class EmptySession:
    async def scalars(self, query):
        if not isinstance(query, Select):
            raise TypeError("Preview accepts SELECT queries only")
        return SimpleNamespace(all=list)

    async def get(self, model, key):
        return None

@asynccontextmanager
async def empty_session():
    yield EmptySession()

def preview_sessionmaker():
    return empty_session

ui.get_sessionmaker = v2.get_sessionmaker = preview_sessionmaker

def preview_user():
    return User(id=1, telegram_id=1, full_name="Local preview")

async def home_user(request):
    return preview_user()

ui.get_current_user = home_user
deps.get_current_user = home_user

preview_pages = {
    "/", "/links", "/partials/links", "/posts", "/channels", "/channels/parse",
    "/digest", "/account", "/collections", "/search", "/quality", "/changelog",
    "/api/posts", "/api/links", "/api/channels", "/api/digest", "/api/stats",
    "/api/workspace", "/api/account/watchlist", "/api/collections",
}

@app.middleware("http")
async def preview_only(request, call_next):
    path = request.url.path
    if request.method not in {"GET", "HEAD"}:
        return JSONResponse({"detail": "Local preview is read-only. Database is disabled."}, 403)
    if path == "/health":
        return JSONResponse({"status": "ok", "mode": "preview", "database": "disabled"})
    if path not in preview_pages and not path.startswith("/static/"):
        return JSONResponse({"detail": "Unavailable in local preview."}, 404)
    return await call_next(request)

# Run inside SessionMiddleware so templates can see the synthetic login.
original_render = ui.render
def preview_render(request, *args, **kwargs):
    request.session["user_id"] = 1
    return original_render(request, *args, **kwargs)

ui.render = preview_render


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8000)
