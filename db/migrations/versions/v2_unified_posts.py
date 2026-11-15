"""Explicit test-only reset to nine-table v2 schema; no production migration."""

from alembic import op
from sqlalchemy import MetaData
from sqlalchemy.engine import make_url

from db.models import Base
from shared.config import get_settings

revision = "v2_unified_posts"
down_revision = "b1c2d3e4f5a6"
branch_labels = None
depends_on = None


def upgrade():
    settings = get_settings()
    database = make_url(settings.database_url).database or ""
    if settings.env != "test" or not settings.schema_v2_reset or "test" not in database:
        raise RuntimeError("V2 requires ENV=test and SCHEMA_V2_RESET=true; data will be reset")
    bind = op.get_bind()
    metadata = MetaData()
    metadata.reflect(bind, only=lambda name, _: name != "alembic_version")
    metadata.drop_all(bind)
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    Base.metadata.create_all(bind)


def downgrade():
    raise RuntimeError("V2 reset is irreversible; restore a backup for the previous application")
