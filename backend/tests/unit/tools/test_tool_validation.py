"""Unit tests for tool argument validation."""

import pytest

from backend.tools.base import BaseTool, ToolResult


class MockValidatedTool(BaseTool):
    """Mock tool with strict schema for testing validation."""

    @property
    def name(self) -> str:
        return "mock_validated_tool"

    @property
    def description(self) -> str:
        return "A mock tool with strict schema validation"

    @property
    def input_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "query": {"type": "string", "minLength": 1},
                "count": {"type": "integer", "minimum": 1, "maximum": 10},
            },
            "required": ["query"],
        }

    @property
    def output_schema(self) -> dict:
        return {
            "type": "object",
            "properties": {
                "results": {"type": "array"},
            },
        }

    @property
    def max_runtime_ms(self) -> int:
        return 5000

    async def execute(self, **kwargs) -> ToolResult:
        query = kwargs.get("query", "")
        count = kwargs.get("count", 5)
        return ToolResult(
            success=True,
            data={"results": [f"Result {i} for {query}" for i in range(count)]},
        )


@pytest.mark.asyncio
async def test_tool_validation_with_valid_args():
    """Test that valid arguments pass validation."""
    import jsonschema

    tool = MockValidatedTool()
    args = {"query": "test query", "count": 5}

    # Should not raise
    jsonschema.validate(instance=args, schema=tool.input_schema)

    # Should execute successfully
    result = await tool.execute(**args)
    assert result.success is True
    assert len(result.data["results"]) == 5


@pytest.mark.asyncio
async def test_tool_validation_with_missing_required():
    """Test that missing required fields fail validation."""
    import jsonschema

    tool = MockValidatedTool()
    args = {"count": 5}  # Missing required 'query'

    # Should raise ValidationError
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(instance=args, schema=tool.input_schema)


@pytest.mark.asyncio
async def test_tool_validation_with_invalid_type():
    """Test that invalid types fail validation."""
    import jsonschema

    tool = MockValidatedTool()
    args = {"query": "test", "count": "not an integer"}

    # Should raise ValidationError
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(instance=args, schema=tool.input_schema)


@pytest.mark.asyncio
async def test_tool_validation_with_out_of_range():
    """Test that out-of-range values fail validation."""
    import jsonschema

    tool = MockValidatedTool()
    args = {"query": "test", "count": 100}  # Exceeds maximum of 10

    # Should raise ValidationError
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(instance=args, schema=tool.input_schema)


@pytest.mark.asyncio
async def test_tool_validation_with_empty_string():
    """Test that empty strings fail minLength validation."""
    import jsonschema

    tool = MockValidatedTool()
    args = {"query": ""}  # Violates minLength: 1

    # Should raise ValidationError
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(instance=args, schema=tool.input_schema)


@pytest.mark.asyncio
async def test_tool_validation_with_optional_field():
    """Test that optional fields work correctly."""
    import jsonschema

    tool = MockValidatedTool()
    args = {"query": "test"}  # 'count' is optional

    # Should not raise
    jsonschema.validate(instance=args, schema=tool.input_schema)

    # Should execute with default count
    result = await tool.execute(**args)
    assert result.success is True
    assert len(result.data["results"]) == 5  # default count
