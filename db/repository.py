"""Scoped post storage and a deduplicated projection of embedded links."""

from copy import deepcopy
from dataclasses import dataclass, field
from types import SimpleNamespace

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from db.models import Post
from shared.access import Scope
from shared.documents import LinkDocument, SourceDocument
from shared.tag_normalizer import normalize_tags
from shared.taxonomy import matches_query, normalize_area
from shared.url_normalizer import normalize_url


def documents_for_urls(urls: list[str]):
    seen = set()
    result = []
    for url in urls:
        url = url.strip()
        if "://" not in url:
            url = "https://" + url
        normalized = normalize_url(url)
        if normalized not in seen:
            document = LinkDocument(url=url, normalized_url=normalized)
            result.append(document.model_dump(mode="json"))
            seen.add(normalized)
    return result


async def create_post(
    session,
    scope: Scope,
    *,
    text: str,
    source: dict,
    urls: list[str],
    entities_json=None,
    post_url=None,
    photo_url=None,
):
    source = SourceDocument.model_validate(source).model_dump(mode="json")
    documents = documents_for_urls(urls)
    for document in documents:
        prior = await session.scalar(
            select(Post)
            .where(
                scope.where(Post),
                Post.links.contains([{"normalized_url": document["normalized_url"]}]),
            )
            .order_by(Post.created_at.desc())
            .limit(1)
        )
        if prior:
            previous = next(
                d for d in prior.links if d["normalized_url"] == document["normalized_url"]
            )
            document.update(
                {
                    k: deepcopy(v)
                    for k, v in previous.items()
                    if k not in {"key", "url", "normalized_url"}
                }
            )
            if document["status"] != "done":
                document["status"] = "pending"
                document["error"] = None
    values = dict(
        **scope.values(),
        text=text,
        source=source,
        links=documents,
        chat_id=source.get("chat_id"),
        message_id=source.get("message_id"),
        entities_json=entities_json or [],
        post_url=post_url,
        photo_url=photo_url,
    )
    result = await session.execute(
        insert(Post).values(**values).on_conflict_do_nothing().returning(Post)
    )
    post = result.scalar_one_or_none()
    if post:
        await session.commit()
        return post, True
    post = await session.scalar(
        select(Post).where(
            scope.where(Post),
            Post.chat_id == values["chat_id"],
            Post.message_id == values["message_id"],
        )
    )
    await session.commit()
    return post, False


async def list_posts(session, scope: Scope, *, q="", tag=None, area=None, include_hidden=False):
    query = select(Post).where(scope.where(Post))
    if not include_hidden:
        query = query.where(Post.is_hidden.is_(False))
    if tag:
        query = query.where(Post.tags.contains(normalize_tags(tag.split(","), limit=None)))
    if area:
        query = query.where(Post.area == normalize_area(area))
    rows = list(
        (await session.scalars(query.order_by(Post.created_at.desc(), Post.id.desc()))).all()
    )
    if q:
        rows = [
            p
            for p in rows
            if matches_query(
                q,
                " ".join(
                    [
                        p.text,
                        p.summary or "",
                        " ".join(p.tags or []),
                        " ".join(
                            str(v)
                            for link in p.links
                            for k, v in link.items()
                            if k in {"url", "title", "description", "tags"}
                        ),
                    ]
                ),
            )
        ]
    return rows


@dataclass
class LinkView:
    post_id: int
    link_key: str
    document: dict
    sources: list = field(default_factory=list)

    def __getattr__(self, key):
        return self.document.get(key)

    @property
    def id(self):
        return f"{self.post_id}/{self.link_key}"

    @property
    def source_count(self):
        return len(self.sources)

    @property
    def unique_senders(self):
        return len({s["sender_id"] for s in self.sources if s.get("sender_id") is not None})


async def query_links(
    session,
    *,
    scope: Scope,
    q="",
    tag=None,
    area=None,
    source_type=None,
    chat=None,
    sort="date",
    page=1,
    page_size=30,
):
    grouped = {}
    for post in await list_posts(session, scope):
        for document in post.links or []:
            if document.get("is_hidden"):
                continue
            normalized = document["normalized_url"]
            view = grouped.setdefault(
                normalized, LinkView(post.id, document["key"], deepcopy(document))
            )
            view.sources.append(
                dict(
                    **post.source,
                    post_id=post.id,
                    text=post.text,
                    created_at=post.created_at.isoformat(),
                )
            )
    items = list(grouped.values())
    if q:
        items = [
            v
            for v in items
            if matches_query(
                q,
                " ".join(
                    [
                        v.url,
                        v.title or "",
                        v.description or "",
                        " ".join(v.tags or []),
                        " ".join(s["text"] for s in v.sources),
                    ]
                ),
            )
        ]
    if tag:
        selected_tags = set(normalize_tags(tag.split(","), limit=None))
        items = [v for v in items if selected_tags.issubset(set(v.tags or []))]
    if area:
        items = [v for v in items if v.area == normalize_area(area)]
    if source_type:
        items = [v for v in items if any(s.get("source_type") == source_type for s in v.sources)]
    if chat:
        items = [v for v in items if any(s.get("chat_title") == chat for s in v.sources)]
    if sort == "priority":
        items.sort(
            key=lambda v: (
                {"high": 2, "normal": 1, "low": 0}.get(v.manual_priority, 1),
                v.priority_score or 0,
            ),
            reverse=True,
        )
    count = len(items)
    offset = (max(1, page) - 1) * page_size
    return SimpleNamespace(items=items[offset : offset + page_size], total=count)


async def update_link(session, scope: Scope, post_id: int, link_key: str, changes: dict):
    target = await session.scalar(select(Post).where(Post.id == post_id, scope.where(Post)))
    if target is None:
        raise LookupError("Post not found")
    link = next((x for x in target.links if x["key"] == link_key), None)
    if link is None:
        raise LookupError("Link not found")
    normalized = link["normalized_url"]
    # Lock in a consistent order so simultaneous group edits cannot deadlock.
    rows = (
        await session.scalars(
            select(Post)
            .where(scope.where(Post))
            .order_by(Post.id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
    ).all()
    for row in rows:
        documents = deepcopy(row.links)
        changed = False
        for item in documents:
            if item["normalized_url"] == normalized:
                item.update(changes)
                item["manual_fields"] = sorted(
                    set(item.get("manual_fields", []))
                    | (set(changes) & {"title", "description", "tags", "area"})
                )
                if "area" in changes:
                    item["area"] = normalize_area(item["area"])
                if "tags" in changes or "area" in changes:
                    item["tags"] = normalize_tags(item.get("tags", []), area=item.get("area"))
                LinkDocument.model_validate(item)
                changed = True
        if changed:
            row.links = documents
    await session.commit()


def serialize_post(post):
    return {
        column.name: getattr(post, column.name)
        for column in Post.__table__.columns
        if column.name not in {"embedding", "process_token"}
    }
