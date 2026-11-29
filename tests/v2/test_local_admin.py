import pytest
from httpx import ASGITransport, AsyncClient
from starlette.requests import Request

from api.deps import local_admin_login_enabled
from api.main import app
from shared.config import get_settings


@pytest.mark.parametrize(
    "env,host,enabled,expected",
    [
        ("dev", "localhost", True, True),
        ("dev", "127.0.0.1", True, True),
        ("dev", "example.com", True, False),
        ("production", "localhost", True, False),
        ("test", "localhost", True, False),
        ("dev", "localhost", False, False),
    ],
)
async def test_local_admin_guard(monkeypatch, env, host, enabled, expected):
    settings = get_settings()
    monkeypatch.setattr(settings, "env", env)
    monkeypatch.setattr(settings, "local_admin_auto_login", enabled)
    request = Request(
        {"type": "http", "scheme": "http", "path": "/", "headers": [(b"host", host.encode())]}
    )
    assert local_admin_login_enabled(request) is expected


async def test_local_admin_session_and_external_denial(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "env", "dev")
    monkeypatch.setattr(settings, "local_admin_auto_login", True)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://localhost") as client:
        result = await client.get("/login")
        assert result.status_code == 303 and result.headers["location"] == "/links"
        assert "session" in client.cookies
        assert (await client.get("/account")).status_code == 200
        await client.post("/api/posts", json={"text": "Local admin note"})
        assert len((await client.get("/api/posts")).json()) == 1
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://external.example"
    ) as client:
        assert (await client.get("/api/posts")).status_code == 401
