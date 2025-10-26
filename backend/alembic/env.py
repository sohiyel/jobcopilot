import os
from pathlib import Path
from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool

from alembic import context

# Import models for autogenerate
from backend.app.core.settings import Settings
from backend.persistence.models import Base

# this is the Alembic Config object, which provides
# access to the values within the .ini file in use.
config = context.config


def _get_database_url() -> str | None:
    """Return database URL from environment or project settings."""
    database_url = os.getenv("DATABASE_URL")
    if database_url:
        return database_url

    project_root = Path(__file__).resolve().parents[2]
    settings = Settings(_root_path=project_root)
    return settings.database_url


def _to_sync_driver(db_url: str) -> str:
    """Convert async driver URL to sync driver URL for Alembic."""
    if db_url.startswith("postgresql+asyncpg://"):
        return db_url.replace("postgresql+asyncpg://", "postgresql://", 1)
    return db_url


database_url = _get_database_url()
if not database_url:
    raise RuntimeError("DATABASE_URL is not configured for Alembic migrations")

config.set_main_option("sqlalchemy.url", _to_sync_driver(database_url))

# Interpret the config file for Python logging.
# This line sets up loggers basically.
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# add your model's MetaData object here
# for 'autogenerate' support
target_metadata = Base.metadata

# other values from the config, defined by the needs of env.py,
# can be acquired:
# my_important_option = config.get_main_option("my_important_option")
# ... etc.


def run_migrations_offline() -> None:
    """Run migrations in 'offline' mode.

    This configures the context with just a URL
    and not an Engine, though an Engine is acceptable
    here as well.  By skipping the Engine creation
    we don't even need a DBAPI to be available.

    Calls to context.execute() here emit the given string to the
    script output.

    """
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """Run migrations in 'online' mode.

    In this scenario we need to create an Engine
    and associate a connection with the context.

    """
    # Get config section and add connection arguments for psycopg2
    configuration = config.get_section(config.config_ini_section, {})

    # Add connect_args to handle IPv6/IPv4 issues and SSL
    configuration["connect_args"] = {
        "connect_timeout": 10,
        "options": "-c search_path=public",
    }

    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
