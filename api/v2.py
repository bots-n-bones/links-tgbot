"""HTTP contracts and pages for the nine-table model."""

from datetime import UTC, datetime
from types import SimpleNamespace

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert

from api.deps import get_scope, require_user
from db.models import (
    ChannelParseJob,
    ChannelVoiceReport,
    ChannelWatch,
    Collection,
    Post,
    ResearchReport,
    User,
    Workspace,
)
from db.repository import create_post, list_posts, query_links, serialize_post, update_link
from db.session import get_sessionmaker
from shared.access import allowed_id
from shared.config import get_settings
from shared.documents import ChannelPost, WorkspaceChatDocument
from shared.tag_normalizer import normalize_tags
from worker.channel_scraper import normalize_channel_username

router = APIRouter()


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PostIn(Input):
    text: str = Field(min_length=1, max_length=100000)


class PostEdit(Input):
    title: str | None = Field(default=None, max_length=100)
    summary: str | None = None
    tags: list[str] | None = None
    area: str | None = None
    is_hidden: bool | None = None


class LinkEdit(Input):
    title: str | None = None
    description: str | None = None
    tags: list[str] | None = None
    area: str | None = None
    manual_priority: str | None = Field(default=None, pattern="^(low|normal|high)$")
    is_tested: bool | None = None
    is_hidden: bool | None = None


class ScopeIn(Input):
    scope: str = Field(pattern="^(personal|team)$")


class WorkspaceIn(Input):
    name: str = Field(min_length=1, max_length=200)


class MemberIn(Input):
    telegram_id: int = Field(gt=0)


class ChatIn(Input):
    chat_id: int
    title: str | None = None


class AskIn(Input):
    question: str = Field(min_length=1, max_length=8000)


class ChannelIn(Input):
    channel_username: str
    post_limit: int = Field(default=50, ge=1)
    date_from: str | None = None
    date_to: str | None = None
    skip_forwards: bool = True
    min_text_length: int = Field(default=0, ge=0)
    text_only: bool = False
    only_links: bool = False
    voice_dna: bool = True


async def scoped_row(session, model, record_id, scope, lock=False):
    query = select(model).where(model.id == record_id, scope.where(model))
    if lock:
        query = query.with_for_update()
    row = await session.scalar(query)
    if row is None:
        raise HTTPException(404, "Not found")
    return row


def row_json(row):
    result = {c.name: getattr(row, c.name) for c in row.__table__.columns}
    if isinstance(row, ChannelParseJob):
        result["median_views"] = row.median_views
    return result


def link_json(link):
    d = dict(link.document)
    d.pop("embedding", None)
    return dict(
        **d,
        post_id=link.post_id,
        link_key=link.link_key,
        sources=link.sources,
        source_count=link.source_count,
        unique_senders=link.unique_senders,
    )


@router.post("/api/scope")
async def select_scope(request: Request, body: ScopeIn, user=Depends(require_user)):
    if body.scope == "team" and user.workspace_id is None:
        raise HTTPException(403, "No team assigned")
    request.session["scope"] = body.scope
    return {"scope": body.scope}


@router.get("/api/posts")
async def posts_api(
    q: str = "", tag: str | None = None, area: str | None = None, scope=Depends(get_scope)
):
    async with get_sessionmaker()() as s:
        return [serialize_post(p) for p in await list_posts(s, scope, q=q, tag=tag, area=area)]


@router.post("/api/posts", status_code=201)
async def add_post(body: PostIn, scope=Depends(get_scope), user=Depends(require_user)):
    from bot.extractors import extract_urls
    from worker.tasks import process_post_task

    urls = extract_urls(SimpleNamespace(text=body.text))
    async with get_sessionmaker()() as s:
        post, _ = await create_post(
            s,
            scope,
            text=body.text,
            urls=urls,
            source={
                "source_type": "manual",
                "sender_id": user.telegram_id,
                "sender_name": user.full_name,
            },
        )
        result = serialize_post(post)
    try:
        # The post is already committed. A broker outage must not turn a saved
        # material into a failed HTTP action; the recovery task queues pending posts.
        process_post_task.apply_async(args=[post.id], retry=False)
    except Exception:
        import logging
        logging.getLogger(__name__).exception("Post %s saved; enqueue deferred to recovery", post.id)
    return result


