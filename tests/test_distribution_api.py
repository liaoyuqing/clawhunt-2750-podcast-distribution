"""GET/PUT distribution endpoints."""
from __future__ import annotations

URL = "/api/admin/podcast/episodes/{episode_id}/distributions"


def _put(client, episode_id: str, platform: str, payload: dict):
    return client.put(f"{URL.format(episode_id=episode_id)}/{platform}", json=payload)


def test_list_distributions_empty(client, episode):
    response = client.get(URL.format(episode_id=episode.id))
    assert response.status_code == 200
    assert response.json() == []


def test_list_distributions_sorted_by_platform(client, episode):
    _put(client, episode.id, "ximalaya", {"status": "submitted", "external_url": "https://www.ximalaya.com/x/1"})
    _put(client, episode.id, "xiaoyuzhou", {"status": "submitted", "external_url": "https://www.xiaoyuzhoufm.com/p/1"})
    _put(client, episode.id, "other", {"status": "not_submitted"})
    response = client.get(URL.format(episode_id=episode.id))
    assert response.status_code == 200
    assert [item["platform"] for item in response.json()] == ["xiaoyuzhou", "ximalaya", "other"]


def test_upsert_updates_same_record(client, episode):
    _put(client, episode.id, "ximalaya", {"status": "submitted", "external_url": "https://www.ximalaya.com/x/1", "submitted_at": "2026-11-01T10:00:00Z"})
    response = _put(client, episode.id, "ximalaya", {"status": "live", "external_url": "https://www.ximalaya.com/x/1", "live_at": "2026-11-03T10:00:00Z"})
    assert response.status_code == 200
    assert response.json()["status"] == "live"
    listing = client.get(URL.format(episode_id=episode.id)).json()
    assert len(listing) == 1
    assert listing[0]["status"] == "live"


def test_unknown_episode_returns_404(client):
    response = client.get(URL.format(episode_id="missing-id"))
    assert response.status_code == 404


def test_invalid_platform_path_returns_422(client, episode):
    response = _put(client, episode.id, "not_a_platform", {"status": "submitted"})
    assert response.status_code == 422