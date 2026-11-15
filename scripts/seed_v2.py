"""Small, explicitly synthetic local demonstration; no production credentials."""

import asyncio

from sqlalchemy import func, select

from db.models import ChannelParseJob, Post, Workspace
from db.repository import create_post
from db.session import get_engine, get_sessionmaker
from shared.access import Scope, authorize
from shared.config import get_settings
from worker.channels_v2 import parse_job
from worker.collections import generate_daily_digest
from worker.posts import process_post


async def seed():
    settings = get_settings()
    if not settings.is_test or "bnb_v2_test" not in settings.database_url:
        raise RuntimeError("Demo seed is restricted to bnb_v2_test")
    async with get_sessionmaker()() as s:
        if await s.scalar(select(func.count(Post.id))):
            print("Existing test posts retained; seed skipped")
            return
        owner = await authorize(s, 1001, full_name="Test owner")
        member = await authorize(s, 1002, full_name="Test member")
        team = Workspace(name="BnB test team")
        s.add(team)
        await s.flush()
        owner.workspace_id = member.workspace_id = team.id
        owner.role = "owner"
        member.role = "member"
        await s.commit()
        personal = Scope(owner.id)
        shared = Scope(owner.id, team.id)
        posts = []
        for scope, content, urls in [
            (personal, "Личная заметка: идея для базы знаний", []),
            (
                personal,
                "Инструмент для дизайна https://example.com/articles/design",
                ["https://example.com/articles/design"],
            ),
            (
                personal,
                "Ещё одно упоминание инструмента https://example.com/articles/design",
                ["https://example.com/articles/design"],
            ),
            (
                shared,
                "Командный материал https://example.com/articles/team",
                ["https://example.com/articles/team"],
            ),
        ]:
            p, _ = await create_post(
                s,
                scope,
                text=content,
                urls=urls,
                source={"source_type": "manual", "sender_id": 1001, "sender_name": "Test owner"},
            )
            posts.append(p.id)
        job = ChannelParseJob(
            **personal.values(),
            requested_by_user_id=owner.id,
            channel_username="testchannel",
            params_json={"post_limit": 3, "voice_dna": True},
        )
        s.add(job)
        await s.commit()
        job_id = job.id
    for post_id in posts:
        await process_post(post_id)
    await parse_job(job_id)
    await generate_daily_digest(scope=personal)
    await get_engine().dispose()
    print(
        "Seeded personal/team posts, duplicate links, nested channel job, "
        "Voice DNA and daily digest"
    )


if __name__ == "__main__":
    asyncio.run(seed())
