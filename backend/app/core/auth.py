"""Supabase authentication middleware for JobCopilot.

This module provides JWT token verification and user authentication
using Supabase Auth. It extracts user_id from validated JWT tokens
and provides FastAPI dependencies for route protection.
"""

import logging
import os
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt

logger = logging.getLogger(__name__)

# HTTP Bearer token scheme for FastAPI
security = HTTPBearer()


def get_supabase_jwt_secret() -> str:
    """Get Supabase JWT secret from environment.

    Returns:
        JWT secret key for token verification

    Raises:
        RuntimeError: If SUPABASE_JWT_SECRET is not set
    """
    secret = os.environ.get("SUPABASE_JWT_SECRET")
    if not secret:
        raise RuntimeError(
            "SUPABASE_JWT_SECRET environment variable is required. "
            "Get this from your Supabase project settings under API > JWT Secret."
        )
    return secret


async def verify_supabase_token(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(security)],
) -> str:
    """Verify Supabase JWT token and extract user_id.

    This dependency validates the JWT token from the Authorization header
    and extracts the user_id (sub claim) from the payload.

    Args:
        credentials: HTTP Bearer credentials from request header

    Returns:
        user_id: UUID string of authenticated user

    Raises:
        HTTPException: 401 if token is invalid, expired, or missing required claims

    Usage:
        @app.get("/protected")
        async def protected_route(user_id: str = Depends(verify_supabase_token)):
            # user_id is now available
            pass
    """
    token = credentials.credentials

    try:
        # Get JWT secret
        jwt_secret = get_supabase_jwt_secret()

        # Decode and verify JWT token
        # Supabase uses HS256 algorithm by default
        payload = jwt.decode(
            token,
            jwt_secret,
            algorithms=["HS256"],
            options={"verify_aud": False},  # Supabase doesn't use aud claim by default
        )

        # Extract user_id from 'sub' claim
        user_id: str | None = payload.get("sub")
        if not user_id:
            logger.warning("JWT token missing 'sub' claim")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication token: missing user identifier",
                headers={"WWW-Authenticate": "Bearer"},
            )

        logger.debug("Token verified for user_id: %s", user_id)
        return user_id

    except JWTError as e:
        logger.warning("JWT verification failed: %s", str(e))
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Invalid or expired authentication token: {str(e)}",
            headers={"WWW-Authenticate": "Bearer"},
        ) from e
    except RuntimeError as e:
        # Configuration error
        logger.error("Authentication configuration error: %s", str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Authentication service misconfigured",
        ) from e


# Type alias for dependency injection
AuthenticatedUser = Annotated[str, Depends(verify_supabase_token)]
