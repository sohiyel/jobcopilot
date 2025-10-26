"""Provider-specific error types and exception hierarchy."""


class ProviderError(Exception):
    """Base exception for all provider-related errors."""

    def __init__(self, message: str, provider: str | None = None) -> None:
        """Initialize provider error.

        Args:
            message: Human-readable error message
            provider: Name of the provider that raised the error
        """
        self.provider = provider
        super().__init__(message)


class ProviderAPIError(ProviderError):
    """Raised when the provider API returns an error response."""

    def __init__(
        self,
        message: str,
        provider: str | None = None,
        status_code: int | None = None,
        response_body: str | None = None,
    ) -> None:
        """Initialize API error.

        Args:
            message: Human-readable error message
            provider: Name of the provider that raised the error
            status_code: HTTP status code from the API response
            response_body: Raw response body from the API
        """
        self.status_code = status_code
        self.response_body = response_body
        super().__init__(message, provider)


class ProviderTimeoutError(ProviderError):
    """Raised when a provider request times out."""

    def __init__(
        self,
        message: str = "Provider request timed out",
        provider: str | None = None,
        timeout_seconds: float | None = None,
    ) -> None:
        """Initialize timeout error.

        Args:
            message: Human-readable error message
            provider: Name of the provider that raised the error
            timeout_seconds: Timeout value that was exceeded
        """
        self.timeout_seconds = timeout_seconds
        super().__init__(message, provider)


class ProviderRateLimitError(ProviderError):
    """Raised when the provider rate limit is exceeded."""

    def __init__(
        self,
        message: str = "Provider rate limit exceeded",
        provider: str | None = None,
        retry_after: float | None = None,
    ) -> None:
        """Initialize rate limit error.

        Args:
            message: Human-readable error message
            provider: Name of the provider that raised the error
            retry_after: Suggested retry delay in seconds
        """
        self.retry_after = retry_after
        super().__init__(message, provider)


class ProviderAuthError(ProviderError):
    """Raised when provider authentication fails."""

    def __init__(
        self,
        message: str = "Provider authentication failed",
        provider: str | None = None,
    ) -> None:
        """Initialize authentication error.

        Args:
            message: Human-readable error message
            provider: Name of the provider that raised the error
        """
        super().__init__(message, provider)


class ProviderConfigError(ProviderError):
    """Raised when provider configuration is invalid."""

    def __init__(
        self,
        message: str,
        provider: str | None = None,
        config_key: str | None = None,
    ) -> None:
        """Initialize configuration error.

        Args:
            message: Human-readable error message
            provider: Name of the provider that raised the error
            config_key: The configuration key that caused the error
        """
        self.config_key = config_key
        super().__init__(message, provider)
