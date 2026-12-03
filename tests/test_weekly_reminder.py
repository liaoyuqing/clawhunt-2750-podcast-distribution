"""Weekly reminder task: submitted for more than 7 days and still not live."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

import app.tasks.weekly_reminder as weekly_reminder
from app.models import DistributionRecord, DistributionStatus, Platform
from app.services import reminders


def _add_record(session, episode, platform, status, submitted_at):
    record = DistributionRecord(
        episode_id=episode.id,
        org_id=episode.org_id,
        site_id=episode.site_id,
        platform=platform,
        status=status,
        external_url="https://www.ximalaya.com/x/1",
        submitted_at=submitted_at,
        created_by="tester",
    )
    session.add(record)
    session.commit()
    return record


def test_only_old_submitted_records_are_listed(session, episode):
    now = datetime(2026, 12, 7, 0, 0, tzinfo=timezone.utc)
    stale = _add_record(session, episode, Platform.ximalaya, DistributionStatus.submitted, now - timedelta(days=10))
    _add_record(session, episode, Platform.xiaoyuzhou, DistributionStatus.submitted, now - timedelta(days=3))
    live = _add_record(session, episode, Platform.other, DistributionStatus.live, now - timedelta(days=10))

    listed = reminders.stale_submitted(session, now=now)
    assert [record.id for record in listed] == [stale.id]
    assert live.id not in [record.id for record in listed]


def test_task_run_uses_injected_time(session, episode, monkeypatch):
    now = datetime(2026, 12, 7, 0, 0, tzinfo=timezone.utc)
    stale = _add_record(session, episode, Platform.ximalaya, DistributionStatus.submitted, now - timedelta(days=8))

    @contextmanager
    def _fake_scope():
        yield session

    monkeypatch.setattr(weekly_reminder, "session_scope", _fake_scope)
    result = weekly_reminder.run(now=now)
    assert result == [{
        "episode_id": stale.episode_id,
        "platform": Platform.ximalaya,
        "external_url": stale.external_url,
        "submitted_at": stale.submitted_at,
    }]

def test_exactly_seven_days_is_not_stale(session, episode):
    """The threshold is strict: exactly days old is not stale, older is."""
    now = datetime(2026, 12, 7, 0, 0, tzinfo=timezone.utc)
    boundary = _add_record(
        session, episode, Platform.ximalaya, DistributionStatus.submitted,
        now - timedelta(days=7),
    )
    just_over = _add_record(
        session, episode, Platform.xiaoyuzhou, DistributionStatus.submitted,
        now - timedelta(days=7) - timedelta(seconds=1),
    )

    listed = reminders.stale_submitted(session, now=now)
    ids = [record.id for record in listed]
    assert boundary.id not in ids
    assert just_over.id in ids
    assert ids == [just_over.id]