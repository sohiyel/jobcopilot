"""LangSmith tracing utilities."""

import functools
import inspect
import logging
import os
import threading
from typing import Any, Callable, TypeVar

from langsmith import Client
from langsmith.run_helpers import traceable as langsmith_traceable

from backend.security import redact_dict, redact_list, redact_text

logger = logging.getLogger(__name__)

F = TypeVar("F", bound=Callable[..., Any])


class TracerClient:
    """Wrapper around LangSmith client for tracing operations.

    Provides centralized tracing functionality with graceful degradation
    when LangSmith is disabled or unavailable.

    This class implements thread-safe singleton pattern for managing
    LangSmith client lifecycle.
    """

    _instance: "TracerClient | None" = None
    _client: Client | None = None
    _enabled: bool = False
    _project_name: str = "llm-agent-template"
    _include_inputs: bool = True
    _include_outputs: bool = True
    _lock = threading.Lock()

    def __new__(cls) -> "TracerClient":
        """Thread-safe singleton pattern to ensure one client instance."""
        if cls._instance is None:
            with cls._lock:
                # Double-check locking pattern
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
        return cls._instance

    @classmethod
    def initialize(
        cls,
        enabled: bool = False,
        api_key: str | None = None,
        project_name: str = "llm-agent-template",
        include_inputs: bool = True,
        include_outputs: bool = True,
    ) -> None:
        """Initialize the LangSmith client.

        Args:
            enabled: Whether tracing is enabled
            api_key: LangSmith API key
            project_name: Project name for traces
            include_inputs: Whether to include input data in traces
            include_outputs: Whether to include output data in traces

        Note:
            Must be called before using the tracer. Safe to call multiple times.
            Uses thread-safe initialization to prevent race conditions.
            Fails gracefully if API key is missing or client creation fails.

        Security Warning:
            IMPORTANT: This method sets the API key in environment variables
            (LANGCHAIN_API_KEY), which is required by LangSmith's SDK.

            Security Implications:
            - API key will be visible in process environment (os.environ)
            - Child processes inherit the environment and will have access
            - Process inspection tools can read environment variables
            - Environment dumps in logs/errors may expose the key

            Production Deployment Recommendations:
            1. Use secrets management (AWS Secrets Manager, HashiCorp Vault, etc.)
            2. Restrict access to production environments
            3. Never log or print os.environ in production
            4. Use read-only API keys when possible
            5. Rotate API keys regularly
            6. Monitor API key usage in LangSmith dashboard
            7. Set up alerts for unusual tracing activity
            8. Consider using sampling in production to reduce exposure

            See DEPLOYMENT.md for detailed security guidelines.
        """
        with cls._lock:
            # Create instance if needed (without re-acquiring lock)
            if cls._instance is None:
                cls._instance = super(TracerClient, cls).__new__(cls)
            instance = cls._instance

            instance._enabled = enabled
            instance._project_name = project_name
            instance._include_inputs = include_inputs
            instance._include_outputs = include_outputs

            if not enabled:
                logger.info("LangSmith tracing is disabled")
                instance._client = None
                return

            if not api_key:
                logger.warning(
                    "LangSmith tracing is enabled but no API key provided. "
                    "Tracing will be disabled."
                )
                instance._enabled = False
                instance._client = None
                return

            try:
                # Set environment variables for LangSmith
                # WARNING: API key will be visible in process environment
                os.environ["LANGCHAIN_TRACING_V2"] = "true"
                os.environ["LANGCHAIN_API_KEY"] = api_key
                os.environ["LANGCHAIN_PROJECT"] = project_name

                # Disable automatic instrumentation of OpenAI SDK to prevent PII leakage
                # We use explicit @traceable decorators instead for better PII control
                os.environ["LANGSMITH_AUTO_TRACE_ENABLED"] = "false"

                instance._client = Client(api_key=api_key)
                logger.info(
                    "LangSmith tracing initialized for project: %s (auto-trace disabled for PII protection)",
                    project_name,
                )

            except Exception as e:
                logger.error("Failed to initialize LangSmith client: %s", str(e))
                instance._enabled = False
                instance._client = None

    @classmethod
    def is_enabled(cls) -> bool:
        """Check if tracing is enabled."""
        instance = cls()
        return instance._enabled

    @classmethod
    def get_client(cls) -> Client | None:
        """Get the LangSmith client instance."""
        instance = cls()
        return instance._client

    @classmethod
    def get_project_name(cls) -> str:
        """Get the current project name."""
        instance = cls()
        return instance._project_name

    @classmethod
    def should_include_inputs(cls) -> bool:
        """Check if inputs should be included in traces."""
        instance = cls()
        return instance._include_inputs

    @classmethod
    def should_include_outputs(cls) -> bool:
        """Check if outputs should be included in traces."""
        instance = cls()
        return instance._include_outputs

    @classmethod
    def filter_input(cls, data: str | dict | list | None) -> str | dict | list | None:
        """Filter input data based on configuration.

        Applies PII redaction to protect sensitive information in traces.

        Args:
            data: Input data to potentially filter (string, dict, list, or None)

        Returns:
            Redacted data if include_inputs=True, otherwise "[FILTERED]"
        """
        if not cls.should_include_inputs():
            return "[FILTERED]"

        # Redact PII from inputs before tracing
        if isinstance(data, str):
            redacted = redact_text(data)
            return redacted if redacted is not None else "[REDACTED]"
        elif isinstance(data, dict):
            redacted = redact_dict(data)
            return redacted if redacted is not None else {"error": "[REDACTED]"}
        elif isinstance(data, list):
            redacted = redact_list(data)
            return redacted if redacted is not None else []
        return data

    @classmethod
    def filter_output(cls, data: str | dict | list | None) -> str | dict | list | None:
        """Filter output data based on configuration.

        Applies PII redaction to protect sensitive information in traces.

        Args:
            data: Output data to potentially filter (string, dict, list, or None)

        Returns:
            Redacted data if include_outputs=True, otherwise "[FILTERED]"
        """
        if not cls.should_include_outputs():
            return "[FILTERED]"

        # Redact PII from outputs before tracing
        if isinstance(data, str):
            redacted = redact_text(data)
            return redacted if redacted is not None else "[REDACTED]"
        elif isinstance(data, dict):
            redacted = redact_dict(data)
            return redacted if redacted is not None else {"error": "[REDACTED]"}
        elif isinstance(data, list):
            redacted = redact_list(data)
            return redacted if redacted is not None else []
        return data

    @classmethod
    def create_trace_url(cls, run_id: str) -> str | None:
        """Create a trace URL for a given run ID.

        Args:
            run_id: The LangSmith run ID

        Returns:
            URL to view the trace in LangSmith, or None if tracing disabled

        Note:
            This generates an authenticated project URL that requires login.
            The URL format is: {host}/o/{org_id}/projects/p/{project_id}/r/{run_id}?poll=true

            To get public share URLs, use client.share_run(run_id) instead.
        """
        if not cls.is_enabled():
            return None

        client = cls.get_client()
        if not client:
            return None

        try:
            # Get the project ID from the project name
            project_name = cls()._project_name
            project = client.read_project(project_name=project_name)
            project_id = project.id

            # Get tenant/organization ID
            tenant_id = client._get_tenant_id()

            # Construct the authenticated project URL
            # This matches LangSmith's client.get_run_url() format
            host_url = client._host_url
            return f"{host_url}/o/{tenant_id}/projects/p/{project_id}/r/{run_id}?poll=true"
        except Exception as e:
            logger.warning(f"Failed to create trace URL: {e}")
            return None


