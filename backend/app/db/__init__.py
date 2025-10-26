"""Database models and queries for JobCopilot."""

from backend.app.db.models import (
    Chunk,
    Document,
    Embedding,
    Generation,
    Profile,
)
from backend.app.db.queries import (
    ensure_user_profile,
    get_last_generation_time,
    get_user_files_count,
    get_user_generations_count,
    get_user_profile,
)

__all__ = [
    "Profile",
    "Document",
    "Chunk",
    "Embedding",
    "Generation",
    "get_user_profile",
    "get_user_files_count",
    "get_user_generations_count",
    "ensure_user_profile",
    "get_last_generation_time",
]
