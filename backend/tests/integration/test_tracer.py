"""Tests for observability tracer module."""

import os
from unittest.mock import MagicMock, patch


from backend.observability.tracer import TracerClient, trace_operation


class TestTracerClient:
    """Tests for TracerClient singleton."""

    def setup_method(self):
        """Reset singleton before each test."""
        TracerClient._instance = None
        TracerClient._client = None
        TracerClient._enabled = False
        TracerClient._project_name = "llm-agent-template"

    def test_singleton_pattern(self):
        """Test that TracerClient implements singleton pattern."""
        client1 = TracerClient()
        client2 = TracerClient()
        assert client1 is client2

    def test_initialize_disabled(self):
        """Test initialization when tracing is disabled."""
        TracerClient.initialize(enabled=False)

        assert not TracerClient.is_enabled()
        assert TracerClient.get_client() is None

    def test_initialize_no_api_key(self):
        """Test initialization fails gracefully without API key."""
        TracerClient.initialize(enabled=True, api_key=None)

        assert not TracerClient.is_enabled()
        assert TracerClient.get_client() is None

    @patch("backend.observability.tracer.Client")
    def test_initialize_with_api_key(self, mock_client_class):
        """Test successful initialization with API key."""
        mock_client_instance = MagicMock()
        mock_client_class.return_value = mock_client_instance

        api_key = "test-api-key"
        project_name = "test-project"

        TracerClient.initialize(enabled=True, api_key=api_key, project_name=project_name)

        assert TracerClient.is_enabled()
        assert TracerClient.get_client() == mock_client_instance
        assert TracerClient.get_project_name() == project_name

        # Verify environment variables were set
        assert os.environ.get("LANGCHAIN_TRACING_V2") == "true"
        assert os.environ.get("LANGCHAIN_API_KEY") == api_key
        assert os.environ.get("LANGCHAIN_PROJECT") == project_name

    @patch("backend.observability.tracer.Client")
    def test_initialize_client_error(self, mock_client_class):
        """Test initialization handles client creation errors."""
        mock_client_class.side_effect = Exception("Client creation failed")

        TracerClient.initialize(enabled=True, api_key="test-key")

        assert not TracerClient.is_enabled()
        assert TracerClient.get_client() is None

    def test_create_trace_url_disabled(self):
        """Test trace URL creation when tracing is disabled."""
        TracerClient.initialize(enabled=False)

        url = TracerClient.create_trace_url("test-run-id")
        assert url is None

    @patch("backend.observability.tracer.Client")
    def test_create_trace_url_enabled(self, mock_client_class):
        """Test trace URL creation when tracing is enabled."""
        mock_client = MagicMock()
        mock_client._host_url = "https://smith.langchain.com"
        mock_client._get_tenant_id.return_value = "test-tenant-id"

        mock_project = MagicMock()
        mock_project.id = "test-project-id"
        mock_client.read_project.return_value = mock_project

        mock_client_class.return_value = mock_client
        project_name = "test-project"

        TracerClient.initialize(enabled=True, api_key="test-key", project_name=project_name)

        run_id = "abc-123-def-456"
        url = TracerClient.create_trace_url(run_id)

        assert url is not None
        assert run_id in url
        assert "test-project-id" in url
        assert url.startswith("https://smith.langchain.com")


class TestTraceOperation:
    """Tests for trace_operation decorator."""

    def setup_method(self):
        """Reset singleton before each test."""
        TracerClient._instance = None
        TracerClient._client = None
        TracerClient._enabled = False

    def test_decorator_when_disabled(self):
        """Test decorator is a no-op when tracing is disabled."""
        TracerClient.initialize(enabled=False)

        @trace_operation(name="test_op", run_type="chain")
        async def test_func(x: int) -> int:
            return x * 2

        # Function should execute normally
        import asyncio

        result = asyncio.run(test_func(5))
        assert result == 10

    @patch("backend.observability.tracer.Client")
    @patch("backend.observability.tracer.traceable")
    def test_decorator_when_enabled(self, mock_traceable, mock_client_class):
        """Test decorator applies traceable when enabled."""
        mock_client_class.return_value = MagicMock()
        TracerClient.initialize(enabled=True, api_key="test-key")

        # Mock the traceable decorator to return a simple wrapper
        def mock_decorator(func):
            return func

        mock_traceable.return_value = mock_decorator

        @trace_operation(name="test_op", run_type="chain", metadata={"key": "value"})
        async def test_func(x: int) -> int:
            return x * 2

        # Verify traceable was called with correct parameters
        mock_traceable.assert_called_once()
        call_kwargs = mock_traceable.call_args.kwargs
        assert call_kwargs["name"] == "test_op"
        assert call_kwargs["run_type"] == "chain"
        assert "key" in call_kwargs["metadata"]


class TestTracerClientMultipleInitializations:
    """Test TracerClient handles multiple initializations."""

    def setup_method(self):
        """Reset singleton before each test."""
        TracerClient._instance = None
        TracerClient._client = None
        TracerClient._enabled = False

    @patch("backend.observability.tracer.Client")
    def test_multiple_initializations(self, mock_client_class):
        """Test that multiple initializations work correctly."""
        mock_client_class.return_value = MagicMock()

        # First initialization
        TracerClient.initialize(enabled=True, api_key="key1", project_name="project1")
        assert TracerClient.get_project_name() == "project1"

        # Second initialization should update settings
        TracerClient.initialize(enabled=True, api_key="key2", project_name="project2")
        assert TracerClient.get_project_name() == "project2"
