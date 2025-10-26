"""OpenAI provider implementation with retry logic and error handling."""

import logging
import time
from typing import Any

from openai import AsyncOpenAI, OpenAIError
from openai import APIError as OpenAIAPIError
from openai import APITimeoutError, AuthenticationError, RateLimitError
from tenacity import (
    AsyncRetrying,
    RetryError,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from backend.providers.base import (
    LLMProvider,
    LLMProviderOptions,
    LLMResponse,
    LLMUsage,
)
from backend.providers.errors import (
    ProviderAPIError,
    ProviderAuthError,
    ProviderConfigError,
    ProviderRateLimitError,
    ProviderTimeoutError,
)

logger = logging.getLogger(__name__)

# Models that only support default temperature (1.0) and don't allow customization
# Note: gpt-5 models are future-proofing and may not be available yet
MODELS_WITH_FIXED_TEMPERATURE = {
    "gpt-5-nano",
    "gpt-5-mini",
    "gpt-5",
    "o1-preview",
    "o1-mini",
}

# Models that use max_completion_tokens instead of max_tokens
MODELS_WITH_MAX_COMPLETION_TOKENS = {
    "gpt-4o",
    "gpt-4o-mini",
    "gpt-4o-2024-08-06",
    "gpt-4o-mini-2024-07-18",
    "o1-preview",
    "o1-mini",
    "gpt-5-nano",
    "gpt-5-mini",
    "gpt-5",
}


class OpenAIProvider(LLMProvider):
    """OpenAI LLM provider implementation with retry and error handling."""

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        """Initialize OpenAI provider.

        Args:
            config: Configuration dictionary containing:
                - api_key: OpenAI API key (required)
                - model: Default model name (default: gpt-4o-mini)
                - temperature: Default temperature (default: 0.7)
                - timeout: Default timeout in seconds (default: 30)
                - max_retries: Maximum retry attempts (default: 3)
        """
        super().__init__(config)
        self.validate_config()

        self.api_key = self.config["api_key"]
        self.default_model = self.config.get("model", "gpt-4o-mini")
        self.default_temperature = self.config.get("temperature", 0.7)
        self.default_timeout = self.config.get("timeout", 30.0)
        self.max_retries = self.config.get("max_retries", 3)

        self.client = AsyncOpenAI(
            api_key=self.api_key,
            timeout=self.default_timeout,
            max_retries=0,  # We handle retries ourselves via tenacity
        )

    @property
    def name(self) -> str:
        """Return provider name."""
        return "openai"

    def validate_config(self) -> None:
        """Validate OpenAI configuration.

        Raises:
            ProviderConfigError: If required config is missing or invalid
        """
        if not self.config.get("api_key"):
            raise ProviderConfigError(
                "OpenAI API key is required",
                provider="openai",
                config_key="api_key",
            )

        # Validate optional numeric configs
        if "temperature" in self.config:
            temp = self.config["temperature"]
            if not isinstance(temp, (int, float)) or not 0 <= temp <= 2:
                raise ProviderConfigError(
                    "temperature must be a number between 0 and 2",
                    provider="openai",
                    config_key="temperature",
                )

        if "timeout" in self.config:
            timeout = self.config["timeout"]
            if not isinstance(timeout, (int, float)) or timeout <= 0:
                raise ProviderConfigError(
                    "timeout must be a positive number",
                    provider="openai",
                    config_key="timeout",
                )

    async def generate(
        self,
        prompt: str,
        options: LLMProviderOptions | None = None,
    ) -> LLMResponse:
        """Generate completion from OpenAI with retry logic.

        Args:
            prompt: Input text prompt
            options: Optional request configuration overrides

        Returns:
            LLMResponse with generated content and metadata

        Raises:
            ProviderAuthError: Invalid API key
            ProviderRateLimitError: Rate limit exceeded
            ProviderTimeoutError: Request timeout
            ProviderAPIError: Other API errors
        """
        options = options or LLMProviderOptions()
        start_time = time.time()

        try:
            response = await self._generate_with_retry(prompt, options)
            latency_ms = (time.time() - start_time) * 1000

            choice = response.choices[0]
            usage = response.usage

            # Log warning if content is empty
            if not choice.message.content:
                logger.warning(
                    "OpenAI returned empty content. finish_reason=%s, model=%s",
                    choice.finish_reason,
                    response.model,
                )

            # Extract tool calls if present
            tool_calls = None
            if choice.message.tool_calls:
                tool_calls = [
                    {
                        "id": tc.id,
                        "type": tc.type,
                        "function": {
                            "name": tc.function.name,
                            "arguments": tc.function.arguments,
                        },
                    }
                    for tc in choice.message.tool_calls
                ]

            return LLMResponse(
                content=choice.message.content or "",
                model=response.model,
                finish_reason=choice.finish_reason,
                usage=LLMUsage(
                    prompt_tokens=usage.prompt_tokens if usage else 0,
                    completion_tokens=usage.completion_tokens if usage else 0,
                    total_tokens=usage.total_tokens if usage else 0,
                )
                if usage
                else None,
                provider=self.name,
                raw_response=response,
                latency_ms=latency_ms,
                tool_calls=tool_calls,
            )

        except RetryError as e:
            # Unwrap the last exception from retry attempts
            if e.last_attempt.failed:
                last_exception = e.last_attempt.exception()
                logger.error(
                    "Failed after %d retry attempts: %s",
                    self.max_retries,
                    last_exception,
                )
                # Re-raise the original exception type
                raise last_exception from e
            raise

        except AuthenticationError as e:
            raise ProviderAuthError(
                f"OpenAI authentication failed: {e}",
                provider=self.name,
            ) from e

        except RateLimitError as e:
            # Extract retry-after from headers if available
            retry_after = None
            if hasattr(e, "response") and e.response:
                retry_after = e.response.headers.get("retry-after")
                if retry_after:
                    try:
                        retry_after = float(retry_after)
                    except ValueError:
                        logger.warning("Failed to parse retry-after header: %s", retry_after)
                        retry_after = None

            raise ProviderRateLimitError(
                f"OpenAI rate limit exceeded: {e}",
                provider=self.name,
                retry_after=retry_after,
            ) from e

        except APITimeoutError as e:
            timeout = options.timeout or self.default_timeout
            raise ProviderTimeoutError(
                f"OpenAI request timed out after {timeout}s: {e}",
                provider=self.name,
                timeout_seconds=timeout,
            ) from e

        except OpenAIAPIError as e:
            raise ProviderAPIError(
                f"OpenAI API error: {e}",
                provider=self.name,
                status_code=e.status_code if hasattr(e, "status_code") else None,
                response_body=str(e),
            ) from e

        except OpenAIError as e:
            raise ProviderAPIError(
                f"OpenAI error: {e}",
                provider=self.name,
            ) from e

    async def _generate_with_retry(
        self,
        prompt: str,
        options: LLMProviderOptions,
    ):
        """Internal method with configurable retry logic for transient errors."""
        model = options.model or self.default_model

        # Build request parameters
        params = {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
        }

        # Only include temperature if model supports it
        if model not in MODELS_WITH_FIXED_TEMPERATURE:
            params["temperature"] = (
                options.temperature if options.temperature is not None else self.default_temperature
            )
        else:
            logger.debug(
                "Model %s only supports default temperature, skipping temperature parameter", model
            )

        if options.max_tokens:
            # Use max_completion_tokens for newer models, max_tokens for legacy models
            if model in MODELS_WITH_MAX_COMPLETION_TOKENS:
                params["max_completion_tokens"] = options.max_tokens
            else:
                params["max_tokens"] = options.max_tokens
        if options.top_p is not None:
            params["top_p"] = options.top_p
        if options.frequency_penalty is not None:
            params["frequency_penalty"] = options.frequency_penalty
        if options.presence_penalty is not None:
            params["presence_penalty"] = options.presence_penalty
        if options.stop:
            params["stop"] = options.stop
        if options.tools:
            params["tools"] = options.tools
        if options.tool_choice:
            params["tool_choice"] = options.tool_choice

        # Log request parameters for debugging
        logger.debug(
            "OpenAI request params: model=%s, params=%s",
            model,
            {k: v for k, v in params.items() if k not in ["messages"]},
        )

        # Use AsyncRetrying to support configurable max_retries
        async for attempt in AsyncRetrying(
            retry=retry_if_exception_type((RateLimitError, APITimeoutError, OpenAIAPIError)),
            wait=wait_exponential(multiplier=1, min=1, max=10),
            stop=stop_after_attempt(self.max_retries),
            reraise=True,
        ):
            with attempt:
                logger.debug(
                    "Attempt %d/%d for OpenAI generation with model %s",
                    attempt.retry_state.attempt_number,
                    self.max_retries,
                    model,
                )
                return await self.client.chat.completions.create(**params)

    async def generate_stream(
        self,
        prompt: str,
        options: LLMProviderOptions | None = None,
    ):
        """Generate streaming completion from OpenAI.

        Args:
            prompt: Input text prompt
            options: Optional request configuration overrides

        Yields:
            str: Chunks of generated text as they arrive

        Raises:
            Same exceptions as generate()
        """
        options = options or LLMProviderOptions()
        options.stream = True

        try:
            model = options.model or self.default_model

            # Build request parameters
            params = {
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "stream": True,
            }

            # Only include temperature if model supports it
            if model not in MODELS_WITH_FIXED_TEMPERATURE:
                params["temperature"] = (
                    options.temperature
                    if options.temperature is not None
                    else self.default_temperature
                )
            else:
                logger.debug(
                    "Model %s only supports default temperature, skipping temperature parameter",
                    model,
                )

            if options.max_tokens:
                # Use max_completion_tokens for newer models, max_tokens for legacy models
                if model in MODELS_WITH_MAX_COMPLETION_TOKENS:
                    params["max_completion_tokens"] = options.max_tokens
                else:
                    params["max_tokens"] = options.max_tokens
            if options.top_p is not None:
                params["top_p"] = options.top_p
            if options.frequency_penalty is not None:
                params["frequency_penalty"] = options.frequency_penalty
            if options.presence_penalty is not None:
                params["presence_penalty"] = options.presence_penalty
            if options.stop:
                params["stop"] = options.stop

            stream = await self.client.chat.completions.create(**params)

            async for chunk in stream:
                if chunk.choices and chunk.choices[0].delta.content:
                    yield chunk.choices[0].delta.content

        except AuthenticationError as e:
            raise ProviderAuthError(
                f"OpenAI authentication failed: {e}",
                provider=self.name,
            ) from e

        except RateLimitError as e:
            retry_after = None
            if hasattr(e, "response") and e.response:
                retry_after = e.response.headers.get("retry-after")
                if retry_after:
                    try:
                        retry_after = float(retry_after)
                    except ValueError:
                        retry_after = None

            raise ProviderRateLimitError(
                f"OpenAI rate limit exceeded: {e}",
                provider=self.name,
                retry_after=retry_after,
            ) from e

        except APITimeoutError as e:
            timeout = options.timeout or self.default_timeout
            raise ProviderTimeoutError(
                f"OpenAI request timed out after {timeout}s: {e}",
                provider=self.name,
                timeout_seconds=timeout,
            ) from e

        except OpenAIAPIError as e:
            raise ProviderAPIError(
                f"OpenAI API error: {e}",
                provider=self.name,
                status_code=e.status_code if hasattr(e, "status_code") else None,
                response_body=str(e),
            ) from e

        except OpenAIError as e:
            raise ProviderAPIError(
                f"OpenAI error: {e}",
                provider=self.name,
            ) from e

    async def health_check(self) -> bool:
        """Check if OpenAI provider is accessible and credentials are valid.

        Performs a minimal API call to verify connectivity and authentication.

        Returns:
            True if provider is healthy, False otherwise
        """
        try:
            # Make a minimal request to verify credentials and connectivity
            await self.client.models.list()
            logger.info("OpenAI provider health check passed")
            return True
        except AuthenticationError:
            logger.error("OpenAI provider health check failed: authentication error")
            return False
        except Exception as e:
            logger.error("OpenAI provider health check failed: %s", e)
            return False
