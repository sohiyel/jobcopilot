"""Upload API schemas for request validation and responses."""

from pydantic import BaseModel, Field, field_validator


class UploadRegisterRequest(BaseModel):
    """Request schema for registering a file upload."""

    file_name: str = Field(..., min_length=1, max_length=255, description="Original filename")
    storage_path: str = Field(..., min_length=1, description="Path in Supabase storage")
    mime: str = Field(..., description="MIME type of the file")
    size_bytes: int = Field(..., gt=0, description="File size in bytes")

    @field_validator("mime")
    @classmethod
    def validate_mime_type(cls, v: str) -> str:
        """Validate that MIME type is allowed."""
        allowed_mimes = [
            "application/pdf",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "text/plain",
        ]
        if v not in allowed_mimes:
            raise ValueError(f"Invalid MIME type. Allowed: {', '.join(allowed_mimes)}")
        return v

    @field_validator("file_name")
    @classmethod
    def validate_file_extension(cls, v: str) -> str:
        """Validate that file has an allowed extension."""
        allowed_extensions = [".pdf", ".docx", ".txt"]
        if not any(v.lower().endswith(ext) for ext in allowed_extensions):
            raise ValueError(f"Invalid file extension. Allowed: {', '.join(allowed_extensions)}")
        return v

    @field_validator("storage_path", "file_name")
    @classmethod
    def sanitize_path(cls, v: str) -> str:
        """Sanitize paths to prevent directory traversal attacks."""
        if ".." in v or v.startswith("/") or v.startswith("\\"):
            raise ValueError("Invalid path: directory traversal patterns not allowed")
        # Check for null bytes
        if "\x00" in v:
            raise ValueError("Invalid path: null bytes not allowed")
        return v


class UploadRegisterResponse(BaseModel):
    """Response schema for successful upload registration."""

    document_id: str = Field(..., description="UUID of created document record")
    file_name: str
    status: str = Field(..., description="Document status (uploaded, indexed, failed)")
    message: str = Field(default="Upload registered successfully")


class DocumentListResponse(BaseModel):
    """Response schema for listing user documents."""

    documents: list[dict] = Field(default_factory=list, description="List of user documents")


class DocumentDeleteResponse(BaseModel):
    """Response schema for successful document deletion."""

    message: str = Field(default="Document deleted successfully")
    document_id: str = Field(..., description="UUID of deleted document")
