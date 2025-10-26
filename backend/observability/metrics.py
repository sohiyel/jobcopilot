"""Cost and latency calculation utilities for observability."""

import logging
from typing import Any

logger = logging.getLogger(__name__)

# OpenAI pricing per 1M tokens (USD)
# Last updated: January 2025
# Source: https://openai.com/pricing
#
# IMPORTANT: Pricing Update Instructions
# =======================================
# This pricing data should be reviewed and updated regularly (at least quarterly).
# To update pricing:
# 1. Visit https://openai.com/pricing for current rates
# 2. Update the values in this dict (prices are per 1M tokens)
# 3. Update the "Last updated" date above
# 4. Run tests: pytest tests/unit/test_observability.py::TestCostCalculation -v
# 5. If adding new models:
#    - Add to OPENAI_PRICING if it's a base model
#    - Add to MODEL_ALIASES if it's a variant of an existing model
#    - Add test case for the new model
#
# Note: Pricing changes do not require code review but should be documented in
# commit messages with the source and date of the update.
OPENAI_PRICING = {
    # GPT-4 models
    "gpt-4": {"input": 30.0, "output": 60.0},
    "gpt-4-32k": {"input": 60.0, "output": 120.0},
    "gpt-4-turbo": {"input": 10.0, "output": 30.0},
    "gpt-4-turbo-preview": {"input": 10.0, "output": 30.0},
    "gpt-4-0125-preview": {"input": 10.0, "output": 30.0},
    "gpt-4-1106-preview": {"input": 10.0, "output": 30.0},
    # GPT-4o models
    "gpt-4o": {"input": 5.0, "output": 15.0},
    "gpt-4o-mini": {"input": 0.15, "output": 0.6},
    "gpt-4o-2024-08-06": {"input": 2.5, "output": 10.0},
    # GPT-3.5 models
    "gpt-3.5-turbo": {"input": 0.5, "output": 1.5},
    "gpt-3.5-turbo-0125": {"input": 0.5, "output": 1.5},
    "gpt-3.5-turbo-1106": {"input": 1.0, "output": 2.0},
    "gpt-3.5-turbo-16k": {"input": 3.0, "output": 4.0},
    # Embedding models
    "text-embedding-ada-002": {"input": 0.1, "output": 0.0},
    "text-embedding-3-small": {"input": 0.02, "output": 0.0},
    "text-embedding-3-large": {"input": 0.13, "output": 0.0},
}

# Model aliases and variant mappings
# Maps specific model variants to their base model for pricing lookup
MODEL_ALIASES = {
    # GPT-4 variants
    "gpt-4-0314": "gpt-4",
    "gpt-4-0613": "gpt-4",
    "gpt-4-32k-0314": "gpt-4-32k",
    "gpt-4-32k-0613": "gpt-4-32k",
    "gpt-4-1106-vision-preview": "gpt-4-turbo",
    "gpt-4-vision-preview": "gpt-4-turbo",
    # GPT-4o variants
    "gpt-4o-2024-05-13": "gpt-4o",
    "gpt-4o-mini-2024-07-18": "gpt-4o-mini",
    # GPT-3.5 variants
    "gpt-3.5-turbo-0301": "gpt-3.5-turbo",
    "gpt-3.5-turbo-0613": "gpt-3.5-turbo",
    "gpt-3.5-turbo-16k-0613": "gpt-3.5-turbo-16k",
}


