"""Tool registry for managing available tools."""

import logging
from typing import Any

from backend.tools.base import BaseTool

logger = logging.getLogger(__name__)


class ToolRegistry:
    """Registry for managing and accessing available tools.

    Provides:
    - Tool registration
    - Tool lookup by name
    - Listing all available tools
    - Conversion to LLM function calling format
    """

    def __init__(self):
        """Initialize empty tool registry."""
        self._tools: dict[str, BaseTool] = {}
        logger.debug("Initialized empty tool registry")

    def register(self, tool: BaseTool) -> None:
        """Register a tool in the registry.

        Args:
            tool: Tool instance to register

        Raises:
            ValueError: If tool with same name already registered
        """
        if tool.name in self._tools:
            raise ValueError(f"Tool '{tool.name}' is already registered")

        self._tools[tool.name] = tool
        logger.info("Registered tool: %s", tool.name)

    def unregister(self, name: str) -> None:
        """Unregister a tool by name.

        Args:
            name: Name of tool to unregister

        Raises:
            KeyError: If tool not found
        """
        if name not in self._tools:
            raise KeyError(f"Tool '{name}' not found in registry")

        del self._tools[name]
        logger.info("Unregistered tool: %s", name)

    def get(self, name: str) -> BaseTool | None:
        """Get a tool by name.

        Args:
            name: Name of tool to retrieve

        Returns:
            Tool instance or None if not found
        """
        return self._tools.get(name)

    def get_all(self) -> list[BaseTool]:
        """Get all registered tools.

        Returns:
            List of all tool instances
        """
        return list(self._tools.values())

    def get_names(self) -> list[str]:
        """Get names of all registered tools.

        Returns:
            List of tool names
        """
        return list(self._tools.keys())

    def has_tool(self, name: str) -> bool:
        """Check if a tool is registered.

        Args:
            name: Tool name to check

        Returns:
            True if tool is registered
        """
        return name in self._tools

    def to_openai_functions(self) -> list[dict[str, Any]]:
        """Convert all tools to OpenAI function calling format.

        Returns:
            List of function definitions for OpenAI API
        """
        return [tool.to_openai_function() for tool in self._tools.values()]

    def clear(self) -> None:
        """Remove all tools from registry."""
        count = len(self._tools)
        self._tools.clear()
        logger.info("Cleared %d tools from registry", count)

    def __len__(self) -> int:
        """Get number of registered tools."""
        return len(self._tools)

    def __contains__(self, name: str) -> bool:
        """Check if tool name is in registry."""
        return name in self._tools


# Global registry instance
_global_registry: ToolRegistry | None = None


def get_registry() -> ToolRegistry:
    """Get the global tool registry instance.

    Returns:
        Singleton ToolRegistry instance
    """
    global _global_registry
    if _global_registry is None:
        _global_registry = ToolRegistry()
    return _global_registry


def initialize_tools(
    web_search_enabled: bool = True,
    web_search_provider: str = "duckduckgo",
    web_search_api_key: str | None = None,
    web_search_timeout: int = 10,
    web_search_max_results: int = 5,
    web_search_rate_limit: int = 10,
    web_search_blocked_domains: list[str] | None = None,
    force_reinit: bool = False,
) -> ToolRegistry:
    """Initialize and populate the global tool registry.

    This function is idempotent - calling it multiple times with the same
    configuration will not recreate tools, preserving their state (e.g., rate limiting).

    Args:
        web_search_enabled: Whether to enable web search tool
        web_search_provider: Search provider ('duckduckgo' or 'serpapi')
        web_search_api_key: API key for search provider
        web_search_timeout: Search timeout in seconds
        web_search_max_results: Default max results
        web_search_rate_limit: Max searches per minute
        web_search_blocked_domains: Domains to block
        force_reinit: Force reinitialization even if already initialized

    Returns:
        Initialized ToolRegistry
    """
    registry = get_registry()

    # Only clear and reinitialize if forced or if registry is empty
    if force_reinit or len(registry) == 0:
        registry.clear()

        # Register web search tool if enabled
        if web_search_enabled:
            from backend.tools.web_search import WebSearchTool

            web_search = WebSearchTool(
                provider=web_search_provider,
                api_key=web_search_api_key,
                timeout=web_search_timeout,
                max_results=web_search_max_results,
                rate_limit_per_minute=web_search_rate_limit,
                blocked_domains=web_search_blocked_domains,
            )
            registry.register(web_search)

        logger.info("Initialized tool registry with %d tools", len(registry))
    else:
        logger.debug("Tool registry already initialized with %d tools, skipping", len(registry))

    return registry
