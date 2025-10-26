"""Tests for chat endpoint and orchestration."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr, ValidationError

from backend.app.main import app
from backend.app.api.schemas.chat import ChatRequest
from backend.providers.base import LLMResponse, LLMUsage
from backend.providers.errors import (
    ProviderAPIError,
    ProviderAuthError,
    ProviderRateLimitError,
    ProviderTimeoutError,
)


# --- Schema Validation Tests ---


def test_chat_request_valid():
    """Test valid ChatRequest creation."""
    request = ChatRequest(
        message="Hello, world!",
        session_id="test-session",
        enable_rag=True,
        temperature=0.5,
        max_tokens=100,
    )
    assert request.message == "Hello, world!"
    assert request.session_id == "test-session"
    assert request.enable_rag is True
    assert request.temperature == 0.5


def test_chat_request_empty_message_fails():
    """Test that empty message is rejected."""
    with pytest.raises(ValidationError):
        ChatRequest(message="")


def test_chat_request_whitespace_message_fails():
    """Test that whitespace-only message is rejected."""
    with pytest.raises(ValueError, match="Message cannot be empty"):
        ChatRequest(message="   ")


def test_chat_request_message_trimmed():
    """Test that message whitespace is trimmed."""
    request = ChatRequest(message="  Hello  ")
    assert request.message == "Hello"


def test_chat_request_empty_session_id_fails():
    """Test that empty session_id is rejected."""
    with pytest.raises(ValidationError):
        ChatRequest(message="Hello", session_id="")


def test_chat_request_temperature_bounds():
    """Test temperature validation bounds."""
    # Valid temperatures
    ChatRequest(message="Hello", temperature=0.0)
    ChatRequest(message="Hello", temperature=2.0)

    # Invalid temperatures
    with pytest.raises(ValueError):
        ChatRequest(message="Hello", temperature=-0.1)
    with pytest.raises(ValueError):
        ChatRequest(message="Hello", temperature=2.1)


def test_chat_request_max_tokens_positive():
    """Test max_tokens must be positive."""
    ChatRequest(message="Hello", max_tokens=1)
    with pytest.raises(ValueError):
        ChatRequest(message="Hello", max_tokens=0)


def test_chat_request_defaults():
    """Test ChatRequest default values."""
    request = ChatRequest(message="Hello")
    assert request.session_id is None
    assert request.enable_rag is False
    assert request.enable_tools is False
    assert request.temperature is None
    assert request.max_tokens is None
    assert request.stream is False


# --- Integration Tests with Mock Provider ---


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
    settings.environment = "development"
    return settings


@pytest.fixture
def mock_llm_response():
    """Create a mock LLM response."""
    return LLMResponse(
        content="Hello! How can I help you?",
        model="gpt-4o-mini",
        finish_reason="stop",
        usage=LLMUsage(prompt_tokens=10, completion_tokens=8, total_tokens=18),
        provider="openai",
        latency_ms=123.45,
    )


@pytest.fixture
def mock_memory_store():
    """Create a mock memory store."""
    mock_store = AsyncMock()
    mock_store.get_or_create_session = AsyncMock()
    mock_store.get_messages = AsyncMock(return_value=[])
    mock_store.add_message = AsyncMock()
    return mock_store


@pytest.mark.asyncio
async def test_chat_endpoint_success(mock_llm_response, mock_settings, mock_memory_store):
    """Test successful chat request with mock provider."""
    with (
        patch("backend.orchestrator.chat.get_settings") as mock_get_settings,
        patch("backend.orchestrator.chat.get_provider") as mock_get_provider,
        patch("backend.orchestrator.chat.MemoryStore") as mock_memory_store_class,
    ):
        # Setup mock settings and provider
        mock_get_settings.return_value = mock_settings
        mock_provider = AsyncMock()
        mock_provider.generate = AsyncMock(return_value=mock_llm_response)
        mock_provider.name = "openai"
        mock_get_provider.return_value = mock_provider

        # Setup mock memory store
        mock_memory_store_class.return_value = mock_memory_store

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.post(
                "/chat",
                json={
                    "message": "Hello, world!",
                    "session_id": "test-session-123",
                    "enable_rag": False,
                    "enable_tools": False,
                },
            )

        assert response.status_code == 200
        data = response.json()
        assert data["message"] == "Hello! How can I help you?"
        assert data["model"] == "gpt-4o-mini"
        assert data["session_id"] == "test-session-123"
        assert data["provider"] == "openai"
        assert data["usage"]["total_tokens"] == 18
        assert "latency_ms" in data

        # Verify provider was called
        mock_provider.generate.assert_called_once()


@pytest.mark.asyncio
async def test_chat_endpoint_empty_message_rejected():
    """Test that empty message is rejected at API level."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.post(
            "/chat",
            json={"message": ""},
        )

    assert response.status_code == 422  # Validation error


