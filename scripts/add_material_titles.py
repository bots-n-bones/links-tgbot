"""Add the nullable title column without resetting the existing database."""
import asyncio
from sqlalchemy import text
from db.session import get_engine


async def main():
    async with get_engine().begin() as connection:
        await connection.execute(text("ALTER TABLE posts ADD COLUMN IF NOT EXISTS title TEXT"))
    await get_engine().dispose()


if __name__ == "__main__":
    asyncio.run(main())
