"""Validated JSON documents shared by web, bot and worker."""

from datetime import datetime
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Document(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)


class LinkDocument(Document):
    key: str = Field(default_factory=lambda: uuid4().hex)
    url: str
    normalized_url: str
    title: str | None = None
    description: str | None = None
    domain: str | None = None
    favicon_url: str | None = None
    tags: list[str] = Field(default_factory=list)
    manual_fields: list[Literal["title", "description", "tags", "area"]] = Field(
        default_factory=list
    )
    area: str | None = None
    status: Literal["pending", "processing", "done", "failed"] = "pending"
    error: str | None = None
    usefulness_score: float | None = None
    usefulness_breakdown: dict | None = None
    priority_score: float = 0
    manual_priority: Literal["low", "normal", "high"] = "normal"
    is_tested: bool = False
    is_hidden: bool = False
    click_count: int = 0
    embedding: list[float] | None = None
    processed_at: datetime | None = None

    @field_validator("url", "normalized_url")
    @classmethod
    def http_url(cls, v):
        from urllib.parse import urlsplit

        if urlsplit(v).scheme not in {"http", "https"} or not urlsplit(v).hostname:
            raise ValueError("HTTP(S) URL required")
        return v


class SourceDocument(Document):
    rich_message: dict | None = None
    published_at: datetime | None = None
    source_type: Literal["direct", "group", "manual"]
    chat_id: int | None = None
    message_id: int | None = None
    chat_title: str | None = None
    sender_id: int | None = None
    sender_name: str | None = None
    forwarded_from: str | None = None
    reply_to_text: str | None = None
    photo_file_id: str | None = None


class WorkspaceChatDocument(Document):
    chat_id: int
    title: str | None = None
    added_at: datetime


class ChannelPost(Document):
    message_id: int
    post_url: str
    text: str | None = None
    published_at: datetime | None = None
    views: int | None = None
    reactions_json: list[dict] = Field(default_factory=list)
    reactions_total: int | None = None
    comments_count: int | None = None
    commenters_json: list = Field(default_factory=list)
    is_forward: bool = False
    has_media: bool = False
    word_count: int = 0
    urls_in_post: list[str] = Field(default_factory=list)

    @property
    def id(self):
        return self.message_id
