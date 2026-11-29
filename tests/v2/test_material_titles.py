from types import SimpleNamespace
from unittest.mock import AsyncMock

from sqlalchemy import select

from db.models import Post
from db.session import get_sessionmaker
from tests.v2.test_application import add
from worker.llm import PostClassification, TagDescriptionResult
from worker.posts import process_post


async def test_unavailable_link_uses_post_title_and_preserves_manual_title(client, monkeypatch):
    item = await add(client, "Video tools https://example.com/unavailable")
    monkeypatch.setattr("worker.posts.fetch_page", AsyncMock(side_effect=RuntimeError("403")))
    llm = SimpleNamespace(classify_post=AsyncMock(return_value=PostClassification(title="Video tools", summary="Tools")))
    monkeypatch.setattr("worker.posts.get_llm_client", lambda: llm)
    await process_post(item["id"])
    data = (await client.get("/api/posts")).json()[0]
    assert data["title"] == data["links"][0]["title"] == "Video tools"
    assert data["status"] == "partial"
    page = (await client.get("/posts")).text
    assert ">Video tools</a>" in page
    async with get_sessionmaker()() as session:
        post = await session.get(Post, item["id"])
        post.title, post.manual_fields = "My title", ["title"]
        await session.commit()
    await process_post(item["id"], refresh_titles=True)
    assert (await client.get("/api/posts")).json()[0]["title"] == "My title"


async def test_available_link_uses_ai_title_and_supplies_post_context(client, monkeypatch):
    item = await add(client, "https://example.com/video")
    monkeypatch.setattr("worker.posts.fetch_page", AsyncMock(return_value=SimpleNamespace(title="Site boilerplate", description="Video", raw_text="Editing tools", domain="example.com", favicon_url=None)))
    llm = SimpleNamespace(
        describe_link=AsyncMock(return_value=TagDescriptionResult(title="Agent video tools", description="Tools for editing")),
        classify_post=AsyncMock(return_value=PostClassification(title="Video toolkit", summary="Tools")),
    )
    monkeypatch.setattr("worker.posts.get_llm_client", lambda: llm)
    await process_post(item["id"])
    data = (await client.get("/api/posts")).json()[0]
    assert data["title"] == "Video toolkit"
    assert data["links"][0]["title"] == "Agent video tools", data["links"][0].get("error")
    assert "Agent video tools" in llm.classify_post.call_args.kwargs["text"]
