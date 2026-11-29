import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select, text

from api.main import app
from bot.access import resolve_scope
from bot.extractors import extract_urls
from db.models import (
    Base,
    QALog,
    User,
)
from db.repository import create_post
from db.session import get_engine, get_sessionmaker
from worker.channels_v2 import parse_job
from worker.collections import generate_daily_digest, generate_weekly_digest
from worker.posts import process_post
from worker.research_v2 import process_research


async def add(client, text="Useful design tools https://example.com/article/one"):
    response = await client.post("/api/posts", json={"text": text})
    assert response.status_code == 201, response.text
    return response.json()


async def team(client, other):
    response = await client.post("/api/workspace", json={"name": "BnB"})
    assert response.status_code == 200
    assert (
        await client.post("/api/workspace/members", json={"telegram_id": 1002})
    ).status_code == 200
    for c in [client, other]:
        assert (await c.post("/api/scope", json={"scope": "team"})).status_code == 200
    return response.json()["id"]


async def test_nine_tables_and_migration():
    async with get_engine().connect() as c:
        names = (
            (await c.execute(text("SELECT tablename FROM pg_tables WHERE schemaname='public'")))
            .scalars()
            .all()
        )
    assert set(names) == set(Base.metadata.tables) | {"alembic_version"}


async def test_deny_non_allowlisted(client):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        assert (await c.post("/test/login", json={"telegram_id": 9999})).status_code == 403
        assert (await c.get("/api/posts")).status_code == 401


@pytest.mark.parametrize(
    "content",
    [
        "Text without links",
        "https://example.com/one",
        "Two https://example.com/one https://example.com/two",
    ],
)
async def test_create_and_process(client, content):
    p = await add(client, content)
    assert p["status"] == "pending"
    await process_post(p["id"])
    result = (await client.get("/api/posts")).json()
    assert len(result) == 1 and result[0]["text"] == content
    assert result[0]["status"] == "done", result
    assert result[0]["summary"]


async def test_hidden_telegram_link_and_dedupe(client):
    source = SimpleNamespace(
        text="🔗 Our chat",
        caption=None,
        entities=[
            SimpleNamespace(type="text_link", url="https://example.com/one", offset=3, length=8)
        ],
    )
    urls = extract_urls(source)
    scope = await resolve_scope(1001)
    async with get_sessionmaker()() as s:
        p, new = await create_post(
            s,
            scope,
            text=source.text,
            source={"source_type": "direct", "chat_id": 10, "message_id": 20},
            urls=urls + ["https://example.com/one?utm_source=tg"],
        )
        p2, new2 = await create_post(
            s,
            scope,
            text=source.text,
            source={"source_type": "direct", "chat_id": 10, "message_id": 20},
            urls=urls,
        )
    assert new and not new2 and p.id == p2.id and len(p.links) == 1
    await process_post(p.id)
    key = (await client.get("/api/posts")).json()[0]["links"][0]["key"]
    await process_post(p.id)
    assert (await client.get("/api/posts")).json()[0]["links"][0]["key"] == key


async def test_bot_autosaves_message_once_before_processing(client, monkeypatch):
    from bot.ingest import save_message
    from worker.tasks import process_post_task

    queued = []
    monkeypatch.setattr(process_post_task, "delay", lambda post_id: queued.append(post_id))
    message = SimpleNamespace(
        chat=SimpleNamespace(id=1001, type="private", title=None),
        message_id=44,
        from_user=SimpleNamespace(id=1001, full_name="Test User"),
        text="Useful link https://example.com/autosave",
        caption=None,
        entities=[],
        caption_entities=[],
        reply_to_message=None,
        forward_origin=None,
        photo=None,
    )
    scope = await resolve_scope(1001)

    post, is_new = await save_message(message, scope)
    duplicate, duplicate_is_new = await save_message(message, scope)

    assert is_new and not duplicate_is_new
    assert duplicate.id == post.id and post.status == "pending"
    assert post.links[0]["url"] == "https://example.com/autosave"
    assert queued == [post.id]


async def test_personal_isolation(client, other):
    p = await add(client)
    assert (await other.get("/api/posts")).json() == []
    assert (await other.patch(f"/api/posts/{p['id']}", json={"summary": "leak"})).status_code == 404
    assert (await other.post("/api/scope", json={"scope": "team"})).status_code == 403


