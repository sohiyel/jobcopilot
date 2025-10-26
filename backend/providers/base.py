"""Base provider interface and data models for LLM providers."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass
class LLMProviderOptions:
    """Configuration options for LLM provider requests."""

    model: str | None = None
    temperature: float | None = None
    max_tokens: int | None = None
    top_p: float | None = None
    frequency_penalty: float | None = None
    presence_penalty: float | None = None
    stop: list[str] | None = None
    timeout: int | float | None = None
    stream: bool = False
    tools: list[dict[str, Any]] | None = None
    tool_choice: str | None = None


@dataclass
class LLMUsage:
    """Token usage statistics from an LLM request."""

    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


@dataclass
class LLMResponse:
    """Structured response from an LLM provider."""

    content: str
    model: str
    finish_reason: str | None = None
    usage: LLMUsage | None = None
    provider: str | None = None
    raw_response: Any | None = None
    latency_ms: float | None = None
    tool_calls: list[dict[str, Any]] | None = None


class LLMProvider(ABC):
    """Abstract base class for LLM providers.

    This interface allows swapping providers (OpenAI, Anthropic, local models)
    without changing orchestrator code.
    """

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        """Initialize the provider with optional configuration.

        Args:
            config: Provider-specific configuration dictionary
        """
        self.config = config or {}

    @property
    @abstractmethod
    def name(self) -> str:
        """Return the provider name (e.g., 'openai', 'anthropic')."""
        pass

    @abstractmethod
    async def generate(
        self,
        prompt: str,
        options: LLMProviderOptions | None = None,
    ) -> LLMResponse:
        """Generate a completion from the LLM.

        This method handles:
        - Retry logic with exponential backoff
        - Timeout management
        - Rate limit handling
        - Error surface mapping

        Args:
            prompt: The input text prompt
            options: Optional request configuration overrides

        Returns:
            LLMResponse with generated content and metadata

        Raises:
            ProviderError: Base class for all provider errors
            ProviderAPIError: API returned an error response
            ProviderTimeoutError: Request exceeded timeout
            ProviderRateLimitError: Rate limit exceeded
            ProviderAuthError: Authentication failed
        """
        pass

    @abstractmethod
    async def generate_stream(
        self,
        prompt: str,
        options: LLMProviderOptions | None = None,
    ):
        """Generate a streaming completion from the LLM.

        Args:
            prompt: The input text prompt
            options: Optional request configuration overrides

        Yields:
            Chunks of generated text as they arrive

        Raises:
            Same exceptions as generate()
        """
        pass

    def validate_config(self) -> None:
        """Validate provider configuration.

        Raises:
            ProviderConfigError: If configuration is invalid
        """
        pass

    async def health_check(self) -> bool:
        """Check if the provider is accessible and credentials are valid.

        This method performs a minimal request to verify the provider is
        reachable and authentication is working. Useful for monitoring
        and startup validation.

        Returns:
            True if provider is healthy, False otherwise

        Note:
            This is an optional method. Providers may choose to implement
            it for health monitoring purposes.
        """
        return True
