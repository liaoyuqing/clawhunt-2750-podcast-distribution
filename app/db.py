"""Database engine, session factory and schema initialisation.

The connection URL is taken from DATABASE_URL (or a local SQLite fallback).
"""
from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import database_echo, database_url


class Base(DeclarativeBase):
    pass


def build_engine(url: str | None = None, echo: bool | None = None) -> Engine:
    return create_engine(
        url or database_url(),
        echo=database_echo() if echo is None else echo,
        future=True,
        pool_pre_ping=True,
    )


_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        _engine = build_engine()
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(bind=get_engine(), expire_on_commit=False, future=True)
    return _session_factory


def get_db() -> Iterator[Session]:
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()


@contextmanager
def session_scope() -> Iterator[Session]:
    session = get_session_factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def init_db(engine: Engine | None = None) -> None:
    from . import models  # noqa: F401  (register mappers)

    Base.metadata.create_all(engine or get_engine())
