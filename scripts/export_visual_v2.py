"""Export only the isolated local demonstration for Explorer/Airtable."""

import asyncio
import json
import sys
from pathlib import Path

from sqlalchemy import select

from db.models import Base
from db.session import get_engine, get_sessionmaker
from shared.config import get_settings


async def export(path):
    settings = get_settings()
    if not settings.is_test or "bnb_v2_test" not in settings.database_url:
        raise RuntimeError("Visual export restricted to isolated local test DB")
    result = {
        "source": "implemented-v2-local-test",
        "examples": "synthetic",
        "schema": {},
        "rows": {},
    }
    async with get_sessionmaker()() as session:
        for mapper in Base.registry.mappers:
            model = mapper.class_
            table = model.__tablename__
            result["schema"][table] = [
                {
                    "name": c.name,
                    "type": str(c.type),
                    "nullable": c.nullable,
                    "target": next((fk.target_fullname.split(".")[0] for fk in c.foreign_keys), ""),
                }
                for c in model.__table__.columns
            ]
            records = (await session.scalars(select(model).order_by(model.id))).all()
            result["rows"][table] = [
                {
                    c.name: getattr(r, c.name)
                    for c in model.__table__.columns
                    if c.name not in {"embedding", "process_token"}
                }
                for r in records
            ]

    # Deliberately exclude all embeddings, including vectors inside links.
    def safe(value):
        if isinstance(value, dict):
            return {k: safe(v) for k, v in value.items() if k not in {"embedding", "process_token"}}
        if isinstance(value, list):
            return [safe(v) for v in value]
        return value

    Path(path).write_text(json.dumps(safe(result), ensure_ascii=False, default=str, indent=2))
    await get_engine().dispose()


if __name__ == "__main__":
    asyncio.run(export(sys.argv[1]))