async def test_team_access_and_personal_remains(client, other):
    private = await add(client, "private")
    await team(client, other)
    shared = await add(client, "team material")
    items = (await other.get("/api/posts")).json()
    assert [p["id"] for p in items] == [shared["id"]]
    await client.post("/api/scope", json={"scope": "personal"})
    assert [p["id"] for p in (await client.get("/api/posts")).json()] == [private["id"]]


async def test_cannot_add_member_from_another_team(client, other):
    await client.post("/api/workspace", json={"name": "A"})
    await other.post("/api/workspace", json={"name": "B"})
    assert (
        await client.post("/api/workspace/members", json={"telegram_id": 1002})
    ).status_code == 409


async def test_group_no_fallback_and_chat_uniqueness(client, other):
    assert await resolve_scope(123, chat_id=-100, is_group=True) is None
    await client.post("/api/workspace", json={"name": "A"})
    await other.post("/api/workspace", json={"name": "B"})
    assert (await client.post("/api/workspace/chats", json={"chat_id": -100})).status_code == 200
    scope = await resolve_scope(123, chat_id=-100, is_group=True)
    assert scope and scope.workspace_id
    assert (await other.post("/api/workspace/chats", json={"chat_id": -100})).status_code == 409
    assert (await client.get("/api/posts")).json() == []


async def test_partial_retry_and_concurrent_claim(client, monkeypatch):
    import worker.posts as worker

    original = worker.fetch_page
    calls = []

    async def flaky(url):
        calls.append(url)
        if url.endswith("/two"):
            raise RuntimeError("unavailable")
        await asyncio.sleep(0.05)
        return await original(url)

    monkeypatch.setattr(worker, "fetch_page", flaky)
    p = await add(client, "https://example.com/one https://example.com/two")
    await asyncio.gather(process_post(p["id"]), process_post(p["id"]))
    row = (await client.get("/api/posts")).json()[0]
    assert row["status"] == "partial"
    keys = [x["key"] for x in row["links"]]
    assert calls.count("https://example.com/one") == 1
    monkeypatch.setattr(worker, "fetch_page", original)
    await process_post(p["id"])
    row = (await client.get("/api/posts")).json()[0]
    assert row["status"] == "done" and keys == [x["key"] for x in row["links"]]


async def test_link_projection_updates_and_hiding(client, other):
    await add(client, "https://example.com/one")
    await add(client, "Also https://example.com/one?utm_source=tg")
    result = (await client.get("/api/links")).json()
    assert result["total"] == 1 and result["items"][0]["source_count"] == 2
    link = result["items"][0]
    path = f"/api/links/{link['post_id']}/{link['key']}"
    assert (await other.patch(path, json={"title": "bad"})).status_code == 404
    assert (
        await client.patch(path, json={"title": "Changed", "tags": ["DESIGN", "design"]})
    ).status_code == 200
    assert all(p["links"][0]["title"] == "Changed" for p in (await client.get("/api/posts")).json())
    assert (await client.get("/api/links?tag=design&q=changed")).json()["total"] == 1
    await client.patch(path, json={"is_hidden": True})
    assert (await client.get("/api/links")).json()["total"] == 0
    assert len((await client.get("/api/posts")).json()) == 2


async def test_research_target_and_isolation(client, other):
    p = await add(client)
    key = p["links"][0]["key"]
    r = await client.post(f"/api/links/{p['id']}/{key}/research")
    assert r.status_code == 202
    await process_research(r.json()["id"])
    assert (await client.get(f"/api/research/{r.json()['id']}")).json()["status"] == "done"
    assert (await other.get(f"/api/research/{r.json()['id']}")).status_code == 404
    assert (await client.get(f"/research/{r.json()['id']}/download")).status_code == 200


async def test_ask_scoped_and_logged(client, other):
    p = await add(client)
    await process_post(p["id"])
    result = await client.post("/api/ask", json={"question": "Design tools?"})
    assert result.status_code == 200 and result.json()["matched_links"]
    empty = await other.post("/api/ask", json={"question": "Design tools?"})
    assert empty.json()["matched_links"] == []
    async with get_sessionmaker()() as s:
        logs = (await s.scalars(select(QALog))).all()
        assert len(logs) == 2 and logs[0].matched_post_ids == [p["id"]]


