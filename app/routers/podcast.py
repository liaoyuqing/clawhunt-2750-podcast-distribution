"""Podcast distribution routes: admin listing/upsert, takedown, links, reminders."""
from __future__ import annotations

import os
from dataclasses import dataclass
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


@dataclass(frozen=True)
class TenantScope:
    """The tenant the current request may read and write."""

    org_id: str | None
    site_id: str | None


def _principal_required() -> bool:
    """Whether the placeholder identity headers are mandatory.

    The flag is read from the environment on every request so a deployment can
    switch the service to fail-closed without a code change. It is off by
    default so the local test run and the single-tenant development setup need
    no headers, and it is the switch to turn on before the service is reachable
    from anywhere untrusted, until S2-IAM supplies real principals.
    """
    raw = (os.environ.get("PODCAST_REQUIRE_PRINCIPAL") or "").strip().lower()
    return raw in {"1", "true", "yes", "on"}


def current_actor(x_actor: str | None = Header(None, alias="X-Actor")) -> str:
    """Placeholder identity seam for the S2-IAM order.

    Authentication is delivered by S2-IAM, which is a separate order; this one
    only needs the acting employee to stamp updated_by. Until S2-IAM lands, the
    caller sends the acting employee in the X-Actor header. After S2-IAM is
    integrated this dependency becomes the single place to read the principal
    resolved from the access token instead of the header.
    """
    actor = (x_actor or "").strip()
    if actor:
        return actor
    if _principal_required():
        raise HTTPException(status_code=401, detail="X-Actor header is required")
    return "podcast-ops"


def current_scope(
    x_org_id: str | None = Header(None, alias="X-Org-Id"),
    x_site_id: str | None = Header(None, alias="X-Site-Id"),
) -> TenantScope:
    """The tenant seam, filled by the gateway until S2-IAM owns it.

    Admin endpoints take the tenant from X-Org-Id / X-Site-Id; the mini-program
    endpoints have the same headers injected by the gateway that serves the
    WeChat client. When S2-IAM is integrated this dependency reads the tenant
    from the resolved principal instead, and every route keeps working unchanged.
    An absent header means no tenant filter, which is the single-tenant default
    used by the local test run.
    """
    org_id = (x_org_id or "").strip() or None
    site_id = (x_site_id or "").strip() or None
    if _principal_required() and org_id is None:
        # Fail closed: an unauthenticated caller must never read across tenants.
        raise HTTPException(status_code=401, detail="X-Org-Id header is required")
    return TenantScope(org_id=org_id, site_id=site_id)


def _episode_or_404(session: Session, episode_id: str, scope: TenantScope):
    """Load the episode inside the caller's tenant.

    An episode belonging to another org is reported as 404, the same response
    as a missing one, so the endpoint does not disclose that it exists.
    """
    episode = dist_service.get_episode(session, episode_id, org_id=scope.org_id, site_id=scope.site_id)
    if episode is None:
        raise HTTPException(status_code=404, detail="episode not found")
    return episode


@router.get("/admin/podcast/episodes/{episode_id}/distributions", response_model=list[DistributionOut])
def list_distributions(
    episode_id: str,
    session: Session = Depends(get_db),
    scope: TenantScope = Depends(current_scope),
) -> list[DistributionOut]:
    """Return every platform record of the episode, ordered by platform."""
    episode = _episode_or_404(session, episode_id, scope)
    records = dist_service.list_distributions(session, episode.id, org_id=scope.org_id, site_id=scope.site_id)
    return [DistributionOut.model_validate(record) for record in records]


@router.put("/admin/podcast/episodes/{episode_id}/distributions/{platform}", response_model=DistributionOut)
def upsert_distribution(
    episode_id: str,
    platform: Platform,
    body: DistributionUpsertBody,
    session: Session = Depends(get_db),
    actor: str = Depends(current_actor),
    scope: TenantScope = Depends(current_scope),
) -> DistributionOut:
    """Upsert one platform record; invalid https or non-whitelisted host yields 422."""
    episode = _episode_or_404(session, episode_id, scope)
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
    actor: str = Depends(current_actor),
    scope: TenantScope = Depends(current_scope),
) -> dict:
    """Take the episode down: live records become pending_takedown with tasks."""
    episode = _episode_or_404(session, episode_id, scope)
    tasks = takedown_service.takedown_episode(session, episode, actor)
    session.commit()
    return {"episode_id": episode.id, "count": len(tasks), "tasks": [task.title for task in tasks]}


@router.post("/admin/podcast/episodes/{episode_id}/distributions/{platform}/confirm-takedown", response_model=DistributionOut)
def confirm_takedown(
    episode_id: str,
    platform: Platform,
    session: Session = Depends(get_db),
    actor: str = Depends(current_actor),
    scope: TenantScope = Depends(current_scope),
) -> DistributionOut:
    """Employee confirms the external takedown and the record becomes taken_down."""
    episode = _episode_or_404(session, episode_id, scope)
    record = dist_service.get_distribution(session, episode.id, platform, org_id=scope.org_id, site_id=scope.site_id)
    if record is None:
        raise HTTPException(status_code=404, detail="distribution record not found")
    takedown_service.confirm_takedown(session, record, actor)
    session.commit()
    return DistributionOut.model_validate(record)


@router.get("/mini/podcast/episodes/{episode_id}/external-links", response_model=list[ExternalLinkOut])
def external_links(
    episode_id: str,
    session: Session = Depends(get_db),
    scope: TenantScope = Depends(current_scope),
) -> list[ExternalLinkOut]:
    """Mini-program episode detail external_links: live records only."""
    episode = _episode_or_404(session, episode_id, scope)
    links = links_service.get_live_external_links(session, episode.id, org_id=scope.org_id, site_id=scope.site_id)
    return [ExternalLinkOut.model_validate(link) for link in links]


@router.get("/admin/podcast/distributions/stale-submitted", response_model=list[StaleRecordOut])
def stale_submitted(
    now: datetime | None = Query(None),
    days: int = Query(7, ge=0, le=3650),
    session: Session = Depends(get_db),
    scope: TenantScope = Depends(current_scope),
) -> list[StaleRecordOut]:
    """Records submitted for more than the given days and still not live."""
    records = reminders.stale_submitted(
        session, now=now, days=days, org_id=scope.org_id, site_id=scope.site_id
    )
    return [
        StaleRecordOut.model_validate({
            "episode_id": record.episode_id,
            "platform": record.platform,
            "external_url": record.external_url,
            "submitted_at": record.submitted_at,
        })
        for record in records
    ]