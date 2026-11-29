"""Initialize v2 directly. Reset affects only the configured database schema."""

import argparse
import asyncio

from sqlalchemy import text

from db.models import Base
from db.session import get_engine


async def initialize(reset=False):
    engine = get_engine()
    async with engine.begin() as connection:
        await connection.execute(text("SELECT pg_advisory_xact_lock(2602026)"))
        existing = (
            (
                await connection.execute(
                    text("SELECT tablename FROM pg_tables WHERE schemaname='public'")
                )
            )
            .scalars()
            .all()
        )
        if existing and not reset:
            raise RuntimeError("Database is not empty. Stop application services and use --reset.")
        if reset:
            # Recreate just this application's schema, never other databases or volumes.
            await connection.execute(text("DROP SCHEMA public CASCADE"))
            await connection.execute(text("CREATE SCHEMA public"))
        await connection.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await connection.run_sync(Base.metadata.create_all)
    await engine.dispose()
    print("Empty v2 database ready: 9 application tables, no example records.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--reset", action="store_true", help="Delete all existing public-schema data"
    )
    asyncio.run(initialize(parser.parse_args().reset))
