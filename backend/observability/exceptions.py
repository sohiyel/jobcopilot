"""Custom exceptions for observability module."""


class ObservabilityError(Exception):
    """Base exception for observability-related errors."""

    pass


class ObservabilityConfigError(ObservabilityError):
    """Raised when observability configuration is invalid."""

    pass


class TracingNotEnabledError(ObservabilityError):
    """Raised when tracing operations are attempted while tracing is disabled."""

    pass


class TracingInitializationError(ObservabilityError):
    """Raised when tracing client initialization fails."""

    pass
