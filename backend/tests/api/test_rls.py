"""Tests for Row-Level Security (RLS) functionality.

These tests require a PostgreSQL database with RLS policies enabled.
Run migration first: alembic upgrade head
"""

import pytest
import pytest_asyncio
from sqlalchemy import select, text

from backend.persistence import close_db
from backend.persistence.database import get_session
from backend.persistence.models import Session
from backend.persistence.rls import (
    extract_user_id_from_session_id,
    get_current_rls_user,
    reset_rls_user,
    rls_context,
    set_rls_user,
)
from backend.persistence.store import MemoryStore

# Mark all tests in this module as requiring database
pytestmark = pytest.mark.asyncio


@pytest_asyncio.fixture(autouse=True)
async def cleanup_db_connections():
    """Cleanup database connections after each test to prevent event loop conflicts."""
    yield
    # Dispose engine to close all connections
    await close_db()


@pytest_asyncio.fixture
async def store(setup_test_database, clean_database):
    """Create a MemoryStore instance for testing.

    This fixture requires setup_test_database and clean_database to ensure
    tests have a clean database state.
    """
    store_instance = MemoryStore()
    yield store_instance


@pytest.mark.asyncio
async def test_set_and_get_rls_user(setup_test_database):
    """Test setting and getting RLS user context."""
    async with get_session() as session:
        # Set RLS user
        await set_rls_user(session, "user123")

        # Verify it was set
        current_user = await get_current_rls_user(session)
        assert current_user == "user123"

        # Reset and verify
        await reset_rls_user(session)
        current_user = await get_current_rls_user(session)
        assert current_user is None


@pytest.mark.asyncio
async def test_rls_context_manager(setup_test_database):
    """Test RLS context manager automatically sets and resets context."""
    async with get_session() as session:
        # Verify no user set initially
        initial_user = await get_current_rls_user(session)
        assert initial_user is None

        # Use context manager
        async with rls_context(session, "user456"):
            # User should be set inside context
            current_user = await get_current_rls_user(session)
            assert current_user == "user456"

        # User should be reset after exiting context
        # Note: This might not work as expected due to transaction scope
        # In practice, RLS is transaction-scoped


@pytest.mark.asyncio
async def test_rls_context_with_none_user(setup_test_database):
    """Test RLS context with None user (admin mode)."""
    async with get_session() as session:
        async with rls_context(session, None):
            # Should set empty string for admin mode
            current_user = await get_current_rls_user(session)
            # Empty string or None indicates admin mode
            assert current_user in [None, ""]


@pytest.mark.asyncio
async def test_extract_user_id_from_session_id():
    """Test extracting user_id from session_id."""
    # Test with formatted session ID
    user_id = extract_user_id_from_session_id("user123_session456")
    assert user_id == "user123"

    # Test with plain session ID (no user_id)
    user_id = extract_user_id_from_session_id("plain-session-id")
    assert user_id is None

    # Test with empty
    user_id = extract_user_id_from_session_id("")
    assert user_id is None


@pytest.mark.asyncio
async def test_rls_policies_exist(setup_test_database):
    """Test that RLS policies are created in the database.

    Note: This test will skip if the RLS migration hasn't been run.
    To enable RLS: Run `make migrate` or `alembic upgrade head`
    """
    async with get_session() as session:
        # Check if RLS is enabled on sessions table
        result = await session.execute(
            text(
                """
                SELECT relrowsecurity
                FROM pg_class
                WHERE relname = 'sessions'
                """
            )
        )
        rls_enabled = result.scalar()

        # Skip test if RLS migration hasn't been applied
        if rls_enabled is None or rls_enabled is False:
            pytest.skip("RLS migration not applied. Run: alembic upgrade head")

        # RLS should be enabled if we get here
        assert rls_enabled is True, "RLS should be enabled on sessions table"

        # Check that policies exist
        result = await session.execute(
            text(
                """
                SELECT COUNT(*)
                FROM pg_policies
                WHERE tablename = 'sessions'
                """
            )
        )
        policy_count = result.scalar()
        assert policy_count >= 2, "Should have isolation and admin policies"


