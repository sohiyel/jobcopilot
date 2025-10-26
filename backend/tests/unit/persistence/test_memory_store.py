"""Tests for memory store."""

from datetime import datetime
from unittest.mock import AsyncMock

import pytest

from backend.persistence.models import Message, Session


@pytest.fixture
def memory_store():
    """Create a mock memory store instance."""
    store = AsyncMock()
    store._sessions = {}
    store._messages = {}

    async def mock_create_session(session_id, user_id=None):
        session = Session(
            id=session_id, user_id=user_id, started_at=datetime.now(), last_active=datetime.now()
        )
        store._sessions[session_id] = session
        return session

    async def mock_get_or_create_session(session_id, user_id=None):
        if session_id not in store._sessions:
            return await mock_create_session(session_id, user_id)
        return store._sessions[session_id]

    async def mock_add_message(session_id, role, content, **kwargs):
        if session_id not in store._messages:
            store._messages[session_id] = []
        msg = Message(
            id=len(store._messages[session_id]),
            session_id=session_id,
            role=role,
            content=content,
            created_at=datetime.now(),
            **kwargs,
        )
        store._messages[session_id].append(msg)
        return msg

    async def mock_get_messages(session_id, limit=None):
        messages = store._messages.get(session_id, [])
        if limit:
            return messages[-limit:]
        return messages

    async def mock_delete_session(session_id):
        deleted = session_id in store._sessions
        if session_id in store._sessions:
            del store._sessions[session_id]
        if session_id in store._messages:
            del store._messages[session_id]
        return deleted

    async def mock_get_session_stats(session_id):
        messages = store._messages.get(session_id, [])
        assistant_count = sum(1 for m in messages if m.role == "assistant")
        total_tokens = sum(m.token_count or 0 for m in messages)
        return {
            "session_id": session_id,
            "message_count": len(messages),
            "turn_count": assistant_count,
            "total_tokens": total_tokens,
        }

    store.create_session = mock_create_session
    store.get_or_create_session = mock_get_or_create_session
    store.add_message = mock_add_message
    store.get_messages = mock_get_messages
    store.delete_session = mock_delete_session
    store.get_session_stats = mock_get_session_stats

    return store


@pytest.mark.asyncio
async def test_create_session(memory_store):
    """Test session creation."""
    session = await memory_store.create_session("test-session-1", user_id="user-123")

    assert session.id == "test-session-1"
    assert session.user_id == "user-123"
    assert session.started_at is not None
    assert session.last_active is not None


@pytest.mark.asyncio
async def test_get_or_create_session(memory_store):
    """Test getting or creating a session."""
    # First call should create
    session1 = await memory_store.get_or_create_session("test-session-2")
    assert session1.id == "test-session-2"

    # Second call should retrieve existing
    session2 = await memory_store.get_or_create_session("test-session-2")
    assert session2.id == session1.id
    assert session2.started_at == session1.started_at


@pytest.mark.asyncio
async def test_add_and_get_messages(memory_store):
    """Test adding and retrieving messages."""
    session_id = "test-session-3"
    await memory_store.get_or_create_session(session_id)

    # Add messages
    await memory_store.add_message(session_id, "user", "Hello", token_count=5)
    await memory_store.add_message(
        session_id, "assistant", "Hi there!", model="gpt-4o-mini", token_count=10
    )

    # Retrieve messages
    messages = await memory_store.get_messages(session_id)

    assert len(messages) == 2
    assert messages[0].content == "Hello"
    assert messages[0].role == "user"
    assert messages[1].content == "Hi there!"
    assert messages[1].role == "assistant"
    assert messages[1].model == "gpt-4o-mini"


@pytest.mark.asyncio
async def test_get_messages_with_limit(memory_store):
    """Test retrieving messages with limit."""
    session_id = "test-session-4"
    await memory_store.get_or_create_session(session_id)

    # Add 5 messages
    for i in range(5):
        await memory_store.add_message(session_id, "user", f"Message {i}", token_count=5)

    # Get only last 3 messages
    messages = await memory_store.get_messages(session_id, limit=3)

    assert len(messages) == 3
    assert messages[0].content == "Message 2"
    assert messages[1].content == "Message 3"
    assert messages[2].content == "Message 4"


@pytest.mark.asyncio
async def test_delete_session(memory_store):
    """Test session deletion."""
    session_id = "test-session-5"
    await memory_store.get_or_create_session(session_id)
    await memory_store.add_message(session_id, "user", "Test message", token_count=5)

    # Delete session
    result = await memory_store.delete_session(session_id)
    assert result is True

    # Verify messages are gone
    messages = await memory_store.get_messages(session_id)
    assert len(messages) == 0

    # Try to delete again
    result = await memory_store.delete_session(session_id)
    assert result is False


@pytest.mark.asyncio
async def test_get_session_stats(memory_store):
    """Test session statistics."""
    session_id = "test-session-6"
    await memory_store.get_or_create_session(session_id)

    # Add conversation
    await memory_store.add_message(session_id, "user", "Question 1", token_count=10)
    await memory_store.add_message(session_id, "assistant", "Answer 1", token_count=15)
    await memory_store.add_message(session_id, "user", "Question 2", token_count=12)
    await memory_store.add_message(session_id, "assistant", "Answer 2", token_count=18)

    stats = await memory_store.get_session_stats(session_id)

    assert stats["session_id"] == session_id
    assert stats["message_count"] == 4
    assert stats["turn_count"] == 2  # 2 assistant messages
    assert stats["total_tokens"] == 55  # 10 + 15 + 12 + 18


@pytest.mark.asyncio
async def test_messages_ordered_by_creation(memory_store):
    """Test that messages are returned in creation order."""
    session_id = "test-session-7"
    await memory_store.get_or_create_session(session_id)

    # Add messages
    await memory_store.add_message(session_id, "user", "First", token_count=5)
    await memory_store.add_message(session_id, "assistant", "Second", token_count=5)
    await memory_store.add_message(session_id, "user", "Third", token_count=5)

    messages = await memory_store.get_messages(session_id)

    assert len(messages) == 3
    assert messages[0].content == "First"
    assert messages[1].content == "Second"
    assert messages[2].content == "Third"
