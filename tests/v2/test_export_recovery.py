from datetime import UTC, datetime, timedelta

from db.models import Post
from db.session import get_sessionmaker
from worker.tasks import process_post_task, recover


async def test_export_respects_query_and_scope(client, other):
    await client.post("/api/posts", json={"text": "alpha unique export note"})
    await client.post("/api/posts", json={"text": "beta excluded export note"})
    for kind in ["csv", "md"]:
        result = await client.get(f"/export/posts.{kind}?q=alpha")
        assert result.status_code == 200
        assert "alpha unique" in result.text
        assert "beta excluded" not in result.text
        assert "alpha unique" not in (await other.get(f"/export/posts.{kind}")).text


async def test_recovery_requeues_stale_not_active_or_done(client, monkeypatch):
    ids = []
    for text in ["pending", "stale", "missing timestamp", "active", "done"]:
        ids.append((await client.post("/api/posts", json={"text": text})).json()["id"])
    async with get_sessionmaker()() as session:
        for index, record_id in enumerate(ids):
            post = await session.get(Post, record_id)
            post.status = "pending" if index == 0 else "done" if index == 4 else "processing"
            post.processing_started_at = (
                datetime.now(UTC) - timedelta(hours=1)
                if index == 1
                else None if index == 2 else datetime.now(UTC)
            )
        await session.commit()
    queued = []
    monkeypatch.setattr(process_post_task, "delay", queued.append)
    await recover()
    assert set(queued) == set(ids[:3])
