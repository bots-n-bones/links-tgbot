from bot.extractors import extract_urls, rich_message_data
from bot.post_capture import build_post_payload, is_public_channel_forward
from copy import deepcopy
from sqlalchemy import select
from db.models import Post
from db.repository import create_post, documents_for_urls
from db.session import get_sessionmaker


def entities_to_json(entities):
    return [
        {"type": e.type, "offset": e.offset, "length": e.length, "url": getattr(e, "url", None)}
        for e in entities or []
    ]


async def save_message(message, scope, *, edited=False, require_links=False):
    from worker.tasks import process_post_task

    urls = extract_urls(message)
    if require_links and not urls:
        # Keep edits to previously captured posts, but never create a linkless post.
        async with get_sessionmaker()() as session:
            existing = await session.scalar(select(Post.id).where(
                scope.where(Post), Post.chat_id == message.chat.id,
                Post.message_id == message.message_id,
            )) if edited else None
        if existing is None:
            return None, False
    payload = build_post_payload(message, urls)
    source = {
        k: payload[k]
        for k in [
            "chat_id",
            "message_id",
            "chat_title",
            "sender_id",
            "sender_name",
            "photo_file_id",
        ]
    }
    origin_date = getattr(message.forward_origin, "date", None) if message.forward_origin else None
    if rich_message_data(message):
        source["rich_message"] = rich_message_data(message)
    source["published_at"] = origin_date or getattr(message, "date", None)
    source["source_type"] = "group" if message.chat.type in {"group", "supergroup"} else "direct"
    if message.reply_to_message:
        source["reply_to_text"] = message.reply_to_message.text or message.reply_to_message.caption
    if message.forward_origin:
        source["forwarded_from"] = str(
            getattr(message.forward_origin, "chat", None) or message.forward_origin.type
        )
    async with get_sessionmaker()() as s:
        post, is_new = await create_post(
            s,
            scope,
            text=payload["text"] or "",
            source=source,
            urls=urls,
            entities_json=entities_to_json(message.entities or message.caption_entities),
            post_url=(
                payload["post_url"]
                if message.chat.type != "private" or is_public_channel_forward(message)
                else None
            ),
        )
        if edited and not is_new:
            post = await s.scalar(
                select(Post).where(Post.id == post.id, scope.where(Post)).with_for_update()
            )
            old = {link["normalized_url"]: link for link in post.links}
            links = documents_for_urls(urls)
            for item in links:
                previous = old.get(item["normalized_url"])
                if previous:
                    item.update(deepcopy(previous))
            post.source = {**post.source, "rich_message": rich_message_data(message)}
            post.text = payload["text"] or ""
            post.entities_json = entities_to_json(message.entities or message.caption_entities)
            post.links = links
            post.status = "pending"
            post.process_token = None
            post.processing_started_at = None
            post.error_message = None
            await s.commit()
    if is_new or edited:
        process_post_task.delay(post.id)
    return post, is_new
