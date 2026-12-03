"""Pydantic request/response schemas and the external_url validator."""
from __future__ import annotations

from datetime import datetime
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator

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

    @field_validator("external_url")
    @classmethod
    def validate_external_url(cls, value: str | None, info: ValidationInfo) -> str | None:
        if value is None:
            return value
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
