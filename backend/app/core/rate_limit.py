"""Rate limiting logic for Premium plan users.

This module implements DB-based rate limiting for Premium users to enforce
the configurable requests-per-minute (RPM) limit from config.yaml.
"""

import logging
import uuid
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.db.queries import get_last_generation_time

logger = logging.getLogger(__name__)


async def check_premium_rate_limit(
    session: AsyncSession,
    user_id: str | uuid.UUID,
    rate_limit_seconds: int,
) -> tuple[bool, float | None]:
    """Check if Premium user has exceeded rate limit.

    Args:
        session: Database session
        user_id: User UUID
        rate_limit_seconds: Minimum seconds between generations (60 for 1/min)

    Returns:
        Tuple of (is_allowed, seconds_until_allowed)
        - is_allowed: True if generation is allowed, False if rate limited
        - seconds_until_allowed: Seconds to wait if rate limited, None if allowed

    Example:
        For 1 request per minute (rpm=1), rate_limit_seconds=60
        If last generation was 45 seconds ago, returns (False, 15.0)
        If last generation was 65 seconds ago, returns (True, None)
    """
    if isinstance(user_id, str):
        user_id = uuid.UUID(user_id)

    # Get timestamp of last generation
    last_generation_time = await get_last_generation_time(session, user_id)

    # If no previous generations, allow
    if last_generation_time is None:
        logger.debug("No previous generations for user %s, rate limit check passed", user_id)
        return (True, None)

    # Calculate time since last generation
    now = datetime.now(timezone.utc)

    # Ensure last_generation_time is timezone-aware
    if last_generation_time.tzinfo is None:
        last_generation_time = last_generation_time.replace(tzinfo=timezone.utc)

    time_since_last = now - last_generation_time
    seconds_since_last = time_since_last.total_seconds()

    # Check if enough time has passed
    if seconds_since_last >= rate_limit_seconds:
        logger.debug(
            "Rate limit check passed for user %s (%.1fs since last generation)",
            user_id,
            seconds_since_last,
        )
        return (True, None)

    # Calculate wait time
    seconds_to_wait = rate_limit_seconds - seconds_since_last

    logger.info(
        "Rate limit exceeded for user %s (%.1fs since last, need to wait %.1fs)",
        user_id,
        seconds_since_last,
        seconds_to_wait,
    )

    return (False, seconds_to_wait)


def rpm_to_seconds(rpm: int) -> int:
    """Convert requests per minute to seconds between requests.

    Args:
        rpm: Requests per minute (e.g., 1 for 1/min, 2 for 2/min)

    Returns:
        Seconds between requests (e.g., 60 for rpm=1, 30 for rpm=2)

    Raises:
        ValueError: If rpm is invalid
    """
    if rpm <= 0:
        raise ValueError("RPM must be positive")

    return 60 // rpm
