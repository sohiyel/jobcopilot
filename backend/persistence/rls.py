"""Row-Level Security (RLS) context management for multi-tenancy.

This module provides utilities for setting and managing PostgreSQL RLS context
variables to enforce data isolation between users/tenants.
"""

import logging
import re
from contextlib import asynccontextmanager
from typing import AsyncGenerator, Optional

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


def _validate_user_id(user_id: str) -> None:
    """Validate user_id to prevent SQL injection.

    Args:
        user_id: User identifier to validate

    Raises:
        ValueError: If user_id contains invalid characters

    Note:
        Allows alphanumeric characters, underscores, and hyphens (for UUIDs).
        Rejects dangerous characters like quotes, semicolons, spaces, and backslashes.
    """
    if not user_id:
        raise ValueError("user_id cannot be empty")

    if len(user_id) > 255:
        raise ValueError("user_id cannot exceed 255 characters")

    # Allow: letters, numbers, underscores, hyphens (for UUID format)
    # Reject: quotes, semicolons, spaces, backslashes, and other dangerous chars
    if not re.match(r"^[a-zA-Z0-9_-]+$", user_id):
        raise ValueError(
            f"user_id contains invalid characters: {user_id}. "
            "Only alphanumeric, underscore, and hyphen characters are allowed."
        )


@asynccontextmanager
async def rls_context(
    session: AsyncSession, user_id: Optional[str] = None
) -> AsyncGenerator[AsyncSession, None]:
    """Set RLS context for the current database session.

    This context manager sets the `app.current_user_id` PostgreSQL session variable
    which is used by Row-Level Security policies to filter data by user.

    Args:
        session: SQLAlchemy async session
        user_id: User ID to set as current user (None for admin/bypass mode)

    Usage:
        async with get_session() as session:
            async with rls_context(session, user_id="user123"):
                # All queries will be filtered by user_id="user123"
                result = await session.execute(select(Session))

    Note:
        - When user_id is None or empty, RLS policies allow full access (admin mode)
        - RLS context is automatically reset when exiting the context manager
        - This is transaction-scoped and does not persist across connections
    """
    try:
        if user_id:
            # Set the RLS context variables
            # Note: SET commands don't support parameterized queries in PostgreSQL
            # We validate user_id to prevent SQL injection
            _validate_user_id(user_id)
            await session.execute(text(f"SET LOCAL app.current_user_id = '{user_id}'"))
            await _maybe_set_supabase_claims(session, user_id=user_id, role="authenticated")
            logger.debug("RLS context set for user_id: %s", user_id)
        else:
            # Clear the context variable for admin/bypass mode
            await session.execute(text("SET LOCAL app.current_user_id = ''"))
            await _maybe_set_supabase_claims(session, user_id="", role="service_role")
            logger.debug("RLS context cleared (admin mode)")

        yield session

    finally:
        # Reset the context variable (optional, but good practice)
        try:
            await session.execute(text("RESET app.current_user_id"))
            await _maybe_reset_supabase_claims(session)
            logger.debug("RLS context reset")
        except Exception as e:
            logger.warning("Failed to reset RLS context: %s", e)


async def set_rls_user(session: AsyncSession, user_id: Optional[str]) -> None:
    """Set the current user for RLS policies.

    This is a standalone function for cases where you can't use the context manager.

    Args:
        session: SQLAlchemy async session
        user_id: User ID to set as current user (None for admin/bypass mode)

    Warning:
        This function does not automatically reset the context. You must manually
        call reset_rls_user() or use the rls_context() context manager instead.
    """
    if user_id:
        _validate_user_id(user_id)
        await session.execute(text(f"SET LOCAL app.current_user_id = '{user_id}'"))
        await _maybe_set_supabase_claims(session, user_id=user_id, role="authenticated")
        logger.debug("RLS user set to: %s", user_id)
    else:
        await session.execute(text("SET LOCAL app.current_user_id = ''"))
        await _maybe_set_supabase_claims(session, user_id="", role="service_role")
        logger.debug("RLS user cleared (admin mode)")


async def reset_rls_user(session: AsyncSession) -> None:
    """Reset the RLS user context.

    Args:
        session: SQLAlchemy async session
    """
    try:
        await session.execute(text("RESET app.current_user_id"))
        await _maybe_reset_supabase_claims(session)
        logger.debug("RLS user context reset")
    except Exception as e:
        logger.warning("Failed to reset RLS user context: %s", e)


async def get_current_rls_user(session: AsyncSession) -> Optional[str]:
    """Get the current RLS user ID from the session.

    Args:
        session: SQLAlchemy async session

    Returns:
        Current user ID or None if not set
    """
    # Prefer app.current_user_id (set by backend) but fall back to Supabase request context if present
    result = await session.execute(text("SELECT current_setting('app.current_user_id', TRUE)"))
    user_id = result.scalar()
    if user_id and user_id != "":
        return user_id

    result = await session.execute(text('SELECT current_setting(\'request.jwt.claim.sub\', TRUE)'))
    supabase_user = result.scalar()
    return supabase_user if supabase_user and supabase_user != "" else None


async def _maybe_set_supabase_claims(session: AsyncSession, user_id: str, role: str) -> None:
    """Attempt to set Supabase-specific JWT claim GUCs if supported by the database."""
    try:
        await session.execute(text(f"SET LOCAL request.jwt.claim.sub = '{user_id}'"))
        await session.execute(text(f"SET LOCAL request.jwt.claim.role = '{role}'"))
    except Exception as exc:  # pragma: no cover - optional behavior, depends on DB
        logger.debug("Supabase request.jwt.claim GUCs not available: %s", exc)


async def _maybe_reset_supabase_claims(session: AsyncSession) -> None:
    """Attempt to reset Supabase-specific JWT claim GUCs if supported by the database."""
    try:
        await session.execute(text("RESET request.jwt.claim.sub"))
        await session.execute(text("RESET request.jwt.claim.role"))
    except Exception as exc:  # pragma: no cover - optional behavior, depends on DB
        logger.debug("Supabase request.jwt.claim GUCs reset skipped: %s", exc)


def extract_user_id_from_session_id(session_id: str) -> Optional[str]:
    """Extract user ID from session ID.

    For simple implementations, you can encode user_id in the session_id.
    For example: "user123_session456" or use JWT tokens.

    Args:
        session_id: Session identifier

    Returns:
        Extracted user ID or None

    Note:
        This is a placeholder implementation. In production, you should:
        1. Use JWT tokens with user_id claims
        2. Query a sessions table to get user_id
        3. Use OAuth/OIDC user identifiers
    """
    # Example: session_id format "user123_session456"
    if "_" in session_id:
        parts = session_id.split("_", 1)
        if len(parts) == 2:
            return parts[0]

    # If no user_id is found, return None (admin mode)
    return None
