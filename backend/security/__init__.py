"""Security utilities for the LLM agent.

This package provides:
- PII redaction for logs and traces
- Input moderation and content filtering
- Security configuration and utilities
"""

from backend.security.logging import (
    PIIRedactingFilter,
    SecureFormatter,
    configure_secure_logging,
    get_secure_logger,
)
from backend.security.moderation import (
    ModerationDecision,
    ModerationHook,
    ModerationResult,
    ModerationService,
    configure_default_service as configure_moderation,
    get_default_service as get_moderation_service,
    moderate_content,
)
from backend.security.redaction import (
    PIIRedactor,
    check_for_pii,
    configure_default_redactor,
    get_default_redactor,
    redact_dict,
    redact_list,
    redact_text,
)

__all__ = [
    # Redaction
    "PIIRedactor",
    "get_default_redactor",
    "configure_default_redactor",
    "redact_text",
    "redact_dict",
    "redact_list",
    "check_for_pii",
    # Moderation
    "ModerationService",
    "ModerationHook",
    "ModerationResult",
    "ModerationDecision",
    "get_moderation_service",
    "configure_moderation",
    "moderate_content",
    # Logging
    "PIIRedactingFilter",
    "SecureFormatter",
    "configure_secure_logging",
    "get_secure_logger",
]