@router.patch("/api/posts/{post_id}")
async def edit_post(post_id: int, body: PostEdit, scope=Depends(get_scope)):
    changes = body.model_dump(exclude_none=True)
    async with get_sessionmaker()() as s:
        p = await scoped_row(s, Post, post_id, scope, lock=True)
        from shared.taxonomy import normalize_area

        if "area" in changes:
            changes["area"] = normalize_area(changes["area"])
        if "tags" in changes or "area" in changes:
            changes["tags"] = normalize_tags(
                changes.get("tags", p.tags), area=changes.get("area", p.area)
            )
        for k, v in changes.items():
            setattr(p, k, v)
        await s.commit()
        return serialize_post(p)


@router.post("/api/posts/{post_id}/retry", status_code=202)
async def retry_post(post_id: int, scope=Depends(get_scope)):
    from worker.tasks import process_post_task

    async with get_sessionmaker()() as s:
        p = await scoped_row(s, Post, post_id, scope, lock=True)
        if p.status == "processing":
            raise HTTPException(409, "Processing")
        if p.status == "done":
            return {"status": "done"}
        p.status = "pending"
        await s.commit()
    process_post_task.delay(post_id)
    return {"status": "pending"}


@router.get("/api/links")
async def links_api(
    q: str = "",
    tag: str | None = None,
    area: str | None = None,
    chat: str | None = None,
    source_type: str | None = None,
    sort: str = "date",
    page: int = 1,
    scope=Depends(get_scope),
):
    async with get_sessionmaker()() as s:
        result = await query_links(
            s,
            scope=scope,
            q=q,
            tag=tag,
            area=area,
            chat=chat,
            source_type=source_type,
            sort=sort,
            page=page,
        )
    return {"items": [link_json(x) for x in result.items], "total": result.total}


@router.patch("/api/links/{post_id}/{link_key}")
async def edit_link(post_id: int, link_key: str, body: LinkEdit, scope=Depends(get_scope)):
    async with get_sessionmaker()() as s:
        try:
            await update_link(s, scope, post_id, link_key, body.model_dump(exclude_none=True))
        except LookupError:
            raise HTTPException(404, "Link not found") from None
    return {"ok": True}


@router.get("/links/{post_id}/{link_key}/visit")
async def visit(post_id: int, link_key: str, scope=Depends(get_scope)):
    async with get_sessionmaker()() as s:
        post = await scoped_row(s, Post, post_id, scope, lock=True)
        links = [dict(x) for x in post.links]
        link = next((x for x in links if x["key"] == link_key), None)
        if not link:
            raise HTTPException(404, "Link not found")
        link["click_count"] = link.get("click_count", 0) + 1
        post.links = links
        await s.commit()
        return RedirectResponse(link["url"], status_code=303)


@router.post("/api/links/{post_id}/{link_key}/research", status_code=202)
async def start_research(post_id: int, link_key: str, scope=Depends(get_scope)):
    from worker.tasks import generate_research_report

    async with get_sessionmaker()() as s:
        post = await scoped_row(s, Post, post_id, scope)
        if not any(x["key"] == link_key for x in post.links):
            raise HTTPException(404, "Link not found")
        report = await s.scalar(
            select(ResearchReport).where(
                ResearchReport.post_id == post_id, ResearchReport.link_key == link_key
            )
        )
        if not report:
            await s.execute(
                insert(ResearchReport)
                .values(**scope.values(), post_id=post_id, link_key=link_key)
                .on_conflict_do_nothing(index_elements=["post_id", "link_key"])
            )
            await s.commit()
            report = await s.scalar(
                select(ResearchReport).where(
                    ResearchReport.post_id == post_id, ResearchReport.link_key == link_key
                )
            )
        if report.status == "failed":
            report.status = "pending"
            report.error_message = None
            await s.commit()
        report_id = report.id
    generate_research_report.delay(report_id)
    return {"id": report_id, "status": report.status}


