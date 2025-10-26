"""Pytest configuration for backend tests."""

import os
from pathlib import Path
from warnings import filterwarnings

import pytest_asyncio

# Load .env file first if it exists (for DB_EXTERNAL_PORT and other settings)
env_file = Path(__file__).parent.parent.parent / ".env"
if env_file.exists():
    with open(env_file) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                if key not in os.environ:  # Don't override existing env vars
                    os.environ[key] = value

# Set test database URL before importing anything else (unless already set)
# Use DB_EXTERNAL_PORT from environment, fallback to 5432
if "DATABASE_URL" not in os.environ:
    db_port = os.getenv("DB_EXTERNAL_PORT", "5432")
    os.environ["DATABASE_URL"] = (
        f"postgresql+asyncpg://postgres:postgres@localhost:{db_port}/agent_test"
    )

# Disable rate limiting for tests
os.environ["RATE_LIMIT_ENABLED"] = "false"

filterwarnings(
    "ignore",
    category=PendingDeprecationWarning,
    module="starlette.formparsers",
)


@pytest_asyncio.fixture(scope="function")
async def setup_test_database():
    """Set up test database for tests that need it.

    Not autouse - tests must explicitly request this fixture if they need a real database.
    """
    from backend.persistence import close_db, init_db

    # Initialize database tables
    await init_db()

    yield

    # Clean up
    await close_db()


@pytest_asyncio.fixture
async def clean_database():
    """Clean database between tests.

    This fixture is not autouse. Tests that need database cleaning should request it explicitly.
    """
    from sqlalchemy import text

    from backend.persistence.database import get_session

    # Clean up data before each test
    async with get_session() as session:
        # Delete from JobCopilot tables (B4)
        await session.execute(text("DELETE FROM generations"))
        await session.execute(text("DELETE FROM embeddings"))
        await session.execute(text("DELETE FROM chunks"))
        await session.execute(text("DELETE FROM documents"))
        await session.execute(text("DELETE FROM profiles"))
        # Delete from memory tables
        await session.execute(text("DELETE FROM messages"))
        await session.execute(text("DELETE FROM sessions"))
        await session.commit()

    yield

    # Clean up after test too
    async with get_session() as session:
        # Delete from JobCopilot tables (B4)
        await session.execute(text("DELETE FROM generations"))
        await session.execute(text("DELETE FROM embeddings"))
        await session.execute(text("DELETE FROM chunks"))
        await session.execute(text("DELETE FROM documents"))
        await session.execute(text("DELETE FROM profiles"))
        # Delete from memory tables
        await session.execute(text("DELETE FROM messages"))
        await session.execute(text("DELETE FROM sessions"))
        await session.commit()