@pytest.mark.asyncio
async def test_chat_endpoint_missing_message_rejected():
    """Test that missing message field is rejected."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.post(
            "/chat",
            json={},
        )

    assert response.status_code == 422  # Validation error


@pytest.mark.asyncio
async def test_chat_endpoint_invalid_temperature():
    """Test that invalid temperature is rejected."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.post(
            "/chat",
            json={"message": "Hello", "temperature": 3.0},  # Out of bounds
        )

    assert response.status_code == 422


@pytest.mark.asyncio
async def test_chat_endpoint_streaming_not_supported():
    """Test that streaming=true is rejected with validation error."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.post(
            "/chat",
            json={"message": "Hello", "stream": True},
        )

    assert response.status_code == 422
    assert "streaming" in response.json()["detail"][0]["msg"].lower()


# --- Error Handling Tests ---


@pytest.mark.asyncio
async def test_chat_endpoint_provider_auth_error(mock_settings, mock_memory_store):
    """Test handling of provider authentication errors."""
    with (
        patch("backend.orchestrator.chat.get_settings") as mock_get_settings,
        patch("backend.orchestrator.chat.get_provider") as mock_get_provider,
        patch("backend.orchestrator.chat.MemoryStore") as mock_memory_store_class,
    ):
        mock_get_settings.return_value = mock_settings
        mock_provider = AsyncMock()
        mock_provider.generate = AsyncMock(
            side_effect=ProviderAuthError("Invalid API key", provider="openai")
        )
        mock_get_provider.return_value = mock_provider
        mock_memory_store_class.return_value = mock_memory_store

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.post(
                "/chat",
                json={"message": "Hello"},
            )

        assert response.status_code == 500
        assert "authentication" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_chat_endpoint_provider_rate_limit(mock_settings, mock_memory_store):
    """Test handling of provider rate limit errors."""
    with (
        patch("backend.orchestrator.chat.get_settings") as mock_get_settings,
        patch("backend.orchestrator.chat.get_provider") as mock_get_provider,
        patch("backend.orchestrator.chat.MemoryStore") as mock_memory_store_class,
    ):
        mock_get_settings.return_value = mock_settings
        mock_provider = AsyncMock()
        mock_provider.generate = AsyncMock(
            side_effect=ProviderRateLimitError("Rate limit exceeded", provider="openai")
        )
        mock_get_provider.return_value = mock_provider
        mock_memory_store_class.return_value = mock_memory_store

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.post(
                "/chat",
                json={"message": "Hello"},
            )

        assert response.status_code == 429
        assert "rate limit" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_chat_endpoint_provider_timeout(mock_settings, mock_memory_store):
    """Test handling of provider timeout errors."""
    with (
        patch("backend.orchestrator.chat.get_settings") as mock_get_settings,
        patch("backend.orchestrator.chat.get_provider") as mock_get_provider,
        patch("backend.orchestrator.chat.MemoryStore") as mock_memory_store_class,
    ):
        mock_get_settings.return_value = mock_settings
        mock_provider = AsyncMock()
        mock_provider.generate = AsyncMock(
            side_effect=ProviderTimeoutError("Request timed out", provider="openai")
        )
        mock_get_provider.return_value = mock_provider
        mock_memory_store_class.return_value = mock_memory_store

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.post(
                "/chat",
                json={"message": "Hello"},
            )

        assert response.status_code == 504
        assert "timed out" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_chat_endpoint_provider_api_error(mock_settings, mock_memory_store):
    """Test handling of provider API errors."""
    with (
        patch("backend.orchestrator.chat.get_settings") as mock_get_settings,
        patch("backend.orchestrator.chat.get_provider") as mock_get_provider,
        patch("backend.orchestrator.chat.MemoryStore") as mock_memory_store_class,
    ):
        mock_get_settings.return_value = mock_settings
        mock_memory_store_class.return_value = mock_memory_store
        mock_provider = AsyncMock()
        mock_provider.generate = AsyncMock(
            side_effect=ProviderAPIError("API error occurred", provider="openai")
        )
        mock_get_provider.return_value = mock_provider

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.post(
                "/chat",
                json={"message": "Hello"},
            )

        assert response.status_code == 502


@pytest.mark.asyncio
async def test_chat_endpoint_missing_api_key(mock_memory_store):
    """Test handling of missing API key configuration."""
    with (
        patch("backend.orchestrator.chat.get_settings") as mock_get_settings,
        patch("backend.app.api.errors.get_settings") as mock_error_get_settings,
        patch("backend.orchestrator.chat.MemoryStore") as mock_memory_store_class,
    ):
        mock_settings = mock_get_settings.return_value
        mock_settings.openai_api_key = None
        mock_settings.llm_provider = "openai"
        mock_settings.llm_model = "gpt-4o-mini"
        mock_settings.llm_temperature = 0.7
        mock_settings.llm_timeout = 30
        mock_settings.llm_max_retries = 3
        mock_settings.llm_max_tokens = None
        mock_settings.memory_max_tokens = 4000
        mock_settings.memory_max_turns = 10
        mock_settings.environment = "development"
        mock_memory_store_class.return_value = mock_memory_store

        # Also mock settings in error handler
        mock_error_get_settings.return_value = mock_settings

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.post(
                "/chat",
                json={"message": "Hello"},
            )

        assert response.status_code == 500
        # In development mode, the error detail should include the actual error message
        detail = response.json()["detail"].lower()
        assert "api key" in detail or "llm provider" in detail


@pytest.mark.asyncio
async def test_chat_endpoint_optional_fields(mock_llm_response, mock_settings, mock_memory_store):
    """Test chat endpoint with only required fields."""
    with (
        patch("backend.orchestrator.chat.get_settings") as mock_get_settings,
        patch("backend.orchestrator.chat.get_provider") as mock_get_provider,
        patch("backend.orchestrator.chat.MemoryStore") as mock_memory_store_class,
    ):
        mock_get_settings.return_value = mock_settings
        mock_provider = AsyncMock()
        mock_provider.generate = AsyncMock(return_value=mock_llm_response)
        mock_provider.name = "openai"
        mock_get_provider.return_value = mock_provider
        mock_memory_store_class.return_value = mock_memory_store

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.post(
                "/chat",
                json={"message": "Hello"},  # Only required field
            )

        assert response.status_code == 200
        data = response.json()
        assert data["message"] is not None
        assert data["session_id"] is not None  # Auto-generated when not provided


@pytest.mark.asyncio
async def test_chat_orchestrator_passes_options(
    mock_llm_response, mock_settings, mock_memory_store
):
    """Test that orchestrator passes options to provider correctly."""
    with (
        patch("backend.orchestrator.chat.get_settings") as mock_get_settings,
        patch("backend.orchestrator.chat.get_provider") as mock_get_provider,
        patch("backend.orchestrator.chat.MemoryStore") as mock_memory_store_class,
    ):
        mock_get_settings.return_value = mock_settings
        mock_provider = AsyncMock()
        mock_provider.generate = AsyncMock(return_value=mock_llm_response)
        mock_provider.name = "openai"
        mock_get_provider.return_value = mock_provider
        mock_memory_store_class.return_value = mock_memory_store

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            response = await client.post(
                "/chat",
                json={
                    "message": "Hello",
                    "temperature": 0.9,
                    "max_tokens": 500,
                },
            )

        assert response.status_code == 200

        # Verify provider was called with correct options
        assert mock_provider.generate.called
        call_args = mock_provider.generate.call_args
        # Args: (prompt, options)
        args, kwargs = call_args
        options = kwargs.get("options") if kwargs else args[1]
        assert options.temperature == 0.9
        assert options.max_tokens == 500
