"""Exercise the original forms against v2 storage, including cross-user denial."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

from sqlalchemy import select

from bot.access import resolve_scope
from bot.handlers.commands import cancel_command, help_command, menu_action
from db.session import get_sessionmaker
from tests.v2.test_application import add
from tests.v2.test_telegram_handlers import message
from worker.channels_v2 import parse_job
from worker.posts import process_post
from worker.research_v2 import process_research


async def test_original_link_edit_propagates_and_hide_keeps_posts(client, other):
    a = await add(client)
    await process_post(a["id"])
    await add(client)
    data = (await client.get("/api/links")).json()["items"][0]
    target = f'/links/{data["post_id"]}/{data["link_key"]}'
    assert (await client.get("/links")).status_code == 200
    fragment = await client.get(target + "/edit-form")
    assert 'hx-patch="/ui/links/' in fragment.text
    result = await client.patch(
        "/ui" + target,
        data={
            "title": "Edited title",
            "description": "Description",
            "tags": "AI, Design",
            "area": "design",
            "priority": "high",
        },
    )
    assert result.status_code == 200 and "Edited title" in result.text
    items = (await client.get("/api/posts")).json()
    assert all(p["links"][0]["title"] == "Edited title" for p in items)
    assert (
        await client.patch("/api" + target + "/priority", data={"priority": "low"})
    ).status_code == 200
    changed = (await client.get("/api/posts")).json()
    assert all(
        p["links"][0]["manual_priority"] == "low"
        for p in changed
    )
    assert (await other.get(target)).status_code == 404
    assert (await other.patch("/ui" + target, data={"title": "intrusion"})).status_code == 404
    assert (await client.patch("/api" + target + "/hide")).status_code == 200
    assert (await client.get("/api/links")).json()["total"] == 0
    assert len((await client.get("/api/posts")).json()) == 2


async def test_post_forms_ask_research_reload(client):
    result = await client.post("/posts/add", data={"text": "A saved note without links"})
    assert result.status_code == 200 and "A saved note" in result.text
    assert "HX-Trigger" in result.headers
    assert (await client.get("/posts/1")).status_code == 200
    p = await add(client)
    await process_post(p["id"])
    d = (await client.get("/api/links")).json()["items"][0]
    target = f'/links/{d["post_id"]}/{d["link_key"]}'
    assert (await client.post("/ask", data={"question": "design"})).status_code == 200
    result = await client.post(target + "/research")
    assert result.status_code == 200 and "Researching" in result.text
    async with get_sessionmaker()() as session:
        from db.models import ResearchReport

        report = await session.scalar(select(ResearchReport))
    await process_research(report.id)
    result = await client.get(target)
    assert result.status_code == 200 and "Download .md" in result.text
    assert (await client.get(target + "/research/status")).status_code == 200


async def test_channel_wizard_watch_and_report(client, other):
    result = await client.post(
        "/channels/parse",
        data={
            "channel_input": "@sample_channel",
            "post_limit": "10",
            "min_text_length": "0",
            "voice_dna": "on",
        },
    )
    assert result.status_code == 303, result.text
    path = result.headers["location"]
    progress = await client.get(path)
    assert progress.status_code == 200 and "parse-progress-card" in progress.text
    await parse_job(int(path.rsplit("/", 1)[1]))
    for suffix in ("/results", "/report"):
        assert (await client.get(path + suffix)).status_code == 200
        assert (await other.get(path + suffix)).status_code == 404
    assert (
        await client.post("/api/account/watchlist", json={"channel_username": "sample_channel"})
    ).status_code == 200
    assert "sample_channel" in (await client.get("/channels?mine=true")).text
    assert (await client.delete("/api/account/watchlist/sample_channel")).status_code == 200
    assert "No watched channels" in (await client.get("/channels?mine=true")).text


async def test_original_pages_and_account_without_invites(client):
    for path in (
        "/links",
        "/posts",
        "/channels",
        "/channels/parse",
        "/digest",
        "/account",
        "/changelog",
    ):
        result = await client.get(path)
        assert result.status_code == 200, path
        assert "NOVA-260" in result.text and "scope-select" in result.text
    assert "A team is optional" in (await client.get("/account")).text
    assert (await client.post("/api/workspace", json={"name": "Restored UI"})).status_code == 200
    account = (await client.get("/account")).text
    assert "Add registered user" in account and "Connected group chats" in account
    assert "telegram-invite" not in account
    assert (await client.get("/api/invites/example")).status_code == 410


async def test_bot_menu_stats_and_cancel(client, monkeypatch):
    from aiogram.types import Message

    reply = AsyncMock()
    monkeypatch.setattr(Message, "answer", reply)
    state = SimpleNamespace(clear=AsyncMock())
    await help_command(message(1001, 1001, "/start"), state)
    assert "personal database" in reply.call_args.args[0]
    await cancel_command(message(1001, 1001, "/cancel"), state)
    assert state.clear.await_count == 2
    p = await add(client)
    await process_post(p["id"])
    text = await menu_action("stats", await resolve_scope(1001))
    assert "Posts saved in the last 7 days: 1" in text and "Top saved-post tags" in text
