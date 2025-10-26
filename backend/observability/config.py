"""Configuration for observability features."""

import logging
import random
from typing import Literal

logger = logging.getLogger(__name__)

# Sampling strategies
SamplingStrategy = Literal["always", "never", "probabilistic"]


class ObservabilityConfig:
    """Configuration for LangSmith observability.

    This class encapsulates all observability-related configuration
    with sensible defaults and validation.
    """

    def __init__(
        self,
        enabled: bool = False,
        api_key: str | None = None,
        project_name: str = "jobcopilot",
        sampling_rate: float = 1.0,
        sampling_strategy: SamplingStrategy = "always",
        include_inputs: bool = True,
        include_outputs: bool = True,
        environment: str = "development",
    ):
        """Initialize observability configuration.

        Args:
            enabled: Whether observability is enabled
            api_key: LangSmith API key
            project_name: Project name for traces
            sampling_rate: Fraction of requests to trace (0.0 to 1.0)
            sampling_strategy: Sampling strategy:
                - "always": Always trace (sampling_rate must be 1.0)
                - "never": Never trace (ignores sampling_rate)
                - "probabilistic": Trace based on sampling_rate probability
            include_inputs: Whether to include input data in traces
            include_outputs: Whether to include output data in traces
            environment: Environment name (development, staging, production)

        Raises:
            ValueError: If configuration is invalid
        """
        self.enabled = enabled
        self.api_key = api_key
        self.project_name = project_name
        self.sampling_rate = sampling_rate
        self.sampling_strategy = sampling_strategy
        self.include_inputs = include_inputs
        self.include_outputs = include_outputs
        self.environment = environment

        self._validate()

    def _validate(self) -> None:
        """Validate configuration."""
        if self.enabled and not self.api_key:
            logger.warning(
                "Observability is enabled but no API key provided. " "Tracing will be disabled."
            )

        if not 0.0 <= self.sampling_rate <= 1.0:
            raise ValueError("sampling_rate must be between 0.0 and 1.0")

        if self.sampling_strategy not in ("always", "never", "probabilistic"):
            raise ValueError(
                f"Invalid sampling strategy: {self.sampling_strategy}. "
                "Must be one of: always, never, probabilistic"
            )

        # Validate "always" strategy requires sampling_rate of 1.0
        if self.sampling_strategy == "always" and self.sampling_rate != 1.0:
            raise ValueError(
                'sampling_strategy "always" requires sampling_rate to be 1.0. '
                'Use "probabilistic" strategy for partial sampling.'
            )

    def should_sample(self) -> bool:
        """Determine if the current request should be traced.

        Returns:
            True if request should be traced

        Note:
            - "always" strategy: Always traces (100% sampling)
            - "never" strategy: Never traces (0% sampling)
            - "probabilistic" strategy: Traces based on sampling_rate probability
              (e.g., 0.5 = 50% of requests, 0.1 = 10% of requests)
        """
        if not self.enabled:
            return False

        if self.sampling_strategy == "never":
            return False

        if self.sampling_strategy == "always":
            # Always trace (sampling_rate must be 1.0, validated in _validate)
            return True

        # Probabilistic sampling based on sampling_rate
        return random.random() < self.sampling_rate

    def get_trace_metadata(self) -> dict[str, str]:
        """Get base metadata to attach to all traces.

        Returns:
            Dict with environment and project information
        """
        return {
            "environment": self.environment,
            "project": self.project_name,
        }

    def filter_input_data(self, data: str | dict | None) -> str | dict | None:
        """Filter input data based on configuration.

        Args:
            data: Input data to potentially filter

        Returns:
            Original data if include_inputs=True, otherwise "[FILTERED]"
        """
        if self.include_inputs:
            return data
        return "[FILTERED]"

    def filter_output_data(self, data: str | dict | None) -> str | dict | None:
        """Filter output data based on configuration.

        Args:
            data: Output data to potentially filter

        Returns:
            Original data if include_outputs=True, otherwise "[FILTERED]"
        """
        if self.include_outputs:
            return data
        return "[FILTERED]"

    @classmethod
    def from_settings(cls, settings) -> "ObservabilityConfig":
        """Create config from application settings.

        Args:
            settings: Application settings object

        Returns:
            ObservabilityConfig instance
        """
        api_key = None
        if hasattr(settings, "langsmith_api_key") and settings.langsmith_api_key:
            api_key = settings.langsmith_api_key.get_secret_value()

        # Helper to get attribute with default, checking for actual value presence
        def safe_getattr(obj, name: str, default):
            """Get attribute safely, using default if not set or is a mock."""
            try:
                value = getattr(obj, name, default)
                # If value is the object itself or doesn't have expected type, use default
                if value is obj or (default is not None and not isinstance(value, type(default))):
                    return default
                return value
            except AttributeError:
                return default

        return cls(
            enabled=safe_getattr(settings, "langsmith_tracing_enabled", False),
            api_key=api_key,
            project_name=safe_getattr(settings, "langsmith_project_name", "jobcopilot"),
            sampling_rate=safe_getattr(settings, "langsmith_sampling_rate", 1.0),
            sampling_strategy=safe_getattr(settings, "langsmith_sampling_strategy", "always"),
            include_inputs=safe_getattr(settings, "langsmith_include_inputs", True),
            include_outputs=safe_getattr(settings, "langsmith_include_outputs", True),
            environment=safe_getattr(settings, "environment", "development"),
        )

    def __repr__(self) -> str:
        """String representation."""
        return (
            f"ObservabilityConfig(enabled={self.enabled}, "
            f"project={self.project_name}, "
            f"environment={self.environment}, "
            f"sampling_rate={self.sampling_rate})"
        )
