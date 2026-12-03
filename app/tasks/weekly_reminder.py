"""Weekly reminder task (runs on Mondays).

Lists distribution records that have been submitted for more than 7 days and
are still not live. Time is injectable so the rule is unit testable.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from ..db import session_scope
from ..services import reminders


def run(now: datetime | None = None, org_id: str | None = None, site_id: str | None = None) -> list[dict]:
    moment = now or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    with session_scope() as session:
        records = reminders.stale_submitted(session, now=moment, org_id=org_id, site_id=site_id)
        return [
            {
                "episode_id": record.episode_id,
                "platform": record.platform,
                "external_url": record.external_url,
                "submitted_at": record.submitted_at,
            }
            for record in records
        ]


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser(description="Weekly podcast distribution reminder")
    parser.add_argument("--now", help="ISO-8601 reference time (defaults to now, UTC)")
    args = parser.parse_args()
    moment = datetime.fromisoformat(args.now) if args.now else datetime.now(timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    items = run(now=moment)
    print(json.dumps({"count": len(items), "items": items}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
