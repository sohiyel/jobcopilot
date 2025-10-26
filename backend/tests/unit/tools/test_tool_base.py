"""Unit tests for tool base contract."""

import pytest

from backend.tools.base import BaseTool, ToolResult


class MockTool(BaseTool):
    """Mock tool for testing base interface."""

    @property
    def name(self) -> str:
        return "mock_tool"

    @property
    def description(self) -> str:
        return "A mock tool for testing"

    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "input_text": {"type": "string"},
            },
            "required": ["input_text"],
        }

    @property
    def output_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "output_text": {"type": "string"},
            },
            "required": ["output_text"],
        }

    @property
    def max_runtime_ms(self) -> int:
        return 5000

    async def execute(self, **kwargs) -> ToolResult:
        input_text = kwargs.get("input_text", "")
        return ToolResult(
            success=True,
            data={"output_text": f"Processed: {input_text}"},
        )


@pytest.mark.asyncio
async def test_tool_contract():
    """Test that tool implements all required properties."""
    tool = MockTool()

    assert tool.name == "mock_tool"
    assert tool.description == "A mock tool for testing"
    assert tool.max_runtime_ms == 5000
    assert "properties" in tool.input_schema
    assert "properties" in tool.output_schema


@pytest.mark.asyncio
async def test_tool_execute():
    """Test tool execution returns correct format."""
    tool = MockTool()

    result = await tool.execute(input_text="test input")

    assert isinstance(result, ToolResult)
    assert result.success is True
    assert result.data == {"output_text": "Processed: test input"}
    assert result.error is None


@pytest.mark.asyncio
async def test_tool_to_openai_function():
    """Test conversion to OpenAI function format."""
    tool = MockTool()

    openai_func = tool.to_openai_function()

    assert openai_func["type"] == "function"
    assert openai_func["function"]["name"] == "mock_tool"
    assert openai_func["function"]["description"] == "A mock tool for testing"
    assert openai_func["function"]["parameters"] == tool.input_schema


@pytest.mark.asyncio
async def test_tool_result_with_error():
    """Test ToolResult with error state."""
    result = ToolResult(
        success=False,
        error="Something went wrong",
    )

    assert result.success is False
    assert result.error == "Something went wrong"
    assert result.data is None


@pytest.mark.asyncio
async def test_tool_result_with_metadata():
    """Test ToolResult with metadata."""
    result = ToolResult(
        success=True,
        data={"key": "value"},
        metadata={"execution_time_ms": 123},
    )

    assert result.success is True
    assert result.data == {"key": "value"}
    assert result.metadata == {"execution_time_ms": 123}


@pytest.mark.asyncio
async def test_validate_and_execute():
    """Test validate_and_execute wrapper method."""
    tool = MockTool()

    result = await tool.validate_and_execute(input_text="validated input")

    assert result.success is True
    assert result.data == {"output_text": "Processed: validated input"}
