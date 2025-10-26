"""Tests for observability configuration module."""

from unittest.mock import MagicMock

import pytest
from pydantic import SecretStr

from backend.observability.config import ObservabilityConfig


class TestObservabilityConfig:
    """Tests for ObservabilityConfig class."""

    def test_default_config(self):
        """Test default configuration values."""
        config = ObservabilityConfig()

        assert not config.enabled
        assert config.api_key is None
        assert config.project_name == "jobcopilot"
        assert config.sampling_rate == 1.0
        assert config.sampling_strategy == "always"
        assert config.include_inputs
        assert config.include_outputs
        assert config.environment == "development"

    def test_custom_config(self):
        """Test configuration with custom values."""
        config = ObservabilityConfig(
            enabled=True,
            api_key="test-key",
            project_name="my-project",
            sampling_rate=0.5,
            sampling_strategy="probabilistic",
            include_inputs=False,
            include_outputs=False,
            environment="production",
        )

        assert config.enabled
        assert config.api_key == "test-key"
        assert config.project_name == "my-project"
        assert config.sampling_rate == 0.5
        assert config.sampling_strategy == "probabilistic"
        assert not config.include_inputs
        assert not config.include_outputs
        assert config.environment == "production"

    def test_invalid_sampling_rate_too_low(self):
        """Test that invalid sampling rate raises error."""
        with pytest.raises(ValueError, match="sampling_rate must be between 0.0 and 1.0"):
            ObservabilityConfig(sampling_rate=-0.1)

    def test_invalid_sampling_rate_too_high(self):
        """Test that invalid sampling rate raises error."""
        with pytest.raises(ValueError, match="sampling_rate must be between 0.0 and 1.0"):
            ObservabilityConfig(sampling_rate=1.5)

    def test_invalid_sampling_strategy(self):
        """Test that invalid sampling strategy raises error."""
        with pytest.raises(ValueError, match="Invalid sampling strategy"):
            ObservabilityConfig(sampling_strategy="invalid")

    def test_enabled_without_api_key_warns(self, caplog):
        """Test that enabling without API key logs warning."""
        config = ObservabilityConfig(enabled=True, api_key=None)

        assert config.enabled
        assert config.api_key is None
        # Warning should be logged
        assert any("no API key provided" in record.message for record in caplog.records)


class TestObservabilityConfigSampling:
    """Tests for sampling logic."""

    def test_should_sample_when_disabled(self):
        """Test that sampling returns False when disabled."""
        config = ObservabilityConfig(enabled=False, sampling_rate=1.0)

        assert not config.should_sample()

    def test_should_sample_never_strategy(self):
        """Test that 'never' strategy always returns False."""
        config = ObservabilityConfig(enabled=True, api_key="test", sampling_strategy="never")

        assert not config.should_sample()

    def test_should_sample_always_strategy_full_rate(self):
        """Test that 'always' strategy with 1.0 rate returns True."""
        config = ObservabilityConfig(
            enabled=True, api_key="test", sampling_strategy="always", sampling_rate=1.0
        )

        assert config.should_sample()

    def test_should_sample_always_strategy_partial_rate(self):
        """Test that 'always' strategy with partial rate raises ValueError."""
        # 'always' strategy requires sampling_rate to be 1.0
        with pytest.raises(
            ValueError, match='sampling_strategy "always" requires sampling_rate to be 1.0'
        ):
            ObservabilityConfig(
                enabled=True, api_key="test", sampling_strategy="always", sampling_rate=0.5
            )

    def test_should_sample_probabilistic_strategy(self):
        """Test probabilistic sampling strategy uses probability."""
        config = ObservabilityConfig(
            enabled=True, api_key="test", sampling_strategy="probabilistic", sampling_rate=0.5
        )

        # Run multiple times to test probabilistic behavior
        # With 50% sampling rate, we expect roughly half to be True
        samples = [config.should_sample() for _ in range(100)]
        true_count = sum(samples)

        # Allow some variance: should be roughly 50 out of 100
        assert 30 <= true_count <= 70  # Reasonable range for randomness


class TestObservabilityConfigMetadata:
    """Tests for metadata generation."""

    def test_get_trace_metadata(self):
        """Test trace metadata generation."""
        config = ObservabilityConfig(
            enabled=True, project_name="test-project", environment="staging"
        )

        metadata = config.get_trace_metadata()

        assert metadata["environment"] == "staging"
        assert metadata["project"] == "test-project"


class TestObservabilityConfigFromSettings:
    """Tests for creating config from settings."""

    def test_from_settings_basic(self):
        """Test creating config from settings object."""
        # Mock settings object
        settings = MagicMock()
        settings.langsmith_tracing_enabled = True
        settings.langsmith_api_key = SecretStr("test-key")
        settings.langsmith_project_name = "my-project"
        settings.langsmith_sampling_rate = 0.8
        settings.langsmith_sampling_strategy = "probabilistic"
        settings.langsmith_include_inputs = False
        settings.langsmith_include_outputs = False
        settings.environment = "production"

        config = ObservabilityConfig.from_settings(settings)

        assert config.enabled
        assert config.api_key == "test-key"
        assert config.project_name == "my-project"
        assert config.sampling_rate == 0.8
        assert config.sampling_strategy == "probabilistic"
        assert not config.include_inputs
        assert not config.include_outputs
        assert config.environment == "production"

    def test_from_settings_with_defaults(self):
        """Test creating config from settings with missing attributes."""
        # Mock settings object with minimal attributes
        settings = MagicMock()
        # Configure the mock to only have specific attributes
        settings.configure_mock(
            langsmith_tracing_enabled=False,
            langsmith_api_key=None,
            environment="development",
        )

        config = ObservabilityConfig.from_settings(settings)

        assert not config.enabled
        assert config.api_key is None
        # Should use defaults for missing attributes
        assert config.project_name == "jobcopilot"  # Updated from "llm-agent-template"
        assert config.sampling_rate == 1.0
        assert config.environment == "development"

    def test_repr(self):
        """Test string representation."""
        config = ObservabilityConfig(
            enabled=True,
            project_name="test-project",
            environment="dev",
            sampling_rate=0.5,
            sampling_strategy="probabilistic",
        )

        repr_str = repr(config)

        assert "ObservabilityConfig" in repr_str
        assert "enabled=True" in repr_str
        assert "project=test-project" in repr_str
        assert "environment=dev" in repr_str
        assert "sampling_rate=0.5" in repr_str
