"""
Alembic migration environment for Orus Chatbot.

Uses SYNCHRONOUS psycopg2 driver for migrations (Alembic requirement).
The FastAPI app uses ASYNCHRONOUS asyncpg driver at runtime.

DATABASE_URL env var format for Alembic:
    postgresql+psycopg2://user:password@host:port/dbname

Note: Replace 'asyncpg' with 'psycopg2' in the URL for migrations.
"""

import os
import re
from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool
from alembic import context

# ── Import your models so Alembic can detect them ─────────────────────────────
# This import chain: env.py → app.db.database → app.models.models → Base
# Alembic compares Base.metadata against current DB schema
from app.db.database import Base
import app.models.models  # noqa: F401 — registers all models on Base.metadata

# ── Alembic config object ──────────────────────────────────────────────────────
config = context.config

# ── Set up Python logging from alembic.ini ────────────────────────────────────
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# ── Target metadata for autogenerate ──────────────────────────────────────────
target_metadata = Base.metadata


def get_sync_database_url() -> str:
    """
    Read DATABASE_URL from environment and convert asyncpg → psycopg2.

    The app uses: postgresql+asyncpg://user:pass@host/db
    Alembic needs: postgresql+psycopg2://user:pass@host/db

    We do a simple string replacement. If the URL is already psycopg2,
    this is a no-op.
    """
    url = os.environ.get("DATABASE_URL", config.get_main_option("sqlalchemy.url"))

    if not url:
        raise ValueError(
            "DATABASE_URL is not set. "
            "Export it before running alembic: "
            "export DATABASE_URL=postgresql+asyncpg://..."
        )

    # Convert async driver prefix to sync driver prefix
    url = re.sub(r"^postgresql\+asyncpg", "postgresql+psycopg2", url)
    url = re.sub(r"^postgres://", "postgresql+psycopg2://", url)  # Heroku-style URLs

    return url


def run_migrations_offline() -> None:
    """
    Run migrations in 'offline' mode.

    Generates SQL scripts without connecting to DB.
    Useful for reviewing what Alembic will do before running it.

    Usage: alembic upgrade head --sql
    """
    url = get_sync_database_url()

    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        # Compare server_default values (important for DateTime defaults)
        compare_server_defaults=True,
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """
    Run migrations in 'online' mode (default).

    Creates a real DB connection, applies migrations, commits.
    """
    configuration = config.get_section(config.config_ini_section, {})
    configuration["sqlalchemy.url"] = get_sync_database_url()

    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,  # No pool for migration scripts — one connection, then done
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            # Compare server_default values
            compare_server_defaults=True,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()