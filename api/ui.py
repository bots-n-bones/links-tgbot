"""Original web workflows backed by scoped v2 services."""

from collections import Counter
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace as NS
from urllib.parse import parse_qs, urlencode, urlsplit
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from pydantic import AnyHttpUrl, TypeAdapter, ValidationError
from sqlalchemy import delete, select

from api import v2
from api.deps import get_current_user, get_scope, require_user
from api.presenters import job_view, link_view, post_view, report_view
from api.templates_env import templates
from bot.formatting import render_markdown_links_html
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
from db.repository import list_posts, query_links
from db.session import get_sessionmaker
from shared.config import get_settings
from shared.documents import ChannelPost
from shared.tag_normalizer import normalize_tags
from shared.taxonomy import normalize_area

router = APIRouter()
PAGE_SIZE = 30


def render(request, template, user, scope, **context):
    request.session["display_name"] = (
        user.full_name or user.username or str(user.telegram_id)
    )
    request.session["avatar_url"] = user.avatar_url
    listing_path = "/posts" if request.url.path.startswith("/posts") else "/links"
    current = urlsplit(request.headers.get("HX-Current-URL", ""))
    if current.path in {"/links", "/posts"} and current.netloc == request.url.netloc:
        listing_path = current.path
        params = parse_qs(current.query)
        for key in ("tag", "q", "area", "sort"):
            context.setdefault(key, params.get(key, ["date" if key == "sort" else ""])[0])
    selected_tags = normalize_tags(
        (context.get("tag") or request.query_params.get("tag", "")).split(","), limit=None
    )
    context["selected_tags"] = selected_tags
    context["selected_tags_csv"] = ",".join(selected_tags)

    def tag_url(name):
        chosen = (
            [t for t in selected_tags if t != name]
            if name in selected_tags
            else [*selected_tags, name]
        )
        return (
            listing_path
            + "?"
            + urlencode(
                dict(
                    tag=",".join(chosen),
                    area=context.get("area") or "",
                    sort=context.get("sort", "date"),
                    q=context.get("q", ""),
                )
            )
        )

    context["tag_url"] = tag_url
    return templates.TemplateResponse(
        request, template, dict(user=user, scope=scope, test_mode=get_settings().is_test, **context)
    )


async def materials(scope, kind, q="", tag=None, area=None, sort="date", page=1):
    page = max(1, page)
    area = normalize_area(area) if area else None
    async with get_sessionmaker()() as session:
        if kind == "links":
            all_items = (await query_links(session, scope=scope, page_size=100000)).items
            items = (
                await query_links(
                    session,
                    scope=scope,
                    q=q,
                    tag=tag or None,
                    area=area or None,
                    sort=sort,
                    page_size=100000,
                )
            ).items
            if sort == "usefulness":
                items.sort(key=lambda x: x.usefulness_score or 0, reverse=True)
            converted = [link_view(x) for x in items]
            posts = {p.id: p for p in await list_posts(session, scope)}
            posts_by_link = {x.id: post_view(posts[x.post_id]) for x in items if x.post_id in posts}
        else:
            all_items = await list_posts(session, scope)
            items = await list_posts(session, scope, q=q, tag=tag or None)
            items = [p for p in items if not area or p.area == normalize_area(area)]
            if sort == "priority":
                items.sort(key=lambda p: p.priority_score, reverse=True)
            converted = [post_view(p) for p in items]
            posts_by_link = {}
    return dict(
        **{kind: converted[(page - 1) * PAGE_SIZE : page * PAGE_SIZE]},
        total=len(items),
        page=page,
        page_size=PAGE_SIZE,
        all_tags=Counter(t for x in all_items for t in x.tags or []).most_common(),
        tag=tag,
        area=area,
        sort=sort,
        q=q,
        posts_by_link=posts_by_link,
        last_saved_at=max((p.created_at for p in posts.values()), default=None) if kind == "links" else max((p.created_at for p in all_items), default=None),
    )


@router.get("/")
async def home(request: Request):
    return RedirectResponse("/links" if await get_current_user(request) else "/login", 303)


@router.get("/links")
@router.get("/partials/links")
async def links(
    request: Request,
    q: str = "",
    tag: str | None = None,
    area: str | None = None,
    sort: str = "date",
    page: int = 1,
    scope=Depends(get_scope),
    user=Depends(require_user),
):
    return render(
        request,
        "_links_list.html" if request.url.path.startswith("/partials/") else "index.html",
        user,
        scope,
        **await materials(scope, "links", q, tag, area, sort, page),
    )


