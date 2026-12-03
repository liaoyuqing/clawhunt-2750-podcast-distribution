"""Distribution record queries, upserts and mini-program external links."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models import DistributionRecord, DistributionStatus, Episode
from ..timeutil import as_utc

PLATFORM_ORDER = ["xiaoyuzhou", "ximalaya", "apple_podcasts", "other"]


def get_episode(session: Session, episode_id: str, org_id: str | None = None, site_id: str | None = None) -> Episode | None:
    stmt = select(Episode).where(Episode.id == episode_id, Episode.deleted_at.is_(None))
    if org_id:
        stmt = stmt.where(Episode.org_id == org_id)
    if site_id:
        stmt = stmt.where(Episode.site_id == site_id)
    return session.execute(stmt).scalar_one_or_none()


def _platform_key(platform: str) -> int:
    try:
        return PLATFORM_ORDER.index(platform)
    except ValueError:
        return len(PLATFORM_ORDER)


def _platform_value(platform) -> str:
    return platform.value if hasattr(platform, "value") else platform


def list_distributions(session: Session, episode_id: str, org_id: str | None = None, site_id: str | None = None) -> list[DistributionRecord]:
    stmt = select(DistributionRecord).where(
        DistributionRecord.episode_id == episode_id,
        DistributionRecord.deleted_at.is_(None),
    )
    if org_id:
        stmt = stmt.where(DistributionRecord.org_id == org_id)
    if site_id:
        stmt = stmt.where(DistributionRecord.site_id == site_id)
    records = list(session.execute(stmt).scalars().all())
    records.sort(key=lambda record: (_platform_key(_platform_value(record.platform)), str(record.platform)))
    return records


def get_distribution(session: Session, episode_id: str, platform, org_id: str | None = None, site_id: str | None = None) -> DistributionRecord | None:
    stmt = select(DistributionRecord).where(
        DistributionRecord.episode_id == episode_id,
        DistributionRecord.platform == _platform_value(platform),
        DistributionRecord.deleted_at.is_(None),
    )
    if org_id:
        stmt = stmt.where(DistributionRecord.org_id == org_id)
    if site_id:
        stmt = stmt.where(DistributionRecord.site_id == site_id)
    return session.execute(stmt).scalar_one_or_none()


def _status_value(status) -> str:
    return getattr(status, "value", status)


def _apply_payload(record: DistributionRecord, payload, actor: str, now: datetime) -> None:
    record.status = payload.status
    record.external_url = payload.external_url
    record.note = payload.note
    record.submitted_at = as_utc(payload.submitted_at)
    record.live_at = as_utc(payload.live_at)
    record.updated_by = payload.updated_by or actor
    record.updated_at = now


def upsert_distribution(session: Session, episode: Episode, platform, payload, actor: str) -> DistributionRecord:
    """Insert or update one (episode_id, platform) record atomically.

    Two concurrent PUTs for the same episode and platform must not both try to
    insert: the second one would hit the unique constraint and surface as a 500.
    PostgreSQL and SQLite therefore use their native ON CONFLICT DO UPDATE, which
    is a single atomic statement. Other dialects fall back to insert inside a
    savepoint and retry once as an update after an IntegrityError.
    """
    platform_value = _platform_value(platform)
    now = datetime.now(timezone.utc)
    values = {
        "id": str(uuid.uuid4()),
        "org_id": episode.org_id,
        "site_id": episode.site_id,
        "episode_id": episode.id,
        "platform": platform_value,
        "status": _status_value(payload.status),
        "external_url": payload.external_url,
        "note": payload.note,
        "submitted_at": as_utc(payload.submitted_at),
        "live_at": as_utc(payload.live_at),
        "updated_by": payload.updated_by or actor,
        "created_by": actor,
        "created_at": now,
        "updated_at": now,
        "deleted_at": None,
    }
    update_cols = {
        "status": values["status"],
        "external_url": values["external_url"],
        "note": values["note"],
        "submitted_at": values["submitted_at"],
        "live_at": values["live_at"],
        "updated_by": values["updated_by"],
        "updated_at": values["updated_at"],
        "deleted_at": None,
    }
    dialect = session.get_bind().dialect.name
    if dialect in ("postgresql", "sqlite"):
        insert_fn = pg_insert if dialect == "postgresql" else sqlite_insert
        statement = insert_fn(DistributionRecord.__table__).values(**values)
        statement = statement.on_conflict_do_update(
            index_elements=["episode_id", "platform"],
            set_=update_cols,
        )
        session.execute(statement)
        session.flush()
        record = get_distribution(session, episode.id, platform)
        if record is None:
            raise RuntimeError("distribution record missing after upsert")
        return record

    record = get_distribution(session, episode.id, platform)
    if record is None:
        try:
            with session.begin_nested():
                session.add(DistributionRecord(
                    episode_id=episode.id,
                    org_id=episode.org_id,
                    site_id=episode.site_id,
                    platform=platform_value,
                    created_by=actor,
                ))
                session.flush()
        except IntegrityError:
            record = get_distribution(session, episode.id, platform)
            if record is None:
                raise
    if record is None:
        record = get_distribution(session, episode.id, platform)
    _apply_payload(record, payload, actor, now)
    session.flush()
    return record


def get_live_external_links(session: Session, episode_id: str, org_id: str | None = None, site_id: str | None = None) -> list[dict]:
    """Mini-program episode detail external_links: only status=live records."""
    stmt = select(DistributionRecord).where(
        DistributionRecord.episode_id == episode_id,
        DistributionRecord.status == DistributionStatus.live.value,
        DistributionRecord.deleted_at.is_(None),
    )
    if org_id:
        stmt = stmt.where(DistributionRecord.org_id == org_id)
    if site_id:
        stmt = stmt.where(DistributionRecord.site_id == site_id)
    records = list(session.execute(stmt).scalars().all())
    records.sort(key=lambda record: _platform_key(_platform_value(record.platform)))
    return [
        {"platform": record.platform, "external_url": record.external_url}
        for record in records
        if record.external_url
    ]
