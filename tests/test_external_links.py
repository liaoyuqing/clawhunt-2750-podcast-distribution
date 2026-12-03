"""Acceptance criterion 3: mini-program external_links only contains live records."""
from __future__ import annotations

LINKS = "/api/mini/podcast/episodes/{episode_id}/external-links"
DIST = "/api/admin/podcast/episodes/{episode_id}/distributions"


def _put(client, episode_id: str, platform: str, payload: dict):
    return client.put(f"{DIST.format(episode_id=episode_id)}/{platform}", json=payload)


def test_only_live_records_appear(client, episode):
    _put(client, episode.id, "xiaoyuzhou", {"status": "live", "external_url": "https://www.xiaoyuzhoufm.com/p/1", "live_at": "2026-11-01T10:00:00Z"})
    _put(client, episode.id, "ximalaya", {"status": "submitted", "external_url": "https://www.ximalaya.com/x/1", "submitted_at": "2026-11-01T10:00:00Z"})
    _put(client, episode.id, "other", {"status": "pending_takedown", "external_url": "https://podcast.example-podcast.example/1"})

    response = client.get(LINKS.format(episode_id=episode.id))
    assert response.status_code == 200
    links = response.json()
    assert len(links) == 1
    assert links[0]["platform"] == "xiaoyuzhou"
    assert links[0]["external_url"] == "https://www.xiaoyuzhoufm.com/p/1"


def test_links_empty_after_takedown(client, episode):
    _put(client, episode.id, "xiaoyuzhou", {"status": "live", "external_url": "https://www.xiaoyuzhoufm.com/p/1", "live_at": "2026-11-01T10:00:00Z"})
    client.post(f"/api/admin/podcast/episodes/{episode.id}/takedown", params={"actor": "staff-a"})
    response = client.get(LINKS.format(episode_id=episode.id))
    assert response.status_code == 200
    assert response.json() == []
