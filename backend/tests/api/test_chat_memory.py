"""Integration tests for chat session memory functionality."""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_chat_session_memory_recall(client: AsyncClient):
    """Test that chat remembers context within a session."""
    session_id = "test-memory-session"

    # First message: establish context
    response1 = await client.post(
        "/chat",
        json={
            "message": "My name is Alice and I love Python programming.",
            "session_id": session_id,
            "enable_rag": False,
        },
    )

    assert response1.status_code == 200
    data1 = response1.json()
    assert data1["session_id"] == session_id

    # Second message: test memory recall
    response2 = await client.post(
        "/chat",
        json={
            "message": "What is my name and what do I love?",
            "session_id": session_id,
            "enable_rag": False,
        },
    )

    assert response2.status_code == 200
    data2 = response2.json()
    assert data2["session_id"] == session_id

    # Check that the response contains information from the first message
    message_lower = data2["message"].lower()
    assert "alice" in message_lower
    assert "python" in message_lower


@pytest.mark.asyncio
async def test_chat_different_sessions_isolated(client: AsyncClient):
    """Test that different sessions don't share memory."""
    session1_id = "test-session-1"
    session2_id = "test-session-2"

    # Session 1: Set context
    await client.post(
        "/chat",
        json={
            "message": "My favorite color is blue.",
            "session_id": session1_id,
        },
    )

    # Session 2: Ask about context from session 1
    response = await client.post(
        "/chat",
        json={
            "message": "What is my favorite color?",
            "session_id": session2_id,
        },
    )

    assert response.status_code == 200
    data = response.json()
    # Session 2 should not know about session 1's context
    # The model should indicate it doesn't know or ask for clarification
    message_lower = data["message"].lower()
    # This is a heuristic check - the exact response may vary
    assert (
        "don't know" in message_lower
        or "not sure" in message_lower
        or "tell me" in message_lower
        or "what is" in message_lower
    )
