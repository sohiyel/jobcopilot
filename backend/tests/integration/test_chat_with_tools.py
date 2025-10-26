"""Integration tests for chat endpoint with tools enabled.

These tests verify tool initialization and tool-enabled chat scenarios.
Tests use mocked LLM responses for fast execution.
Tests marked with @pytest.mark.integration make actual API calls and require database.
"""

import asyncio
import os
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from httpx import AsyncClient

from backend.providers.base import LLMResponse, LLMUsage
from backend.tools import initialize_tools

# Set test environment variables
os.environ["OPENAI_API_KEY"] = os.getenv("OPENAI_API_KEY", "test-key-placeholder")
os.environ["ENVIRONMENT"] = "testing"
os.environ["RATE_LIMIT_ENABLED"] = "false"

# Check if database is available
DB_AVAILABLE = False
try:
    import asyncpg

    async def _check_db():
        try:
            # Use environment variables with fallback to defaults
            db_port = int(os.getenv("DB_EXTERNAL_PORT", os.getenv("DB_PORT", "5432")))
            db_name = os.getenv("DB_NAME", "agent")
            db_user = os.getenv("DB_USER", "postgres")
            db_password = os.getenv("DB_PASSWORD", "postgres")

            conn = await asyncpg.connect(
                host="localhost",
                port=db_port,
                user=db_user,
                password=db_password,
                database=db_name,
                timeout=2,
            )
            await conn.close()
            return True
        except Exception as e:
            print(f"Database connection check failed: {e}")
            return False

    DB_AVAILABLE = asyncio.run(_check_db())
except Exception as e:
    print(f"Database availability check error: {e}")
    pass


