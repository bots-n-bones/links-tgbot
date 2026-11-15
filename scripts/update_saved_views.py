"""Add saved-view settings without dropping tables or records."""

import asyncio
from sqlalchemy import text
from db.session import get_engine


async def main():
    async with get_engine().begin() as c:
        for table in ("users", "workspaces"):
            await c.execute(
                text(
                    f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS saved_views JSONB NOT NULL DEFAULT '[]'::jsonb"
                )
            )
    await get_engine().dispose()
    print("Saved-view settings ready; existing records preserved.")


if __name__ == "__main__":
    asyncio.run(main())
