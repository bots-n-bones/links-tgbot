"""Presentation adapters: the original interface over v2 documents, never ORM aliases."""

from datetime import datetime
from types import SimpleNamespace as NS
from urllib.parse import urlsplit

from db.models import ChannelParseJobStatus, ChannelVoiceReportStatus, ManualPriority, SourceType


def named_tags(tags):
    return [NS(name=name) for name in tags or []]


def post_view(post):
    data = {c.name: getattr(post, c.name) for c in post.__table__.columns}
    data.update(
        tags=named_tags(post.tags),
        chat_title=post.source.get("chat_title") or post.source.get("channel_username"),
        link_ids=[link["key"] for link in post.links],
        is_public=bool(
            post.post_url
            and urlsplit(post.post_url).hostname == "t.me"
            and "/c/" not in post.post_url
        ),
        post_url=post.post_url or f"/posts/{post.id}",
    )
    return NS(**data)


def link_view(link):
    data = dict(link.document)
    sources = []
    for source in link.sources:
        item = dict(source)
        item["created_at"] = datetime.fromisoformat(item["created_at"])
        item["source_type"] = SourceType(item.get("source_type") or "manual")
        sources.append(NS(**item))
    data.update(
        id=link.id,
        dom_id=f"{link.post_id}-{link.link_key}",
        tags=named_tags(link.tags),
        manual_priority=ManualPriority(link.manual_priority or "normal"),
        sources=sources,
        source_count=link.source_count,
        created_at=max(s.created_at for s in sources),
        domain=urlsplit(link.url).hostname,
    )
    return NS(**data)


def job_view(job):
    from statistics import median

    data = {c.name: getattr(job, c.name) for c in job.__table__.columns}
    views = [p["views"] for p in job.posts if p.get("views") is not None]
    data["median_views"] = median(views) if views else None
    data["status"] = ChannelParseJobStatus("done" if job.status == "analyzing" else job.status)
    for key in ("date_range_from", "date_range_to"):
        data[key] = datetime.fromisoformat(data[key]) if data[key] else None
    return NS(**data)


def report_view(report):
    if report is None:
        return None
    data = {c.name: getattr(report, c.name) for c in report.__table__.columns}
    data["status"] = ChannelVoiceReportStatus(report.status)
    return NS(**data)
