"""Generate titles for existing posts, preserving manual fields and processing status."""
from sqlalchemy import select
import sys
from db.models import Post
from db.session import get_sessionmaker
from worker.posts import process_post
from worker.tasks import run_task


async def main():
    async with get_sessionmaker()() as session:
        query = select(Post.id).order_by(Post.id)
        if "--all" not in sys.argv:
            query = query.where(Post.title.is_(None))
        ids = list(await session.scalars(query))
    for post_id in ids:
        await process_post(post_id, refresh_titles=True)
        print(f"Titles updated for post {post_id}", flush=True)


if __name__ == "__main__":
    run_task(main())
