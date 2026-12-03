"""Weekly reminder: records submitted for more than 7 days and still not live."""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import DistributionRecord, DistributionStatus
from ..timeutil import as_utc


def stale_submitted(
    session: Session,
    now: datetime | None = None,
    org_id: str | None = None,
    site_id: str | None = None,
    days: int = 7,
) -> list[DistributionRecord]:
    """Records with status=submitted and submitted_at older than the given days."""
    moment = as_utc(now) or datetime.now().astimezone()
    cutoff = moment - timedelta(days=days)
    stmt = select(DistributionRecord).where(
        DistributionRecord.status == DistributionStatus.submitted.value,
        DistributionRecord.submitted_at.is_not(None),
        DistributionRecord.submitted_at < cutoff,
        DistributionRecord.deleted_at.is_(None),
    )
    if org_id:
        stmt = stmt.where(DistributionRecord.org_id == org_id)
    if site_id:
        stmt = stmt.where(DistributionRecord.site_id == site_id)
    records = list(session.execute(stmt).scalars().all())
    records.sort(key=lambda record: record.submitted_at)
    return records