@router.get("/posts")
async def posts(
    request: Request,
    q: str = "",
    tag: str | None = None,
    area: str | None = None,
    sort: str = "date",
    page: int = 1,
    scope=Depends(get_scope),
    user=Depends(require_user),
):
    return render(
        request,
        "posts.html",
        user,
        scope,
        **await materials(scope, "posts", q, tag, area, sort, page),
    )


@router.post("/links/add")
@router.post("/posts/add")
async def add_material(request: Request, scope=Depends(get_scope), user=Depends(require_user)):
    form = await request.form()
    text = str(form.get("text") or form.get("url") or "").strip()
    if request.url.path == "/links/add":
        if not text or any(c.isspace() for c in text):
            raise HTTPException(422, "Enter one valid website URL, for example https://example.com")
        candidate = text if "://" in text else "https://" + text
        try:
            url = TypeAdapter(AnyHttpUrl).validate_python(candidate)
            if url.username or url.password:
                raise ValueError("Credentials are not supported")
            text = str(url)
        except (ValidationError, ValueError) as exc:
            raise HTTPException(422, "Enter a valid HTTP or HTTPS website URL") from exc
    try:
        result = await v2.add_post(v2.PostIn(text=text), scope, user)
    except ValidationError as exc:
        raise HTTPException(422, "Enter text or a URL") from exc
    kind = "links" if request.url.path.startswith("/links") else "posts"
    response = render(request, f"_{kind}_list.html", user, scope, **await materials(scope, kind))
    response.headers["HX-Trigger"] = "materialAdded"
    async with get_sessionmaker()() as session:
        latest = await list_posts(session, scope)
    timestamp = max((p.created_at for p in latest), default=None)
    if timestamp:
        response.body += (
            '<p class="card-meta" id="material-last-saved" hx-swap-oob="outerHTML">'
            f'Last saved post (UTC): {timestamp:%d.%m.%Y %H:%M}. '
            'This is the save time, not the publication date.</p>'
        ).encode()
    response.body += (
        f'<p id="add-{kind[:-1]}-status" hx-swap-oob="innerHTML">'
        f'Saved. Processing post #{result["id"]}…</p>'
    ).encode()
    response.headers["content-length"] = str(len(response.body))
    return response


@router.get("/posts/{post_id}")
async def post_detail(
    request: Request, post_id: int, scope=Depends(get_scope), user=Depends(require_user)
):
    async with get_sessionmaker()() as session:
        post = await v2.scoped_row(session, Post, post_id, scope)
    return render(request, "post_detail.html", user, scope, post=post_view(post))


@router.get("/posts/{post_id}/photo")
async def post_photo(post_id: int, scope=Depends(get_scope)):
    async with get_sessionmaker()() as session:
        await v2.scoped_row(session, Post, post_id, scope)
    path = Path("data/post-photos") / f"{post_id}.jpg"
    if not path.is_file():
        raise HTTPException(404, "Photo unavailable")
    return FileResponse(path, media_type="image/jpeg")


async def selected_link(scope, post_id, link_key):
    async with get_sessionmaker()() as session:
        post = await v2.scoped_row(session, Post, post_id, scope)
        document = next((d for d in post.links if d["key"] == link_key), None)
        if not document:
            raise HTTPException(404, "Link not found")
        links = await query_links(session, scope=scope, page_size=100000)
        link = next(
            (x for x in links.items if x.normalized_url == document["normalized_url"]), None
        )
    if not link:
        raise HTTPException(404, "Link hidden or unavailable")
    return link_view(link)


async def research_context(scope, post_id, link_key):
    async with get_sessionmaker()() as session:
        await v2.scoped_row(session, Post, post_id, scope)
        report = await session.scalar(
            select(ResearchReport).where(
                scope.where(ResearchReport),
                ResearchReport.post_id == post_id,
                ResearchReport.link_key == link_key,
            )
        )
    return dict(
        report=report,
        report_html=render_markdown_links_html(report.report_md) if report else "",
        link_id=f"{post_id}/{link_key}",
    )


@router.get("/links/{post_id}/{link_key}")
async def link_detail(
    request: Request,
    post_id: int,
    link_key: str,
    scope=Depends(get_scope),
    user=Depends(require_user),
):
    return render(
        request,
        "link.html",
        user,
        scope,
        link=await selected_link(scope, post_id, link_key),
        **await research_context(scope, post_id, link_key),
    )


