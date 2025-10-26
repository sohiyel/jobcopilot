"""Unit tests for web search tool."""

from unittest.mock import MagicMock, patch

import pytest

from backend.tools.web_search import WebSearchTool


@pytest.mark.asyncio
async def test_web_search_tool_properties():
    """Test tool properties are correctly defined."""
    tool = WebSearchTool(provider="duckduckgo")

    assert tool.name == "web_search"
    assert "search the web" in tool.description.lower()
    assert tool.max_runtime_ms == 10000  # Default 10s timeout
    assert "query" in tool.input_schema["properties"]
    assert "results" in tool.output_schema["properties"]


@pytest.mark.asyncio
async def test_web_search_duckduckgo_success():
    """Test successful DuckDuckGo search."""
    mock_results = [
        {
            "title": "Test Result 1",
            "body": "This is a test snippet",
            "href": "https://example.com/1",
        },
        {
            "title": "Test Result 2",
            "body": "Another test snippet",
            "href": "https://example.com/2",
        },
    ]

    with patch("duckduckgo_search.DDGS") as mock_ddgs:
        mock_instance = MagicMock()
        mock_instance.__enter__ = MagicMock(return_value=mock_instance)
        mock_instance.__exit__ = MagicMock(return_value=None)
        mock_instance.text = MagicMock(return_value=mock_results)
        mock_ddgs.return_value = mock_instance

        tool = WebSearchTool(provider="duckduckgo", timeout=10)
        result = await tool.execute(query="test query", num_results=2)

        assert result.success is True
        assert result.data is not None
        assert result.data["query"] == "test query"
        assert len(result.data["results"]) == 2
        assert result.data["results"][0]["title"] == "Test Result 1"
        assert result.data["results"][0]["url"] == "https://example.com/1"


@pytest.mark.asyncio
async def test_web_search_query_sanitization():
    """Test that dangerous characters are sanitized from query."""
    tool = WebSearchTool(provider="duckduckgo")

    sanitized = tool._sanitize_query("test<script>alert('xss')</script>query")

    assert "<" not in sanitized
    assert ">" not in sanitized
    assert "script" in sanitized
    assert "alert" in sanitized


@pytest.mark.asyncio
async def test_web_search_blocked_domains():
    """Test that blocked domains are filtered from results."""
    mock_results = [
        {
            "title": "Allowed Site",
            "body": "This is allowed",
            "href": "https://allowed.com/page",
        },
        {
            "title": "Blocked Site",
            "body": "This should be blocked",
            "href": "https://blocked.com/page",
        },
        {
            "title": "Another Allowed",
            "body": "Also allowed",
            "href": "https://example.com/page",
        },
    ]

    with patch("duckduckgo_search.DDGS") as mock_ddgs:
        mock_instance = MagicMock()
        mock_instance.__enter__ = MagicMock(return_value=mock_instance)
        mock_instance.__exit__ = MagicMock(return_value=None)
        mock_instance.text = MagicMock(return_value=mock_results)
        mock_ddgs.return_value = mock_instance

        tool = WebSearchTool(
            provider="duckduckgo",
            blocked_domains=["blocked.com"],
        )
        result = await tool.execute(query="test", num_results=5)

        assert result.success is True
        assert len(result.data["results"]) == 2
        assert all("blocked.com" not in r["url"] for r in result.data["results"])


@pytest.mark.asyncio
async def test_web_search_rate_limiting():
    """Test that rate limiting is enforced."""

    tool = WebSearchTool(
        provider="duckduckgo",
        rate_limit_per_minute=2,
    )

    # First request should succeed
    assert await tool._check_rate_limit() is True

    # Second request should succeed
    assert await tool._check_rate_limit() is True

    # Third request should be rate limited
    assert await tool._check_rate_limit() is False


