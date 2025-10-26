"""Pydantic schemas for tool inputs and outputs."""

from typing import Annotated

from pydantic import BaseModel, Field


class WebSearchInput(BaseModel):
    """Input schema for web search tool."""

    query: Annotated[
        str,
        Field(
            min_length=1,
            max_length=500,
            description="Search query to execute",
        ),
    ]
    num_results: Annotated[
        int,
        Field(
            default=5,
            ge=1,
            le=10,
            description="Number of search results to return (1-10)",
        ),
    ] = 5


class WebSearchResult(BaseModel):
    """Individual search result."""

    title: str
    snippet: str
    url: str
    published_at: str | None = None


class WebSearchOutput(BaseModel):
    """Output schema for web search tool."""

    results: list[WebSearchResult]
    query: str
    total_results: int
