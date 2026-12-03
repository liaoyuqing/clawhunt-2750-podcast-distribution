"""Shared pytest fixtures: an isolated SQLite session and a TestClient."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.main import app
from app.models import Episode, EpisodeStatus


@pytest.fixture()
def engine():
    eng = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    Base.metadata.create_all(eng)
    yield eng
    eng.dispose()


@pytest.fixture()
def session_factory(engine):
    return sessionmaker(bind=engine, expire_on_commit=False, future=True)


@pytest.fixture()
def session(session_factory):
    db = session_factory()
    yield db
    db.close()


@pytest.fixture()
def episode(session):
    ep = Episode(
        org_id="org-demo",
        site_id="site-demo",
        title="Episode one",
        status=EpisodeStatus.published,
        created_by="tester",
        updated_by="tester",
    )
    session.add(ep)
    session.commit()
    session.refresh(ep)
    return ep


@pytest.fixture()
def client(session):
    def _override_get_db():
        yield session

    app.dependency_overrides[get_db] = _override_get_db
    yield TestClient(app)
    app.dependency_overrides.clear()