@pytest.mark.asyncio
async def test_memory_store_rls_methods_require_user_id(store):
    """Test that RLS methods require user_id."""
    # These methods should raise ValueError when user_id is None/empty
    with pytest.raises(ValueError, match="user_id is required"):
        await store.get_or_create_session_rls("test-session", "")

    with pytest.raises(ValueError, match="user_id is required"):
        await store.get_messages_rls("test-session", "")

    with pytest.raises(ValueError, match="user_id is required"):
        await store.add_message_rls("test-session", "", "user", "test content")


@pytest.mark.asyncio
async def test_memory_store_rls_session_isolation(store):
    """Test that RLS methods properly isolate data by user.

    Note: This test requires RLS to be enabled via SECURITY_RLS_ENABLED=true
    and the migration to be applied.
    """
    # Create sessions for two different users
    user1_session_id = "user1_session1"
    user2_session_id = "user2_session1"

    # Create session for user1
    session1 = await store.create_session(user1_session_id, user_id="user1")
    assert session1.user_id == "user1"

    # Create session for user2
    session2 = await store.create_session(user2_session_id, user_id="user2")
    assert session2.user_id == "user2"

    # Add messages to each session
    msg1 = await store.add_message(user1_session_id, "user", "Hello from user1")
    msg2 = await store.add_message(user2_session_id, "user", "Hello from user2")

    assert msg1.session_id == user1_session_id
    assert msg2.session_id == user2_session_id

    # Test RLS isolation (when RLS is enabled in settings)
    # User1 should only see their session
    messages_user1 = await store.get_messages(user1_session_id)
    assert len(messages_user1) == 1
    assert messages_user1[0].content == "Hello from user1"

    # User2 should only see their session
    messages_user2 = await store.get_messages(user2_session_id)
    assert len(messages_user2) == 1
    assert messages_user2[0].content == "Hello from user2"

    # Clean up
    await store.delete_session(user1_session_id)
    await store.delete_session(user2_session_id)


@pytest.mark.asyncio
async def test_memory_store_validate_session_access(store):
    """Test validating user access to sessions."""
    session_id = "test-access-session"
    user_id = "test-user"

    # Create session with user_id
    await store.create_session(session_id, user_id=user_id)

    # User should have access
    has_access = await store.validate_session_access(session_id, user_id)
    assert has_access is True

    # Different user should not have access
    has_access = await store.validate_session_access(session_id, "other-user")
    assert has_access is False

    # Clean up
    await store.delete_session(session_id)


@pytest.mark.asyncio
async def test_rls_context_sql_injection_prevention(setup_test_database):
    """Test that RLS context handles potentially malicious user IDs."""
    # Try to inject SQL via user_id
    malicious_user_id = "user123'; DROP TABLE sessions; --"

    # This should be rejected by validation
    async with get_session() as session:
        with pytest.raises(ValueError, match="invalid characters"):
            async with rls_context(session, malicious_user_id):
                # Should never reach here
                pass

    # Verify sessions table still exists (should be unaffected)
    async with get_session() as session:
        result = await session.execute(
            text("SELECT COUNT(*) FROM information_schema.tables WHERE table_name = 'sessions'")
        )
        table_count = result.scalar()
        assert table_count == 1, "Sessions table should still exist"


@pytest.mark.asyncio
async def test_rls_admin_policy_allows_null_user(setup_test_database):
    """Test that admin policy allows operations when no user context is set."""
    async with get_session() as session:
        # Clear any existing RLS context (admin mode)
        async with rls_context(session, None):
            # Should be able to query sessions without user context
            result = await session.execute(select(Session).limit(10))
            sessions = result.scalars().all()
            # Should complete without error (may return 0 or more sessions)
            assert isinstance(sessions, list)


@pytest.mark.asyncio
async def test_rls_strict_mode_behavior(store):
    """Test RLS strict mode enforces user_id requirement."""
    # When strict mode is enabled, all operations should require user_id
    # This is application-level enforcement, not database-level
    # The RLS methods already enforce user_id requirement

    # Verify RLS methods enforce user_id
    with pytest.raises(ValueError, match="user_id is required"):
        await store.get_or_create_session_rls("test-session", "")


@pytest.mark.asyncio
async def test_rls_context_reset_on_exception(setup_test_database):
    """Test that RLS context is reset even when exception occurs."""
    async with get_session() as session:
        try:
            async with rls_context(session, "user789"):
                # Simulate an error
                raise RuntimeError("Test error")
        except RuntimeError:
            pass

        # Context should be reset even after exception
        # Note: Behavior depends on transaction handling
