"""Add manual-edit protection and normalize existing classification without deleting posts."""

import asyncio
from copy import deepcopy

from sqlalchemy import select, text

from db.models import Post
from db.session import get_engine, get_sessionmaker
from shared.tag_normalizer import normalize_tags
from shared.taxonomy import normalize_area


async def update():
    async with get_engine().begin() as connection:
        await connection.execute(
            text(
                "ALTER TABLE posts ADD COLUMN IF NOT EXISTS manual_fields "
                "JSONB NOT NULL DEFAULT '[]'::jsonb"
            )
        )
    async with get_sessionmaker()() as session:
        posts = (await session.scalars(select(Post).with_for_update())).all()
        for post in posts:
            if post.area:
                post.area = normalize_area(post.area)
            post.tags = normalize_tags(post.tags, area=post.area)
            links = deepcopy(post.links)
            for link in links:
                if link.get("area"):
                    link["area"] = normalize_area(link["area"])
                link["tags"] = normalize_tags(link.get("tags", []), area=link.get("area"))
                link.setdefault("manual_fields", [])
            post.links = links
        await session.commit()
        print(f"Taxonomy updated: {len(posts)} posts retained; no records deleted.")
    await get_engine().dispose()


if __name__ == "__main__":
    asyncio.run(update())