@router.get("/api/research/{report_id}")
async def research_status(report_id: int, scope=Depends(get_scope)):
    async with get_sessionmaker()() as s:
        return row_json(await scoped_row(s, ResearchReport, report_id, scope))


@router.get("/research/{report_id}/download")
async def research_download(report_id: int, scope=Depends(get_scope)):
    async with get_sessionmaker()() as s:
        r = await scoped_row(s, ResearchReport, report_id, scope)
    return download(r.report_md, f"research-{report_id}.md")


@router.post("/api/ask")
async def ask(body: AskIn, scope=Depends(get_scope), user=Depends(require_user)):
    from dataclasses import asdict

    from worker.rag import answer_question

    return asdict(await answer_question(body.question, scope=scope, user_id=user.id))


@router.get("/api/stats")
async def stats(scope=Depends(get_scope)):
    from shared.statistics import database_stats
    async with get_sessionmaker()() as session:
        return await database_stats(session, scope)


@router.get("/api/workspace")
async def workspace_details(user=Depends(require_user)):
    async with get_sessionmaker()() as s:
        w = await s.get(Workspace, user.workspace_id) if user.workspace_id else None
        members = (
            (await s.scalars(select(User).where(User.workspace_id == user.workspace_id))).all()
            if w
            else []
        )
    return {
        "workspace": row_json(w) if w else None,
        "members": [
            {"id": m.id, "telegram_id": m.telegram_id, "full_name": m.full_name, "role": m.role}
            for m in members
        ],
    }


@router.post("/api/workspace")
async def workspace_update(body: WorkspaceIn, user=Depends(require_user)):
    if not body.name.strip():
        raise HTTPException(422, "Name required")
    async with get_sessionmaker()() as s:
        current = await s.scalar(select(User).where(User.id == user.id).with_for_update())
        if current.workspace_id:
            if current.role != "owner":
                raise HTTPException(403, "Only owner can edit team")
            w = await s.get(Workspace, current.workspace_id)
            w.name = body.name.strip()
        else:
            w = Workspace(name=body.name.strip())
            s.add(w)
            await s.flush()
            current.workspace_id = w.id
            current.role = "owner"
            current.joined_at = datetime.now(UTC)
        await s.commit()
        return row_json(w)


@router.post("/api/workspace/members")
async def add_member(body: MemberIn, user=Depends(require_user)):
    async with get_sessionmaker()() as s:
        owner = await s.get(User, user.id)
        if not owner.workspace_id or owner.role != "owner":
            raise HTTPException(403, "Owner required")
        target = await s.scalar(
            select(User).where(User.telegram_id == body.telegram_id).with_for_update()
        )
        if not target:
            raise HTTPException(404, "User must log in first")
        if not allowed_id(target.telegram_id):
            raise HTTPException(403, "User is not allowed")
        if target.workspace_id and target.workspace_id != owner.workspace_id:
            raise HTTPException(409, "User belongs to another team")
        if target.workspace_id is None:
            target.workspace_id = owner.workspace_id
            target.role = "member"
            target.joined_at = datetime.now(UTC)
        await s.commit()
        return {"id": target.id, "workspace_id": target.workspace_id, "role": target.role}


