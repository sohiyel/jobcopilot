"""Tests for observability metrics module."""

import pytest

from backend.observability.metrics import (
    aggregate_costs,
    calculate_cost,
    calculate_latency_percentiles,
    create_usage_metadata,
)


class TestCalculateCost:
    """Tests for cost calculation."""

    def test_gpt4o_mini_cost(self):
        """Test cost calculation for GPT-4o-mini."""
        # GPT-4o-mini: $0.15 / 1M input, $0.6 / 1M output
        cost = calculate_cost(
            model="gpt-4o-mini", prompt_tokens=1000, completion_tokens=500, provider="openai"
        )

        # Expected: (1000/1M * 0.15) + (500/1M * 0.6) = 0.00015 + 0.0003 = 0.00045
        assert cost == pytest.approx(0.00045, rel=1e-6)

    def test_gpt4_turbo_cost(self):
        """Test cost calculation for GPT-4 Turbo."""
        # GPT-4 Turbo: $10 / 1M input, $30 / 1M output
        cost = calculate_cost(
            model="gpt-4-turbo", prompt_tokens=10000, completion_tokens=5000, provider="openai"
        )

        # Expected: (10000/1M * 10) + (5000/1M * 30) = 0.1 + 0.15 = 0.25
        assert cost == pytest.approx(0.25, rel=1e-6)

    def test_gpt35_turbo_cost(self):
        """Test cost calculation for GPT-3.5 Turbo."""
        # GPT-3.5 Turbo: $0.5 / 1M input, $1.5 / 1M output
        cost = calculate_cost(
            model="gpt-3.5-turbo", prompt_tokens=2000, completion_tokens=1000, provider="openai"
        )

        # Expected: (2000/1M * 0.5) + (1000/1M * 1.5) = 0.001 + 0.0015 = 0.0025
        assert cost == pytest.approx(0.0025, rel=1e-6)

    def test_embedding_model_cost(self):
        """Test cost calculation for embedding models."""
        # text-embedding-ada-002: $0.1 / 1M tokens (no output cost)
        cost = calculate_cost(
            model="text-embedding-ada-002",
            prompt_tokens=5000,
            completion_tokens=0,
            provider="openai",
        )

        # Expected: (5000/1M * 0.1) + 0 = 0.0005
        assert cost == pytest.approx(0.0005, rel=1e-6)

    def test_unknown_model(self):
        """Test cost calculation for unknown model returns 0."""
        cost = calculate_cost(
            model="unknown-model-xyz", prompt_tokens=1000, completion_tokens=500, provider="openai"
        )

        assert cost == 0.0

    def test_non_openai_provider(self):
        """Test cost calculation for non-OpenAI provider returns 0."""
        cost = calculate_cost(
            model="gpt-4o-mini", prompt_tokens=1000, completion_tokens=500, provider="anthropic"
        )

        assert cost == 0.0

    def test_model_name_normalization(self):
        """Test that model names with prefixes are normalized correctly."""
        # Test with prefix match - gpt-3.5-turbo-0125 should match gpt-3.5-turbo
        cost1 = calculate_cost(
            model="gpt-3.5-turbo-0125",
            prompt_tokens=1000,
            completion_tokens=500,
            provider="openai",
        )
        cost2 = calculate_cost(
            model="gpt-3.5-turbo", prompt_tokens=1000, completion_tokens=500, provider="openai"
        )

        # Both should match the base model pricing
        assert cost1 == cost2


class TestCreateUsageMetadata:
    """Tests for usage metadata creation."""

    def test_basic_metadata(self):
        """Test creating basic usage metadata."""
        metadata = create_usage_metadata(
            prompt_tokens=1000,
            completion_tokens=500,
            total_tokens=1500,
            model="gpt-4o-mini",
            provider="openai",
        )

        assert metadata["usage"]["prompt_tokens"] == 1000
        assert metadata["usage"]["completion_tokens"] == 500
        assert metadata["usage"]["total_tokens"] == 1500
        assert metadata["model"] == "gpt-4o-mini"
        assert metadata["provider"] == "openai"
        assert metadata["cost_usd"] == pytest.approx(0.00045, rel=1e-6)

    def test_metadata_with_latency(self):
        """Test metadata includes latency and tokens per second."""
        metadata = create_usage_metadata(
            prompt_tokens=1000,
            completion_tokens=500,
            total_tokens=1500,
            model="gpt-4o-mini",
            provider="openai",
            latency_ms=1000.0,  # 1 second
        )

        assert metadata["latency_ms"] == 1000.0
        # 500 tokens in 1 second = 500 tokens/sec
        assert metadata["tokens_per_second"] == pytest.approx(500.0, rel=1e-2)

    def test_metadata_zero_latency(self):
        """Test metadata handles zero latency gracefully."""
        metadata = create_usage_metadata(
            prompt_tokens=1000,
            completion_tokens=500,
            total_tokens=1500,
            model="gpt-4o-mini",
            latency_ms=0.0,
        )

        # Should not crash, but tokens_per_second shouldn't be calculated
        assert "latency_ms" in metadata
        assert "tokens_per_second" not in metadata


