"""Distribution record queries, upserts and mini-program external links."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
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


def upsert_distribution(session: Session, episode: Episode, platform, payload, actor: str) -> DistributionRecord:
    record = get_distribution(session, episode.id, platform)
    if record is None:
        record = DistributionRecord(
            episode_id=episode.id,
            org_id=episode.org_id,
            site_id=episode.site_id,
            platform=_platform_value(platform),
            created_by=actor,
        )
        session.add(record)
    record.status = payload.status
    record.external_url = payload.external_url
    record.note = payload.note
    record.submitted_at = as_utc(payload.submitted_at)
    record.live_at = as_utc(payload.live_at)
    record.updated_by = payload.updated_by or actor
    record.updated_at = datetime.now(timezone.utc)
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
