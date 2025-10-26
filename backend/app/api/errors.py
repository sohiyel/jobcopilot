"""Shared error handling utilities for API endpoints."""

import logging
from functools import wraps
from typing import Callable, TypeVar

from fastapi import HTTPException

from backend.app.core.settings import get_settings
from backend.observability.exceptions import ObservabilityConfigError
from backend.providers.errors import (
    ProviderAPIError,
    ProviderAuthError,
    ProviderError,
    ProviderRateLimitError,
    ProviderTimeoutError,
)

logger = logging.getLogger(__name__)
T = TypeVar("T")


def handle_provider_errors(endpoint_name: str) -> Callable[[Callable[..., T]], Callable[..., T]]:
    """Decorator to handle provider errors with consistent error responses.

    Args:
        endpoint_name: Name of the endpoint for logging

    Returns:
        Decorator function
    """

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        async def wrapper(*args, **kwargs) -> T:
            try:
                return await func(*args, **kwargs)
            except HTTPException as e:
                # Log HTTPException before re-raising (includes moderation failures, validation errors, etc.)
                logger.warning(
                    "%s - HTTP exception: status=%s, detail=%s",
                    endpoint_name,
                    e.status_code,
                    e.detail,
                )
                raise
            except ProviderAuthError as e:
                logger.error("%s - Authentication error: %s", endpoint_name, e)
                raise HTTPException(
                    status_code=500,
                    detail="LLM provider authentication failed. Please check configuration.",
                )
            except ProviderRateLimitError as e:
                logger.warning("%s - Rate limit exceeded: %s", endpoint_name, e)
                raise HTTPException(
                    status_code=429,
                    detail="LLM provider rate limit exceeded. Please try again later.",
                )
            except ProviderTimeoutError as e:
                logger.error("%s - Timeout: %s", endpoint_name, e)
                raise HTTPException(
                    status_code=504,
                    detail="LLM provider request timed out. Please try again.",
                )
            except ProviderAPIError as e:
                logger.error("%s - Provider API error: %s", endpoint_name, e)
                settings = get_settings()
                error_detail = (
                    str(e)
                    if settings.environment == "development"
                    else "LLM provider error occurred"
                )
                raise HTTPException(status_code=502, detail=error_detail)
            except ProviderError as e:
                logger.error("%s - Provider error: %s", endpoint_name, e, exc_info=True)
                raise HTTPException(
                    status_code=500,
                    detail="An error occurred while processing your request.",
                )
            except ObservabilityConfigError as e:
                # Handle observability configuration errors
                logger.error("%s - Observability configuration error: %s", endpoint_name, e)
                settings = get_settings()
                error_detail = (
                    str(e)
                    if settings.environment == "development"
                    else "Service configuration error"
                )
                raise HTTPException(
                    status_code=500,
                    detail=error_detail,
                )
            except Exception as e:
                logger.error("%s - Unexpected error: %s", endpoint_name, e, exc_info=True)
                settings = get_settings()
                error_detail = (
                    str(e)
                    if settings.environment == "development"
                    else "An unexpected error occurred"
                )
                raise HTTPException(status_code=500, detail=error_detail)

        return wrapper

    return decorator


def handle_endpoint_errors(endpoint_name: str) -> Callable[[Callable[..., T]], Callable[..., T]]:
    """Decorator to handle general endpoint errors.

    Args:
        endpoint_name: Name of the endpoint for logging

    Returns:
        Decorator function
    """

    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        def wrapper(*args, **kwargs) -> T:
            try:
                return func(*args, **kwargs)
            except Exception as e:
                logger.error("%s failed: %s", endpoint_name, e, exc_info=True)
                settings = get_settings()
                error_detail = (
                    str(e) if settings.environment == "development" else "Service unavailable"
                )
                raise HTTPException(status_code=500, detail=error_detail)

        return wrapper

    return decorator