def traceable(
    name: str | None = None,
    run_type: str = "chain",
    metadata: dict[str, Any] | None = None,
    tags: list[str] | None = None,
    **kwargs: Any,
) -> Callable[[F], F]:
    """PII-safe wrapper around LangSmith's @traceable decorator.

    This replaces LangSmith's @traceable with automatic PII redaction.
    All function inputs and outputs are sanitized before being sent to LangSmith.

    Args:
        name: Name of the operation (defaults to function name)
        run_type: Type of run (chain, llm, tool, retriever, etc.)
        metadata: Additional metadata to attach to the trace
        tags: Tags for filtering/categorizing traces
        **kwargs: Additional arguments passed to LangSmith's traceable

    Returns:
        Decorated function with PII-safe tracing

    Example:
        from backend.observability import traceable

        @traceable(name="memory_read", run_type="chain")
        async def read_memory(session_id: str, message: str):
            # message will be automatically redacted in traces
            pass

    Security Note:
        This function provides automatic PII protection by intercepting
        function inputs and outputs before they reach LangSmith, ensuring
        sensitive data like emails, phone numbers, SSNs, etc. are redacted.
    """

    def decorator(func: F) -> F:
        # Get function name for default operation name
        func_name = name or func.__name__

        @functools.wraps(func)
        async def async_wrapper(*args: Any, **func_kwargs: Any) -> Any:
            # If tracing disabled, just run the function
            if not TracerClient.is_enabled():
                return await func(*args, **func_kwargs)

            # Sanitize inputs before tracing
            sanitized_kwargs = {}
            sig = inspect.signature(func)
            param_names = list(sig.parameters.keys())

            # Map positional args to parameter names and sanitize
            for i, arg in enumerate(args):
                if i < len(param_names):
                    param_name = param_names[i]
                    sanitized_kwargs[param_name] = TracerClient.filter_input(arg)

            # Sanitize keyword arguments
            for key, value in func_kwargs.items():
                sanitized_kwargs[key] = TracerClient.filter_input(value)

            # Apply LangSmith's traceable with sanitized inputs in metadata
            trace_metadata = {**(metadata or {}), "inputs": sanitized_kwargs}

            original_result: dict[str, Any] = {}

            @langsmith_traceable(
                name=func_name, run_type=run_type, metadata=trace_metadata, tags=tags or [], **kwargs
            )
            async def traced_inner(**inner_kwargs: Any) -> Any:
                # Call original function with ORIGINAL (unredacted) arguments
                # The function needs real data to work correctly
                result = await func(*args, **func_kwargs)
                # Store original result for returning to caller
                original_result["value"] = result
                # Sanitize output for tracing only
                # This ensures LangSmith only sees redacted data, but callers get original
                redacted_result = TracerClient.filter_output(result)
                return redacted_result

            # Call traced_inner with sanitized kwargs for LangSmith to capture
            # This ensures LangSmith only sees redacted data
            await traced_inner(**sanitized_kwargs)
            return original_result.get("value")

        @functools.wraps(func)
        def sync_wrapper(*args: Any, **func_kwargs: Any) -> Any:
            # If tracing disabled, just run the function
            if not TracerClient.is_enabled():
                return func(*args, **func_kwargs)

            # Sanitize inputs before tracing
            sanitized_kwargs = {}
            sig = inspect.signature(func)
            param_names = list(sig.parameters.keys())

            # Map positional args to parameter names and sanitize
            for i, arg in enumerate(args):
                if i < len(param_names):
                    param_name = param_names[i]
                    sanitized_kwargs[param_name] = TracerClient.filter_input(arg)

            # Sanitize keyword arguments
            for key, value in func_kwargs.items():
                sanitized_kwargs[key] = TracerClient.filter_input(value)

            # Apply LangSmith's traceable with sanitized inputs in metadata
            trace_metadata = {**(metadata or {}), "inputs": sanitized_kwargs}

            original_result: dict[str, Any] = {}

            @langsmith_traceable(
                name=func_name, run_type=run_type, metadata=trace_metadata, tags=tags or [], **kwargs
            )
            def traced_inner(**inner_kwargs: Any) -> Any:
                # Call original function with ORIGINAL (unredacted) arguments
                # The function needs real data to work correctly
                result = func(*args, **func_kwargs)
                # Store original result for returning to caller
                original_result["value"] = result
                # Sanitize output for tracing only
                # This ensures LangSmith only sees redacted data, but callers get original
                redacted_result = TracerClient.filter_output(result)
                return redacted_result

            # Call traced_inner with sanitized kwargs for LangSmith to capture
            # This ensures LangSmith only sees redacted data
            traced_inner(**sanitized_kwargs)
            return original_result.get("value")

        # Return appropriate wrapper
        if inspect.iscoroutinefunction(func):
            return async_wrapper  # type: ignore
        return sync_wrapper  # type: ignore

    return decorator


def trace_operation(
    name: str,
    run_type: str = "chain",
    metadata: dict[str, Any] | None = None,
    tags: list[str] | None = None,
) -> Callable[[F], F]:
    """Decorator to trace a function as a LangSmith operation with PII redaction.

    This is an alias for the `traceable` decorator with explicit naming.

    Args:
        name: Name of the operation (e.g., "memory_read", "rag_retrieval")
        run_type: Type of run (chain, llm, tool, retriever, etc.)
        metadata: Additional metadata to attach to the trace
        tags: Tags for filtering/categorizing traces

    Returns:
        Decorated function that creates a trace span with PII redaction

    Example:
        @trace_operation(name="memory_read", run_type="chain")
        async def read_memory(session_id: str):
            # Function implementation
            pass
    """
    return traceable(name=name, run_type=run_type, metadata=metadata, tags=tags)