@router.get("/links/{post_id}/{link_key}/{fragment}")
async def link_fragment(
    request: Request,
    post_id: int,
    link_key: str,
    fragment: str,
    scope=Depends(get_scope),
    user=Depends(require_user),
):
    if fragment == "visit":
        return await v2.visit(post_id, link_key, scope)
    template = {
        "edit-form": "_link_card_edit.html",
        "card": "_link_card.html",
        "detail-edit-form": "_link_detail_edit.html",
        "detail-view": "_link_detail_view.html",
    }.get(fragment)
    if not template:
        raise HTTPException(404)
    return render(
        request, template, user, scope, link=await selected_link(scope, post_id, link_key)
    )


@router.patch("/ui/links/{post_id}/{link_key}")
@router.patch("/api/links/{post_id}/{link_key}/{action}")
async def edit_link(
    request: Request,
    post_id: int,
    link_key: str,
    action: str = "edit",
    hidden: bool = True,
    scope=Depends(get_scope),
    user=Depends(require_user),
):
    form = await request.form()
    if action == "hide":
        changes = {"is_hidden": hidden}
    elif action == "priority":
        changes = {"manual_priority": str(form.get("priority", "normal"))}
    elif action == "edit":
        changes = {k: str(form[k]) for k in ("title", "description", "area") if k in form}
        if "tags" in form:
            changes["tags"] = str(form["tags"]).split(",")
        if "priority" in form:
            changes.update(manual_priority=str(form["priority"]))
    else:
        raise HTTPException(404)
    try:
        body = v2.LinkEdit(**changes)
    except ValidationError as exc:
        raise HTTPException(422, "Invalid link settings") from exc
    await v2.edit_link(post_id, link_key, body, scope)
    if changes.get("is_hidden"):
        return HTMLResponse("")
    return render(
        request,
        "_link_detail_view.html" if form.get("view") == "detail" else "_link_card.html",
        user,
        scope,
        link=await selected_link(scope, post_id, link_key),
    )


@router.patch("/api/posts/{post_id}/hide")
async def hide_post(post_id: int, hidden: bool = True, scope=Depends(get_scope)):
    await v2.edit_post(post_id, v2.PostEdit(is_hidden=hidden), scope)
    return HTMLResponse("")


@router.post("/ask")
async def ask(request: Request, scope=Depends(get_scope), user=Depends(require_user)):
    question = str((await request.form()).get("question", "")).strip()
    if not question:
        raise HTTPException(422, "Enter a question")
    result = await v2.ask(v2.AskIn(question=question), scope, user)
    return render(
        request,
        "_ask_result.html",
        user,
        scope,
        answer_html=render_markdown_links_html(result["answer"]),
    )


@router.post("/links/{post_id}/{link_key}/research")
@router.get("/links/{post_id}/{link_key}/research/status")
async def research(
    request: Request,
    post_id: int,
    link_key: str,
    scope=Depends(get_scope),
    user=Depends(require_user),
):
    if request.method == "POST":
        await v2.start_research(post_id, link_key, scope)
    return render(
        request,
        "_research_status.html",
        user,
        scope,
        **await research_context(scope, post_id, link_key),
    )


@router.post("/research/{report_id}/add-links")
async def research_add(report_id: int, scope=Depends(get_scope), user=Depends(require_user)):
    async with get_sessionmaker()() as session:
        report = await v2.scoped_row(session, ResearchReport, report_id, scope)
        existing = {
            x.normalized_url
            for x in (await query_links(session, scope=scope, page_size=100000)).items
        }
    from shared.url_normalizer import normalize_url

    added = 0
    for source in report.sources_json:
        url = source.get("url", "")
        if url.startswith(("https://", "http://")) and normalize_url(url) not in existing:
            await v2.add_post(v2.PostIn(text=url), scope, user)
            existing.add(normalize_url(url))
            added += 1
    return HTMLResponse(f"Saved {added} new links.")


@router.get("/digest")
@router.get("/digest/{digest_id}")
async def digest(
    request: Request,
    digest_id: int | None = None,
    scope=Depends(get_scope),
    user=Depends(require_user),
):
    async with get_sessionmaker()() as session:
        items = list(
            (
                await session.scalars(
                    select(Collection)
                    .where(scope.where(Collection), Collection.theme != "manual")
                    .order_by(Collection.created_at.desc(), Collection.id.desc())
                )
            ).all()
        )
    numbers = {item.id: len(items) - i for i, item in enumerate(items)}
    if digest_id is not None:
        item = next((x for x in items if x.id == digest_id), None)
        if item is None:
            raise HTTPException(404)
        return render(
            request,
            "digest_detail.html",
            user,
            scope,
            collection=item,
            issue_no=numbers[item.id],
            total=len(items),
            back_href="/digest",
            published_msk=item.created_at.astimezone(ZoneInfo("Europe/Moscow")).strftime(
                "%d %b %Y %H:%M"
            ),
        )
    return render(
        request,
        "digest.html",
        user,
        scope,
        total=len(items),
        latest=items[0] if items else None,
        past=items[1:],
        issue_numbers=numbers,
        schedule_note="Daily and weekly digests for the selected database.",
        is_today_msk=lambda dt: dt.astimezone(ZoneInfo("Europe/Moscow")).date()
        == datetime.now(ZoneInfo("Europe/Moscow")).date(),
    )


