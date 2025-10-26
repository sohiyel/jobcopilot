"""Tests for base provider interface and contract."""

import pytest

from backend.providers.base import (
    LLMProvider,
    LLMProviderOptions,
    LLMResponse,
    LLMUsage,
)


class MockProvider(LLMProvider):
    """Mock provider implementation for testing base contract."""

    @property
    def name(self) -> str:
        return "mock"

    async def generate(
        self,
        prompt: str,
        options: LLMProviderOptions | None = None,
    ) -> LLMResponse:
        """Mock generate implementation."""
        return LLMResponse(
            content="Mock response",
            model="mock-model",
            finish_reason="stop",
            usage=LLMUsage(
                prompt_tokens=10,
                completion_tokens=5,
                total_tokens=15,
            ),
            provider="mock",
            latency_ms=100.0,
        )

    async def generate_stream(
        self,
        prompt: str,
        options: LLMProviderOptions | None = None,
    ):
        """Mock streaming implementation."""
        chunks = ["Mock ", "stream ", "response"]
        for chunk in chunks:
            yield chunk


def test_llm_provider_options_defaults():
    """Test LLMProviderOptions has correct defaults."""
    options = LLMProviderOptions()
    assert options.model is None
    assert options.temperature is None
    assert options.max_tokens is None
    assert options.top_p is None
    assert options.frequency_penalty is None
    assert options.presence_penalty is None
    assert options.stop is None
    assert options.timeout is None
    assert options.stream is False


def test_llm_provider_options_custom_values():
    """Test LLMProviderOptions accepts custom values."""
    options = LLMProviderOptions(
        model="gpt-4",
        temperature=0.5,
        max_tokens=100,
        top_p=0.9,
        stream=True,
    )
    assert options.model == "gpt-4"
    assert options.temperature == 0.5
    assert options.max_tokens == 100
    assert options.top_p == 0.9
    assert options.stream is True


def test_llm_usage_structure():
    """Test LLMUsage dataclass structure."""
    usage = LLMUsage(
        prompt_tokens=10,
        completion_tokens=20,
        total_tokens=30,
    )
    assert usage.prompt_tokens == 10
    assert usage.completion_tokens == 20
    assert usage.total_tokens == 30


def test_llm_response_structure():
    """Test LLMResponse dataclass structure."""
    usage = LLMUsage(prompt_tokens=10, completion_tokens=5, total_tokens=15)
    response = LLMResponse(
        content="Test response",
        model="gpt-4",
        finish_reason="stop",
        usage=usage,
        provider="openai",
        latency_ms=150.5,
    )

    assert response.content == "Test response"
    assert response.model == "gpt-4"
    assert response.finish_reason == "stop"
    assert response.usage == usage
    assert response.provider == "openai"
    assert response.latency_ms == 150.5
    assert response.raw_response is None


@pytest.mark.asyncio
async def test_mock_provider_generate():
    """Test mock provider implements generate correctly."""
    provider = MockProvider()
    response = await provider.generate("Test prompt")

    assert isinstance(response, LLMResponse)
    assert response.content == "Mock response"
    assert response.model == "mock-model"
    assert response.provider == "mock"
    assert response.usage is not None
    assert response.usage.total_tokens == 15


@pytest.mark.asyncio
async def test_mock_provider_generate_with_options():
    """Test mock provider accepts options."""
    provider = MockProvider()
    options = LLMProviderOptions(
        model="custom-model",
        temperature=0.8,
    )
    response = await provider.generate("Test prompt", options)

    assert isinstance(response, LLMResponse)
    assert response.content == "Mock response"


@pytest.mark.asyncio
async def test_mock_provider_generate_stream():
    """Test mock provider implements streaming."""
    provider = MockProvider()
    chunks = []

    async for chunk in provider.generate_stream("Test prompt"):
        chunks.append(chunk)

    assert len(chunks) == 3
    assert "".join(chunks) == "Mock stream response"


def test_provider_name_property():
    """Test provider name property."""
    provider = MockProvider()
    assert provider.name == "mock"


def test_provider_config_initialization():
    """Test provider accepts config in constructor."""
    config = {"api_key": "test-key", "model": "test-model"}
    provider = MockProvider(config=config)
    assert provider.config == config


def test_provider_default_config():
    """Test provider has empty config by default."""
    provider = MockProvider()
    assert provider.config == {}


def test_provider_validate_config_no_error():
    """Test default validate_config doesn't raise errors."""
    provider = MockProvider()
    # Should not raise any exception
    provider.validate_config()


def test_abstract_provider_cannot_instantiate():
    """Test that LLMProvider base class cannot be instantiated directly."""
    with pytest.raises(TypeError):
        LLMProvider()  # type: ignore
