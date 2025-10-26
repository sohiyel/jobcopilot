"""Unit tests for tool registry."""

import pytest

from backend.tools.base import BaseTool, ToolResult
from backend.tools.registry import ToolRegistry, get_registry, initialize_tools


class DummyTool(BaseTool):
    """Dummy tool for testing registry."""

    def __init__(self, tool_name: str = "dummy"):
        self._name = tool_name

    @property
    def name(self) -> str:
        return self._name

    @property
    def description(self) -> str:
        return "A dummy tool"

    @property
    def input_schema(self) -> dict:
        return {"type": "object", "properties": {}}

    @property
    def output_schema(self) -> dict:
        return {"type": "object", "properties": {}}

    @property
    def max_runtime_ms(self) -> int:
        return 1000

    async def execute(self, **kwargs) -> ToolResult:
        return ToolResult(success=True, data={})


def test_registry_init():
    """Test registry initialization."""
    registry = ToolRegistry()

    assert len(registry) == 0
    assert registry.get_names() == []
    assert registry.get_all() == []


def test_registry_register():
    """Test tool registration."""
    registry = ToolRegistry()
    tool = DummyTool()

    registry.register(tool)

    assert len(registry) == 1
    assert "dummy" in registry
    assert registry.get("dummy") == tool


def test_registry_register_duplicate_error():
    """Test that registering duplicate tool name raises error."""
    registry = ToolRegistry()
    tool1 = DummyTool("test_tool")
    tool2 = DummyTool("test_tool")

    registry.register(tool1)

    with pytest.raises(ValueError, match="already registered"):
        registry.register(tool2)


def test_registry_unregister():
    """Test tool unregistration."""
    registry = ToolRegistry()
    tool = DummyTool()

    registry.register(tool)
    assert len(registry) == 1

    registry.unregister("dummy")
    assert len(registry) == 0
    assert registry.get("dummy") is None


def test_registry_unregister_not_found():
    """Test unregistering non-existent tool raises error."""
    registry = ToolRegistry()

    with pytest.raises(KeyError, match="not found"):
        registry.unregister("nonexistent")


def test_registry_get():
    """Test getting tool by name."""
    registry = ToolRegistry()
    tool = DummyTool()

    registry.register(tool)

    retrieved = registry.get("dummy")
    assert retrieved == tool

    not_found = registry.get("nonexistent")
    assert not_found is None


def test_registry_get_all():
    """Test getting all tools."""
    registry = ToolRegistry()
    tool1 = DummyTool("tool1")
    tool2 = DummyTool("tool2")

    registry.register(tool1)
    registry.register(tool2)

    all_tools = registry.get_all()
    assert len(all_tools) == 2
    assert tool1 in all_tools
    assert tool2 in all_tools


def test_registry_get_names():
    """Test getting all tool names."""
    registry = ToolRegistry()
    tool1 = DummyTool("tool1")
    tool2 = DummyTool("tool2")

    registry.register(tool1)
    registry.register(tool2)

    names = registry.get_names()
    assert len(names) == 2
    assert "tool1" in names
    assert "tool2" in names


def test_registry_has_tool():
    """Test checking if tool exists."""
    registry = ToolRegistry()
    tool = DummyTool()

    registry.register(tool)

    assert registry.has_tool("dummy") is True
    assert registry.has_tool("nonexistent") is False


def test_registry_to_openai_functions():
    """Test conversion to OpenAI function format."""
    registry = ToolRegistry()
    tool1 = DummyTool("tool1")
    tool2 = DummyTool("tool2")

    registry.register(tool1)
    registry.register(tool2)

    functions = registry.to_openai_functions()

    assert len(functions) == 2
    assert all(f["type"] == "function" for f in functions)
    assert any(f["function"]["name"] == "tool1" for f in functions)
    assert any(f["function"]["name"] == "tool2" for f in functions)


def test_registry_clear():
    """Test clearing all tools from registry."""
    registry = ToolRegistry()
    tool1 = DummyTool("tool1")
    tool2 = DummyTool("tool2")

    registry.register(tool1)
    registry.register(tool2)
    assert len(registry) == 2

    registry.clear()
    assert len(registry) == 0
    assert registry.get_names() == []


def test_registry_len():
    """Test registry length."""
    registry = ToolRegistry()

    assert len(registry) == 0

    registry.register(DummyTool("tool1"))
    assert len(registry) == 1

    registry.register(DummyTool("tool2"))
    assert len(registry) == 2


def test_registry_contains():
    """Test 'in' operator for registry."""
    registry = ToolRegistry()
    tool = DummyTool()

    registry.register(tool)

    assert "dummy" in registry
    assert "nonexistent" not in registry


def test_get_registry_singleton():
    """Test that get_registry returns singleton instance."""
    # Clear any existing registry first
    registry1 = get_registry()
    registry1.clear()

    # Add a tool to first instance
    tool = DummyTool("test")
    registry1.register(tool)

    # Get registry again
    registry2 = get_registry()

    # Should be same instance
    assert registry2 is registry1
    assert registry2.has_tool("test")


def test_initialize_tools_web_search_enabled():
    """Test initializing tools with web search enabled."""
    # Clear existing registry
    registry = get_registry()
    registry.clear()

    # Initialize with web search enabled
    initialized = initialize_tools(
        web_search_enabled=True,
        web_search_provider="duckduckgo",
        web_search_timeout=5,
        web_search_max_results=3,
        web_search_rate_limit=5,
    )

    assert len(initialized) == 1
    assert initialized.has_tool("web_search")


def test_initialize_tools_web_search_disabled():
    """Test initializing tools with web search disabled."""
    # Clear existing registry
    registry = get_registry()
    registry.clear()

    # Initialize with web search disabled
    initialized = initialize_tools(web_search_enabled=False)

    assert len(initialized) == 0


def test_initialize_tools_idempotent():
    """Test that initialize_tools is idempotent and preserves tool instances."""
    # Clear existing registry
    registry = get_registry()
    registry.clear()

    # Initialize tools first time
    first_init = initialize_tools(web_search_enabled=True)
    assert len(first_init) == 1
    first_tool = first_init.get("web_search")

    # Initialize tools second time (should reuse existing tool)
    second_init = initialize_tools(web_search_enabled=True)
    assert len(second_init) == 1
    second_tool = second_init.get("web_search")

    # Should be the same tool instance (preserving rate limiting state)
    assert first_tool is second_tool


def test_initialize_tools_clears_previous():
    """Test that initialize_tools with force_reinit clears previous tools."""
    # Clear existing registry
    registry = get_registry()
    registry.clear()

    # Add a dummy tool manually
    registry.register(DummyTool("manual_tool"))
    assert len(registry) == 1

    # Initialize tools with force_reinit (should clear previous)
    initialized = initialize_tools(web_search_enabled=True, force_reinit=True)

    # Should only have web_search, not manual_tool
    assert len(initialized) == 1
    assert initialized.has_tool("web_search")
    assert not initialized.has_tool("manual_tool")
