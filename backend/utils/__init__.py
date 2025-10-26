"""Utility helpers for backend services."""

import uuid


def ensure_uuid(value: str | uuid.UUID) -> uuid.UUID:
    """Convert string to UUID if needed.

    Args:
        value: String or UUID object

    Returns:
        UUID object

    Raises:
        ValueError: If string is not a valid UUID

    Example:
        >>> ensure_uuid("550e8400-e29b-41d4-a716-446655440000")
        UUID('550e8400-e29b-41d4-a716-446655440000')
        >>> ensure_uuid(uuid.uuid4())
        UUID('...')
    """
    if isinstance(value, str):
        return uuid.UUID(value)
    return value


__all__ = ["ensure_uuid"]
