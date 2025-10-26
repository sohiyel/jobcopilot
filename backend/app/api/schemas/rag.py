"""API schemas for RAG endpoints."""

from typing import Annotated, Optional

from pydantic import BaseModel, Field, field_validator


class IngestTextRequest(BaseModel):
    """Request schema for ingesting plain text."""

    text: Annotated[
        str, Field(min_length=1, max_length=1000000, description="Text content to ingest")
    ]
    title: Annotated[
        Optional[str],
        Field(default=None, max_length=500, description="Optional document title"),
    ] = None
    metadata: Annotated[
        Optional[dict],
        Field(default=None, description="Optional metadata dictionary"),
    ] = None

    @field_validator("text")
    @classmethod
    def validate_text_not_empty(cls, v: str) -> str:
        """Ensure text is not just whitespace."""
        if not v or not v.strip():
            raise ValueError("Text cannot be empty or whitespace only")
        return v.strip()


class IngestUrlRequest(BaseModel):
    """Request schema for ingesting content from a URL."""

    url: Annotated[str, Field(min_length=1, max_length=2048, description="URL to fetch and ingest")]
    timeout: Annotated[
        int,
        Field(default=30, ge=5, le=120, description="Request timeout in seconds"),
    ] = 30

    @field_validator("url")
    @classmethod
    def validate_url(cls, v: str) -> str:
        """Ensure URL is not empty and has valid scheme."""
        if not v or not v.strip():
            raise ValueError("URL cannot be empty")
        url = v.strip()
        if not url.startswith(("http://", "https://")):
            raise ValueError("URL must start with http:// or https://")
        return url


class IngestResponse(BaseModel):
    """Response schema for ingestion endpoints."""

    document_id: str
    title: Optional[str] = None
    source_type: str
    chunks_created: int
    message: str


class SearchRequest(BaseModel):
    """Request schema for RAG search endpoint."""

    query: Annotated[str, Field(min_length=1, max_length=10000, description="Search query text")]
    top_k: Annotated[
        int,
        Field(default=5, ge=1, le=50, description="Number of results to return"),
    ] = 5
    use_mmr: Annotated[
        bool,
        Field(default=True, description="Use MMR for diversity"),
    ] = True
    document_ids: Annotated[
        Optional[list[str]],
        Field(default=None, description="Optional list of document IDs to filter by"),
    ] = None

    @field_validator("query")
    @classmethod
    def validate_query_not_empty(cls, v: str) -> str:
        """Ensure query is not just whitespace."""
        if not v or not v.strip():
            raise ValueError("Query cannot be empty or whitespace only")
        return v.strip()


class SearchResult(BaseModel):
    """Individual search result."""

    text: str
    document_id: str
    document_title: Optional[str] = None
    source_uri: Optional[str] = None
    chunk_id: int
    span_idx: int
    similarity_score: float


class SearchResponse(BaseModel):
    """Response schema for RAG search endpoint."""

    query: str
    results: list[SearchResult]
    total_results: int
    sources: list[dict]


class Citation(BaseModel):
    """Citation information for retrieved context."""

    document_id: str
    title: Optional[str] = None
    uri: Optional[str] = None
