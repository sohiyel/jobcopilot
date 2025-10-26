"""System status endpoints."""

from fastapi import APIRouter
from pydantic import BaseModel

from backend.app.api.errors import handle_endpoint_errors
from backend.app.core.settings import get_settings

router = APIRouter()


class RootResponse(BaseModel):
    """Root endpoint response model."""

    message: str
    app: str


class StatusResponse(BaseModel):
    """Status endpoint response model."""

    status: str
    app: str
    environment: str


@router.get("/", response_model=RootResponse, include_in_schema=False)
@handle_endpoint_errors("Root endpoint")
def read_root() -> RootResponse:
    """Serve a minimal payload for the service root."""
    settings = get_settings()
    return RootResponse(
        message="LLM Agent Template backend is running",
        app=settings.app_name,
    )


@router.get("/status", response_model=StatusResponse, summary="Service healthcheck")
@handle_endpoint_errors("Status check")
def read_status() -> StatusResponse:
    """Return a simple health payload used for smoke testing."""
    settings = get_settings()
    return StatusResponse(
        status="ok",
        app=settings.app_name,
        environment=settings.environment,
    )
