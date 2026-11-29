"""Nine application tables for PostgreSQL v2."""

import enum
from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class SourceType(enum.StrEnum):
    group = "group"
    direct = "direct"
    manual = "manual"


class WorkspaceRole(enum.StrEnum):
    owner = "owner"
    member = "member"


class ManualPriority(enum.StrEnum):
    low = "low"
    normal = "normal"
    high = "high"


class PostStatus(enum.StrEnum):
    pending = "pending"
    processing = "processing"
    done = "done"
    partial = "partial"
    failed = "failed"


class ChannelParseJobStatus(enum.StrEnum):
    pending = "pending"
    validating = "validating"
    scraping = "scraping"
    storing = "storing"
    analyzing = "analyzing"
    done = "done"
    failed = "failed"


class ChannelVoiceReportStatus(enum.StrEnum):
    pending = "pending"
    done = "done"
    failed = "failed"


class Workspace(Base):
    __tablename__ = "workspaces"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    chats: Mapped[list] = mapped_column(JSONB, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    username: Mapped[str | None] = mapped_column(String(100))
    full_name: Mapped[str | None] = mapped_column(String(200))
    avatar_url: Mapped[str | None] = mapped_column(Text)
    workspace_id: Mapped[int | None] = mapped_column(ForeignKey("workspaces.id"), index=True)
    role: Mapped[str | None] = mapped_column(String(20))
    joined_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    authorized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Owned:
    owner_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    workspace_id: Mapped[int | None] = mapped_column(ForeignKey("workspaces.id"), index=True)


class Post(Owned, Base):
    __tablename__ = "posts"
    __table_args__ = (
        Index(
            "uq_personal_message",
            "owner_user_id",
            "chat_id",
            "message_id",
            unique=True,
            postgresql_where=text("workspace_id IS NULL AND chat_id IS NOT NULL"),
        ),
        Index(
            "uq_team_message",
            "workspace_id",
            "chat_id",
            "message_id",
            unique=True,
            postgresql_where=text("workspace_id IS NOT NULL AND chat_id IS NOT NULL"),
        ),
        Index("ix_posts_tags", "tags", postgresql_using="gin"),
        Index("ix_posts_links", "links", postgresql_using="gin"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    text: Mapped[str] = mapped_column(Text, default="")
    source: Mapped[dict] = mapped_column(JSONB, default=dict)
    chat_id: Mapped[int | None] = mapped_column(BigInteger)
    message_id: Mapped[int | None] = mapped_column(BigInteger)
    entities_json: Mapped[list] = mapped_column(JSONB, default=list)
    post_url: Mapped[str | None] = mapped_column(Text)
    photo_url: Mapped[str | None] = mapped_column(Text)
    summary: Mapped[str | None] = mapped_column(Text)
    title: Mapped[str | None] = mapped_column(Text)
    area: Mapped[str | None]
    tags: Mapped[list] = mapped_column(JSONB, default=list)
    links: Mapped[list] = mapped_column(JSONB, default=list)
    status: Mapped[str] = mapped_column(default="pending", index=True)
    error_message: Mapped[str | None] = mapped_column(Text)
    process_token: Mapped[str | None]
    processing_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    priority_score: Mapped[float] = mapped_column(default=0)
    is_hidden: Mapped[bool] = mapped_column(default=False)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(1536))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ResearchReport(Owned, Base):
    __tablename__ = "research_reports"
    __table_args__ = (Index("uq_research_target", "post_id", "link_key", unique=True),)
    id: Mapped[int] = mapped_column(primary_key=True)
    post_id: Mapped[int] = mapped_column(ForeignKey("posts.id"))
    link_key: Mapped[str]
    status: Mapped[str] = mapped_column(default="pending")
    topic: Mapped[str | None] = mapped_column(Text)
    report_md: Mapped[str] = mapped_column(Text, default="")
    sources_json: Mapped[list] = mapped_column(JSONB, default=list)
    error_message: Mapped[str | None] = mapped_column(Text)
    model: Mapped[str | None]
    tokens_used: Mapped[int | None]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Collection(Owned, Base):
    __tablename__ = "collections"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    theme: Mapped[str]
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    summary_md: Mapped[str] = mapped_column(Text, default="")
    post_ids: Mapped[list] = mapped_column(JSONB, default=list)
    articles: Mapped[list] = mapped_column(JSONB, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class QALog(Owned, Base):
    __tablename__ = "qa_logs"
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    question: Mapped[str] = mapped_column(Text)
    answer_md: Mapped[str] = mapped_column(Text)
    matched_post_ids: Mapped[list] = mapped_column(JSONB, default=list)
    matched_links: Mapped[list] = mapped_column(JSONB, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ChannelParseJob(Owned, Base):
    @property
    def median_views(self):
        from statistics import median

        values = [post["views"] for post in self.posts if post.get("views") is not None]
        return median(values) if values else None

    __tablename__ = "channel_parse_jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    requested_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(default="pending")
    channel_username: Mapped[str]
    channel_title: Mapped[str | None]
    channel_meta_json: Mapped[dict] = mapped_column(JSONB, default=dict)
    params_json: Mapped[dict] = mapped_column(JSONB, default=dict)
    posts: Mapped[list] = mapped_column(JSONB, default=list)
    progress_current: Mapped[int] = mapped_column(default=0)
    progress_total: Mapped[int] = mapped_column(default=0)
    posts_count: Mapped[int] = mapped_column(default=0)
    avg_views: Mapped[int | None]
    date_range_from: Mapped[str | None]
    date_range_to: Mapped[str | None]
    error_message: Mapped[str | None] = mapped_column(Text)
    processing_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ChannelVoiceReport(Base):
    __tablename__ = "channel_voice_reports"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("channel_parse_jobs.id"), unique=True)
    status: Mapped[str] = mapped_column(default="pending")
    metrics_json: Mapped[dict | None] = mapped_column(JSONB)
    post_analyses_json: Mapped[list | None] = mapped_column(JSONB)
    profile_json: Mapped[dict | None] = mapped_column(JSONB)
    chart_data_json: Mapped[dict | None] = mapped_column(JSONB)
    report_sections_json: Mapped[dict | None] = mapped_column(JSONB)
    report_md: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[float | None]
    model: Mapped[str | None]
    tokens_used: Mapped[int | None]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ChannelWatch(Base):
    __tablename__ = "channel_watches"
    __table_args__ = (Index("uq_watch_user_channel", "user_id", "channel_username", unique=True),)
    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    channel_username: Mapped[str]
    notify_on_new_report: Mapped[bool] = mapped_column(default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


# Compatibility name for existing stylometry code; this is NOT an ORM table.
from shared.documents import ChannelPost as ChannelParsedPost  # noqa: E402,F401
