"""API schemas for motivation letter generation."""

from pydantic import BaseModel, Field, field_validator


class GenerateRequest(BaseModel):
    """Request schema for generating a motivation letter."""

    job_title: str | None = Field(
        None,
        max_length=500,
        description="Optional job title",
    )
    job_description: str = Field(
        ...,
        min_length=10,
        max_length=10000,
        description="Job description text (10-10,000 characters)",
    )

    @field_validator("job_description")
    @classmethod
    def validate_job_description(cls, v: str) -> str:
        """Validate job description is not empty or just whitespace."""
        if not v or not v.strip():
            raise ValueError("job_description cannot be empty or whitespace")
        return v.strip()

    @field_validator("job_title")
    @classmethod
    def validate_job_title(cls, v: str | None) -> str | None:
        """Validate and sanitize job title."""
        if v is not None:
            v = v.strip()
            if not v:
                return None
        return v


class GenerateResponse(BaseModel):
    """Response schema for successful generation."""

    generation_id: str = Field(..., description="UUID of generation record")
    output_text: str = Field(..., description="Generated motivation letter text")
    job_title: str | None = Field(None, description="Job title (if provided)")
    model: str = Field(..., description="LLM model used for generation")
    prompt_tokens: int | None = Field(None, description="Number of prompt tokens used")
    completion_tokens: int | None = Field(None, description="Number of completion tokens used")
    total_tokens: int | None = Field(None, description="Total tokens used")
    created_at: str = Field(..., description="ISO timestamp of generation")
    word_count: int = Field(..., description="Word count of generated letter")


class GenerateErrorResponse(BaseModel):
    """Error response for generation failures."""

    detail: str = Field(..., description="Error message")
    error_code: str | None = Field(None, description="Specific error code")
    retry_after: float | None = Field(
        None,
        description="Seconds to wait before retrying (for rate limit errors)",
    )
