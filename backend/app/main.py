"""ASGI application entry point."""

# Register legacy multipart module alias for FastAPI/Starlette compatibility
# This import must occur before FastAPI initialization to ensure proper module resolution
# TODO: Remove this workaround when FastAPI fully supports python-multipart v0.0.9+
# Tracking: https://github.com/tiangolo/fastapi/issues/11011
from backend.utils import multipart  # noqa: F401
from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware
from slowapi.util import get_remote_address

from backend.app.api.routes import api_router
from backend.app.core.settings import get_settings
from backend.persistence import close_db, init_db
from backend.observability import ObservabilityConfig, TracerClient
from backend.security import configure_default_redactor, configure_moderation
from backend.tools import initialize_tools

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager for startup and shutdown events."""
    settings = get_settings()

    # Startup: Initialize database
    await init_db()

    # Startup: Initialize security features (S8)
    configure_default_redactor(
        enabled=settings.security_pii_redaction_enabled,
        redact_emails=settings.security_redact_emails,
        redact_phones=settings.security_redact_phones,
        redact_ssn=settings.security_redact_ssn,
        redact_credit_cards=settings.security_redact_credit_cards,
        redact_api_keys=settings.security_redact_api_keys,
        redact_ip_addresses=settings.security_redact_ip_addresses,
        redact_addresses=settings.security_redact_addresses,
    )

    configure_moderation(
        enabled=settings.security_moderation_enabled,
        enable_injection_check=settings.security_moderation_check_injection,
        enable_length_check=settings.security_moderation_check_length,
        max_content_length=settings.security_moderation_max_content_length,
        strict_mode=settings.security_moderation_strict_mode,
        blocked_strings=settings.parsed_moderation_blocked_strings,
    )

    # Startup: Initialize LangSmith tracing (S6)
    obs_config = ObservabilityConfig.from_settings(settings)
    if obs_config.enabled:
        TracerClient.initialize(
            enabled=obs_config.enabled,
            api_key=obs_config.api_key,
            project_name=obs_config.project_name,
            include_inputs=obs_config.include_inputs,
            include_outputs=obs_config.include_outputs,
        )

    # Startup: Initialize tools once at application startup
    if settings.tools_enabled and settings.web_search_enabled:
        api_key = (
            settings.web_search_api_key.get_secret_value() if settings.web_search_api_key else None
        )
        initialize_tools(
            web_search_enabled=settings.web_search_enabled,
            web_search_provider=settings.web_search_provider,
            web_search_api_key=api_key,
            web_search_timeout=settings.web_search_timeout,
            web_search_max_results=settings.web_search_max_results,
            web_search_rate_limit=settings.web_search_rate_limit,
            web_search_blocked_domains=settings.parsed_web_search_blocked_domains,
        )

    yield
    # Shutdown: Close database connections
    await close_db()


def create_application() -> FastAPI:
    """Instantiate the FastAPI application and register routes."""
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )

    # Configure rate limiting
    if settings.rate_limit_enabled:
        limiter = Limiter(
            key_func=get_remote_address,
            default_limits=[f"{settings.rate_limit_requests}/{settings.rate_limit_period}seconds"],
        )
        app.state.limiter = limiter
        app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
        app.add_middleware(SlowAPIMiddleware)

    # Configure CORS for frontend communication
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=settings.cors_allow_methods,
        allow_headers=settings.cors_allow_headers,
    )

    # Add security headers middleware
    @app.middleware("http")
    async def add_security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
        return response

    app.include_router(api_router)
    return app


app = create_application()
