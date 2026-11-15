"""Integration check against a dedicated empty test database; never production."""
import asyncio
from datetime import UTC, datetime
from unittest.mock import AsyncMock, patch

from sqlalchemy import select, text

from db.models import Base, ChannelParseJob, ChannelWatch, Post, User, Workspace
from db.session import get_engine, get_sessionmaker
from shared.config import get_settings
from worker.channel_scraper import ScrapedPost
from worker.channel_watches import check_watch


async def main():
    settings = get_settings()
    assert settings.is_test and "watch_test" in settings.database_url
    async with get_engine().begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
        await connection.execute(text("TRUNCATE " + ", ".join(Base.metadata.tables) + " RESTART IDENTITY CASCADE"))
    async with get_sessionmaker()() as session:
        workspace = Workspace(name="Watcher test")
        session.add(workspace)
        await session.flush()
        user = User(telegram_id=1001, workspace_id=workspace.id)
        session.add(user)
        await session.flush()
        watch = ChannelWatch(user_id=user.id, channel_username="test_channel")
        session.add(watch)
        await session.commit()
        watch_id = watch.id
    def publication(i):
        return ScrapedPost(message_id=i, post_url=f"https://t.me/test_channel/{i}",
                           text=f"Publication {i}", published_at=datetime.now(UTC), views=100)
    scrape = AsyncMock(return_value=[publication(1), publication(2), publication(2)])
    with patch("worker.channel_watches.scrape_channel_posts", scrape):
        await check_watch(watch_id)
        scrape.return_value = [publication(2), publication(3)]
        await check_watch(watch_id)
        assert scrape.call_args.kwargs["after_message_id"] == 2
        scrape.return_value = []
        await check_watch(watch_id)
        scrape.side_effect = RuntimeError("network unavailable")
        try:
            await check_watch(watch_id)
        except RuntimeError:
            pass
        else:
            raise AssertionError("Expected failed check")
    async with get_sessionmaker()() as session:
        jobs = list((await session.scalars(select(ChannelParseJob).order_by(ChannelParseJob.id))).all())
        assert len(jobs) == 2, len(jobs)
        assert [p["message_id"] for j in jobs for p in j.posts] == [2, 1, 3]
        assert jobs[-1].params_json["last_message_id"] == 3
        assert all(j.params_json["voice_dna"] is False for j in jobs)
        assert (await session.scalar(select(Post.id))) is None
        user = await session.get(User, watch.user_id)
        user.telegram_id = 9999
        await session.commit()
    scrape = AsyncMock()
    with patch("worker.channel_watches.scrape_channel_posts", scrape):
        await check_watch(watch_id)
        scrape.assert_not_awaited()
    await get_engine().dispose()
    print("PASS: incremental checks, duplicate prevention, empty checks, failure recovery, team scope, no Posts/Links writes, no automatic Voice DNA, disallowed users")


if __name__ == "__main__":
    asyncio.run(main())
