"""Hourly channel updates, stored only in channel parse jobs."""

import logging
from dataclasses import asdict
from datetime import UTC, datetime

from sqlalchemy import select, text

from db.models import ChannelParseJob, ChannelWatch, User
from db.session import get_sessionmaker
from shared.access import Scope, allowed_id
from shared.config import get_settings
from shared.documents import ChannelPost
from worker.channel_scraper import scrape_channel_posts

log = logging.getLogger(__name__)


def new_documents(publications, known_ids):
    documents = {}
    for publication in publications:
        values = asdict(publication)
        values["reactions_json"] = values.pop("reactions")
        document = ChannelPost.model_validate(values).model_dump(mode="json")
        if document["message_id"] not in known_ids:
            documents[document["message_id"]] = document
    return sorted(documents.values(), key=lambda p: p["message_id"], reverse=True)


async def check_watch(watch_id):
    settings = get_settings()
    async with get_sessionmaker()() as session:
        # The row lock prevents overlapping checks and coordinates with Unwatch.
        watch = await session.scalar(
            select(ChannelWatch).where(ChannelWatch.id == watch_id)
            .with_for_update(skip_locked=True)
        )
        if watch is None:
            return
        user = await session.get(User, watch.user_id)
        if not user or not allowed_id(user.telegram_id):
            return
        scope = Scope(user.id, user.workspace_id)
        lock_key = f"channel-watch:{scope.workspace_id or 'personal-' + str(user.id)}:{watch.channel_username.lower()}"
        locked = await session.scalar(text(
            "SELECT pg_try_advisory_xact_lock(hashtextextended(:key, 0))"
        ), {"key": lock_key})
        if not locked:
            return
        jobs = list((await session.scalars(select(ChannelParseJob).where(
            scope.where(ChannelParseJob),
            ChannelParseJob.channel_username == watch.channel_username,
        ).order_by(ChannelParseJob.id.desc()))).all())
        previous = next((j for j in jobs if j.params_json.get("watch_id") == watch.id), None)
        known = {p["message_id"] for j in jobs for p in j.posts}
        cursor = previous.params_json.get("last_message_id", 0) if previous else max(known, default=0)
        # First check seeds up to 50 recent posts; subsequent checks stop at the cursor.
        publications = await scrape_channel_posts(
            watch.channel_username, limit=1000 if cursor else 50,
            skip_forwards=False, after_message_id=cursor,
        )
        if cursor and len(publications) >= 1000:
            raise RuntimeError("More than 1000 new channel posts; manual catch-up required")
        documents = new_documents(publications, known)
        checkpoint = max([cursor, *(p.message_id for p in publications)])
        params = dict(
            watch_id=watch.id, voice_dna=False, last_message_id=checkpoint,
            last_checked_at=datetime.now(UTC).isoformat(),
        )
        if not documents and previous:
            previous.params_json = {**previous.params_json, **params}
            await session.commit()
            return
        job = ChannelParseJob(
            **scope.values(), requested_by_user_id=user.id,
            channel_username=watch.channel_username,
            channel_title=watch.channel_username,
            params_json=params, posts=documents, status="done",
            posts_count=len(documents), progress_current=len(documents),
            progress_total=len(documents), finished_at=datetime.now(UTC),
        )
        dates = [p["published_at"][:10] for p in documents if p.get("published_at")]
        job.date_range_from = min(dates) if dates else None
        job.date_range_to = max(dates) if dates else None
        session.add(job)
        await session.commit()
        target, notify, username, job_id = (
            user.telegram_id, watch.notify_on_new_report, watch.channel_username, job.id
        )
    if documents and notify and settings.bot_token and not settings.is_test:
        from aiogram import Bot

        async with Bot(settings.bot_token) as bot:
            await bot.send_message(
                target,
                f"@{username}: {len(documents)} new posts saved in Channels.\n"
                f"{settings.dashboard_url.rstrip('/')}/channels/parse/{job_id}/results",
                disable_web_page_preview=True,
            )


async def check_watches():
    async with get_sessionmaker()() as session:
        ids = list((await session.scalars(select(ChannelWatch.id))).all())
    for watch_id in ids:
        try:
            await check_watch(watch_id)
        except Exception:
            log.exception("Channel watch %s check failed; checkpoint retained", watch_id)
