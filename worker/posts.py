"""Single resumable pipeline: claim a post, enrich nested links, then classify it."""

from copy import deepcopy
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from urllib.parse import urlsplit
from uuid import uuid4

from sqlalchemy import select

from db.models import Post
from db.session import get_sessionmaker
from shared.access import Scope
from shared.config import get_settings
from shared.redact import redact_text
from shared.tag_normalizer import normalize_tags
from shared.taxonomy import SEED_TAGS
from worker.embeddings import get_embedding_client
from worker.fetcher import fetch_metadata
from worker.llm import get_llm_client, normalize_area


async def fetch_page(url):
    if get_settings().is_test:
        return SimpleNamespace(
            title=urlsplit(url).hostname,
            description=None,
            raw_text="Local test metadata",
            domain=urlsplit(url).hostname,
            favicon_url=None,
        )
    return await fetch_metadata(url)


async def process_post(post_id: int, *, refresh_titles: bool = False):
    sm = get_sessionmaker()
    token = uuid4().hex
    async with sm() as s:
        post = await s.scalar(
            select(Post).where(Post.id == post_id).with_for_update(skip_locked=True)
        )
        if post is None or (post.status == "done" and not refresh_titles):
            return
        if (
            post.status == "processing"
            and post.processing_started_at
            and post.processing_started_at > datetime.now(UTC) - timedelta(minutes=15)
        ):
            return
        previous_status = post.status
        post.status = "processing"
        post.process_token = token
        post.processing_started_at = datetime.now(UTC)
        original_text, documents = post.text, deepcopy(post.links)
        scoped_posts = (
            await s.scalars(
                select(Post).where(Scope(post.owner_user_id, post.workspace_id).where(Post))
            )
        ).all()
        known_tags = sorted(
            set(SEED_TAGS)
            | {tag for item in scoped_posts for tag in item.tags}
            | {tag for item in scoped_posts for link in item.links for tag in link.get("tags", [])}
        )[:200]
        photo_file_id = post.source.get("photo_file_id") if not post.photo_url else None
        await s.commit()

    if photo_file_id and get_settings().bot_token and not get_settings().is_test:
        from pathlib import Path

        from aiogram import Bot

        try:
            directory = Path("data/post-photos")
            directory.mkdir(parents=True, exist_ok=True)
            filename = f"{post_id}.jpg"
            async with Bot(get_settings().bot_token) as bot:
                await bot.download(photo_file_id, destination=directory / filename)
            async with sm() as s:
                row = await s.scalar(select(Post).where(Post.id == post_id).with_for_update())
                row.photo_url = f"/posts/{post_id}/photo"
                await s.commit()
        except Exception:
            # Keep Telegram's file ID in source so the image can be recovered later.
            pass

    llm = get_llm_client()
    unavailable = set()
    for document in documents:
        if document.get("status") == "done" and not refresh_titles:
            continue
        try:
            meta = await fetch_page(document["url"])
            described = await llm.describe_link(
                url=document["url"],
                title=meta.title,
                og_description=meta.description,
                page_text=meta.raw_text,
                message_text=original_text,
                sender=None,
                known_tags=known_tags,
            )
            update = dict(
                title=(described.title.strip() or meta.title or meta.domain)[:100],
                description=described.description,
                tags=normalize_tags(described.tags, area=described.area),
                area=normalize_area(described.area),
                domain=meta.domain,
                favicon_url=meta.favicon_url,
                status="done",
                error=None,
                usefulness_score=described.usefulness.total,
                usefulness_breakdown=described.usefulness.model_dump(),
                processed_at=datetime.now(UTC).isoformat(),
                embedding=await get_embedding_client().embed(described.description),
            )
        except Exception as exc:
            unavailable.add(document["key"])
            update = {"status": "failed", "error": redact_text(str(exc))[:1000]}
        if refresh_titles:
            update = {"title": update["title"]} if "title" in update else {}
        async with sm() as s:
            post = await s.scalar(select(Post).where(Post.id == post_id).with_for_update())
            if post is None or post.process_token != token:
                return
            current = deepcopy(post.links)
            for item in current:
                if item["key"] == document["key"]:
                    # Do not overwrite concurrent manual edits to descriptive fields.
                    for key, val in update.items():
                        if key not in item.get("manual_fields", []) and (
                            key not in {"title", "description", "tags", "area"}
                            or item.get(key) == document.get(key)
                        ):
                            item[key] = val
                    item["tags"] = normalize_tags(item.get("tags", []), area=item.get("area"))
            post.links = current
            await s.commit()
        document.update(update)

    error = None
    try:
        link_context = "\n".join(
            f"{d['url']}: {d.get('title') or ''}\n{d.get('description') or ''}"
            for d in documents
        )
        classification = await llm.classify_post(
            text=original_text + "\n<link_context>\n" + link_context + "\n</link_context>", model=get_settings().openai_model_mini, known_tags=known_tags
        )
        embedding = await get_embedding_client().embed(original_text + " " + classification.summary)
    except Exception as exc:
        error = redact_text(str(exc))[:1000]
    async with sm() as s:
        post = await s.scalar(select(Post).where(Post.id == post_id).with_for_update())
        if post is None or post.process_token != token:
            return
        if not error:
            post.title = (classification.title.strip() or classification.summary.strip() or "Saved post")[:100]
            current = deepcopy(post.links)
            for item in current:
                if (item.get("status") == "failed" or item["key"] in unavailable) and "title" not in item.get("manual_fields", []):
                    item["title"] = post.title or classification.title or "Saved post"
            post.links = current
            if not refresh_titles:
                post.summary = classification.summary
            if not refresh_titles:
                post.area = normalize_area(classification.area)
            if not refresh_titles:
                post.tags = normalize_tags(classification.tags, area=post.area)
            else:
                post.tags = normalize_tags(post.tags, area=post.area)
            if not refresh_titles:
                post.embedding = embedding
        failed = sum(d["status"] != "done" for d in post.links)
        post.status = previous_status if refresh_titles else "partial" if failed and not error else "failed" if error else "done"
        if not refresh_titles:
            post.error_message = error
        post.processed_at = datetime.now(UTC)
        post.process_token = None
        await s.commit()
        source = post.source
        status = post.status
    # A single reply after processing; test environment never calls real Telegram.
    if (
        source.get("source_type") == "direct"
        and not refresh_titles
        and get_settings().bot_token
        and not get_settings().is_test
    ):
        from aiogram import Bot

        async with Bot(get_settings().bot_token) as bot:
            await bot.send_message(source["chat_id"], f"Post #{post_id}: {status}")
