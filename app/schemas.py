"""Pydantic request/response schemas and the external_url validator."""
from __future__ import annotations

from datetime import datetime
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator, model_validator

from .config import get_platform_whitelists, normalize_host
from .models import DistributionStatus, Platform


def is_https_url(value: str) -> bool:
    if not value or not isinstance(value, str):
        return False
    parsed = urlparse(value)
    if parsed.scheme.lower() != "https" or not parsed.netloc:
        return False
    if parsed.username or parsed.password:
        return False
    try:
        port = parsed.port
    except ValueError:
        return False
    if port not in (None, 443):
        return False
    return normalize_host(parsed.hostname or "") != ""


URL_REQUIRED_STATUSES = (DistributionStatus.submitted, DistributionStatus.live)

URL_REQUIRED_MESSAGE = "external_url is required when status is submitted or live"


class DistributionUpsertBody(BaseModel):
    status: DistributionStatus
    external_url: str | None = None
    note: str | None = None
    submitted_at: datetime | None = None
    live_at: datetime | None = None
    updated_by: str | None = None


class DistributionUpsert(BaseModel):
    platform: Platform
    status: DistributionStatus
    external_url: str | None = None
    note: str | None = None
    submitted_at: datetime | None = None
    live_at: datetime | None = None
    updated_by: str | None = None

    @model_validator(mode="after")
    def require_external_url_for_published_statuses(self) -> "DistributionUpsert":
        """A submitted or live record must carry a listening link.

        An empty value would otherwise slip past the field validator (it skips
        None) and store a published record with no link at all. Statuses that
        have no valid listening link yet stay permitted to omit it.
        """
        if self.status in URL_REQUIRED_STATUSES and not (self.external_url or "").strip():
            raise ValueError(URL_REQUIRED_MESSAGE)
        return self

    @field_validator("external_url")
    @classmethod
    def validate_external_url(cls, value: str | None, info: ValidationInfo) -> str | None:
        # An empty string means "no link", the same as an omitted field; the
        # model validator below then decides whether that is allowed.
        if value is None or not value.strip():
            return None
        if not is_https_url(value):
            raise ValueError("external_url must use the https scheme")
        platform = info.data.get("platform")
        if platform is None:
            return value
        whitelists = get_platform_whitelists()
        entry = whitelists.get(platform.value)
        host = urlparse(value).hostname or ""
        if entry is None or not entry.allows(host):
            raise ValueError("external_url host is not in the platform domain whitelist")
        return value


class DistributionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    episode_id: str
    org_id: str
    site_id: str
    platform: Platform
    status: DistributionStatus
    external_url: str | None = None
    submitted_at: datetime | None = None
    live_at: datetime | None = None
    note: str | None = None
    updated_by: str | None = None
    created_at: datetime
    updated_at: datetime


class ExternalLinkOut(BaseModel):
    platform: Platform
    external_url: str


class StaleRecordOut(BaseModel):
    episode_id: str
    platform: Platform
    external_url: str | None = None
    submitted_at: datetime | None = None


def parse_upsert(platform: Platform, body: DistributionUpsertBody) -> DistributionUpsert:
    """Attach the path platform and run the Pydantic validators.

    A ValidationError from here maps to HTTP 422 in the router.
    """
    return DistributionUpsert.model_validate({**body.model_dump(), "platform": platform})
