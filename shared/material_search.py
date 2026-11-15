"""Literal search across all accessible material branches, without AI calls."""
from sqlalchemy import select
from db.models import ChannelParseJob
from db.repository import list_posts, query_links
from shared.taxonomy import matches_query


async def search_materials(session, scope, query, limit=30):
    if not query.strip():
        return []
    rows = []
    for post in await list_posts(session, scope, q=query):
        rows.append(dict(kind='Post', title=(post.summary or post.text or 'Post')[:160], text=post.text or '', url=f'/posts/{post.id}'))
    for link in (await query_links(session, scope=scope, q=query, page_size=limit)).items:
        rows.append(dict(kind='Link', title=link.title or link.url, text=link.description or '', url=f'/links/{link.id}'))
    jobs = (await session.scalars(select(ChannelParseJob).where(scope.where(ChannelParseJob)).order_by(ChannelParseJob.created_at.desc()))).all()
    seen = set()
    for job in jobs:
        for post in job.posts or []:
            url = post.get('post_url')
            if not url or url in seen:
                continue
            seen.add(url)
            text = post.get('text') or ''
            if matches_query(query, f'{job.channel_username} {text}'):
                rows.append(dict(kind='Channel post', title=f'@{job.channel_username}', text=text, url=url))
    return rows[:limit]
