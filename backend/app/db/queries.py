"""Database queries for usage calculations and user data.

This module provides functions to query user profiles and calculate
usage statistics (files uploaded, generations used) based on plan type.
"""

import logging
import uuid
from datetime import datetime

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.utils import ensure_uuid
from backend.app.db.models import Document, Generation, Profile

logger = logging.getLogger(__name__)


async def get_user_profile(session: AsyncSession, user_id: str | uuid.UUID) -> Profile | None:
    """Get user profile by user_id.

    Args:
        session: Database session
        user_id: User UUID

    Returns:
        Profile object or None if not found
    """
    user_id = ensure_uuid(user_id)

    result = await session.execute(select(Profile).where(Profile.id == user_id))
    return result.scalar_one_or_none()


async def get_user_files_count(session: AsyncSession, user_id: str | uuid.UUID) -> int:
    """Get count of indexed files for a user.

    Only counts files with status='indexed' as per PRD requirements.

    Args:
        session: Database session
        user_id: User UUID

    Returns:
        Number of indexed files
    """
    user_id = ensure_uuid(user_id)

    result = await session.execute(
        select(func.count(Document.id)).where(
            and_(Document.user_id == user_id, Document.status == "indexed")
        )
    )
    return result.scalar() or 0


async def get_user_generations_count(
    session: AsyncSession, user_id: str | uuid.UUID, generation_cap_type: str
) -> int:
    """Get count of generations for a user based on plan type.

    Calculation logic:
    - 'lifetime': Total count of all generations
    - 'monthly': Count of generations in current calendar month
    - 'none': Always returns 0 (unlimited plan)

    Args:
        session: Database session
        user_id: User UUID
        generation_cap_type: Type of generation limit ('lifetime', 'monthly', 'none')

    Returns:
        Number of generations used
    """
    user_id = ensure_uuid(user_id)

    # For unlimited plans, usage is always 0
    if generation_cap_type == "none":
        return 0

    # Base query
    query = select(func.count(Generation.id)).where(Generation.user_id == user_id)

    # Add time filter for monthly plans
    if generation_cap_type == "monthly":
        # Get start of current month
        now = datetime.utcnow()
        month_start = datetime(now.year, now.month, 1)
        query = query.where(Generation.created_at >= month_start)

    result = await session.execute(query)
    return result.scalar() or 0


async def ensure_user_profile(session: AsyncSession, user_id: str | uuid.UUID) -> Profile:
    """Ensure user profile exists, create if not found.

    This is useful for new users who haven't been added to profiles table yet.
    Creates a profile with default 'registered' plan.

    Args:
        session: Database session
        user_id: User UUID

    Returns:
        Profile object (existing or newly created)
    """
    user_id = ensure_uuid(user_id)

    # Try to get existing profile
    profile = await get_user_profile(session, user_id)

    if profile is None:
        # Create new profile with default plan
        logger.info("Creating new profile for user: %s", user_id)
        profile = Profile(id=user_id, plan="registered")
        session.add(profile)
        await session.flush()

    return profile


async def get_last_generation_time(
    session: AsyncSession, user_id: str | uuid.UUID
) -> datetime | None:
    """Get timestamp of most recent generation for rate limiting.

    Args:
        session: Database session
        user_id: User UUID

    Returns:
        Timestamp of last generation, or None if no generations exist
    """
    user_id = ensure_uuid(user_id)

    result = await session.execute(
        select(Generation.created_at)
        .where(Generation.user_id == user_id)
        .order_by(Generation.created_at.desc())
        .limit(1)
    )
    return result.scalar_one_or_none()
