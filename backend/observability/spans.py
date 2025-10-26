"""Span context managers for different operation types."""

import logging
import time
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator


from backend.observability.tracer import TracerClient

logger = logging.getLogger(__name__)


@asynccontextmanager
async def trace_chat_request(
    session_id: str,
    message: str,
    enable_rag: bool = False,
    enable_tools: bool = False,
    metadata: dict[str, Any] | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """Trace a complete chat request as the root span.

    Args:
        session_id: Session identifier
        message: User message
        enable_rag: Whether RAG is enabled
        enable_tools: Whether tools are enabled
        metadata: Additional metadata

    Yields:
        Context dict with trace information

    Note:
        Input filtering is applied based on TracerClient configuration.
        If include_inputs=False, message will be replaced with "[FILTERED]".
    """
    if not TracerClient.is_enabled():
        # No-op when tracing disabled
        yield {}
        return

    start_time = time.perf_counter()

    # Filter message input based on configuration
    filtered_message = TracerClient.filter_input(message)
    message_preview = (
        filtered_message[:100]
        if isinstance(filtered_message, str) and len(filtered_message) > 100
        else filtered_message
    )

    context = {
        "session_id": session_id,
        "message_preview": message_preview,
        "enable_rag": enable_rag,
        "enable_tools": enable_tools,
        **(metadata or {}),
    }

    try:
        # LangSmith will automatically create the root span via traceable decorator
        # We just track timing here
        yield context

    except Exception as e:
        logger.error("Error in chat request trace: %s", str(e))
        context["error"] = str(e)
        raise

    finally:
        elapsed_ms = (time.perf_counter() - start_time) * 1000
        context["total_latency_ms"] = elapsed_ms


@asynccontextmanager
async def trace_provider_call(
    provider: str,
    model: str,
    metadata: dict[str, Any] | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """Trace an LLM provider API call.

    Args:
        provider: Provider name (e.g., "openai")
        model: Model name (e.g., "gpt-4")
        metadata: Additional metadata

    Yields:
        Context dict with timing and usage information
    """
    if not TracerClient.is_enabled():
        yield {}
        return

    start_time = time.perf_counter()

    context = {
        "provider": provider,
        "model": model,
        **(metadata or {}),
    }

    try:
        yield context

    except Exception as e:
        logger.error("Error in provider call trace: %s", str(e))
        context["error"] = str(e)
        context["error_type"] = type(e).__name__
        raise

    finally:
        elapsed_ms = (time.perf_counter() - start_time) * 1000
        context["latency_ms"] = elapsed_ms


@asynccontextmanager
async def trace_memory_operation(
    operation: str,
    session_id: str,
    metadata: dict[str, Any] | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """Trace a memory read or write operation.

    Args:
        operation: Operation type (e.g., "read", "write")
        session_id: Session identifier
        metadata: Additional metadata

    Yields:
        Context dict with operation details
    """
    if not TracerClient.is_enabled():
        yield {}
        return

    start_time = time.perf_counter()

    context = {
        "operation": operation,
        "session_id": session_id,
        **(metadata or {}),
    }

    try:
        yield context

    except Exception as e:
        logger.error("Error in memory operation trace: %s", str(e))
        context["error"] = str(e)
        raise

    finally:
        elapsed_ms = (time.perf_counter() - start_time) * 1000
        context["latency_ms"] = elapsed_ms


@asynccontextmanager
async def trace_rag_operation(
    operation: str,
    query: str | None = None,
    metadata: dict[str, Any] | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """Trace a RAG operation (ingestion or retrieval).

    Args:
        operation: Operation type (e.g., "ingest", "retrieve")
        query: Query text for retrieval operations
        metadata: Additional metadata

    Yields:
        Context dict with RAG operation details

    Note:
        Input filtering is applied based on TracerClient configuration.
        If include_inputs=False, query will be replaced with "[FILTERED]".
    """
    if not TracerClient.is_enabled():
        yield {}
        return

    start_time = time.perf_counter()

    context = {
        "operation": operation,
        **(metadata or {}),
    }

    if query:
        # Filter query input based on configuration
        filtered_query = TracerClient.filter_input(query)
        query_preview = (
            filtered_query[:100]
            if isinstance(filtered_query, str) and len(filtered_query) > 100
            else filtered_query
        )
        context["query_preview"] = query_preview

    try:
        yield context

    except Exception as e:
        logger.error("Error in RAG operation trace: %s", str(e))
        context["error"] = str(e)
        raise

    finally:
        elapsed_ms = (time.perf_counter() - start_time) * 1000
        context["latency_ms"] = elapsed_ms


@asynccontextmanager
async def trace_tool_execution(
    tool_name: str,
    tool_args: dict[str, Any] | None = None,
    metadata: dict[str, Any] | None = None,
) -> AsyncIterator[dict[str, Any]]:
    """Trace a tool execution.

    Args:
        tool_name: Name of the tool being executed
        tool_args: Tool arguments
        metadata: Additional metadata

    Yields:
        Context dict with tool execution details

    Note:
        Input filtering is applied based on TracerClient configuration.
        If include_inputs=False, tool_args will be replaced with "[FILTERED]".
    """
    if not TracerClient.is_enabled():
        yield {}
        return

    start_time = time.perf_counter()

    # Filter tool args based on configuration
    filtered_args = TracerClient.filter_input(tool_args or {})

    context = {
        "tool_name": tool_name,
        "tool_args": filtered_args,
        **(metadata or {}),
    }

    try:
        yield context

    except Exception as e:
        logger.error("Error in tool execution trace: %s", str(e))
        context["error"] = str(e)
        context["error_type"] = type(e).__name__
        raise

    finally:
        elapsed_ms = (time.perf_counter() - start_time) * 1000
        context["latency_ms"] = elapsed_ms