@router.post("/digest/generate/{kind}")
async def generate_digest(
    request: Request, kind: str, scope=Depends(get_scope), user=Depends(require_user)
):
    result = await v2.digest_generate(kind, scope)
    if result.get("status") == "empty":
        return render(request, "digest_empty.html", user, scope, message=result["message"])
    return RedirectResponse("/digest", 303)


@router.get("/channels")
async def channels(
    request: Request,
    mine: bool = False,
    page: int = 1,
    scope=Depends(get_scope),
    user=Depends(require_user),
):
    async with get_sessionmaker()() as session:
        jobs = list(
            (
                await session.scalars(
                    select(ChannelParseJob)
                    .where(scope.where(ChannelParseJob))
                    .order_by(ChannelParseJob.created_at.desc())
                )
            ).all()
        )
        watched = set(
            (
                await session.scalars(
                    select(ChannelWatch.channel_username).where(ChannelWatch.user_id == user.id)
                )
            ).all()
        )
        # Names are fetched only for already-visible jobs.
        ids = {j.requested_by_user_id for j in jobs}
        users = (await session.scalars(select(User).where(User.id.in_(ids)))).all() if ids else []
    if mine:
        jobs = [j for j in jobs if j.channel_username in watched]
    page = max(1, page)
    return render(
        request,
        "channels/index.html",
        user,
        scope,
        jobs=[job_view(j) for j in jobs[(page - 1) * PAGE_SIZE : page * PAGE_SIZE]],
        total=len(jobs),
        page=page,
        page_size=PAGE_SIZE,
        mine=mine,
        is_logged_in=True,
        watched_usernames=watched,
        requesters={u.id: u.full_name or u.username for u in users},
    )


@router.delete("/api/account/watchlist/{channel}")
async def unwatch(channel: str, user=Depends(require_user)):
    async with get_sessionmaker()() as session:
        await session.execute(
            delete(ChannelWatch).where(
                ChannelWatch.user_id == user.id,
                ChannelWatch.channel_username == channel.lstrip("@"),
            )
        )
        await session.commit()
    return {"ok": True}


@router.get("/channels/parse")
@router.post("/channels/parse")
async def parse_form(request: Request, scope=Depends(get_scope), user=Depends(require_user)):
    form = dict(
        channel_input="",
        post_limit=50,
        date_from="",
        date_to="",
        min_text_length=0,
        text_only=False,
        skip_forwards=True,
        only_links=False,
        voice_dna=True,
    )
    error = None
    if request.method == "POST":
        values = await request.form()
        form.update(values)
        for key in ("text_only", "skip_forwards", "only_links", "voice_dna"):
            form[key] = key in values
        try:
            job = await v2.channel_create(
                v2.ChannelIn(
                    channel_username=form["channel_input"],
                    **{
                        k: v or None if k in {"date_from", "date_to"} else v
                        for k, v in form.items()
                        if k != "channel_input"
                    },
                ),
                scope,
                user,
            )
            return RedirectResponse(f'/channels/parse/{job["id"]}', 303)
        except (HTTPException, ValidationError) as exc:
            error = (
                str(exc.detail) if isinstance(exc, HTTPException) else "Check channel parameters."
            )
    return render(request, "channels/parse_step1.html", user, scope, form=NS(**form), error=error)


@router.get("/channels/parse/{job_id}")
@router.get("/channels/parse/{job_id}/results")
@router.get("/channels/parse/{job_id}/report")
async def channel_detail(
    request: Request,
    job_id: int,
    sort: str = "date",
    scope=Depends(get_scope),
    user=Depends(require_user),
):
    async with get_sessionmaker()() as session:
        job = await v2.scoped_row(session, ChannelParseJob, job_id, scope)
        report = await session.scalar(
            select(ChannelVoiceReport).where(ChannelVoiceReport.job_id == job_id)
        )
    path = request.url.path
    if not path.endswith(("/results", "/report")) and job.status in {"done", "analyzing"}:
        return RedirectResponse(f"/channels/parse/{job_id}/results", 303)
    template = (
        "parse_step4_report.html"
        if path.endswith("/report")
        else "parse_step3.html" if path.endswith("/results") else "parse_step2.html"
    )
    key = {
        "date": "published_at",
        "views": "views",
        "reactions": "reactions_total",
        "comments": "comments_count",
    }.get(sort, "published_at")
    posts = sorted(
        [ChannelPost.model_validate(p) for p in job.posts],
        key=lambda p: (
            (p.published_at.timestamp() if p.published_at else 0)
            if key == "published_at"
            else getattr(p, key) or 0
        ),
        reverse=True,
    )
    return render(
        request,
        f"channels/{template}",
        user,
        scope,
        job=job_view(job),
        posts=posts,
        sort=sort,
        report=report_view(report),
        report_ready=bool(report and report.status == "done"),
        profile=report.profile_json or {} if report else {},
        sections=report.report_sections_json or {} if report else {},
        chart_data=report.chart_data_json or {} if report else {},
        date_range=f"{job.date_range_from or '—'} – {job.date_range_to or '—'}",
    )


