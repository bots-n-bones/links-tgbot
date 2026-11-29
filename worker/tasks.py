"""V2 Celery entrypoints. Queues are isolated from the previous application."""

import asyncio
from datetime import UTC, datetime, timedelta

from celery import Celery
from celery.schedules import crontab
from sqlalchemy import or_, select

from db.models import ChannelParseJob, ChannelVoiceReport, Post, ResearchReport, User, Workspace
from db.session import get_engine, get_sessionmaker
from shared.access import Scope, allowed_id
from shared.config import get_settings

settings = get_settings()
app = Celery("bnb_v2", broker=settings.redis_url, backend=settings.redis_url)
app.conf.update(
    task_default_queue=settings.celery_queue,
    timezone="Europe/Moscow",
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    broker_connection_retry_on_startup=True,
    worker_prefetch_multiplier=1,
)
app.conf.beat_schedule = {
    "watch-channels": {"task": "worker.tasks.check_watched_channels", "schedule": 3600},
    "recover-posts": {"task": "worker.tasks.poll_unprocessed_batch", "schedule": 60},
    "priority": {"task": "worker.tasks.recompute_all_priority_scores", "schedule": 3600},
    "daily": {
        "task": "worker.tasks.generate_daily_digest_task",
        "schedule": crontab(hour=12, minute=0),
    },
    "weekly": {
        "task": "worker.tasks.generate_weekly_digest_task",
        "schedule": crontab(day_of_week="mon", hour=9, minute=0),
    },
}


def run_task(coro):
    async def run():
        try:
            return await coro
        finally:
            await get_engine().dispose()
            get_sessionmaker.cache_clear()
            get_engine.cache_clear()

    return asyncio.run(run())


@app.task(name="worker.tasks.check_watched_channels")
def check_watched_channels():
    from worker.channel_watches import check_watches

    return run_task(check_watches())


@app.task(name="worker.tasks.process_post")
def process_post_task(post_id: int):
    from worker.posts import process_post

    return run_task(process_post(post_id))


async def recover():
    async with get_sessionmaker()() as s:
        ids = (
            await s.scalars(
                select(Post.id).where(
                    or_(
                        Post.status == "pending",
                        (Post.status == "processing")
                        & or_(
                            Post.processing_started_at.is_(None),
                            Post.processing_started_at < datetime.now(UTC) - timedelta(minutes=15),
                        ),
                    )
                )
            )
        ).all()
        jobs = (
            await s.scalars(
                select(ChannelParseJob).where(
                    or_(
                        ChannelParseJob.status.in_(["pending", "analyzing"]),
                        (ChannelParseJob.status == "done")
                        & (ChannelParseJob.posts_count > 0)
                        & (ChannelParseJob.params_json["voice_dna"].as_boolean() == True)
                        & ~select(ChannelVoiceReport.id)
                        .where(ChannelVoiceReport.job_id == ChannelParseJob.id)
                        .exists(),
                        (ChannelParseJob.status.in_(["scraping", "storing", "validating"]))
                        & (
                            or_(
                                ChannelParseJob.processing_started_at.is_(None),
                                ChannelParseJob.processing_started_at
                                < datetime.now(UTC) - timedelta(minutes=15),
                            )
                        ),
                    )
                )
            )
        ).all()
        reports = (
            await s.scalars(select(ResearchReport.id).where(ResearchReport.status == "pending"))
        ).all()
    for post_id in ids:
        process_post_task.delay(post_id)
    for job in jobs:
        (
            analyze_channel_voice_dna
            if job.status in {"analyzing", "done"}
            else run_channel_parse_job
        ).delay(job.id)
    for report_id in reports:
        generate_research_report.delay(report_id)


@app.task(name="worker.tasks.poll_unprocessed_batch")
def poll_unprocessed_batch():
    return run_task(recover())


async def priorities():
    from copy import deepcopy

    from worker.priority import compute_priority_score

    async with get_sessionmaker()() as s:
        posts = (await s.scalars(select(Post).order_by(Post.id).with_for_update())).all()
        groups = {}
        for post in posts:
            scope_key = (
                ("team", post.workspace_id)
                if post.workspace_id
                else ("personal", post.owner_user_id)
            )
            for link in post.links:
                groups.setdefault((scope_key, link["normalized_url"]), []).append(post)
        for post in posts:
            post.priority_score = compute_priority_score(1, 1, post.created_at, datetime.now(UTC))
            docs = deepcopy(post.links)
            for d in docs:
                scope_key = (
                    ("team", post.workspace_id)
                    if post.workspace_id
                    else ("personal", post.owner_user_id)
                )
                sources = groups[(scope_key, d["normalized_url"])]
                senders = {p.source.get("sender_id") for p in sources if p.source.get("sender_id")}
                d["priority_score"] = compute_priority_score(
                    len(sources),
                    len(senders),
                    max(p.created_at for p in sources),
                    datetime.now(UTC),
                )
            post.links = docs
        await s.commit()


@app.task(name="worker.tasks.recompute_all_priority_scores")
def recompute_all_priority_scores():
    return run_task(priorities())


@app.task(name="worker.tasks.generate_research_report")
def generate_research_report(report_id: int):
    from worker.research_v2 import process_research

    return run_task(process_research(report_id))


@app.task(name="worker.tasks.run_channel_parse_job")
def run_channel_parse_job(job_id: int):
    from worker.channels_v2 import parse_job

    return run_task(parse_job(job_id))


@app.task(name="worker.tasks.analyze_channel_voice_dna")
def analyze_channel_voice_dna(job_id: int):
    from worker.voice_dna import analyze_voice_dna

    return run_task(analyze_voice_dna(job_id))


async def digests(weekly=False):
    from worker.collections import generate_daily_digest, generate_weekly_digest

    async with get_sessionmaker()() as s:
        users = (await s.scalars(select(User))).all()
    visited = set()
    for user in users:
        if not allowed_id(user.telegram_id):
            continue
        scopes = [Scope(user.id)]
        if user.workspace_id and user.workspace_id not in visited:
            scopes.append(Scope(user.id, user.workspace_id))
            visited.add(user.workspace_id)
        for scope in scopes:
            collection = await (generate_weekly_digest if weekly else generate_daily_digest)(
                scope=scope
            )
            if collection and settings.bot_token and not settings.is_test:
                from aiogram import Bot

                from worker.collections import format_digest_text

                targets = [user.telegram_id]
                if scope.workspace_id:
                    async with get_sessionmaker()() as s:
                        workspace = await s.get(Workspace, scope.workspace_id)
                        targets = [chat["chat_id"] for chat in workspace.chats]
                async with Bot(settings.bot_token) as bot:
                    for chat_id in targets:
                        from shared.text_chunks import text_chunks
                        for chunk in text_chunks(format_digest_text(collection)):
                            await bot.send_message(chat_id, chunk)


@app.task(name="worker.tasks.generate_daily_digest_task")
def generate_daily_digest_task():
    return run_task(digests())


@app.task(name="worker.tasks.generate_weekly_digest_task")
def generate_weekly_digest_task():
    return run_task(digests(True))
