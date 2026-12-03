"""SQLAlchemy 2 models for podcast distribution tracking."""
from __future__ import annotations

import enum
import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, Index, String, Text, UniqueConstraint
from sqlalchemy import Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def enum_column(enum_cls, name: str):
    """Portable enum column: VARCHAR + CHECK (native_enum=False) so SQLite and
    PostgreSQL share one migration path."""
    return SAEnum(
        enum_cls,
        name=name,
        native_enum=False,
        validate_strings=True,
        length=64,
        create_constraint=True,
    )


class Platform(str, enum.Enum):
    xiaoyuzhou = "xiaoyuzhou"
    ximalaya = "ximalaya"
    apple_podcasts = "apple_podcasts"
    other = "other"


class DistributionStatus(str, enum.Enum):
    not_submitted = "not_submitted"
    submitted = "submitted"
    live = "live"
    rejected = "rejected"
    pending_takedown = "pending_takedown"
    taken_down = "taken_down"


class EpisodeStatus(str, enum.Enum):
    published = "published"
    taken_down = "taken_down"


class TodoStatus(str, enum.Enum):
    open = "open"
    done = "done"


class Episode(Base):
    __tablename__ = "episodes"
    __table_args__ = (Index("ix_episodes_org_site", "org_id", "site_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    org_id: Mapped[str] = mapped_column(String(64), nullable=False)
    site_id: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    status: Mapped[EpisodeStatus] = mapped_column(enum_column(EpisodeStatus, "episode_status_enum"), nullable=False, default=EpisodeStatus.published)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False)
    updated_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class DistributionRecord(Base):
    __tablename__ = "distribution_records"
    __table_args__ = (
        UniqueConstraint("episode_id", "platform", name="uq_distribution_episode_platform"),
        Index("ix_distribution_records_org_site", "org_id", "site_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    org_id: Mapped[str] = mapped_column(String(64), nullable=False)
    site_id: Mapped[str] = mapped_column(String(64), nullable=False)
    episode_id: Mapped[str] = mapped_column(String(36), nullable=False)
    platform: Mapped[Platform] = mapped_column(enum_column(Platform, "platform_enum"), nullable=False)
    status: Mapped[DistributionStatus] = mapped_column(enum_column(DistributionStatus, "distribution_status_enum"), nullable=False, default=DistributionStatus.not_submitted)
    external_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    live_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class TakedownTodo(Base):
    __tablename__ = "takedown_todos"
    __table_args__ = (Index("ix_takedown_todos_org_site", "org_id", "site_id"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    org_id: Mapped[str] = mapped_column(String(64), nullable=False)
    site_id: Mapped[str] = mapped_column(String(64), nullable=False)
    episode_id: Mapped[str] = mapped_column(String(36), nullable=False)
    distribution_record_id: Mapped[str] = mapped_column(String(36), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    assignee: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[TodoStatus] = mapped_column(enum_column(TodoStatus, "todo_status_enum"), nullable=False, default=TodoStatus.open)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow)
    created_by: Mapped[str] = mapped_column(String(64), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
