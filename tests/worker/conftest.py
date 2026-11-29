import os

import pytest

from db import session as db_session_module
from shared import config as config_module

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://user:pass@localhost:5432/linkcollector_test",
)


@pytest.fixture(autouse=True)
def _test_env(monkeypatch):
    """Тестовая БД + ENV=test (форсирует fake LLM/embedding-клиенты вне
    зависимости от реального OPENAI_API_KEY) + пустой BOT_TOKEN (никаких
    реальных вызовов Telegram из воркера в тестах)."""
    monkeypatch.setenv("DATABASE_URL", TEST_DATABASE_URL)
    monkeypatch.setenv("ENV", "test")
    monkeypatch.setenv("BOT_TOKEN", "")

    config_module.get_settings.cache_clear()
    db_session_module.get_engine.cache_clear()
    db_session_module.get_sessionmaker.cache_clear()
    yield
    config_module.get_settings.cache_clear()
    db_session_module.get_engine.cache_clear()
    db_session_module.get_sessionmaker.cache_clear()


@pytest.fixture(autouse=True)
def fixture_public_dns(monkeypatch):
    """HTTP is mocked; fixture DNS must not depend on the execution host proxy."""
    import socket
    original = socket.getaddrinfo
    def resolve(host, port, *args, **kwargs):
        if host in {'example.com', 't.me'}:
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('93.184.216.34', port))]
        return original(host, port, *args, **kwargs)
    monkeypatch.setattr(socket, 'getaddrinfo', resolve)
