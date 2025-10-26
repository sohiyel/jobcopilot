"""Integration tests for basic chat functionality."""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_basic_chat_no_rag_no_tools(client: AsyncClient):
    """Test basic chat without RAG or tools."""
    response = await client.post(
        "/chat",
        json={
            "message": "Hello! What is 2+2?",
            "session_id": "test-basic-chat",
            "enable_rag": False,
            "enable_tools": False,
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert "message" in data
    assert "session_id" in data
    assert data["session_id"] == "test-basic-chat"
    assert "model" in data
    assert "usage" in data
    assert "latency_ms" in data


@pytest.mark.asyncio
async def test_chat_with_optional_parameters(client: AsyncClient):
    """Test chat with temperature and max_tokens parameters."""
    response = await client.post(
        "/chat",
        json={
            "message": "Tell me a very short joke.",
            "session_id": "test-params",
            "temperature": 0.9,
            "max_tokens": 50,
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert "message" in data
    assert "usage" in data
    # Verify max_tokens was respected
    if data["usage"]:
        assert data["usage"]["completion_tokens"] <= 50


@pytest.mark.asyncio
async def test_chat_empty_message_validation(client: AsyncClient):
    """Test that empty message is rejected."""
    response = await client.post(
        "/chat",
        json={"message": ""},
    )

    assert response.status_code == 422
    data = response.json()
    assert "detail" in data


@pytest.mark.asyncio
async def test_chat_invalid_temperature_validation(client: AsyncClient):
    """Test that invalid temperature is rejected."""
    response = await client.post(
        "/chat",
        json={
            "message": "Hello",
            "temperature": 3.0,  # Outside valid range [0.0, 2.0]
        },
    )

    assert response.status_code == 422
    data = response.json()
    assert "detail" in data


@pytest.mark.asyncio
async def test_chat_streaming_not_supported(client: AsyncClient):
    """Test that streaming is not supported."""
    response = await client.post(
        "/chat",
        json={
            "message": "Hello",
            "stream": True,
        },
    )

    assert response.status_code == 422
    data = response.json()
    assert "detail" in data
