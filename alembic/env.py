"""Alembic migration environment.

The database URL is resolved from PODCAST_DATABASE_URL (or DATABASE_URL), with a
local SQLite fallback. render_as_batch is enabled so the same migration set can
run against batch-oriented engines; PostgreSQL and SQLite are the supported
targets. Secrets never live in this file.
"""
from __future__ import annotations

from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app.config import database_url
from app.db import Base
from app import models  # noqa: F401  (register mappers)

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# configparser treats a bare '%' as interpolation syntax, so double the
# percent signs before storing a URL that may carry percent-encoded credentials.
config.set_main_option("sqlalchemy.url", database_url().replace("%", "%%"))

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