@router.post("/api/workspace/chats")
async def register_chat(body: ChatIn, user=Depends(require_user)):
    if body.chat_id >= 0:
        raise HTTPException(422, "Telegram group ID must be negative")
    async with get_sessionmaker()() as s:
        # Global transaction lock prevents concurrent registration in different teams.
        await s.execute(text("SELECT pg_advisory_xact_lock(91827)"))
        owner = await s.get(User, user.id)
        if not owner.workspace_id or owner.role != "owner":
            raise HTTPException(403, "Owner required")
        workspaces = (
            await s.scalars(select(Workspace).order_by(Workspace.id).with_for_update())
        ).all()
        if any(
            w.id != owner.workspace_id and any(c["chat_id"] == body.chat_id for c in w.chats)
            for w in workspaces
        ):
            raise HTTPException(409, "Chat is already connected to another team")
        w = next(w for w in workspaces if w.id == owner.workspace_id)
        w.chats = [c for c in w.chats if c["chat_id"] != body.chat_id] + [
            WorkspaceChatDocument(
                chat_id=body.chat_id, title=body.title, added_at=datetime.now(UTC)
            ).model_dump(mode="json")
        ]
        await s.commit()
        return {"chats": w.chats}


@router.api_route("/api/account/invites", methods=["GET", "POST", "DELETE"])
@router.api_route("/api/account/invites/{path:path}", methods=["GET", "POST", "DELETE"])
@router.api_route("/api/invites/{path:path}", methods=["GET", "POST", "DELETE"])
@router.api_route("/api/invites", methods=["GET", "POST", "DELETE"])
async def removed_invites():
    raise HTTPException(410, "Invitations removed. Owner adds an existing allowed Telegram user.")


@router.get("/api/digest")
async def digest_list(scope=Depends(get_scope)):
    async with get_sessionmaker()() as s:
        return [
            row_json(r)
            for r in (
                await s.scalars(
                    select(Collection)
                    .where(scope.where(Collection), Collection.theme != "manual")
                    .order_by(Collection.created_at.desc())
                )
            ).all()
        ]


@router.post("/api/digest/{kind}")
async def digest_generate(kind: str, scope=Depends(get_scope)):
    from worker.collections import generate_daily_digest, generate_weekly_digest

    if kind not in {"daily", "weekly"}:
        raise HTTPException(422, "daily or weekly required")
    result = await (generate_weekly_digest if kind == "weekly" else generate_daily_digest)(
        scope=scope
    )
    return (
        row_json(result)
        if result
        else {
            "status": "empty",
            "message": "No articles with verified publication dates were found for this period, or the selected database has no saved links. Add relevant materials to guide future digests.",
        }
    )


@router.post("/api/channels/parse", status_code=202)
async def channel_create(body: ChannelIn, scope=Depends(get_scope), user=Depends(require_user)):
    from datetime import date

    from worker.tasks import run_channel_parse_job

    username = normalize_channel_username(body.channel_username)
    if not username:
        raise HTTPException(422, "Invalid public channel")
    if body.post_limit > get_settings().channel_parse_max_posts:
        raise HTTPException(422, "Post limit exceeded")
    try:
        start = date.fromisoformat(body.date_from) if body.date_from else None
        end = date.fromisoformat(body.date_to) if body.date_to else None
        if start and end and start > end:
            raise ValueError()
    except ValueError:
        raise HTTPException(422, "Invalid date range") from None
    async with get_sessionmaker()() as s:
        job = ChannelParseJob(
            **scope.values(),
            requested_by_user_id=user.id,
            channel_username=username,
            params_json=body.model_dump(),
            progress_total=body.post_limit,
        )
        s.add(job)
        await s.commit()
        result = row_json(job)
    run_channel_parse_job.delay(job.id)
    return result


@router.get("/api/channels")
async def channels_list(scope=Depends(get_scope)):
    async with get_sessionmaker()() as s:
        return [
            row_json(j)
            for j in (
                await s.scalars(
                    select(ChannelParseJob)
                    .where(scope.where(ChannelParseJob))
                    .order_by(ChannelParseJob.created_at.desc())
                )
            ).all()
        ]


