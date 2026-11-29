"""Scoped statistics for saved materials and the separate channel branch."""
from collections import Counter
from datetime import UTC, datetime, timedelta
from sqlalchemy import select
from db.models import ChannelParseJob
from db.repository import list_posts, query_links
from shared.url_normalizer import normalize_url


async def database_stats(session, scope):
    posts = await list_posts(session, scope)
    links = await query_links(session, scope=scope)
    cutoff = datetime.now(UTC) - timedelta(days=7)
    jobs = (await session.scalars(select(ChannelParseJob).where(scope.where(ChannelParseJob)).order_by(ChannelParseJob.created_at.desc(), ChannelParseJob.id.desc()))).all()
    channels = {}
    for job in jobs:
        if not job.posts:
            continue
        name = job.channel_username.lstrip('@').casefold()
        channel = channels.setdefault(name, {'username': name, 'posts': {}, 'links': set()})
        for post in job.posts:
            key = post.get('message_id') or post.get('post_url')
            if key is None or key in channel['posts']:
                continue
            channel['posts'][key] = post
            channel['links'].update(normalize_url(u) for u in post.get('urls_in_post') or [])
    rows = []
    for channel in channels.values():
        recent = 0
        for post in channel['posts'].values():
            value = post.get('published_at')
            if value:
                published = datetime.fromisoformat(value.replace('Z', '+00:00'))
                if published.tzinfo is None:
                    published = published.replace(tzinfo=UTC)
                recent += cutoff <= published <= datetime.now(UTC)
        rows.append({'username': channel['username'], 'posts': len(channel['posts']), 'links': len(channel['links']), 'published_last_7_days': recent})
    return {'posts': len(posts), 'links': links.total,
            'posts_saved_last_7_days': sum(p.created_at >= cutoff for p in posts),
            'tags': dict(Counter(t for p in posts for t in p.tags or [])),
            'channels': sorted(rows, key=lambda c: c['username']),
            'channel_posts': sum(c['posts'] for c in rows)}
