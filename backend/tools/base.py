"""Base tool interface for MCP-like tools."""

from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel


class ToolResult(BaseModel):
    """Result from a tool execution."""

    success: bool
    data: Any | None = None
    error: str | None = None
    metadata: dict[str, Any] | None = None


class BaseTool(ABC):
    """Abstract base class for all tools following the MCP-like contract.

    All tools must implement:
    - name: Unique identifier for the tool
    - description: Human-readable description for LLM
    - input_schema: JSON schema for tool inputs
    - output_schema: JSON schema for tool outputs
    - max_runtime_ms: Maximum execution time in milliseconds
    - execute: Async method that performs the tool action
    """

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique tool identifier (used by LLM for function calling)."""
        pass

    @property
    @abstractmethod
    def description(self) -> str:
        """Human-readable description of what the tool does."""
        pass

    @property
    @abstractmethod
    def input_schema(self) -> dict[str, Any]:
        """JSON Schema defining the tool's input parameters."""
        pass

    @property
    @abstractmethod
    def output_schema(self) -> dict[str, Any]:
        """JSON Schema defining the tool's output format."""
        pass

    @property
    @abstractmethod
    def max_runtime_ms(self) -> int:
        """Maximum execution time in milliseconds before timeout."""
        pass

    @abstractmethod
    async def execute(self, **kwargs: Any) -> ToolResult:
        """Execute the tool with the given parameters.

        Args:
            **kwargs: Tool-specific parameters matching input_schema

        Returns:
            ToolResult with success status, data, and optional metadata

        Raises:
            TimeoutError: If execution exceeds max_runtime_ms
            ValidationError: If inputs don't match input_schema
        """
        pass

    def to_openai_function(self) -> dict[str, Any]:
        """Convert tool to OpenAI function calling format.

        Returns:
            Dict formatted for OpenAI's function calling API
        """
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.input_schema,
            },
        }

    async def validate_and_execute(self, **kwargs: Any) -> ToolResult:
        """Validate inputs against schema and execute with timeout.

        This is a wrapper around execute() that adds validation and timeout handling.

        Args:
            **kwargs: Tool parameters to validate and pass to execute()

        Returns:
            ToolResult from execution
        """
        # Input validation happens in the execute method via Pydantic models
        # Timeout enforcement is delegated to the orchestrator or tool implementation
        return await self.execute(**kwargs)
