import time

from jwt import PyJWKClientConnectionError
from sqlalchemy import select
from starlette.testclient import TestClient

from api.main import app
from db.models import User
from shared import telegram_auth
from tests.telegram_login_helpers import login, login_config, signed_token


def test_login_page_renders():
    with TestClient(app) as client:
        resp = client.get("/login")
    assert resp.status_code == 200
    assert "Log in with Telegram" in resp.text
    assert "/static/vendor/telegram-login.js" in resp.text
    assert "telegram-widget.js" not in resp.text
    assert resp.headers["cache-control"] == "no-store"


async def test_login_creates_user_and_session(db_session):
    with TestClient(app) as client:
        resp = login(client, picture="https://t.me/i/userpic/320/ada.jpg")
        assert resp.status_code == 200
        assert resp.json() == {"redirect_url": "/"}
        assert "session" in resp.cookies
        assert client.get("/account", follow_redirects=False).status_code == 200

    user = await db_session.scalar(select(User).where(User.telegram_id == 555555))
    assert user.username == "ada_lovelace"
    assert user.full_name == "Ada"
    assert user.avatar_url == "https://t.me/i/userpic/320/ada.jpg"


async def test_relogin_updates_existing_user(db_session):
    with TestClient(app) as client:
        assert login(client).status_code == 200
        assert login(client, name="Ada Updated").status_code == 200
    user = await db_session.scalar(select(User).where(User.telegram_id == 555555))
    assert user.full_name == "Ada Updated"


def test_token_from_another_browser_rejected():
    with TestClient(app) as first, TestClient(app) as second:
        nonce = login_config(first)["nonce"]
        login_config(second)
        resp = second.post("/login/callback", json={"id_token": signed_token(nonce)})
    assert resp.status_code == 401


def test_missing_challenge_rejected():
    with TestClient(app) as client:
        assert client.post("/login/callback", json={"id_token": signed_token()}).status_code == 401


def test_expired_challenge_rejected(monkeypatch):
    with TestClient(app) as client:
        config = login_config(client)
        import api.routes.auth as auth

        original_time = time.time()
        monkeypatch.setattr(auth.time, "time", lambda: original_time + 601)
        resp = client.post("/login/callback", json={"id_token": signed_token(config["nonce"])})
        assert resp.status_code == 401


async def test_callback_nonce_consumed_after_login(db_session):
    with TestClient(app) as client:
        nonce = login_config(client)["nonce"]
        token = signed_token(nonce)
        assert client.post("/login/callback", json={"id_token": token}).status_code == 200
        assert client.post("/login/callback", json={"id_token": token}).status_code == 401


def test_old_query_login_disabled():
    with TestClient(app) as client:
        assert client.get("/login/callback?id=555555&hash=fake").status_code == 405


def test_jwks_outage_returns_retryable_error(monkeypatch):
    def fail(_):
        raise PyJWKClientConnectionError("offline")

    monkeypatch.setattr(telegram_auth._jwks_client, "get_signing_key_from_jwt", fail)
    with TestClient(app) as client:
        assert login(client).status_code == 503


async def test_logout_clears_session(db_session):
    with TestClient(app) as client:
        assert login(client).status_code == 200
        assert client.post("/logout", follow_redirects=False).status_code == 303
        assert client.get("/account", follow_redirects=False).headers["location"] == "/login"


def _legacy_profile(**overrides):
    import hashlib
    import hmac

    profile = {"id": 555555, "first_name": "Ada", "auth_date": int(time.time())}
    profile.update(overrides)
    check = "\n".join(f"{key}={profile[key]}" for key in sorted(profile))
    profile["hash"] = hmac.new(
        hashlib.sha256(b"999999:compatibility-test-token").digest(),
        check.encode(),
        hashlib.sha256,
    ).hexdigest()
    return profile


async def test_signed_profile_callback_creates_session(db_session, monkeypatch):
    from shared.config import get_settings

    monkeypatch.setenv("BOT_TOKEN", "999999:compatibility-test-token")
    get_settings.cache_clear()
    with TestClient(app) as client:
        nonce = login_config(client)["nonce"]
        resp = client.post(
            "/login/callback",
            json={
                "legacy_auth": _legacy_profile(),
                "login_nonce": nonce,
            },
        )
        assert resp.status_code == 200
        assert client.get("/account", follow_redirects=False).status_code == 200
        # The browser session is established and cannot complete the same login again.
        assert (
            client.post(
                "/login/callback",
                json={
                    "legacy_auth": _legacy_profile(),
                    "login_nonce": nonce,
                },
            ).status_code
            == 401
        )


def test_signed_profile_requires_browser_nonce(monkeypatch):
    from shared.config import get_settings

    monkeypatch.setenv("BOT_TOKEN", "999999:compatibility-test-token")
    get_settings.cache_clear()
    with TestClient(app) as client:
        login_config(client)
        assert (
            client.post(
                "/login/callback",
                json={
                    "legacy_auth": _legacy_profile(),
                    "login_nonce": "another-browser",
                },
            ).status_code
            == 401
        )


def test_signed_profile_rejects_tampering(monkeypatch):
    from shared.config import get_settings

    monkeypatch.setenv("BOT_TOKEN", "999999:compatibility-test-token")
    get_settings.cache_clear()
    with TestClient(app) as client:
        nonce = login_config(client)["nonce"]
        profile = _legacy_profile()
        profile["id"] = 777777
        assert (
            client.post(
                "/login/callback",
                json={
                    "legacy_auth": profile,
                    "login_nonce": nonce,
                },
            ).status_code
            == 401
        )


def test_signed_profile_rejects_expired_auth(monkeypatch):
    from shared.config import get_settings

    monkeypatch.setenv("BOT_TOKEN", "999999:compatibility-test-token")
    get_settings.cache_clear()
    with TestClient(app) as client:
        nonce = login_config(client)["nonce"]
        assert (
            client.post(
                "/login/callback",
                json={
                    "legacy_auth": _legacy_profile(auth_date=int(time.time()) - 1000),
                    "login_nonce": nonce,
                },
            ).status_code
            == 401
        )
