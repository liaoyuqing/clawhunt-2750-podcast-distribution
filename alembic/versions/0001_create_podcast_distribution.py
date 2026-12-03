"""create podcast distribution tables

Revision ID: 0001_create_podcast_distribution
Revises:
Create Date: 2026-12-03

Creates episodes, distribution_records and takedown_todos. Enum columns are
declared with native_enum=False (VARCHAR + CHECK) so one revision applies to
both PostgreSQL and SQLite.
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001_create_podcast_distribution"
down_revision = None
branch_labels = None
depends_on = None


def _enum(name: str, values) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, validate_strings=True, length=64, create_constraint=True)


def upgrade() -> None:
    op.create_table(
        "episodes",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("org_id", sa.String(length=64), nullable=False),
        sa.Column("site_id", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("status", _enum("episode_status_enum", ["published", "taken_down"]), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("updated_by", sa.String(length=64), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_episodes_org_site", "episodes", ["org_id", "site_id"])

    op.create_table(
        "distribution_records",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("org_id", sa.String(length=64), nullable=False),
        sa.Column("site_id", sa.String(length=64), nullable=False),
        sa.Column("episode_id", sa.String(length=36), nullable=False),
        sa.Column("platform", _enum("platform_enum", ["xiaoyuzhou", "ximalaya", "apple_podcasts", "other"]), nullable=False),
        sa.Column("status", _enum("distribution_status_enum", ["not_submitted", "submitted", "live", "rejected", "pending_takedown", "taken_down"]), nullable=False),
        sa.Column("external_url", sa.String(length=512), nullable=True),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("live_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("note", sa.Text, nullable=True),
        sa.Column("updated_by", sa.String(length=64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("episode_id", "platform", name="uq_distribution_episode_platform"),
    )
    op.create_index("ix_distribution_records_org_site", "distribution_records", ["org_id", "site_id"])

    op.create_table(
        "takedown_todos",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("org_id", sa.String(length=64), nullable=False),
        sa.Column("site_id", sa.String(length=64), nullable=False),
        sa.Column("episode_id", sa.String(length=36), nullable=False),
        sa.Column("distribution_record_id", sa.String(length=36), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("assignee", sa.String(length=64), nullable=False),
        sa.Column("status", _enum("todo_status_enum", ["open", "done"]), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=64), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_takedown_todos_org_site", "takedown_todos", ["org_id", "site_id"])


def downgrade() -> None:
    op.drop_index("ix_takedown_todos_org_site", table_name="takedown_todos")
    op.drop_table("takedown_todos")
    op.drop_index("ix_distribution_records_org_site", table_name="distribution_records")
    op.drop_table("distribution_records")
    op.drop_index("ix_episodes_org_site", table_name="episodes")
    op.drop_table("episodes")
