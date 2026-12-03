"""Multi-tenant isolation: the router must pass the caller tenant to services."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.models import DistributionRecord, DistributionStatus, Episode, EpisodeStatus, Platform

ADMIN = "/api/admin/podcast/episodes/{episode_id}/distributions"


def _episode(session, org_id: str, title: str) -> Episode:
    episode = Episode(
        org_id=org_id,
        site_id="site-demo",
        title=title,
        status=EpisodeStatus.published,
        created_by="tester",
        updated_by="tester",
    )
    session.add(episode)
    session.commit()
    session.refresh(episode)
    return episode


def _record(session, episode, status, submitted_at=None) -> DistributionRecord:
    record = DistributionRecord(
        episode_id=episode.id,
        org_id=episode.org_id,
        site_id=episode.site_id,
        platform=Platform.ximalaya,
        status=status,
        external_url="https://www.ximalaya.com/x/1",
        submitted_at=submitted_at,
        created_by="tester",
    )
    session.add(record)
    session.commit()
    return record


def test_cross_org_episode_returns_404(client, session):
    other = _episode(session, "org-b", "Other org episode")
    response = client.get(
        ADMIN.format(episode_id=other.id),
        headers={"X-Org-Id": "org-a"},
    )
    assert response.status_code == 404


def test_same_org_episode_visible(client, session):
    mine = _episode(session, "org-a", "Own episode")
    _record(session, mine, DistributionStatus.live)
    response = client.get(
        ADMIN.format(episode_id=mine.id),
        headers={"X-Org-Id": "org-a", "X-Site-Id": "site-demo"},
    )
    assert response.status_code == 200
    assert [item["platform"] for item in response.json()] == ["ximalaya"]


def test_stale_submitted_filtered_by_org(client, session):
    now = datetime.now(timezone.utc)
    stale_at = now - timedelta(days=10)
    mine = _episode(session, "org-a", "Own stale")
    theirs = _episode(session, "org-b", "Other stale")
    _record(session, mine, DistributionStatus.submitted, stale_at)
    _record(session, theirs, DistributionStatus.submitted, stale_at)

    response = client.get(
        "/api/admin/podcast/distributions/stale-submitted",
        headers={"X-Org-Id": "org-a"},
    )
    assert response.status_code == 200
    payload = response.json()
    assert [item["episode_id"] for item in payload] == [mine.id]


def test_upsert_does_not_cross_org(client, session):
    other = _episode(session, "org-b", "Other org episode")
    response = client.put(
        f"{ADMIN.format(episode_id=other.id)}/xiaoyuzhou",
        headers={"X-Org-Id": "org-a"},
        json={"status": "live", "external_url": "https://www.xiaoyuzhoufm.com/p/1"},
    )
    assert response.status_code == 404

    # Nothing was written for the other tenant.
    from sqlalchemy import select

    rows = session.execute(
        select(DistributionRecord).where(DistributionRecord.episode_id == other.id)
    ).scalars().all()
    assert rows == []

def test_missing_identity_is_rejected_when_principal_is_required(client, session, monkeypatch):
    monkeypatch.setenv("PODCAST_REQUIRE_PRINCIPAL", "1")
    episode = _episode(session, "org-a", "Own episode")

    no_tenant = client.get(ADMIN.format(episode_id=episode.id))
    assert no_tenant.status_code == 401

    no_actor = client.put(
        f"{ADMIN.format(episode_id=episode.id)}/xiaoyuzhou",
        headers={"X-Org-Id": "org-a"},
        json={"status": "live", "external_url": "https://www.xiaoyuzhoufm.com/p/1"},
    )
    assert no_actor.status_code == 401


def test_identity_headers_are_enough_when_principal_is_required(client, session, monkeypatch):
    monkeypatch.setenv("PODCAST_REQUIRE_PRINCIPAL", "1")
    episode = _episode(session, "org-a", "Own episode")

    response = client.put(
        f"{ADMIN.format(episode_id=episode.id)}/xiaoyuzhou",
        headers={"X-Org-Id": "org-a", "X-Site-Id": "site-demo", "X-Actor": "emp-1"},
        json={"status": "live", "external_url": "https://www.xiaoyuzhoufm.com/p/1"},
    )
    assert response.status_code == 200
    assert response.json()["updated_by"] == "emp-1"