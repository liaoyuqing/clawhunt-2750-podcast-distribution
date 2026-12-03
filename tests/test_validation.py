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

def test_percent_encoded_host_is_rejected(client, episode):
    # An encoded host must not be decoded into a whitelisted domain.
    response = _put(client, episode.id, "ximalaya", {"status": "live", "external_url": "https://www%2Eximalaya%2Ecom/x/1"})
    assert response.status_code == 422


def test_userinfo_and_port_hosts_are_rejected(client, episode):
    # A whitelisted domain used as userinfo or with an extra port is not accepted.
    userinfo = _put(client, episode.id, "ximalaya", {"status": "live", "external_url": "https://www.ximalaya.com@evil.example.org/x/1"})
    assert userinfo.status_code == 422
    port = _put(client, episode.id, "ximalaya", {"status": "live", "external_url": "https://www.ximalaya.com:8443/x/1"})
    assert port.status_code == 422

def test_missing_external_url_when_live_returns_422(client, episode):
    response = _put(client, episode.id, "ximalaya", {"status": "live"})
    assert response.status_code == 422
    assert "external_url is required" in str(response.json())


def test_missing_external_url_when_submitted_returns_422(client, episode):
    response = _put(client, episode.id, "apple_podcasts", {"status": "submitted"})
    assert response.status_code == 422
    assert "external_url is required" in str(response.json())


def test_empty_external_url_allowed_when_not_submitted(client, episode):
    response = _put(client, episode.id, "other", {"status": "not_submitted"})
    assert response.status_code == 200
    assert response.json()["external_url"] is None
    rejected = _put(client, episode.id, "xiaoyuzhou", {"status": "rejected", "external_url": ""})
    assert rejected.status_code == 200