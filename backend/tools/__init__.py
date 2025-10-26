"""Tools module for MCP-like tool implementations."""

from backend.tools.base import BaseTool, ToolResult
from backend.tools.registry import ToolRegistry, get_registry, initialize_tools
from backend.tools.schemas import WebSearchInput, WebSearchOutput, WebSearchResult
from backend.tools.web_search import WebSearchTool

__all__ = [
    "BaseTool",
    "ToolResult",
    "ToolRegistry",
    "get_registry",
    "initialize_tools",
    "WebSearchTool",
    "WebSearchInput",
    "WebSearchOutput",
    "WebSearchResult",
]
