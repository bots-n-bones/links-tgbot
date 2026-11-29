from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

from aiogram.types import Message
from sqlalchemy import select

from bot.access import resolve_scope
from bot.handlers.group import handle_group_message
from bot.handlers.private import handle_private_message
from bot.states import MenuState
from db.models import Post, QALog
from db.session import get_sessionmaker


def message(chat_id, user_id, text, group=False):
    return Message.model_validate(
        {
            "message_id": 10,
            "date": datetime.now(UTC),
            "chat": {
                "id": chat_id,
                "type": "supergroup" if group else "private",
                "title": "Test chat",
            },
            "from": {"id": user_id, "is_bot": False, "first_name": "Tester"},
            "text": text,
        }
    )


async def test_private_link_is_stored_once(client, monkeypatch):
    reply = AsyncMock()
    monkeypatch.setattr(Message, "answer", reply)
    state = SimpleNamespace(get_state=AsyncMock(return_value=None))
    item = message(1001, 1001, "A note with https://example.com/article")
    await handle_private_message(item, state)
    await handle_private_message(item, state)
    rows = (await client.get("/api/posts")).json()
    assert len(rows) == 1 and rows[0]["text"] == item.text
    assert reply.await_count == 2


async def test_group_menu_reads_only_assigned_team(client, other, monkeypatch):
    reply = AsyncMock()
    monkeypatch.setattr(Message, "answer", reply)
    await client.post("/api/workspace", json={"name": "A"})
    await client.post("/api/workspace/chats", json={"chat_id": -100})
    assert await resolve_scope(1002, chat_id=-100, is_group=True, for_read=True) is None
    await client.post("/api/workspace/members", json={"telegram_id": 1002})
    readable = await resolve_scope(1002, chat_id=-100, is_group=True, for_read=True)
    assert readable and readable.user_id != 1
    state = SimpleNamespace(
        get_state=AsyncMock(return_value=MenuState.waiting_for_ask.state), clear=AsyncMock()
    )
    await handle_group_message(message(-100, 1002, "What tools?", group=True), state)
    async with get_sessionmaker()() as s:
        assert (await s.scalars(select(Post))).all() == []
        log = await s.scalar(select(QALog))
        assert log.user_id == readable.user_id


async def test_unregistered_group_is_ignored(client):
    state = SimpleNamespace(get_state=AsyncMock(return_value=None))
    await handle_group_message(
        message(-999, 1001, "https://example.com/article", group=True), state
    )
    assert (await client.get("/api/posts")).json() == []


async def test_collection_commands_create_and_list(client, monkeypatch):
    from aiogram.filters import CommandObject
    from bot.handlers.commands import collection_command

    reply = AsyncMock()
    monkeypatch.setattr(Message, "answer", reply)
    await collection_command(
        message(1001, 1001, "/collection_create Test kit"),
        CommandObject(command="collection_create", args="Test kit"),
    )
    assert "created" in reply.call_args.args[0]
    await collection_command(
        message(1001, 1001, "/collections"), CommandObject(command="collections")
    )
    assert "Test kit" in reply.call_args.args[0]


async def test_edited_hidden_url_replaces_saved_link(client, monkeypatch):
    from bot.ingest import save_message
    from aiogram.types import MessageEntity

    scope = await resolve_scope(1001)
    original = message(1001, 1001, "YouTube").model_copy(
        update={
            "entities": [
                MessageEntity(type="text_link", offset=0, length=7, url="https://example.com/old")
            ]
        }
    )
    post, _ = await save_message(original, scope)
    edited = original.model_copy(
        update={
            "entities": [
                MessageEntity(type="text_link", offset=0, length=7, url="https://youtube.com/")
            ]
        }
    )
    await save_message(edited, scope, edited=True)
    rows = (await client.get("/api/posts")).json()
    assert len(rows) == 1 and rows[0]["id"] == post.id
    assert rows[0]["links"][0]["url"] == "https://youtube.com/"
    assert rows[0]["entities_json"][0]["url"] == "https://youtube.com/"


async def test_group_confirms_saved_post_once(client, monkeypatch):
    reply = AsyncMock()
    monkeypatch.setattr(Message, "reply", reply)
    await client.post("/api/workspace", json={"name": "A"})
    await client.post("/api/workspace/chats", json={"chat_id": -100})
    state = SimpleNamespace(get_state=AsyncMock(return_value=None))
    item = message(-100, 1001, "https://example.com/article", group=True)
    await handle_group_message(item, state)
    await handle_group_message(item, state)
    rows = (await client.get("/api/posts?scope=team")).json()
    assert len(rows) == 1
    reply.assert_awaited_once_with(
        f"Post #{rows[0]['id']} saved to the team database. Processing has started.",
        allow_sending_without_reply=True,
    )


async def test_linkless_messages_are_not_saved(client, monkeypatch):
    reply = AsyncMock()
    monkeypatch.setattr(Message, "answer", reply)
    monkeypatch.setattr(Message, "reply", reply)
    state = SimpleNamespace(get_state=AsyncMock(return_value=None))
    await handle_private_message(message(1001, 1001, "Plain text"), state)
    assert "Only posts containing links" in reply.call_args.args[0]
    await client.post("/api/workspace", json={"name": "A"})
    await client.post("/api/workspace/chats", json={"chat_id": -100})
    reply.reset_mock()
    await handle_group_message(message(-100, 1001, "Plain group text", group=True), state)
    reply.assert_not_awaited()
    assert (await client.get("/api/posts")).json() == []
    assert (await client.get("/api/posts?scope=team")).json() == []


