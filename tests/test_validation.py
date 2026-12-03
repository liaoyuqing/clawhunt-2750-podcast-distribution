"""Acceptance criterion 1: https and whitelist validation returns 422."""
from __future__ import annotations

URL = "/api/admin/podcast/episodes/{episode_id}/distributions/{platform}"


def _put(client, episode_id: str, platform: str, payload: dict):
    return client.put(URL.format(episode_id=episode_id, platform=platform), json=payload)


def test_non_https_url_returns_422(client, episode):
    response = _put(client, episode.id, "ximalaya", {"status": "live", "external_url": "http://www.ximalaya.com/x/1"})
    assert response.status_code == 422


def test_domain_not_in_whitelist_returns_422(client, episode):
    response = _put(client, episode.id, "ximalaya", {"status": "live", "external_url": "https://evil.example.org/x/1"})
    assert response.status_code == 422


def test_whitelist_match_is_per_platform(client, episode):
    ok = _put(client, episode.id, "other", {"status": "live", "external_url": "https://podcast.example-podcast.example/1"})
    assert ok.status_code == 200
    cross = _put(client, episode.id, "other", {"status": "live", "external_url": "https://www.ximalaya.com/x/1"})
    assert cross.status_code == 422


def test_valid_whitelisted_https_url_accepted(client, episode):
    response = _put(
        client,
        episode.id,
        "xiaoyuzhou",
        {"status": "live", "external_url": "https://www.xiaoyuzhoufm.com/p/1", "live_at": "2026-11-01T10:00:00Z"},
    )
    assert response.status_code == 200
    assert response.json()["external_url"] == "https://www.xiaoyuzhoufm.com/p/1"


def test_unknown_status_returns_422(client, episode):
    response = _put(client, episode.id, "ximalaya", {"status": "unknown_state"})
    assert response.status_code == 422