@router.get("/account")
async def account(request: Request, scope=Depends(get_scope), user=Depends(require_user)):
    async with get_sessionmaker()() as session:
        workspace = await session.get(Workspace, user.workspace_id) if user.workspace_id else None
        members = (
            (
                await session.scalars(select(User).where(User.workspace_id == user.workspace_id))
            ).all()
            if workspace
            else []
        )
        jobs = (
            await session.scalars(select(ChannelParseJob).where(scope.where(ChannelParseJob)))
        ).all()
        watches = (
            await session.scalars(select(ChannelWatch).where(ChannelWatch.user_id == user.id))
        ).all()
        posts = await list_posts(session, scope)
        links = await query_links(session, scope=scope)
    return render(
        request,
        "account.html",
        user,
        scope,
        account_user=user,
        workspace=workspace,
        members=[
            NS(display_name=m.full_name or str(m.telegram_id), role=m.role)
            for m in members
        ],
        is_owner=user.role == "owner",
        stats=dict(
            links_added=links.total,
            posts_added=len(posts),
            channel_parses=len(jobs),
            watchlist_size=len(watches),
        ),
    )


@router.get("/changelog")
async def changelog(request: Request, scope=Depends(get_scope), user=Depends(require_user)):
    from api.changelog import CHANGELOG

    return render(request, "changelog.html", user, scope, changelog=CHANGELOG)


@router.post("/ui/posts/{post_id}/taxonomy")
async def edit_post_taxonomy(
    request: Request, post_id: int, scope=Depends(get_scope), user=Depends(require_user)
):
    form = await request.form()
    await v2.edit_post(
        post_id,
        v2.PostEdit(area=str(form.get("area", "other")), tags=str(form.get("tags", "")).split(",")),
        scope,
    )
    async with get_sessionmaker()() as session:
        post = await v2.scoped_row(session, Post, post_id, scope)
    return render(request, "_post_taxonomy.html", user, scope, post=post_view(post), saved=True)


@router.get("/quality")
async def quality_page(request: Request, scope=Depends(get_scope), user=Depends(require_user)):
    async with get_sessionmaker()() as session:
        posts = await list_posts(session, scope)
    issues = []
    for post in posts:
        reasons = []
        if post.status in {"failed", "partial"}:
            reasons.append("Processing error")
        if not post.tags:
            reasons.append("No tags")
        if (
            not post.text.strip()
            and not post.links
            and not post.photo_url
            and not post.source.get("photo_file_id")
        ):
            reasons.append("No readable content")
        if reasons:
            issues.append({"post": post_view(post), "reasons": reasons})
    duplicates = {}
    for post in posts:
        for link in post.links:
            duplicates.setdefault(link["normalized_url"], []).append(post.id)
    repeated = [
        {"url": url, "posts": sorted(set(ids))}
        for url, ids in duplicates.items()
        if len(set(ids)) > 1
    ]
    return render(request, "quality.html", user, scope, issues=issues, repeated=repeated)


@router.get("/collections")
async def collections_page(request: Request, scope=Depends(get_scope), user=Depends(require_user)):
    async with get_sessionmaker()() as session:
        items = (
            await session.scalars(
                select(Collection)
                .where(scope.where(Collection), Collection.theme == "manual")
                .order_by(Collection.id.desc())
            )
        ).all()
        posts = await list_posts(session, scope)
    return render(request, "collections.html", user, scope, collections=items, posts=posts)


@router.get("/search")
async def material_search(request: Request, q: str = "", scope=Depends(get_scope), user=Depends(require_user)):
    from shared.material_search import search_materials
    async with get_sessionmaker()() as session:
        results = await search_materials(session, scope, q)
    return render(request, "search.html", user, scope, q=q, results=results)
