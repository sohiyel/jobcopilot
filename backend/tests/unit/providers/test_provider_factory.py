"""Tests for provider factory."""

import pytest

from backend.providers.base import LLMProvider
from backend.providers.errors import ProviderConfigError
from backend.providers.factory import get_provider
from backend.providers.openai_provider import OpenAIProvider


def test_factory_creates_openai_provider():
    """Test factory creates OpenAI provider correctly."""
    config = {"api_key": "test-key"}
    provider = get_provider("openai", config)

    assert isinstance(provider, OpenAIProvider)
    assert isinstance(provider, LLMProvider)
    assert provider.name == "openai"


def test_factory_passes_config_to_provider():
    """Test factory passes configuration to provider."""
    config = {
        "api_key": "test-key",
        "model": "gpt-4",
        "temperature": 0.5,
    }
    provider = get_provider("openai", config)

    assert provider.default_model == "gpt-4"
    assert provider.default_temperature == 0.5


def test_factory_raises_on_unknown_provider():
    """Test factory raises error for unknown provider."""
    config = {"api_key": "test-key"}

    with pytest.raises(ProviderConfigError) as exc_info:
        get_provider("unknown_provider", config)

    assert "Unknown provider 'unknown_provider'" in str(exc_info.value)
    assert "openai" in str(exc_info.value)  # Available providers listed


def test_factory_validates_config():
    """Test factory validates provider configuration."""
    # Empty config should fail OpenAI validation (missing API key)
    config = {}

    with pytest.raises(ProviderConfigError) as exc_info:
        get_provider("openai", config)

    assert "API key is required" in str(exc_info.value)


def test_factory_case_sensitive_provider_name():
    """Test factory requires exact case for provider names."""
    config = {"api_key": "test-key"}

    # "OpenAI" instead of "openai" should fail
    with pytest.raises(ProviderConfigError) as exc_info:
        get_provider("OpenAI", config)

    assert "Unknown provider" in str(exc_info.value)


def test_factory_with_empty_config():
    """Test factory behavior with empty config dictionary."""
    config = {}

    # Should raise config error about missing API key
    with pytest.raises(ProviderConfigError):
        get_provider("openai", config)


def test_factory_returns_different_instances():
    """Test factory returns new instances on each call."""
    config = {"api_key": "test-key"}

    provider1 = get_provider("openai", config)
    provider2 = get_provider("openai", config)

    # Should be different instances
    assert provider1 is not provider2
    # But same type
    assert isinstance(provider1, type(provider2))


def test_factory_with_all_openai_options():
    """Test factory with comprehensive OpenAI configuration."""
    config = {
        "api_key": "test-key-123",
        "model": "gpt-4-turbo",
        "temperature": 0.9,
        "timeout": 45,
        "max_retries": 5,
    }

    provider = get_provider("openai", config)

    assert isinstance(provider, OpenAIProvider)
    assert provider.api_key == "test-key-123"
    assert provider.default_model == "gpt-4-turbo"
    assert provider.default_temperature == 0.9
    assert provider.default_timeout == 45
    assert provider.max_retries == 5
