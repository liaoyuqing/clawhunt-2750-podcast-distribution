"""Podcast distribution routes: admin listing/upsert, takedown, links, reminders."""
from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.encoders import jsonable_encoder
from pydantic import ValidationError
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Platform
from ..schemas import (
    DistributionOut,
    DistributionUpsertBody,
    ExternalLinkOut,
    StaleRecordOut,
    parse_upsert,
)
from ..services import distributions as dist_service
from ..services import external_links as links_service
from ..services import reminders
from ..services import takedown as takedown_service

router = APIRouter(prefix="/api", tags=["podcast-distribution"])


def current_actor(x_actor: str | None = Header(None, alias="X-Actor")) -> str:
    """Placeholder identity seam for the S2-IAM order.

    Authentication is delivered by S2-IAM, which is a separate order; this one
    only needs the acting employee to stamp updated_by. Until S2-IAM lands, the
    caller sends the acting employee in the X-Actor header. After S2-IAM is
    integrated this dependency becomes the single place to read the principal
    resolved from the access token instead of the header.
    """
    return (x_actor or "").strip() or "podcast-ops"


def _episode_or_404(session: Session, episode_id: str):
    episode = dist_service.get_episode(session, episode_id)
    if episode is None:
        raise HTTPException(status_code=404, detail="episode not found")
    return episode


@router.get("/admin/podcast/episodes/{episode_id}/distributions", response_model=list[DistributionOut])
def list_distributions(episode_id: str, session: Session = Depends(get_db)) -> list[DistributionOut]:
    """Return every platform record of the episode, ordered by platform."""
    episode = _episode_or_404(session, episode_id)
    records = dist_service.list_distributions(session, episode.id)
    return [DistributionOut.model_validate(record) for record in records]


@router.put("/admin/podcast/episodes/{episode_id}/distributions/{platform}", response_model=DistributionOut)
def upsert_distribution(
    episode_id: str,
    platform: Platform,
    body: DistributionUpsertBody,
    session: Session = Depends(get_db),
    actor: str = Depends(current_actor),
) -> DistributionOut:
    """Upsert one platform record; invalid https or non-whitelisted host yields 422."""
    episode = _episode_or_404(session, episode_id)
    try:
        payload = parse_upsert(platform, body)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=jsonable_encoder(exc.errors())) from exc
    actor = body.updated_by or actor
    record = dist_service.upsert_distribution(session, episode, platform, payload, actor)
    session.commit()
    return DistributionOut.model_validate(record)


@router.post("/admin/podcast/episodes/{episode_id}/takedown")
def takedown_episode(
    episode_id: str,
    session: Session = Depends(get_db),
    actor: str = Query("podcast-ops"),
) -> dict:
    """Take the episode down: live records become pending_takedown with tasks."""
    episode = _episode_or_404(session, episode_id)
    tasks = takedown_service.takedown_episode(session, episode, actor)
    session.commit()
    return {"episode_id": episode.id, "count": len(tasks), "tasks": [task.title for task in tasks]}


@router.post("/admin/podcast/episodes/{episode_id}/distributions/{platform}/confirm-takedown", response_model=DistributionOut)
def confirm_takedown(
    episode_id: str,
    platform: Platform,
    session: Session = Depends(get_db),
    actor: str = Query("podcast-ops"),
) -> DistributionOut:
    """Employee confirms the external takedown and the record becomes taken_down."""
    episode = _episode_or_404(session, episode_id)
    record = dist_service.get_distribution(session, episode.id, platform)
    if record is None:
        raise HTTPException(status_code=404, detail="distribution record not found")
    takedown_service.confirm_takedown(session, record, actor)
    session.commit()
    return DistributionOut.model_validate(record)


@router.get("/mini/podcast/episodes/{episode_id}/external-links", response_model=list[ExternalLinkOut])
def external_links(episode_id: str, session: Session = Depends(get_db)) -> list[ExternalLinkOut]:
    """Mini-program episode detail external_links: live records only."""
    _episode_or_404(session, episode_id)
    links = links_service.get_live_external_links(session, episode_id)
    return [ExternalLinkOut.model_validate(link) for link in links]


@router.get("/admin/podcast/distributions/stale-submitted", response_model=list[StaleRecordOut])
def stale_submitted(
    now: datetime | None = Query(None),
    days: int = Query(7, ge=0, le=3650),
    session: Session = Depends(get_db),
) -> list[StaleRecordOut]:
    """Records submitted for more than the given days and still not live."""
    records = reminders.stale_submitted(session, now=now, days=days)
    return [
        StaleRecordOut.model_validate({
            "episode_id": record.episode_id,
            "platform": record.platform,
            "external_url": record.external_url,
            "submitted_at": record.submitted_at,
        })
        for record in records
    ]
