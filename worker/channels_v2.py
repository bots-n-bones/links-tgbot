"""Channel parsing stores typed publication documents inside the job."""

from dataclasses import asdict
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select

from db.models import ChannelParseJob
from db.session import get_sessionmaker
from shared.config import get_settings
from shared.documents import ChannelPost
from shared.redact import redact_text
from worker.channel_scraper import scrape_channel_posts, validate_channel


async def parse_job(job_id):
    sm = get_sessionmaker()
    async with sm() as s:
        job = await s.scalar(
            select(ChannelParseJob).where(ChannelParseJob.id == job_id).with_for_update()
        )
        if not job or job.status in {"done", "analyzing"}:
            return
        if job.processing_started_at and job.processing_started_at > datetime.now(UTC) - timedelta(
            minutes=15
        ):
            return
        job.processing_started_at = datetime.now(UTC)
        job.status = "scraping"
        username, params = job.channel_username, job.params_json
        await s.commit()
    try:
        if get_settings().is_test:
            documents = [
                ChannelPost(
                    message_id=i,
                    post_url=f"https://t.me/{username}/{i}",
                    text=f"Local channel example {i}. Useful tools for design and AI.",
                    published_at=datetime.now(UTC),
                    views=100 + i,
                    word_count=12,
                ).model_dump(mode="json")
                for i in range(1, min(params.get("post_limit", 50), 3) + 1)
            ]
            title, meta = username, {}
        else:
            preview = await validate_channel(username)
            title, meta = preview.title, {
                "avatar_url": preview.avatar_url,
                "subscribers": preview.subscribers,
            }

            async def progress(current, total):
                async with sm() as s:
                    row = await s.get(ChannelParseJob, job_id)
                    row.progress_current, row.progress_total = current, total
                    await s.commit()

            posts = await scrape_channel_posts(
                username,
                limit=params.get("post_limit", 50),
                date_from=(
                    date.fromisoformat(params["date_from"]) if params.get("date_from") else None
                ),
                date_to=date.fromisoformat(params["date_to"]) if params.get("date_to") else None,
                skip_forwards=params.get("skip_forwards", True),
                min_text_length=params.get("min_text_length", 0),
                text_only=params.get("text_only", False),
                on_progress=progress,
            )
            documents = []
            for post in posts:
                values = asdict(post)
                values["reactions_json"] = values.pop("reactions")
                documents.append(ChannelPost.model_validate(values).model_dump(mode="json"))
        if params.get("only_links"):
            documents = [p for p in documents if p["urls_in_post"]]
        async with sm() as s:
            job = await s.scalar(
                select(ChannelParseJob).where(ChannelParseJob.id == job_id).with_for_update()
            )
            job.posts = documents
            job.channel_title, job.channel_meta_json = title, meta
            job.posts_count = job.progress_current = len(documents)
            job.progress_total = len(documents)
            views = [p["views"] for p in documents if p["views"] is not None]
            job.avg_views = int(sum(views) / len(views)) if views else None
            dates = [p["published_at"][:10] for p in documents if p["published_at"]]
            job.date_range_from = min(dates) if dates else None
            job.date_range_to = max(dates) if dates else None
            job.status = "done"
            job.error_message = None
            job.finished_at = datetime.now(UTC)
            job.processing_started_at = None
            await s.commit()
        if params.get("voice_dna", True) and documents:
            from worker.voice_dna import analyze_voice_dna

            await analyze_voice_dna(job_id)
    except Exception as exc:
        async with sm() as s:
            job = await s.get(ChannelParseJob, job_id)
            job.status = "failed"
            job.error_message = redact_text(str(exc))[:1000]
            job.processing_started_at = None
            await s.commit()