def calculate_cost(
    model: str,
    prompt_tokens: int,
    completion_tokens: int = 0,
    provider: str = "openai",
) -> float:
    """Calculate the cost of an LLM API call.

    Args:
        model: Model name
        prompt_tokens: Number of input tokens
        completion_tokens: Number of output tokens
        provider: Provider name (currently only "openai" supported)

    Returns:
        Estimated cost in USD

    Note:
        Returns 0.0 if model pricing is not available.
        Pricing is approximate and may change.
    """
    if provider != "openai":
        logger.warning("Cost calculation only supported for OpenAI provider, got: %s", provider)
        return 0.0

    # Normalize model name
    model_key = model.lower()

    # 1. Try exact match first
    if model_key in OPENAI_PRICING:
        pricing = OPENAI_PRICING[model_key]
    # 2. Try alias lookup
    elif model_key in MODEL_ALIASES:
        base_model = MODEL_ALIASES[model_key]
        pricing = OPENAI_PRICING[base_model]
        logger.debug("Mapped model %s to %s for pricing", model, base_model)
    else:
        # 3. Log warning and return 0 for unknown models
        logger.warning(
            "Unknown model for cost calculation: %s. "
            "Add to MODEL_ALIASES or OPENAI_PRICING to enable cost tracking.",
            model,
        )
        return 0.0

    # Calculate cost (pricing is per 1M tokens)
    input_cost = (prompt_tokens / 1_000_000) * pricing["input"]
    output_cost = (completion_tokens / 1_000_000) * pricing["output"]

    total_cost = input_cost + output_cost

    return round(total_cost, 6)  # Round to 6 decimal places for precision


def create_usage_metadata(
    prompt_tokens: int,
    completion_tokens: int,
    total_tokens: int,
    model: str,
    provider: str = "openai",
    latency_ms: float | None = None,
) -> dict[str, Any]:
    """Create standardized usage metadata for tracing.

    Args:
        prompt_tokens: Number of input tokens
        completion_tokens: Number of output tokens
        total_tokens: Total tokens
        model: Model name
        provider: Provider name
        latency_ms: Request latency in milliseconds

    Returns:
        Dict with usage, cost, and latency metadata
    """
    cost_usd = calculate_cost(model, prompt_tokens, completion_tokens, provider)

    metadata = {
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": total_tokens,
        },
        "model": model,
        "provider": provider,
        "cost_usd": cost_usd,
    }

    if latency_ms is not None:
        metadata["latency_ms"] = round(latency_ms, 2)
        # Calculate tokens per second if we have completion tokens
        if completion_tokens > 0 and latency_ms > 0:
            tokens_per_second = (completion_tokens / latency_ms) * 1000
            metadata["tokens_per_second"] = round(tokens_per_second, 2)

    return metadata


def aggregate_costs(trace_metadata: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate costs from multiple trace spans.

    Args:
        trace_metadata: List of metadata dicts from different spans

    Returns:
        Aggregated cost and token usage statistics
    """
    total_cost = 0.0
    total_tokens = 0
    total_prompt_tokens = 0
    total_completion_tokens = 0

    for metadata in trace_metadata:
        if "cost_usd" in metadata:
            total_cost += metadata["cost_usd"]

        if "usage" in metadata:
            usage = metadata["usage"]
            total_tokens += usage.get("total_tokens", 0)
            total_prompt_tokens += usage.get("prompt_tokens", 0)
            total_completion_tokens += usage.get("completion_tokens", 0)

    return {
        "total_cost_usd": round(total_cost, 6),
        "total_tokens": total_tokens,
        "total_prompt_tokens": total_prompt_tokens,
        "total_completion_tokens": total_completion_tokens,
    }


def calculate_latency_percentiles(latencies: list[float]) -> dict[str, float]:
    """Calculate latency percentiles from a list of latency measurements.

    Args:
        latencies: List of latency values in milliseconds

    Returns:
        Dict with p50, p90, p95, p99 percentiles
    """
    if not latencies:
        return {"p50": 0.0, "p90": 0.0, "p95": 0.0, "p99": 0.0}

    sorted_latencies = sorted(latencies)
    n = len(sorted_latencies)

    def percentile(p: float) -> float:
        """Calculate the p-th percentile."""
        idx = int(n * p / 100)
        idx = min(idx, n - 1)  # Handle edge case
        return round(sorted_latencies[idx], 2)

    return {
        "p50": percentile(50),
        "p90": percentile(90),
        "p95": percentile(95),
        "p99": percentile(99),
    }
