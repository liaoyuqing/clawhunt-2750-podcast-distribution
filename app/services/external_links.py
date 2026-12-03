"""Mini-program episode detail external link projection."""
from __future__ import annotations

from sqlalchemy.orm import Session

from .distributions import get_live_external_links

__all__ = ["get_live_external_links"]