class TestAggregateCosts:
    """Tests for cost aggregation."""

    def test_aggregate_single_trace(self):
        """Test aggregating costs from a single trace."""
        metadata_list = [
            {
                "cost_usd": 0.001,
                "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
            }
        ]

        aggregated = aggregate_costs(metadata_list)

        assert aggregated["total_cost_usd"] == 0.001
        assert aggregated["total_tokens"] == 150
        assert aggregated["total_prompt_tokens"] == 100
        assert aggregated["total_completion_tokens"] == 50

    def test_aggregate_multiple_traces(self):
        """Test aggregating costs from multiple traces."""
        metadata_list = [
            {
                "cost_usd": 0.001,
                "usage": {"prompt_tokens": 100, "completion_tokens": 50, "total_tokens": 150},
            },
            {
                "cost_usd": 0.002,
                "usage": {"prompt_tokens": 200, "completion_tokens": 100, "total_tokens": 300},
            },
            {
                "cost_usd": 0.003,
                "usage": {"prompt_tokens": 300, "completion_tokens": 150, "total_tokens": 450},
            },
        ]

        aggregated = aggregate_costs(metadata_list)

        assert aggregated["total_cost_usd"] == pytest.approx(0.006, rel=1e-6)
        assert aggregated["total_tokens"] == 900
        assert aggregated["total_prompt_tokens"] == 600
        assert aggregated["total_completion_tokens"] == 300

    def test_aggregate_empty_list(self):
        """Test aggregating empty list."""
        aggregated = aggregate_costs([])

        assert aggregated["total_cost_usd"] == 0.0
        assert aggregated["total_tokens"] == 0
        assert aggregated["total_prompt_tokens"] == 0
        assert aggregated["total_completion_tokens"] == 0

    def test_aggregate_missing_fields(self):
        """Test aggregation handles missing fields gracefully."""
        metadata_list = [
            {"cost_usd": 0.001},  # Missing usage
            {"usage": {"total_tokens": 100}},  # Missing cost
            {},  # Empty
        ]

        aggregated = aggregate_costs(metadata_list)

        assert aggregated["total_cost_usd"] == 0.001
        assert aggregated["total_tokens"] == 100


class TestCalculateLatencyPercentiles:
    """Tests for latency percentile calculation."""

    def test_percentiles_basic(self):
        """Test percentile calculation with basic data."""
        latencies = [100, 200, 300, 400, 500, 600, 700, 800, 900, 1000]

        percentiles = calculate_latency_percentiles(latencies)

        # p50 should be around the median
        assert percentiles["p50"] == pytest.approx(500, abs=100)
        # p90 should be around 900
        assert percentiles["p90"] == pytest.approx(900, abs=100)
        # p95 should be around 950
        assert percentiles["p95"] >= percentiles["p90"]
        # p99 should be around 990
        assert percentiles["p99"] >= percentiles["p95"]

    def test_percentiles_empty_list(self):
        """Test percentile calculation with empty list."""
        percentiles = calculate_latency_percentiles([])

        assert percentiles["p50"] == 0.0
        assert percentiles["p90"] == 0.0
        assert percentiles["p95"] == 0.0
        assert percentiles["p99"] == 0.0

    def test_percentiles_single_value(self):
        """Test percentile calculation with single value."""
        percentiles = calculate_latency_percentiles([500.0])

        assert percentiles["p50"] == 500.0
        assert percentiles["p90"] == 500.0
        assert percentiles["p95"] == 500.0
        assert percentiles["p99"] == 500.0

    def test_percentiles_ordering(self):
        """Test that percentiles are ordered correctly."""
        latencies = [10, 20, 30, 40, 50, 60, 70, 80, 90, 100]

        percentiles = calculate_latency_percentiles(latencies)

        assert percentiles["p50"] <= percentiles["p90"]
        assert percentiles["p90"] <= percentiles["p95"]
        assert percentiles["p95"] <= percentiles["p99"]
