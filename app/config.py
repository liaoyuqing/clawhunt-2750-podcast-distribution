"""Application settings loaded from the environment or a local config file.

Secrets and deployment-specific values come from the environment only. The
external-platform domain whitelist is read from a YAML config file (its path
can be overridden with PODCAST_PLATFORMS_CONFIG).
"""
from __future__ import annotations

import os
from pathlib import Path

import yaml

BASE_DIR = Path(__file__).resolve().parent.parent

DEFAULT_PLATFORM_CONFIG = BASE_DIR / "config" / "podcast_platforms.yaml"


def _load_yaml(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle) or {}


class PlatformWhitelist:
    """Allowed domains for one platform: exact match or subdomain."""

    def __init__(self, domains) -> None:
        self.domains = tuple(sorted({d.strip().lower() for d in (domains or []) if d and d.strip()}))

    def allows(self, host: str) -> bool:
        host = (host or "").strip().lower().rstrip(".")
        if not host:
            return False
        for domain in self.domains:
            if host == domain or host.endswith("." + domain):
                return True
        return False

    def __repr__(self) -> str:
        return f"PlatformWhitelist({self.domains!r})"


def load_platform_whitelists(path: Path | None = None) -> dict[str, PlatformWhitelist]:
    cfg_path = path or Path(os.environ.get("PODCAST_PLATFORMS_CONFIG", DEFAULT_PLATFORM_CONFIG))
    raw = _load_yaml(cfg_path)
    platforms = raw.get("platforms") or {}
    result: dict[str, PlatformWhitelist] = {}
    for platform, entry in platforms.items():
        domains = entry.get("allowed_domains") if isinstance(entry, dict) else entry
        result[str(platform)] = PlatformWhitelist(domains or [])
    return result


def get_platform_whitelists() -> dict[str, PlatformWhitelist]:
    return load_platform_whitelists()


def database_url() -> str:
    url = os.environ.get("PODCAST_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if url:
        return url
    return f"sqlite:///{(BASE_DIR / 'podcast_distribution.db').as_posix()}"


def database_echo() -> bool:
    return os.environ.get("DATABASE_ECHO", "").lower() in {"1", "true", "yes"}


def default_owner() -> str:
    return os.environ.get("PODCAST_DEFAULT_OWNER", "podcast-ops")


_DEFAULT_YAML = """# Podcast external-platform domain whitelists.
# external_url must be https and its host must match an allowed domain
# (exact match or subdomain) for the target platform.
platforms:
  xiaoyuzhou:
    allowed_domains:
      - xiaoyuzhoufm.com
  ximalaya:
    allowed_domains:
      - ximalaya.com
  apple_podcasts:
    allowed_domains:
      - podcasts.apple.com
  other:
    allowed_domains:
      - example-podcast.example
"""
