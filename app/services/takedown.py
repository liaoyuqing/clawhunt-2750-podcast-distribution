"""Episode takedown cascade and in-app takedown task stub."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import default_owner
from ..models import DistributionRecord, DistributionStatus, Episode, EpisodeStatus, TakedownTask, TaskStatus


def _now() -> datetime:
    return datetime.now(timezone.utc)


def takedown_episode(session: Session, episode: Episode, actor: str) -> list[TakedownTask]:
    """Move every live record of the episode to pending_takedown and open a task.

    The in-app task service is a stub: rows are persisted here so the workflow is
    testable. README documents the integration point to replace this with.
    """
    now = _now()
    owner = episode.updated_by or default_owner()
    stmt = select(DistributionRecord).where(
        DistributionRecord.episode_id == episode.id,
        DistributionRecord.status == DistributionStatus.live.value,
        DistributionRecord.deleted_at.is_(None),
    )
    live_records = list(session.execute(stmt).scalars().all())
    tasks: list[TakedownTask] = []
    for record in live_records:
        record.status = DistributionStatus.pending_takedown
        record.updated_by = actor
        record.updated_at = now
        task = TakedownTask(
            episode_id=episode.id,
            distribution_record_id=record.id,
            org_id=record.org_id,
            site_id=record.site_id,
            title=f"去外部平台下架：{record.platform.value}",
            assignee=owner,
            status=TaskStatus.open,
            created_by=actor,
        )
        session.add(task)
        tasks.append(task)
    episode.status = EpisodeStatus.taken_down
    episode.updated_by = actor
    episode.updated_at = now
    session.flush()
    return tasks


def confirm_takedown(session: Session, record: DistributionRecord, actor: str) -> DistributionRecord:
    """Employee confirms the external takedown; the record becomes taken_down."""
    now = _now()
    record.status = DistributionStatus.taken_down
    record.updated_by = actor
    record.updated_at = now
    task = session.execute(
        select(TakedownTask).where(
            TakedownTask.distribution_record_id == record.id,
            TakedownTask.deleted_at.is_(None),
        )
    ).scalar_one_or_none()
    if task is not None:
        task.status = TaskStatus.done
        task.updated_by = actor
        task.updated_at = now
    session.flush()
    return record
