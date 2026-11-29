import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

from api.main import app
from db.models import Base
from db.session import get_engine, get_sessionmaker
from shared.config import get_settings


@pytest_asyncio.fixture(autouse=True)
async def v2_database(monkeypatch):
    settings = get_settings()
    assert settings.is_test and "bnb_v2_test" in settings.database_url
    async with get_engine().begin() as c:
        await c.run_sync(Base.metadata.create_all)
        await c.execute(
            text("TRUNCATE " + ", ".join(Base.metadata.tables) + " RESTART IDENTITY CASCADE")
        )
    from worker.tasks import (
        analyze_channel_voice_dna,
        generate_research_report,
        process_post_task,
        run_channel_parse_job,
    )

    for task in [
        process_post_task,
        run_channel_parse_job,
        generate_research_report,
        analyze_channel_voice_dna,
    ]:
        monkeypatch.setattr(task, "delay", lambda *args, **kwargs: None)
        monkeypatch.setattr(task, "apply_async", lambda *args, **kwargs: None)
    yield
    await get_engine().dispose()
    get_sessionmaker.cache_clear()
    get_engine.cache_clear()


@pytest_asyncio.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        response = await c.post("/test/login", json={"telegram_id": 1001})
        assert response.status_code == 200
        yield c


@pytest_asyncio.fixture
async def other():
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        assert (await c.post("/test/login", json={"telegram_id": 1002})).status_code == 200
        yield c
