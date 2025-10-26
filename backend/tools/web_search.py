"""Web search tool implementation with multiple provider support."""

import asyncio
import logging
import time
from typing import Any

from backend.tools.base import BaseTool, ToolResult
from backend.tools.schemas import WebSearchInput, WebSearchOutput, WebSearchResult

logger = logging.getLogger(__name__)

# Constants
DEFAULT_TIMEOUT_SECONDS = 10
DEFAULT_MAX_RESULTS = 5
DEFAULT_RATE_LIMIT_PER_MINUTE = 10
RATE_LIMIT_WINDOW_SECONDS = 60
SNIPPET_MAX_LENGTH = 200  # Maximum length for search result snippets


class WebSearchTool(BaseTool):
    """Web search tool with configurable providers and safety guardrails.

    Supports multiple search providers:
    - DuckDuckGo (default, no API key required)
    - SerpAPI (requires API key, more reliable)

    Features:
    - Input sanitization
    - Timeout enforcement
    - Rate limiting
    - Domain blocklist
    - Output normalization
    """

    def __init__(
        self,
        provider: str = "duckduckgo",
        api_key: str | None = None,
        timeout: int = DEFAULT_TIMEOUT_SECONDS,
        max_results: int = DEFAULT_MAX_RESULTS,
        rate_limit_per_minute: int = DEFAULT_RATE_LIMIT_PER_MINUTE,
        blocked_domains: list[str] | None = None,
    ):
        """Initialize web search tool.

        Args:
            provider: Search provider ('duckduckgo' or 'serpapi')
            api_key: API key for provider (required for serpapi)
            timeout: Maximum execution time in seconds
            max_results: Default number of results to return
            rate_limit_per_minute: Maximum searches per minute
            blocked_domains: List of domains to exclude from results
        """
        self._provider = provider
        self._api_key = api_key
        self._timeout = timeout
        self._max_results = max_results
        self._rate_limit = rate_limit_per_minute
        self._blocked_domains = set(blocked_domains or [])

        # Rate limiting state (thread-safe)
        self._request_times: list[float] = []
        self._rate_limit_lock = asyncio.Lock()

        # Validate provider configuration
        if provider == "serpapi" and not api_key:
            raise ValueError("SerpAPI provider requires an API key")

        logger.info(
            "Initialized WebSearchTool: provider=%s, timeout=%ds, max_results=%d",
            provider,
            timeout,
            max_results,
        )

    @property
    def name(self) -> str:
        """Tool name for function calling."""
        return "web_search"

    @property
    def description(self) -> str:
        """Tool description for LLM."""
        return (
            "Search the web for current information. Use this when you need "
            "up-to-date facts, recent events, or information not in your training data. "
            "Returns titles, snippets, and URLs from relevant web pages."
        )

    @property
    def input_schema(self) -> dict[str, Any]:
        """JSON Schema for tool inputs."""
        return {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "The search query to execute",
                    "minLength": 1,
                    "maxLength": 500,
                },
                "num_results": {
                    "type": "integer",
                    "description": "Number of results to return (1-10)",
                    "minimum": 1,
                    "maximum": 10,
                    "default": 5,
                },
            },
            "required": ["query"],
        }

    @property
    def output_schema(self) -> dict[str, Any]:
        """JSON Schema for tool outputs."""
        return {
            "type": "object",
            "properties": {
                "results": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "title": {"type": "string"},
                            "snippet": {"type": "string"},
                            "url": {"type": "string"},
                            "published_at": {"type": "string", "nullable": True},
                        },
                        "required": ["title", "snippet", "url"],
                    },
                },
                "query": {"type": "string"},
                "total_results": {"type": "integer"},
            },
            "required": ["results", "query", "total_results"],
        }

    @property
    def max_runtime_ms(self) -> int:
        """Maximum execution time in milliseconds."""
        return self._timeout * 1000

    async def _check_rate_limit(self) -> bool:
        """Check if rate limit allows another request (thread-safe).

        Returns:
            True if request is allowed, False if rate limited
        """
        async with self._rate_limit_lock:
            now = time.time()
            # Remove requests older than rate limit window
            self._request_times = [
                t for t in self._request_times if now - t < RATE_LIMIT_WINDOW_SECONDS
            ]

            if len(self._request_times) >= self._rate_limit:
                logger.warning(
                    "Rate limit exceeded: %d requests in last minute", len(self._request_times)
                )
                return False

            self._request_times.append(now)
            return True

    def _sanitize_query(self, query: str) -> str:
        """Sanitize search query to prevent injection attacks.

        Args:
            query: Raw search query

        Returns:
            Sanitized query
        """
        # Remove potentially dangerous characters
        dangerous_chars = ["<", ">", "{", "}", "[", "]", "\\", "|"]
        sanitized = query
        for char in dangerous_chars:
            sanitized = sanitized.replace(char, "")

        # Trim whitespace
        sanitized = " ".join(sanitized.split())

        return sanitized

    def _is_domain_blocked(self, url: str) -> bool:
        """Check if URL domain is in blocklist.

        Args:
            url: URL to check

        Returns:
            True if domain is blocked
        """
        if not self._blocked_domains:
            return False

        from urllib.parse import urlparse

        try:
            domain = urlparse(url).netloc.lower()
            # Check exact match and subdomain match
            return any(
                domain == blocked.lower() or domain.endswith(f".{blocked.lower()}")
                for blocked in self._blocked_domains
            )
        except Exception as e:
            logger.warning("Error parsing URL %s: %s", url, str(e))
            return True  # Block on error to be safe

    async def _search_duckduckgo(self, query: str, num_results: int) -> list[WebSearchResult]:
        """Execute search using DuckDuckGo.

        Args:
            query: Search query
            num_results: Number of results to return

        Returns:
            List of search results
        """
        try:
            from duckduckgo_search import DDGS
        except ImportError as e:
            raise ImportError(
                "duckduckgo-search package is required for DuckDuckGo provider. "
                "Install with: pip install duckduckgo-search"
            ) from e

        results = []

        try:
            # DuckDuckGo search is synchronous, so run in thread pool
            def _sync_search():
                with DDGS() as ddgs:
                    return list(ddgs.text(query, max_results=num_results))

            loop = asyncio.get_event_loop()
            search_results = await loop.run_in_executor(None, _sync_search)

            for result in search_results:
                url = result.get("href", "")

                # Skip blocked domains
                if self._is_domain_blocked(url):
                    logger.debug("Skipping blocked domain: %s", url)
                    continue

                results.append(
                    WebSearchResult(
                        title=result.get("title", ""),
                        snippet=result.get("body", ""),
                        url=url,
                        published_at=None,  # DuckDuckGo doesn't provide publish dates
                    )
                )

        except Exception as e:
            logger.error("DuckDuckGo search failed: %s", str(e), exc_info=True)
            raise

        return results

    async def _search_serpapi(self, query: str, num_results: int) -> list[WebSearchResult]:
        """Execute search using SerpAPI.

        Args:
            query: Search query
            num_results: Number of results to return

        Returns:
            List of search results
        """
        try:
            from serpapi import GoogleSearch
        except ImportError as e:
            raise ImportError(
                "google-search-results package is required for SerpAPI provider. "
                "Install with: pip install google-search-results"
            ) from e

        if not self._api_key:
            raise ValueError("SerpAPI requires an API key")

        results = []

        try:
            # SerpAPI is synchronous, run in thread pool
            def _sync_search():
                search = GoogleSearch(
                    {
                        "q": query,
                        "num": num_results,
                        "api_key": self._api_key,
                    }
                )
                return search.get_dict()

            loop = asyncio.get_event_loop()
            search_results = await loop.run_in_executor(None, _sync_search)

            for result in search_results.get("organic_results", []):
                url = result.get("link", "")

                # Skip blocked domains
                if self._is_domain_blocked(url):
                    logger.debug("Skipping blocked domain: %s", url)
                    continue

                results.append(
                    WebSearchResult(
                        title=result.get("title", ""),
                        snippet=result.get("snippet", ""),
                        url=url,
                        published_at=result.get("date"),
                    )
                )

        except Exception as e:
            logger.error("SerpAPI search failed: %s", str(e), exc_info=True)
            raise

        return results

    def _format_results_as_markdown(self, results: list[WebSearchResult], query: str) -> str:
        """Format search results as markdown for LLM consumption.

        Args:
            results: List of search results
            query: Original search query

        Returns:
            Formatted markdown string
        """
        if not results:
            return "No results found."

        markdown = f"## Web Search Results\n\nQuery: **{query}**\n\n"
        for idx, result in enumerate(results, 1):
            markdown += f"### {idx}. {result.title}\n\n"
            markdown += f"{result.snippet}\n\n"
            markdown += f"**Source:** [{result.url}]({result.url})\n\n"
            markdown += "---\n\n"

        return markdown

    async def execute(self, **kwargs: Any) -> ToolResult:
        """Execute web search with the given parameters.

        Args:
            **kwargs: Should contain 'query' and optional 'num_results'

        Returns:
            ToolResult with search results or error
        """
        try:
            # Validate and parse inputs
            inputs = WebSearchInput(**kwargs)

            # Sanitize query
            sanitized_query = self._sanitize_query(inputs.query)

            if not sanitized_query:
                return ToolResult(
                    success=False,
                    error="Search query is empty after sanitization",
                )

            # Check rate limit
            if not await self._check_rate_limit():
                return ToolResult(
                    success=False,
                    error="Rate limit exceeded. Please try again later.",
                )

            logger.info(
                "Executing web search: provider=%s, query='%s', num_results=%d",
                self._provider,
                sanitized_query,
                inputs.num_results,
            )

            # Execute search with timeout
            try:
                if self._provider == "duckduckgo":
                    results = await asyncio.wait_for(
                        self._search_duckduckgo(sanitized_query, inputs.num_results),
                        timeout=self._timeout,
                    )
                elif self._provider == "serpapi":
                    results = await asyncio.wait_for(
                        self._search_serpapi(sanitized_query, inputs.num_results),
                        timeout=self._timeout,
                    )
                else:
                    raise ValueError(f"Unsupported search provider: {self._provider}")

            except asyncio.TimeoutError:
                logger.error("Search timeout after %d seconds", self._timeout)
                return ToolResult(
                    success=False,
                    error=f"Search timed out after {self._timeout} seconds",
                )

            # Build output
            output = WebSearchOutput(
                results=results,
                query=sanitized_query,
                total_results=len(results),
            )

            # Format results as markdown for better LLM consumption
            formatted_markdown = self._format_results_as_markdown(results, sanitized_query)

            logger.info("Search completed: %d results found", len(results))

            return ToolResult(
                success=True,
                data=output.model_dump(),
                metadata={
                    "provider": self._provider,
                    "sanitized_query": sanitized_query,
                    "original_query": inputs.query,
                    "formatted_markdown": formatted_markdown,
                },
            )

        except Exception as e:
            logger.error("Web search execution failed: %s", str(e), exc_info=True)
            return ToolResult(
                success=False,
                error=f"Search failed: {str(e)}",
            )