async def test_hidden_link_is_still_saved(client, monkeypatch):
    monkeypatch.setattr(Message, "answer", AsyncMock())
    state = SimpleNamespace(get_state=AsyncMock(return_value=None))
    item = message(1001, 1001, "YouTube")
    from aiogram.types import MessageEntity
    item = item.model_copy(update={"entities": [MessageEntity(type="text_link", offset=0, length=7, url="https://youtube.com")]})
    await handle_private_message(item, state)
    rows = (await client.get("/api/posts")).json()
    assert len(rows) == 1 and len(rows[0]["links"]) == 1


async def test_link_filter_handles_edits_without_creating_linkless_posts(client):
    from bot.ingest import save_message
    scope = await resolve_scope(1001)
    plain = message(1001, 1001, "No link")
    assert await save_message(plain, scope, edited=True, require_links=True) == (None, False)
    linked = message(1001, 1001, "https://example.com/article")
    post, is_new = await save_message(linked, scope, edited=True, require_links=True)
    assert is_new
    updated, is_new = await save_message(plain, scope, edited=True, require_links=True)
    assert not is_new and updated.id == post.id
    rows = (await client.get("/api/posts")).json()
    assert len(rows) == 1 and rows[0]["text"] == "No link" and rows[0]["links"] == []


async def test_telegram_bare_domain_url_is_saved(client, monkeypatch):
    from aiogram.types import MessageEntity
    reply = AsyncMock()
    monkeypatch.setattr(Message, "answer", reply)
    state = SimpleNamespace(get_state=AsyncMock(return_value=None))
    text = "Repository: github.com/nikitaCodeSave/Rich-Studio"
    item = message(1001, 1001, text).model_copy(update={"entities": [
        MessageEntity(type="url", offset=12, length=len("github.com/nikitaCodeSave/Rich-Studio"))
    ]})
    await handle_private_message(item, state)
    rows = (await client.get("/api/posts")).json()
    assert len(rows) == 1
    assert rows[0]["text"] == text
    assert rows[0]["links"][0]["url"] == "https://github.com/nikitaCodeSave/Rich-Studio"
    assert "saved" in reply.call_args.args[0]


async def test_save_failure_has_clear_reply(client, monkeypatch):
    reply = AsyncMock()
    monkeypatch.setattr(Message, "answer", reply)
    monkeypatch.setattr("bot.handlers.private.save_message", AsyncMock(side_effect=RuntimeError("storage failed")))
    state = SimpleNamespace(get_state=AsyncMock(return_value=None))
    await handle_private_message(message(1001, 1001, "https://example.com"), state)
    assert "Could not save" in reply.call_args.args[0]


def test_any_domain_without_scheme_gets_https():
    from db.repository import documents_for_urls
    urls = ["example.org/article", "www.example.net", "GitHub.com/repo", "https://example.org/article", "http://example.edu/path"]
    docs = documents_for_urls(urls)
    assert len(docs) == 4
    assert [d["url"] for d in docs] == ["https://example.org/article", "https://www.example.net", "https://GitHub.com/repo", "http://example.edu/path"]


async def test_rich_post_with_button_saved(client, monkeypatch):
    reply = AsyncMock()
    monkeypatch.setattr(Message, "answer", reply)
    state = SimpleNamespace(get_state=AsyncMock(return_value=None))
    data = message(1001, 1001, "").model_dump()
    data.pop("text")
    data["rich_message"] = {"blocks": [
        {"type": "heading", "size": 2, "text": "How to try"},
        {"type": "paragraph", "text": ["Repository: ", {
            "type": "url", "text": "Rich Studio",
            "url": "github.com/nikitaCodeSave/Rich-Studio"}]},
        {"type": "buttons", "buttons": [{"text": "Open repository",
            "url": "https://github.com/nikitaCodeSave/Rich-Studio"}]},
    ]}
    item = Message.model_validate(data)
    await handle_private_message(item, state)
    rows = (await client.get("/api/posts")).json()
    assert len(rows) == 1
    assert "Repository: Rich Studio" in rows[0]["text"]
    assert len(rows[0]["links"]) == 1
    assert rows[0]["links"][0]["url"].startswith("https://github.com/")
    assert "saved" in reply.call_args.args[0]
    async with get_sessionmaker()() as session:
        post = await session.scalar(select(Post))
        assert post.source["rich_message"] == data["rich_message"]


def test_nested_rich_button_and_no_metadata_links():
    from bot.extractors import extract_urls, message_text
    item = SimpleNamespace(rich_message={"blocks": [
        {"type": "paragraph", "text": {"type": "button", "button": {
            "text": "Read", "url": "https://example.org/article"}}},
        {"type": "photo", "photo": {"file_id": "https://not-a-link.test"}},
    ]})
    assert extract_urls(item) == ["https://example.org/article"]
    assert message_text(item) == "Read"


async def test_default_team_auto_enrollment(client, monkeypatch):
    from shared.config import get_settings
    from shared.access import authorize
    team = (await client.post("/api/workspace", json={"name": "Shared"})).json()
    monkeypatch.setattr(get_settings(), "default_workspace_id", team["id"])
    async with get_sessionmaker()() as session:
        user = await authorize(session, 1002)
        assert user.workspace_id == team["id"]
        assert user.role == "member"
        assert await authorize(session, 999999999) is None
    scope = await resolve_scope(1002)
    assert scope.workspace_id == team["id"]
