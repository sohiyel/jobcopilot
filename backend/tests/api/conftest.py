"""Pytest configuration and fixtures for API integration tests."""

import asyncio
import os
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import AsyncClient

# Set test environment variables FIRST, before any backend imports
os.environ["ENVIRONMENT"] = "testing"
os.environ["RATE_LIMIT_ENABLED"] = "false"  # Disable rate limiting for tests
os.environ["SECURITY_MODERATION_STRICT_MODE"] = "true"  # Enable strict moderation for tests

# Load .env file if it exists (for DB_EXTERNAL_PORT and other settings)
env_file = Path(__file__).parent.parent.parent.parent / ".env"
if env_file.exists():
    with open(env_file) as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                # Override certain settings for tests
                if key in ["SECURITY_MODERATION_STRICT_MODE", "RATE_LIMIT_ENABLED", "ENVIRONMENT"]:
                    continue  # Skip these - already set above
                if key not in os.environ:  # Don't override existing env vars
                    os.environ[key] = value

# Set OpenAI API key after loading .env
os.environ["OPENAI_API_KEY"] = os.getenv("OPENAI_API_KEY", "test-key-placeholder")


def pytest_configure(config):
    """Configure pytest with custom markers."""
    config.addinivalue_line(
        "markers", "requires_db: mark test as requiring a database (skip if db unavailable)"
    )
    config.addinivalue_line(
        "markers", "requires_llm: mark test as requiring a valid LLM API key (skip if unavailable)"
    )


def pytest_collection_modifyitems(config, items):
    """Auto-mark integration tests as requiring database and skip if DB unavailable."""
    import asyncpg

    # Check if database is available
    db_available = False
    try:
        # Try to connect to test database synchronously during collection
        import asyncio

        async def check_db():
            try:
                # Use DB_EXTERNAL_PORT from env, fallback to 5432
                db_port = int(os.getenv("DB_EXTERNAL_PORT", "5432"))
                conn = await asyncpg.connect(
                    host="localhost",
                    port=db_port,
                    user="postgres",
                    password="postgres",
                    database="agent_test",
                    timeout=2,
                )
                await conn.close()
                return True
            except Exception:
                return False

        # Use new event loop to avoid conflicts with pytest-asyncio
        loop = asyncio.new_event_loop()
        try:
            db_available = loop.run_until_complete(check_db())
        finally:
            loop.close()
    except Exception:
        pass

    # Check if valid LLM API key is available
    llm_api_key = os.getenv("OPENAI_API_KEY", "")
    llm_available = bool(
        llm_api_key and llm_api_key != "test-key-placeholder" and llm_api_key.startswith("sk-")
    )

    skip_db = pytest.mark.skip(reason="Test database not available (run docker-compose up db)")
    skip_llm = pytest.mark.skip(reason="Valid LLM API key not available (set OPENAI_API_KEY)")

    for item in items:
        # Mark all integration tests that need database
        if "api_integration" in str(item.fspath):
            # Skip validation-only tests that don't need database
            if any(keyword in item.name for keyword in ["validation", "invalid", "empty_message"]):
                continue
            # All other integration tests require database
            item.add_marker(pytest.mark.requires_db)
            if not db_available:
                item.add_marker(skip_db)

            # Mark tests that require LLM (chat tests without mocking)
            if "test_chat" in str(item.fspath) and "validation" not in item.name:
                item.add_marker(pytest.mark.requires_llm)
                if not llm_available:
                    item.add_marker(skip_llm)


@pytest_asyncio.fixture
async def client(request):
    """Create an async HTTP client for testing the API using ASGI transport.

    Uses ASGITransport to test the application in-process without requiring
    a running server. Sets up database for tests that need it.

    Note: Database setup is handled by marking tests with requires_db, which
    skips them if DB is unavailable. This fixture no longer requires DB fixtures
    to prevent hanging when DB is not available.
    """
    from httpx import ASGITransport

    # Clear settings cache to pick up test environment variables
    from backend.app.core.settings import get_settings

    get_settings.cache_clear()

    # Reconfigure security with test settings
    from backend.security import configure_default_redactor, configure_moderation

    settings = get_settings()

    configure_default_redactor(
        enabled=settings.security_pii_redaction_enabled,
        redact_emails=settings.security_redact_emails,
        redact_phones=settings.security_redact_phones,
        redact_ssn=settings.security_redact_ssn,
        redact_credit_cards=settings.security_redact_credit_cards,
        redact_api_keys=settings.security_redact_api_keys,
        redact_ip_addresses=settings.security_redact_ip_addresses,
        redact_addresses=settings.security_redact_addresses,
    )

    configure_moderation(
        enabled=settings.security_moderation_enabled,
        enable_injection_check=settings.security_moderation_check_injection,
        enable_length_check=settings.security_moderation_check_length,
        max_content_length=settings.security_moderation_max_content_length,
        strict_mode=settings.security_moderation_strict_mode,
        blocked_strings=settings.parsed_moderation_blocked_strings,
    )

    from backend.app.main import app

    transport = ASGITransport(app=app)

    # Increased timeout for slower models (e.g., GPT-5) and hybrid requests with tools + RAG
    async with AsyncClient(
        transport=transport, base_url="http://testserver", timeout=90.0
    ) as client:
        yield client


@pytest.fixture(autouse=True)
async def cleanup_between_tests():
    """Clean up database connections between tests."""
    yield
    # Close database connections to prevent event loop issues
    from backend.persistence import close_db

    await close_db()
    # Add small delay after each test
    await asyncio.sleep(0.5)
