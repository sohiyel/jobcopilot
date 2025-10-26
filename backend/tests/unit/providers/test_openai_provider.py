"""Tests for OpenAI provider implementation."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from openai import APITimeoutError, AuthenticationError, RateLimitError
from openai import APIError as OpenAIAPIError

from backend.providers.base import LLMProviderOptions
from backend.providers.errors import (
    ProviderAPIError,
    ProviderAuthError,
    ProviderConfigError,
    ProviderRateLimitError,
    ProviderTimeoutError,
)
from backend.providers.openai_provider import OpenAIProvider


def test_openai_provider_initialization():
    """Test OpenAI provider initializes with correct defaults."""
    config = {"api_key": "test-key"}
    provider = OpenAIProvider(config=config)

    assert provider.name == "openai"
    assert provider.api_key == "test-key"
    assert provider.default_model == "gpt-4o-mini"
    assert provider.default_temperature == 0.7
    assert provider.default_timeout == 30.0
    assert provider.max_retries == 3


def test_openai_provider_custom_config():
    """Test OpenAI provider accepts custom configuration."""
    config = {
        "api_key": "test-key",
        "model": "gpt-4",
        "temperature": 0.5,
        "timeout": 60,
        "max_retries": 5,
    }
    provider = OpenAIProvider(config=config)

    assert provider.default_model == "gpt-4"
    assert provider.default_temperature == 0.5
    assert provider.default_timeout == 60
    assert provider.max_retries == 5


def test_openai_provider_missing_api_key():
    """Test OpenAI provider raises error when API key is missing."""
    config = {}
    with pytest.raises(ProviderConfigError) as exc_info:
        OpenAIProvider(config=config)

    assert "API key is required" in str(exc_info.value)
    assert exc_info.value.provider == "openai"
    assert exc_info.value.config_key == "api_key"


def test_openai_provider_invalid_temperature():
    """Test OpenAI provider validates temperature range."""
    config = {"api_key": "test-key", "temperature": 3.0}
    with pytest.raises(ProviderConfigError) as exc_info:
        OpenAIProvider(config=config)

    assert "temperature must be a number between 0 and 2" in str(exc_info.value)
    assert exc_info.value.config_key == "temperature"


def test_openai_provider_invalid_timeout():
    """Test OpenAI provider validates timeout is positive."""
    config = {"api_key": "test-key", "timeout": -1}
    with pytest.raises(ProviderConfigError) as exc_info:
        OpenAIProvider(config=config)

    assert "timeout must be a positive number" in str(exc_info.value)
    assert exc_info.value.config_key == "timeout"


@pytest.mark.asyncio
async def test_generate_success():
    """Test successful generation with OpenAI provider."""
    config = {"api_key": "test-key"}
    provider = OpenAIProvider(config=config)

    # Mock the OpenAI response
    mock_response = MagicMock()
    mock_response.choices = [
        MagicMock(
            message=MagicMock(content="Generated response"),
            finish_reason="stop",
        )
    ]
    mock_response.usage = MagicMock(
        prompt_tokens=10,
        completion_tokens=20,
        total_tokens=30,
    )
    mock_response.model = "gpt-4o-mini"

    with patch.object(
        provider.client.chat.completions,
        "create",
        new_callable=AsyncMock,
        return_value=mock_response,
    ):
        response = await provider.generate("Test prompt")

        assert response.content == "Generated response"
        assert response.model == "gpt-4o-mini"
        assert response.finish_reason == "stop"
        assert response.provider == "openai"
        assert response.usage is not None
        assert response.usage.prompt_tokens == 10
        assert response.usage.completion_tokens == 20
        assert response.usage.total_tokens == 30
        assert response.latency_ms is not None
        assert response.latency_ms > 0


@pytest.mark.asyncio
async def test_generate_with_options():
    """Test generation with custom options."""
    config = {"api_key": "test-key"}
    provider = OpenAIProvider(config=config)

    mock_response = MagicMock()
    mock_response.choices = [
        MagicMock(
            message=MagicMock(content="Custom response"),
            finish_reason="stop",
        )
    ]
    mock_response.usage = MagicMock(prompt_tokens=5, completion_tokens=10, total_tokens=15)
    mock_response.model = "gpt-4"

    mock_create = AsyncMock(return_value=mock_response)

    with patch.object(
        provider.client.chat.completions,
        "create",
        new_callable=lambda: mock_create,
    ):
        options = LLMProviderOptions(
            model="gpt-4",
            temperature=0.5,
            max_tokens=100,
            top_p=0.9,
            frequency_penalty=0.1,
            presence_penalty=0.2,
            stop=["END"],
        )
        await provider.generate("Test prompt", options)

        # Verify the correct parameters were passed
        call_args = mock_create.call_args[1]
        assert call_args["model"] == "gpt-4"
        assert call_args["temperature"] == 0.5
        assert call_args["max_tokens"] == 100
        assert call_args["top_p"] == 0.9
        assert call_args["frequency_penalty"] == 0.1
        assert call_args["presence_penalty"] == 0.2
        assert call_args["stop"] == ["END"]


@pytest.mark.asyncio
async def test_generate_authentication_error():
    """Test authentication error handling."""
    config = {"api_key": "invalid-key"}
    provider = OpenAIProvider(config=config)

    with (
        patch.object(
            provider.client.chat.completions,
            "create",
            new_callable=AsyncMock,
            side_effect=AuthenticationError(
                "Invalid API key",
                response=MagicMock(),
                body=None,
            ),
        ),
        patch("asyncio.sleep", new_callable=AsyncMock),
    ):  # Mock sleep to speed up retries
        with pytest.raises(ProviderAuthError) as exc_info:
            await provider.generate("Test prompt")

        assert "authentication failed" in str(exc_info.value).lower()
        assert exc_info.value.provider == "openai"


@pytest.mark.asyncio
async def test_generate_rate_limit_error():
    """Test rate limit error handling."""
    config = {"api_key": "test-key"}
    provider = OpenAIProvider(config=config)

    mock_response = MagicMock()
    mock_response.headers = {"retry-after": "5"}

    with (
        patch.object(
            provider.client.chat.completions,
            "create",
            new_callable=AsyncMock,
            side_effect=RateLimitError(
                "Rate limit exceeded",
                response=mock_response,
                body=None,
            ),
        ),
        patch("asyncio.sleep", new_callable=AsyncMock),
    ):  # Mock sleep to speed up retries
        with pytest.raises(ProviderRateLimitError) as exc_info:
            await provider.generate("Test prompt")

        assert "rate limit exceeded" in str(exc_info.value).lower()
        assert exc_info.value.provider == "openai"
        assert exc_info.value.retry_after == 5.0


@pytest.mark.asyncio
async def test_generate_timeout_error():
    """Test timeout error handling."""
    config = {"api_key": "test-key", "timeout": 10}
    provider = OpenAIProvider(config=config)

    with (
        patch.object(
            provider.client.chat.completions,
            "create",
            new_callable=AsyncMock,
            side_effect=APITimeoutError(request=MagicMock()),
        ),
        patch("asyncio.sleep", new_callable=AsyncMock),
    ):  # Mock sleep to speed up retries
        with pytest.raises(ProviderTimeoutError) as exc_info:
            await provider.generate("Test prompt")

        assert "timed out" in str(exc_info.value).lower()
        assert exc_info.value.provider == "openai"
        assert exc_info.value.timeout_seconds == 10


@pytest.mark.asyncio
async def test_generate_api_error():
    """Test general API error handling."""
    config = {"api_key": "test-key"}
    provider = OpenAIProvider(config=config)

    mock_request = MagicMock()
    api_error = OpenAIAPIError("API error", request=mock_request, body={})
    api_error.status_code = 500

    with (
        patch.object(
            provider.client.chat.completions,
            "create",
            new_callable=AsyncMock,
            side_effect=api_error,
        ),
        patch("asyncio.sleep", new_callable=AsyncMock),
    ):  # Mock sleep to speed up retries
        with pytest.raises(ProviderAPIError) as exc_info:
            await provider.generate("Test prompt")

        assert "API error" in str(exc_info.value)
        assert exc_info.value.provider == "openai"


@pytest.mark.asyncio
async def test_generate_stream_success():
    """Test successful streaming generation."""
    config = {"api_key": "test-key"}
    provider = OpenAIProvider(config=config)

    # Mock streaming response
    async def mock_stream():
        chunks = ["Hello ", "world", "!"]
        for text in chunks:
            chunk = MagicMock()
            chunk.choices = [MagicMock(delta=MagicMock(content=text))]
            yield chunk

    with patch.object(
        provider.client.chat.completions,
        "create",
        new_callable=AsyncMock,
        return_value=mock_stream(),
    ):
        chunks = []
        async for chunk in provider.generate_stream("Test prompt"):
            chunks.append(chunk)

        assert len(chunks) == 3
        assert "".join(chunks) == "Hello world!"


@pytest.mark.asyncio
async def test_generate_stream_with_empty_deltas():
    """Test streaming handles empty content deltas."""
    config = {"api_key": "test-key"}
    provider = OpenAIProvider(config=config)

    async def mock_stream():
        # Include chunks with no content (common in streaming)
        chunks_data = [
            ("Hello", True),
            (None, False),  # Empty delta
            (" world", True),
        ]
        for content, has_content in chunks_data:
            chunk = MagicMock()
            chunk.choices = [MagicMock(delta=MagicMock(content=content))]
            yield chunk

    with patch.object(
        provider.client.chat.completions,
        "create",
        new_callable=AsyncMock,
        return_value=mock_stream(),
    ):
        chunks = []
        async for chunk in provider.generate_stream("Test prompt"):
            chunks.append(chunk)

        assert len(chunks) == 2
        assert "".join(chunks) == "Hello world"


@pytest.mark.asyncio
async def test_generate_stream_authentication_error():
    """Test streaming with authentication error."""
    config = {"api_key": "invalid-key"}
    provider = OpenAIProvider(config=config)

    with patch.object(
        provider.client.chat.completions,
        "create",
        new_callable=AsyncMock,
        side_effect=AuthenticationError(
            "Invalid API key",
            response=MagicMock(),
            body=None,
        ),
    ):
        with pytest.raises(ProviderAuthError):
            async for _ in provider.generate_stream("Test prompt"):
                pass


@pytest.mark.asyncio
async def test_retry_logic_eventual_success():
    """Test retry logic succeeds after transient failures."""
    config = {"api_key": "test-key", "max_retries": 3}
    provider = OpenAIProvider(config=config)

    mock_response = MagicMock()
    mock_response.choices = [MagicMock(message=MagicMock(content="Success"), finish_reason="stop")]
    mock_response.usage = MagicMock(prompt_tokens=10, completion_tokens=5, total_tokens=15)
    mock_response.model = "gpt-4o-mini"

    # First two calls fail, third succeeds
    mock_create = AsyncMock(
        side_effect=[
            APITimeoutError(request=MagicMock()),
            APITimeoutError(request=MagicMock()),
            mock_response,
        ]
    )

    with (
        patch.object(
            provider.client.chat.completions,
            "create",
            new_callable=lambda: mock_create,
        ),
        patch("asyncio.sleep", new_callable=AsyncMock),
    ):  # Mock sleep to speed up retries
        response = await provider.generate("Test prompt")
        assert response.content == "Success"
        # Verify it retried 3 times total
        assert mock_create.call_count == 3
