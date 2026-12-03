"""Concurrent upsert: many writers on one (episode_id, platform) must not 500."""
from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker

from app.models import DistributionRecord, DistributionStatus, Episode, Platform
from app.schemas import DistributionUpsert
from app.services import distributions as dist_service


def _prepare(tmp_path):
    engine = create_engine(
        f"sqlite:///{(tmp_path / 'concurrent.db').as_posix()}",
        connect_args={"check_same_thread": False, "timeout": 30},
        future=True,
    )
    from app.db import Base

    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False, future=True)
    setup = factory()
    episode = Episode(
        org_id="org-demo",
        site_id="site-demo",
        title="Episode concurrent",
        created_by="tester",
        updated_by="tester",
    )
    setup.add(episode)
    setup.commit()
    setup.refresh(episode)
    episode_id = episode.id
    setup.close()
    return engine, factory, episode_id


def test_eight_concurrent_puts_create_one_record(tmp_path):
    """Eight writers race on the same key: one row, no error, last write wins.

    The database is a file-backed SQLite database shared by all threads. SQLite
    serializes writers with a database lock, so this exercises the atomic
    ON CONFLICT DO UPDATE path rather than lost-update ordering; a duplicate key
    would surface as an IntegrityError, which is exactly what this test rules out.
    """
    engine, factory, episode_id = _prepare(tmp_path)
    statuses = [DistributionStatus.submitted, DistributionStatus.live]
    errors: list[BaseException] = []
    barrier = threading.Barrier(8)

    def worker(index: int) -> None:
        session = factory()
        try:
            barrier.wait(timeout=30)
            episode = dist_service.get_episode(session, episode_id)
            payload = DistributionUpsert(
                platform=Platform.ximalaya,
                status=statuses[index % len(statuses)],
                external_url="https://www.ximalaya.com/x/1",
                updated_by=f"worker-{index}",
            )
            dist_service.upsert_distribution(session, episode, Platform.ximalaya, payload, f"worker-{index}")
            session.commit()
        except BaseException as exc:  # noqa: BLE001 - recorded and asserted below
            errors.append(exc)
            session.rollback()
        finally:
            session.close()

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(worker, range(8)))

    assert errors == []
    check = factory()
    try:
        count = check.execute(
            select(func.count())
            .select_from(DistributionRecord)
            .where(DistributionRecord.episode_id == episode_id)
        ).scalar_one()
        assert count == 1
        record = dist_service.get_distribution(check, episode_id, Platform.ximalaya)
        assert record is not None
        assert record.status in {statuses[0], statuses[1]}
        assert record.external_url == "https://www.ximalaya.com/x/1"
        assert record.updated_by in {f"worker-{i}" for i in range(8)}
    finally:
        check.close()
        engine.dispose()