@router.get("/api/channels/parse/{job_id}/status")
async def channels_status(job_id: int, scope=Depends(get_scope)):
    async with get_sessionmaker()() as s:
        job = await scoped_row(s, ChannelParseJob, job_id, scope)
        r = await s.scalar(select(ChannelVoiceReport).where(ChannelVoiceReport.job_id == job_id))
    collection_done = job.status in {"done", "analyzing"}
    return {
        **row_json(job),
        "status": "done" if collection_done else job.status,
        "progress_current": job.posts_count if collection_done else job.progress_current,
        "progress_total": job.posts_count if collection_done else job.progress_total,
        "voice_report_status": (
            r.status
            if r
            else (
                "analyzing"
                if collection_done and job.params_json.get("voice_dna") and job.posts_count
                else None
            )
        ),
        "progress_pct": (
            100
            if collection_done
            else min(100, round(job.progress_current / max(job.progress_total, 1) * 100, 1))
        ),
    }


@router.post("/api/channels/parse/{job_id}/report", status_code=202)
async def channel_analyze(job_id: int, scope=Depends(get_scope)):
    from worker.tasks import analyze_channel_voice_dna

    async with get_sessionmaker()() as s:
        await scoped_row(s, ChannelParseJob, job_id, scope)
    analyze_channel_voice_dna.delay(job_id)
    return {"status": "pending"}


@router.get("/api/account/watchlist")
async def watchlist(user=Depends(require_user)):
    async with get_sessionmaker()() as s:
        return [
            row_json(w)
            for w in (
                await s.scalars(select(ChannelWatch).where(ChannelWatch.user_id == user.id))
            ).all()
        ]


@router.post("/api/account/watchlist")
async def watch_add(body: dict, user=Depends(require_user)):
    username = normalize_channel_username(str(body.get("channel_username", "")))
    if not username:
        raise HTTPException(422, "Invalid channel")
    async with get_sessionmaker()() as s:
        await s.execute(
            insert(ChannelWatch)
            .values(
                user_id=user.id,
                channel_username=username,
                notify_on_new_report=bool(body.get("notify_on_new_report", True)),
            )
            .on_conflict_do_nothing(index_elements=["user_id", "channel_username"])
        )
        await s.commit()
    from worker.tasks import check_watched_channels

    check_watched_channels.delay()
    return {"ok": True}


def download(content, filename, media_type="text/markdown"):
    return Response(
        content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/channels/parse/{job_id}/export/{filename}")
async def channel_export(job_id: int, filename: str, scope=Depends(get_scope)):
    from api.export_channels import channel_posts_to_csv, channel_posts_to_markdown

    async with get_sessionmaker()() as s:
        job = await scoped_row(s, ChannelParseJob, job_id, scope)
        if filename == "report.md":
            report = await s.scalar(
                select(ChannelVoiceReport).where(ChannelVoiceReport.job_id == job_id)
            )
            if not report:
                raise HTTPException(404, "No report")
            return download(report.report_md or "", filename)
    posts = [ChannelPost.model_validate(p) for p in job.posts]
    if filename == "posts.csv":
        return download(channel_posts_to_csv(posts), filename, "text/csv")
    if filename == "posts.md":
        return download(channel_posts_to_markdown(posts), filename)
    raise HTTPException(404, "Unknown export")


@router.get("/export/{filename}")
async def material_export(
    filename: str,
    q: str = "",
    tag: str | None = None,
    area: str | None = None,
    scope=Depends(get_scope),
):
    from api.export import _to_csv

    async with get_sessionmaker()() as s:
        if filename.startswith("posts."):
            rows = [
                {"id": p.id, "text": p.text, "summary": p.summary or "", "tags": ", ".join(p.tags)}
                for p in await list_posts(s, scope, q=q, tag=tag, area=area)
            ]
            columns = ["id", "text", "summary", "tags"]
        elif filename.startswith("links."):
            result = await query_links(s, scope=scope, q=q, tag=tag, area=area, page_size=100000)
            rows = [
                {
                    "url": v.url,
                    "title": v.title or "",
                    "description": v.description or "",
                    "tags": ", ".join(v.tags or []),
                }
                for v in result.items
            ]
            columns = ["url", "title", "description", "tags"]
        else:
            raise HTTPException(404, "Unknown export")
    if filename.endswith(".csv"):
        return download(_to_csv(columns, rows), filename, "text/csv")
    if filename.endswith(".md"):
        return download(
            "\n\n".join("\n".join(f"{k}: {v}" for k, v in r.items()) for r in rows), filename
        )
    raise HTTPException(404, "Unknown export")



class CollectionIn(Input):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=4000)
    post_ids: list[int] = Field(default_factory=list, max_length=500)


