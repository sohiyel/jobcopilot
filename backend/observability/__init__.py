"""Observability module for LangSmith tracing."""

from backend.observability.config import ObservabilityConfig
from backend.observability.exceptions import (
    ObservabilityConfigError,
    ObservabilityError,
    TracingInitializationError,
    TracingNotEnabledError,
)
from backend.observability.metrics import (
    aggregate_costs,
    calculate_cost,
    calculate_latency_percentiles,
    create_usage_metadata,
)
from backend.observability.spans import (
    trace_chat_request,
    trace_memory_operation,
    trace_provider_call,
    trace_rag_operation,
    trace_tool_execution,
)
from backend.observability.tracer import TracerClient, trace_operation, traceable

__all__ = [
    "TracerClient",
    "ObservabilityConfig",
    "ObservabilityError",
    "ObservabilityConfigError",
    "TracingNotEnabledError",
    "TracingInitializationError",
    "trace_operation",
    "traceable",
    "trace_chat_request",
    "trace_provider_call",
    "trace_memory_operation",
    "trace_rag_operation",
    "trace_tool_execution",
    "calculate_cost",
    "create_usage_metadata",
    "aggregate_costs",
    "calculate_latency_percentiles",
]