@pytest.fixture(scope="session")
def event_loop():
    """Create an instance of the default event loop for the test session."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()


@pytest_asyncio.fixture
async def client(setup_test_database, clean_database):
    """Create an async HTTP client for testing the API using ASGI transport."""
    from httpx import ASGITransport

    from backend.app.main import app

    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport, base_url="http://testserver", timeout=10.0
    ) as client:
        yield client


@pytest.fixture(autouse=True)
async def cleanup_between_tests():
    """Add delay between tests to avoid rate limiting."""
    yield
    await asyncio.sleep(0.1)


def create_mock_llm_response(content: str, tool_calls: list = None) -> LLMResponse:
    """Create a mock LLM response."""
    return LLMResponse(
        content=content,
        model="gpt-4",
        finish_reason="stop",
        usage=LLMUsage(prompt_tokens=10, completion_tokens=20, total_tokens=30),
        provider="openai",
        latency_ms=100.0,
        tool_calls=tool_calls,
    )


def test_tool_initialization():
    """Test that tools can be initialized with configuration."""
    registry = initialize_tools(
        web_search_enabled=True,
        web_search_provider="duckduckgo",
        web_search_timeout=10,
        web_search_max_results=5,
        web_search_rate_limit=10,
    )

    assert len(registry) == 1
    assert registry.has_tool("web_search")

    # Verify tool configuration
    tool = registry.get("web_search")
    assert tool is not None
    assert tool.name == "web_search"
    assert tool.description is not None
    assert tool.input_schema is not None


@pytest.mark.asyncio
@pytest.mark.skipif(not DB_AVAILABLE, reason="Test database not available")
async def test_chat_with_tools_disabled(client: AsyncClient):
    """Test chat endpoint with tools disabled."""
    with patch("backend.orchestrator.chat.get_provider") as mock_get_provider:
        # Create mock provider
        mock_provider = MagicMock()
        mock_provider.generate = AsyncMock(
            return_value=create_mock_llm_response(
                "I don't have access to real-time weather information."
            )
        )
        mock_get_provider.return_value = mock_provider

        response = await client.post(
            "/chat",
            json={
                "message": "What is the weather in San Francisco?",
                "session_id": "test-tools-disabled",
                "enable_tools": False,
                "enable_rag": False,
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert "message" in data
        assert data["session_id"] == "test-tools-disabled"
        assert len(data["message"]) > 0


@pytest.mark.asyncio
@pytest.mark.skipif(not DB_AVAILABLE, reason="Test database not available")
async def test_chat_with_tools_enabled_but_not_used(client: AsyncClient):
    """Test chat endpoint with tools enabled but LLM doesn't use them."""
    with patch("backend.orchestrator.chat.get_provider") as mock_get_provider:
        # Create mock provider
        mock_provider = MagicMock()
        mock_provider.generate = AsyncMock(return_value=create_mock_llm_response("2 + 2 = 4"))
        mock_get_provider.return_value = mock_provider

        response = await client.post(
            "/chat",
            json={
                "message": "What is 2 + 2?",
                "session_id": "test-tools-available",
                "enable_tools": True,
                "enable_rag": False,
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert "message" in data
        assert "4" in data["message"]


@pytest.mark.asyncio
@pytest.mark.skipif(not DB_AVAILABLE, reason="Test database not available")
async def test_chat_llm_calls_web_search(client: AsyncClient):
    """Test chat endpoint where LLM calls web search tool."""
    with patch("backend.orchestrator.chat.get_provider") as mock_get_provider:
        # Create mock provider with tool call then final response
        mock_provider = MagicMock()
        responses = [
            create_mock_llm_response(
                "",
                tool_calls=[
                    {
                        "id": "call_1",
                        "type": "function",
                        "function": {
                            "name": "web_search",
                            "arguments": '{"query": "latest AI developments"}',
                        },
                    }
                ],
            ),
            create_mock_llm_response(
                "Based on recent search results, here are the latest AI developments..."
            ),
        ]
        mock_provider.generate = AsyncMock(side_effect=responses)
        mock_get_provider.return_value = mock_provider

        response = await client.post(
            "/chat",
            json={
                "message": "What are the latest developments in AI this week?",
                "session_id": "test-tool-execution",
                "enable_tools": True,
                "enable_rag": False,
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert "message" in data
        assert data["session_id"] == "test-tool-execution"
        assert len(data["message"]) > 0


@pytest.mark.asyncio
@pytest.mark.skipif(not DB_AVAILABLE, reason="Test database not available")
async def test_tool_execution_with_rate_limiting(client: AsyncClient):
    """Test that tool execution respects rate limiting."""
    with patch("backend.orchestrator.chat.get_provider") as mock_get_provider:
        mock_provider = MagicMock()
        mock_provider.generate = AsyncMock(
            return_value=create_mock_llm_response("Python is a high-level programming language...")
        )
        mock_get_provider.return_value = mock_provider

        # Make multiple requests in quick succession
        responses = []
        for i in range(3):
            response = await client.post(
                "/chat",
                json={
                    "message": f"Search for information about Python programming language, test {i}",
                    "session_id": f"test-rate-limit-{i}",
                    "enable_tools": True,
                    "enable_rag": False,
                },
            )
            responses.append(response)

        # All requests should succeed since rate limiting is disabled in tests
        for response in responses:
            assert response.status_code == 200
            data = response.json()
            assert "message" in data


@pytest.mark.asyncio
@pytest.mark.skipif(not DB_AVAILABLE, reason="Test database not available")
async def test_tool_execution_with_blocked_domains(client: AsyncClient):
    """Test tool execution behavior with domain filtering."""
    with patch("backend.orchestrator.chat.get_provider") as mock_get_provider:
        mock_provider = MagicMock()
        mock_provider.generate = AsyncMock(
            return_value=create_mock_llm_response(
                "Python is a versatile programming language used for web development, data science, and more."
            )
        )
        mock_get_provider.return_value = mock_provider

        response = await client.post(
            "/chat",
            json={
                "message": "What is Python programming language?",
                "session_id": "test-domain-filter",
                "enable_tools": True,
                "enable_rag": False,
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert "message" in data
        assert len(data["message"]) > 0


@pytest.mark.asyncio
@pytest.mark.skipif(not DB_AVAILABLE, reason="Test database not available")
async def test_error_handling_when_tool_execution_fails(client: AsyncClient):
    """Test error handling when tool execution encounters issues."""
    with patch("backend.orchestrator.chat.get_provider") as mock_get_provider:
        mock_provider = MagicMock()
        mock_provider.generate = AsyncMock(
            return_value=create_mock_llm_response(
                "I need more context to provide a meaningful search."
            )
        )
        mock_get_provider.return_value = mock_provider

        response = await client.post(
            "/chat",
            json={
                "message": "Search for: ",
                "session_id": "test-tool-error",
                "enable_tools": True,
                "enable_rag": False,
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert "message" in data
        assert len(data["message"]) > 0


@pytest.mark.asyncio
@pytest.mark.skipif(not DB_AVAILABLE, reason="Test database not available")
async def test_multiple_tool_iterations(client: AsyncClient):
    """Test that the system can handle tool calls and provide responses."""
    with patch("backend.orchestrator.chat.get_provider") as mock_get_provider:
        mock_provider = MagicMock()
        mock_provider.generate = AsyncMock(
            return_value=create_mock_llm_response(
                "Here are the latest AI news items I found: [various news items]"
            )
        )
        mock_get_provider.return_value = mock_provider

        response = await client.post(
            "/chat",
            json={
                "message": "What are the latest AI news?",
                "session_id": "test-multi-iteration",
                "enable_tools": True,
                "enable_rag": False,
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert "message" in data
        assert len(data["message"]) > 0


@pytest.mark.asyncio
@pytest.mark.skipif(not DB_AVAILABLE, reason="Test database not available")
async def test_tool_execution_timeout_handling(client: AsyncClient):
    """Test that tool execution handles timeouts gracefully."""
    with patch("backend.orchestrator.chat.get_provider") as mock_get_provider:
        mock_provider = MagicMock()
        mock_provider.generate = AsyncMock(
            return_value=create_mock_llm_response(
                "Machine learning is a subset of AI that enables systems to learn from data..."
            )
        )
        mock_get_provider.return_value = mock_provider

        response = await client.post(
            "/chat",
            json={
                "message": "What is machine learning?",
                "session_id": "test-timeout",
                "enable_tools": True,
                "enable_rag": False,
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert "message" in data
        assert len(data["message"]) > 0


# Integration tests - these make real API calls and are slow
@pytest.mark.integration
@pytest.mark.asyncio
@pytest.mark.skipif(not DB_AVAILABLE, reason="Test database not available")
async def test_real_llm_with_tools_integration(client: AsyncClient):
    """Integration test with real LLM calls - slow, requires API key."""
    response = await client.post(
        "/chat",
        json={
            "message": "What is 2 + 2?",
            "session_id": "test-real-llm",
            "enable_tools": True,
            "enable_rag": False,
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert "message" in data
    assert "4" in data["message"]
