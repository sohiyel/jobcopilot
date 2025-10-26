"""Factory for creating and configuring LLM providers."""

from typing import Any

from backend.providers.base import LLMProvider
from backend.providers.errors import ProviderConfigError
from backend.providers.openai_provider import OpenAIProvider


def get_provider(
    provider_name: str,
    config: dict[str, Any],
) -> LLMProvider:
    """Factory function to create and configure an LLM provider.

    This allows swapping providers by changing only configuration,
    without modifying orchestrator code.

    Args:
        provider_name: Name of the provider ('openai', 'anthropic', etc.)
        config: Provider-specific configuration dictionary

    Returns:
        Configured LLMProvider instance

    Raises:
        ProviderConfigError: If provider_name is unknown or config is invalid

    Example:
        >>> config = {"api_key": "sk-...", "model": "gpt-4"}
        >>> provider = get_provider("openai", config)
        >>> response = await provider.generate("Hello, world!")
    """
    providers = {
        "openai": OpenAIProvider,
        # Future providers can be registered here:
        # "anthropic": AnthropicProvider,
        # "local": LocalProvider,
    }

    if provider_name not in providers:
        available = ", ".join(providers.keys())
        raise ProviderConfigError(
            f"Unknown provider '{provider_name}'. Available: {available}",
            provider=provider_name,
        )

    provider_class = providers[provider_name]
    return provider_class(config=config)
