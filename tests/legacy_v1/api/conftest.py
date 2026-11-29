import os

import pytest
import pytest_asyncio
from starlette.testclient import TestClient

from api.main import app
from db import session as db_session_module
from db.models import User, WorkspaceMember, WorkspaceRole
from shared import config as config_module
from shared import telegram_auth
from tests.telegram_login_helpers import PUBLIC_JWK, login

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://user:pass@localhost:5432/linkcollector_test",
)

TEST_BOT_TOKEN = "999999:test-bot-token-for-api-tests"


@pytest.fixture(autouse=True)
def _test_env(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", TEST_DATABASE_URL)
    monkeypatch.setenv("ENV", "test")
    monkeypatch.setenv("TELEGRAM_CLIENT_ID", "999999")
    monkeypatch.setattr(
        telegram_auth._jwks_client, "get_signing_key_from_jwt", lambda _: PUBLIC_JWK
    )

    config_module.get_settings.cache_clear()
    db_session_module.get_engine.cache_clear()
    db_session_module.get_sessionmaker.cache_clear()
    yield
    config_module.get_settings.cache_clear()
    db_session_module.get_engine.cache_clear()
    db_session_module.get_sessionmaker.cache_clear()


@pytest_asyncio.fixture
async def authed_client(db_session, workspace_id, monkeypatch):
    """TestClient, залогиненный через Telegram Login Widget и привязанный к
    workspace_id (фикстура из tests/conftest.py) с ролью owner — большинству
    api-тестов дашборда после волны 4 нужен именно такой клиент, т.к. каждый
    роут требует Depends(get_current_workspace_id)."""
    monkeypatch.setenv("BOT_TOKEN", TEST_BOT_TOKEN)
    config_module.get_settings.cache_clear()

    telegram_id = 900001
    user = User(telegram_id=telegram_id)
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)
    db_session.add(
        WorkspaceMember(workspace_id=workspace_id, user_id=user.id, role=WorkspaceRole.owner)
    )
    await db_session.commit()

    with TestClient(app) as client:
        resp = login(client, id=telegram_id)
        assert resp.status_code == 200
        yield client