async def test_nested_channel_results_voice_and_exports(client, other):
    r = await client.post(
        "/api/channels/parse", json={"channel_username": "kyloai", "post_limit": 3}
    )
    assert r.status_code == 202, r.text
    job = r.json()
    await parse_job(job["id"])
    result = (await client.get(f"/api/channels/parse/{job['id']}/status")).json()
    assert result["posts_count"] == 3 and len(result["posts"]) == 3
    assert result["voice_report_status"] == "done", result
    for name in ["posts.csv", "posts.md", "report.md"]:
        assert (await client.get(f"/channels/parse/{job['id']}/export/{name}")).status_code == 200
        assert (await other.get(f"/channels/parse/{job['id']}/export/{name}")).status_code == 404
    assert (await client.get(f"/channels/parse/{job['id']}/results?sort=views")).status_code == 200


async def test_channel_parse_limit_allows_1000_and_rejects_above_configured_max(client):
    accepted = await client.post(
        "/api/channels/parse", json={"channel_username": "kyloai", "post_limit": 1000}
    )
    assert accepted.status_code == 202, accepted.text

    rejected = await client.post(
        "/api/channels/parse", json={"channel_username": "kyloai", "post_limit": 1001}
    )
    assert rejected.status_code == 422


async def test_digest_period_and_external_articles(client, other):
    p = await add(client)
    await process_post(p["id"])
    scope = await resolve_scope(1001)
    now = datetime.now(UTC)
    daily = await generate_daily_digest(scope=scope, now=now)
    weekly = await generate_weekly_digest(scope=scope, now=now)
    assert daily and weekly
    assert daily.period_end - daily.period_start == timedelta(days=1)
    assert weekly.period_end - weekly.period_start == timedelta(days=7)
    assert daily.articles and weekly.articles
    assert len((await client.get("/api/posts")).json()) == 1
    assert (await other.get("/api/digest")).json() == []


@pytest.mark.parametrize(
    "path",
    [
        "/posts",
        "/links",
        "/channels",
        "/digest",
        "/account",
        "/export/posts.csv",
        "/export/links.md",
    ],
)
async def test_pages_and_exports(client, path):
    result = await client.get(path)
    assert result.status_code == 200, result.text


async def test_removed_invites(client):
    assert (await client.post("/api/account/invites")).status_code == 410


async def test_csrf_cross_origin(client):
    assert (
        await client.post(
            "/api/posts", json={"text": "bad"}, headers={"Origin": "https://attacker.example"}
        )
    ).status_code == 403


async def test_telegram_callback_nonce_and_allowlist(monkeypatch):
    import json
    import re

    from shared import telegram_auth
    from shared.config import get_settings
    from tests.telegram_login_helpers import PUBLIC_JWK, signed_token

    monkeypatch.setenv("TELEGRAM_CLIENT_ID", "999999")
    get_settings.cache_clear()
    monkeypatch.setattr(
        telegram_auth._jwks_client, "get_signing_key_from_jwt", lambda _: PUBLIC_JWK
    )
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        page = await c.get("/login")
        config = json.loads(
            re.search(
                r'id="telegram-login-config" type="application/json">(.*?)</script>', page.text
            )[1]
        )
        payload = {"id_token": signed_token(config["nonce"], id=1001)}
        assert (await c.post("/login/callback", json=payload)).status_code == 200
        assert (await c.get("/api/posts")).status_code == 200
        assert (await c.post("/login/callback", json=payload)).status_code == 401
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        page = await c.get("/login")
        config = json.loads(
            re.search(
                r'id="telegram-login-config" type="application/json">(.*?)</script>', page.text
            )[1]
        )
        assert (
            await c.post(
                "/login/callback", json={"id_token": signed_token(config["nonce"], id=9999)}
            )
        ).status_code == 403
    get_settings.cache_clear()


async def test_reset_guard(monkeypatch):
    import runpy

    from shared.config import get_settings

    monkeypatch.setenv("SCHEMA_V2_RESET", "false")
    get_settings.cache_clear()
    migration = runpy.run_path("db/migrations/versions/v2_unified_posts.py")
    with pytest.raises(RuntimeError, match="ENV=test"):
        migration["upgrade"]()
    get_settings.cache_clear()
