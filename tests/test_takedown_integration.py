"""Acceptance criterion 2: takedown cascade creates todos (integration test)."""
from __future__ import annotations

from sqlalchemy import select

from app.models import TakedownTodo, TodoStatus

URL = "/api/admin/podcast/episodes/{episode_id}/distributions"


def _put_live(client, episode_id: str, platform: str, url: str):
    return client.put(f"{URL.format(episode_id=episode_id)}/{platform}", json={"status": "live", "external_url": url, "live_at": "2026-11-01T10:00:00Z"})


def test_takedown_moves_live_records_and_opens_todos(client, episode, session):
    _put_live(client, episode.id, "xiaoyuzhou", "https://www.xiaoyuzhoufm.com/p/1")
    _put_live(client, episode.id, "ximalaya", "https://www.ximalaya.com/x/1")
    client.put(f"{URL.format(episode_id=episode.id)}/apple_podcasts", json={"status": "rejected"})

    response = client.post(f"/api/admin/podcast/episodes/{episode.id}/takedown", params={"actor": "staff-a"})
    assert response.status_code == 200
    assert response.json()["count"] == 2

    listing = client.get(URL.format(episode_id=episode.id)).json()
    statuses = {item["platform"]: item["status"] for item in listing}
    assert statuses["xiaoyuzhou"] == "pending_takedown"
    assert statuses["ximalaya"] == "pending_takedown"
    assert statuses["apple_podcasts"] == "rejected"

    todos = session.execute(select(TakedownTodo).where(TakedownTodo.episode_id == episode.id)).scalars().all()
    assert len(todos) == 2
    assert all(todo.status == TodoStatus.open for todo in todos)
    assert all(todo.title.startswith("去外部平台下架") for todo in todos)


def test_confirm_takedown_marks_taken_down(client, episode, session):
    _put_live(client, episode.id, "ximalaya", "https://www.ximalaya.com/x/1")
    client.post(f"/api/admin/podcast/episodes/{episode.id}/takedown", params={"actor": "staff-a"})

    response = client.post(
        f"{URL.format(episode_id=episode.id)}/ximalaya/confirm-takedown",
        params={"actor": "staff-a"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "taken_down"

    todo = session.execute(select(TakedownTodo).where(TakedownTodo.episode_id == episode.id)).scalars().first()
    assert todo is not None
    assert todo.status == TodoStatus.done