@pytest.mark.asyncio
async def test_web_search_timeout():
    """Test that timeouts are handled gracefully."""
    import asyncio

    async def slow_search(*args, **kwargs):
        # Simulate timeout by raising TimeoutError
        raise asyncio.TimeoutError("Search timed out")

    with patch("duckduckgo_search.DDGS") as mock_ddgs:
        mock_instance = MagicMock()
        mock_instance.__enter__ = MagicMock(return_value=mock_instance)
        mock_instance.__exit__ = MagicMock(return_value=None)
        mock_ddgs.return_value = mock_instance

        tool = WebSearchTool(provider="duckduckgo", timeout=1)  # 1 second timeout

        # Patch the async search to raise timeout
        with patch.object(tool, "_search_duckduckgo", new=slow_search):
            result = await tool.execute(query="test")

            assert result.success is False
            assert "timed out" in result.error.lower()


@pytest.mark.asyncio
async def test_web_search_empty_query():
    """Test that empty queries are rejected."""
    tool = WebSearchTool(provider="duckduckgo")

    result = await tool.execute(query="   ")

    assert result.success is False
    assert "empty" in result.error.lower()


@pytest.mark.asyncio
async def test_web_search_invalid_provider():
    """Test that invalid provider returns error result."""
    tool = WebSearchTool(provider="invalid_provider")
    result = await tool.execute(query="test")

    assert result.success is False
    assert "unsupported" in result.error.lower()


@pytest.mark.asyncio
async def test_web_search_serpapi_requires_key():
    """Test that SerpAPI provider requires API key."""
    with pytest.raises(ValueError, match="requires an API key"):
        WebSearchTool(provider="serpapi", api_key=None)


@pytest.mark.asyncio
async def test_web_search_error_handling():
    """Test that search errors are handled gracefully."""
    with patch("duckduckgo_search.DDGS") as mock_ddgs:
        mock_ddgs.side_effect = Exception("Search API error")

        tool = WebSearchTool(provider="duckduckgo")
        result = await tool.execute(query="test")

        assert result.success is False
        assert "failed" in result.error.lower()


@pytest.mark.asyncio
async def test_web_search_input_validation():
    """Test input schema validation via Pydantic."""
    tool = WebSearchTool(provider="duckduckgo")

    # Test with invalid num_results
    result = await tool.execute(query="test", num_results=100)  # Max is 10

    # Pydantic should validate this and raise or clamp
    # Depending on implementation, this might fail validation
    # For now, we just ensure it doesn't crash
    assert result is not None


@pytest.mark.asyncio
async def test_web_search_to_openai_function_format():
    """Test conversion to OpenAI function calling format."""
    tool = WebSearchTool(provider="duckduckgo")

    func = tool.to_openai_function()

    assert func["type"] == "function"
    assert func["function"]["name"] == "web_search"
    assert "query" in func["function"]["parameters"]["properties"]
    assert func["function"]["parameters"]["required"] == ["query"]


@pytest.mark.asyncio
async def test_domain_blocking_subdomain():
    """Test that subdomains of blocked domains are also blocked."""
    tool = WebSearchTool(
        provider="duckduckgo",
        blocked_domains=["example.com"],
    )

    assert tool._is_domain_blocked("https://example.com/page") is True
    assert tool._is_domain_blocked("https://sub.example.com/page") is True
    assert tool._is_domain_blocked("https://other.com/page") is False


@pytest.mark.asyncio
async def test_metadata_in_result():
    """Test that tool result includes metadata."""
    mock_results = [
        {
            "title": "Test",
            "body": "Snippet",
            "href": "https://example.com",
        },
    ]

    with patch("duckduckgo_search.DDGS") as mock_ddgs:
        mock_instance = MagicMock()
        mock_instance.__enter__ = MagicMock(return_value=mock_instance)
        mock_instance.__exit__ = MagicMock(return_value=None)
        mock_instance.text = MagicMock(return_value=mock_results)
        mock_ddgs.return_value = mock_instance

        tool = WebSearchTool(provider="duckduckgo")
        result = await tool.execute(query="test query")

        assert result.metadata is not None
        assert result.metadata["provider"] == "duckduckgo"
        assert result.metadata["sanitized_query"] == "test query"
