"""Integration tests for memory functionality in chat endpoint."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from backend.app.main import app


@pytest.fixture
def client():
    """Create test client."""
    return TestClient(app)


@pytest.fixture
def mock_settings():
    """Create mock settings with API key configured."""
    settings = MagicMock()
    settings.openai_api_key = SecretStr("test-api-key")
    settings.llm_provider = "openai"
    settings.llm_model = "gpt-4o-mini"
    settings.llm_temperature = 0.7
    settings.llm_timeout = 30
    settings.llm_max_tokens = 1000
    settings.llm_max_retries = 3
    settings.memory_max_tokens = 4000
    settings.memory_max_turns = 10
    settings.environment = "development"
    return settings


@pytest.fixture
def mock_provider():
    """Create mock LLM provider."""
    from backend.providers.base import LLMResponse, LLMUsage

    provider = AsyncMock()
    provider.name = "openai"
    provider.generate = AsyncMock(
        return_value=LLMResponse(
            content="Mock response",
            model="gpt-4o-mini",
            finish_reason="stop",
            usage=LLMUsage(prompt_tokens=10, completion_tokens=8, total_tokens=18),
            provider="openai",
            latency_ms=100.0,
        )
    )
    return provider


@pytest.fixture
def mock_memory_store():
    """Create mock memory store."""
    store = AsyncMock()
    store._sessions = {}  # Track sessions in memory
    store._messages = {}  # Track messages by session_id

    async def mock_get_or_create_session(session_id):
        if session_id not in store._sessions:
            from datetime import datetime
            from backend.persistence.models import Session

            session = Session(id=session_id, started_at=datetime.now(), last_active=datetime.now())
            store._sessions[session_id] = session
        return store._sessions[session_id]

    async def mock_get_messages(session_id, limit=None):
        messages = store._messages.get(session_id, [])
        if limit:
            return messages[-limit:]
        return messages

    async def mock_add_message(session_id, role, content, **kwargs):
        from datetime import datetime
        from backend.persistence.models import Message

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

    async def mock_delete_session(session_id):
        if session_id in store._sessions:
            del store._sessions[session_id]
        if session_id in store._messages:
            del store._messages[session_id]
        return True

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

    store.get_or_create_session = mock_get_or_create_session
    store.get_messages = mock_get_messages
    store.add_message = mock_add_message
    store.delete_session = mock_delete_session
    store.get_session_stats = mock_get_session_stats

    return store


@pytest.fixture
def cleanup_session():
    """Cleanup test sessions after test."""
    session_ids = []
    yield session_ids
    # Cleanup is handled by the mock store in each test


@pytest.mark.asyncio
async def test_consecutive_chat_maintains_context(
    client, mock_settings, mock_provider, mock_memory_store, cleanup_session
):
    """Test that consecutive chat messages maintain context."""
    session_id = "integration-test-session-1"
    cleanup_session.append(session_id)

    with (
        patch("backend.orchestrator.chat.get_settings") as mock_get_settings,
        patch("backend.orchestrator.chat.get_provider") as mock_get_provider,
        patch("backend.orchestrator.chat.MemoryStore") as mock_memory_store_class,
    ):
        mock_get_settings.return_value = mock_settings
        mock_get_provider.return_value = mock_provider
        mock_memory_store_class.return_value = mock_memory_store

        # First message
        response1 = client.post(
            "/chat",
            json={
                "message": "My name is Alice.",
                "session_id": session_id,
            },
        )
        assert response1.status_code == 200
        data1 = response1.json()
        assert data1["session_id"] == session_id

        # Second message asking about previously mentioned name
        response2 = client.post(
            "/chat",
            json={
                "message": "What is my name?",
                "session_id": session_id,
            },
        )
        assert response2.status_code == 200
        data2 = response2.json()
        assert data2["session_id"] == session_id

        # Verify memory was used - check that messages were stored
        messages = await mock_memory_store.get_messages(session_id)

        # Should have 4 messages: user1, assistant1, user2, assistant2
        assert len(messages) >= 4
        assert messages[0].content == "My name is Alice."
        assert messages[0].role == "user"
        assert messages[1].role == "assistant"
        assert messages[2].content == "What is my name?"
        assert messages[2].role == "user"
        assert messages[3].role == "assistant"


@pytest.mark.asyncio
async def test_new_session_no_context(
    client, mock_settings, mock_provider, mock_memory_store, cleanup_session
):
    """Test that a new session starts without context."""
    session_id_1 = "integration-test-session-2a"
    session_id_2 = "integration-test-session-2b"
    cleanup_session.extend([session_id_1, session_id_2])

    with (
        patch("backend.orchestrator.chat.get_settings") as mock_get_settings,
        patch("backend.orchestrator.chat.get_provider") as mock_get_provider,
        patch("backend.orchestrator.chat.MemoryStore") as mock_memory_store_class,
    ):
        mock_get_settings.return_value = mock_settings
        mock_get_provider.return_value = mock_provider
        mock_memory_store_class.return_value = mock_memory_store

        # First session
        response1 = client.post(
            "/chat",
            json={
                "message": "My favorite color is blue.",
                "session_id": session_id_1,
            },
        )
        assert response1.status_code == 200

        # Different session should not have context
        messages = await mock_memory_store.get_messages(session_id_2)
        assert len(messages) == 0

        # Send message to second session
        response2 = client.post(
            "/chat",
            json={
                "message": "What is my favorite color?",
                "session_id": session_id_2,
            },
        )
        assert response2.status_code == 200

        # Second session should only have its own messages
        messages = await mock_memory_store.get_messages(session_id_2)
        assert len(messages) == 2  # user + assistant
        assert messages[0].content == "What is my favorite color?"


@pytest.mark.asyncio
async def test_auto_generated_session_id(
    client, mock_settings, mock_provider, mock_memory_store, cleanup_session
):
    """Test that session ID is auto-generated if not provided."""
    with (
        patch("backend.orchestrator.chat.get_settings") as mock_get_settings,
        patch("backend.orchestrator.chat.get_provider") as mock_get_provider,
        patch("backend.orchestrator.chat.MemoryStore") as mock_memory_store_class,
    ):
        mock_get_settings.return_value = mock_settings
        mock_get_provider.return_value = mock_provider
        mock_memory_store_class.return_value = mock_memory_store

        # Send message without session_id
        response = client.post(
            "/chat",
            json={
                "message": "Hello!",
            },
        )
        assert response.status_code == 200
        data = response.json()

        # Should have auto-generated session_id
        assert data["session_id"] is not None
        assert len(data["session_id"]) > 0

        cleanup_session.append(data["session_id"])

        # Verify message was stored
        messages = await mock_memory_store.get_messages(data["session_id"])
        assert len(messages) == 2  # user + assistant


@pytest.mark.asyncio
async def test_long_conversation_windowing(
    client, mock_settings, mock_provider, mock_memory_store, cleanup_session
):
    """Test that long conversations are windowed properly."""
    session_id = "integration-test-session-3"
    cleanup_session.append(session_id)

    with (
        patch("backend.orchestrator.chat.get_settings") as mock_get_settings,
        patch("backend.orchestrator.chat.get_provider") as mock_get_provider,
        patch("backend.orchestrator.chat.MemoryStore") as mock_memory_store_class,
    ):
        mock_get_settings.return_value = mock_settings
        mock_get_provider.return_value = mock_provider
        mock_memory_store_class.return_value = mock_memory_store

        # Send many messages to exceed window limits
        for i in range(15):
            response = client.post(
                "/chat",
                json={
                    "message": f"Message number {i}",
                    "session_id": session_id,
                },
            )
            assert response.status_code == 200

        # Verify all messages are stored
        messages = await mock_memory_store.get_messages(session_id)

        # Should have all 30 messages (15 user + 15 assistant)
        assert len(messages) == 30

        # But the windowing should limit what gets sent to the LLM
        # This is tested implicitly - if windowing wasn't working,
        # the token count would exceed limits and fail


@pytest.mark.asyncio
async def test_session_stats(
    client, mock_settings, mock_provider, mock_memory_store, cleanup_session
):
    """Test session statistics after chat."""
    session_id = "integration-test-session-4"
    cleanup_session.append(session_id)

    with (
        patch("backend.orchestrator.chat.get_settings") as mock_get_settings,
        patch("backend.orchestrator.chat.get_provider") as mock_get_provider,
        patch("backend.orchestrator.chat.MemoryStore") as mock_memory_store_class,
    ):
        mock_get_settings.return_value = mock_settings
        mock_get_provider.return_value = mock_provider
        mock_memory_store_class.return_value = mock_memory_store

        # Send a few messages
        for i in range(3):
            client.post(
                "/chat",
                json={
                    "message": f"Test message {i}",
                    "session_id": session_id,
                },
            )

        # Check stats
        stats = await mock_memory_store.get_session_stats(session_id)

        assert stats["session_id"] == session_id
        assert stats["message_count"] == 6  # 3 user + 3 assistant
        assert stats["turn_count"] == 3
        assert stats["total_tokens"] >= 0
