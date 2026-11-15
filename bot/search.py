"""The same scoped search for commands and both menu entry points."""

import html

from db.repository import list_posts, query_links
from db.session import get_sessionmaker
from shared.config import get_settings


async def search_reply(query, scope):
    from shared.material_search import search_materials
    async with get_sessionmaker()() as session:
        results = await search_materials(session, scope, query, limit=12)
    lines = []
    for item in results:
        url = item['url']
        if url.startswith('/'):
            url = get_settings().dashboard_url.rstrip('/') + url
        lines.append(f'<a href="{html.escape(url, quote=True)}">{html.escape(item["title"][:160])}</a>\n{html.escape(item["text"][:120])}')
    return "\n\n".join(lines) or "No matches in the selected database. Try a title, text fragment or tag."
