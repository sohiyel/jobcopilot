"""Chat endpoint request and response schemas."""

from typing import Annotated

from pydantic import BaseModel, Field, field_validator


class ChatRequest(BaseModel):
    """Request schema for the /chat endpoint."""

    message: Annotated[str, Field(min_length=1, max_length=32000, description="User message text")]
    session_id: Annotated[
        str | None,
        Field(
            default=None, min_length=1, max_length=255, description="Optional session identifier"
        ),
    ] = None
    enable_rag: Annotated[bool, Field(default=False, description="Enable RAG retrieval")] = False
    enable_tools: Annotated[
        bool, Field(default=False, description="Enable tool usage (e.g., web search)")
    ] = False
    temperature: Annotated[
        float | None,
        Field(default=None, ge=0.0, le=2.0, description="LLM temperature override"),
    ] = None
    max_tokens: Annotated[
        int | None,
        Field(default=None, ge=1, le=16000, description="Maximum tokens for response"),
    ] = None
    stream: Annotated[bool, Field(default=False, description="Enable streaming response")] = False

    @field_validator("message")
    @classmethod
    def validate_message_not_empty(cls, v: str) -> str:
        """Ensure message is not just whitespace."""
        if not v or not v.strip():
            raise ValueError("Message cannot be empty or whitespace only")
        return v.strip()

    @field_validator("session_id")
    @classmethod
    def validate_session_id(cls, v: str | None) -> str | None:
        """Validate session ID format if provided."""
        if v is not None and (not v or not v.strip()):
            raise ValueError("Session ID cannot be empty or whitespace only")
        return v.strip() if v else None

    @field_validator("stream")
    @classmethod
    def validate_streaming_not_supported(cls, v: bool) -> bool:
        """Reject streaming requests as not yet implemented."""
        if v:
            raise ValueError("Streaming is not yet supported. Please set stream=false or omit it.")
        return v


class TokenUsage(BaseModel):
    """Token usage statistics."""

    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class Citation(BaseModel):
    """Citation information for RAG retrieved context."""

    document_id: str
    title: str | None = None
    uri: str | None = None


class ChatResponse(BaseModel):
    """Response schema for the /chat endpoint."""

    message: str
    session_id: str | None = None
    model: str
    finish_reason: str | None = None
    usage: TokenUsage | None = None
    latency_ms: float | None = None
    provider: str | None = None
    citations: list[Citation] | None = None
    trace_url: str | None = None  # S6: LangSmith trace URL