@router.get("/api/collections")
async def manual_collections(scope=Depends(get_scope)):
    async with get_sessionmaker()() as session:
        return [
            row_json(c)
            for c in (
                await session.scalars(
                    select(Collection)
                    .where(scope.where(Collection), Collection.theme == "manual")
                    .order_by(Collection.id.desc())
                )
            ).all()
        ]


@router.post("/api/collections", status_code=201)
async def save_collection(body: CollectionIn, scope=Depends(get_scope)):
    async with get_sessionmaker()() as session:
        for post_id in set(body.post_ids):
            await scoped_row(session, Post, post_id, scope)
        now = datetime.now(UTC)
        result = Collection(
            **scope.values(),
            title=body.title,
            summary_md=body.description,
            theme="manual",
            post_ids=sorted(set(body.post_ids)),
            articles=[],
            period_start=now,
            period_end=now,
        )
        session.add(result)
        await session.commit()
        return row_json(result)


@router.patch("/api/collections/{collection_id}")
async def edit_collection(collection_id: int, body: CollectionIn, scope=Depends(get_scope)):
    async with get_sessionmaker()() as session:
        result = await scoped_row(session, Collection, collection_id, scope, lock=True)
        if result.theme != "manual":
            raise HTTPException(409, "Generated digests cannot be edited as collections")
        for post_id in set(body.post_ids):
            await scoped_row(session, Post, post_id, scope)
        result.title, result.summary_md = body.title, body.description
        result.post_ids = sorted(set(body.post_ids))
        await session.commit()
        return row_json(result)


@router.get("/collections/{collection_id}/export/{filename}")
async def collection_export(collection_id: int, filename: str, scope=Depends(get_scope)):
    from api.export import _to_csv

    async with get_sessionmaker()() as session:
        collection = await scoped_row(session, Collection, collection_id, scope)
        if collection.theme != "manual":
            raise HTTPException(404)
        posts = [p for p in await list_posts(session, scope) if p.id in collection.post_ids]
        rows = [
            {
                "id": p.id,
                "text": p.text,
                "summary": p.summary or "",
                "tags": ", ".join(p.tags),
                "source": p.post_url or "",
                "links": "\n".join(link["url"] for link in p.links),
            }
            for p in posts
        ]
    if filename == "posts.csv":
        return download(
            _to_csv(["id", "text", "summary", "tags", "source", "links"], rows),
            f"collection-{collection_id}.csv",
            "text/csv",
        )
    if filename == "posts.md":
        return download(
            f"# {collection.title}\n\n{collection.summary_md}\n\n"
            + "\n\n".join(
                "\n".join(f"{key}: {value}" for key, value in row.items()) for row in rows
            ),
            f"collection-{collection_id}.md",
        )
    raise HTTPException(404)


@router.post("/api/collections/{collection_id}/posts/{post_id}")
async def collection_add_post(collection_id: int, post_id: int, scope=Depends(get_scope)):
    async with get_sessionmaker()() as session:
        collection = await scoped_row(session, Collection, collection_id, scope, lock=True)
        if collection.theme != "manual":
            raise HTTPException(409, "Generated digest is not a manual collection")
        await scoped_row(session, Post, post_id, scope)
        if post_id not in collection.post_ids:
            if len(collection.post_ids) >= 500:
                raise HTTPException(422, "Collection limit is 500 posts")
            collection.post_ids = sorted([*collection.post_ids, post_id])
            await session.commit()
        return row_json(collection)
