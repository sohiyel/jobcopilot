"""Input moderation and content filtering for security hardening.

This module provides extensible hooks for moderating user inputs before they
reach the LLM or other system components. It includes basic pattern-based
filtering and a framework for integrating external moderation services.

Security Note:
    Moderation is a defense-in-depth measure and should be combined with:
    - Rate limiting
    - Input validation
    - Output sanitization
    - Proper authentication and authorization
    - Monitoring and alerting
"""

import logging
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)


class ModerationDecision(str, Enum):
    """Decision made by a moderation check."""

    ALLOW = "allow"  # Content is safe to process
    BLOCK = "block"  # Content should be rejected
    FLAG = "flag"  # Content is suspicious, log/alert but allow


@dataclass
class ModerationResult:
    """Result from a moderation check.

    Attributes:
        decision: Whether to allow, block, or flag the content
        reason: Human-readable reason for the decision
        confidence: Confidence score (0.0 to 1.0) for the decision
        metadata: Additional context (e.g., matched patterns, category)
    """

    decision: ModerationDecision
    reason: str
    confidence: float = 1.0
    metadata: dict[str, Any] | None = None

    def __post_init__(self):
        """Validate confidence score."""
        if not 0.0 <= self.confidence <= 1.0:
            raise ValueError(f"Confidence must be between 0.0 and 1.0, got {self.confidence}")


class ModerationHook(ABC):
    """Abstract base class for moderation hooks.

    Implement this interface to create custom moderation logic that can be
    chained together in the ModerationService.

    Example:
        class CustomHook(ModerationHook):
            def moderate(self, content: str) -> ModerationResult:
                if "forbidden_word" in content.lower():
                    return ModerationResult(
                        decision=ModerationDecision.BLOCK,
                        reason="Forbidden content detected",
                        confidence=1.0
                    )
                return ModerationResult(
                    decision=ModerationDecision.ALLOW,
                    reason="Content is safe"
                )
    """

    @abstractmethod
    def moderate(self, content: str, context: dict[str, Any] | None = None) -> ModerationResult:
        """Moderate content and return a decision.

        Args:
            content: Text content to moderate
            context: Additional context (user_id, session_id, etc.)

        Returns:
            ModerationResult with decision and reasoning
        """
        pass


class InjectionAttackHook(ModerationHook):
    """Detect potential SQL injection and command injection attempts.

    This is a basic heuristic-based detector. For production, consider:
    - Web Application Firewall (WAF)
    - Parameterized queries (SQL injection prevention)
    - Input sanitization libraries
    - Regular security audits
    """

    # Common SQL injection patterns
    # Note: These are heuristic-based and may have false positives in technical discussions
    SQL_INJECTION_PATTERNS = [
        re.compile(r"(?i)(\bUNION\b.*\bSELECT\b)", re.IGNORECASE),
        re.compile(r"(?i)(\bDROP\b.*\bTABLE\b)", re.IGNORECASE),
        re.compile(r"(?i)(\bINSERT\b.*\bINTO\b)", re.IGNORECASE),
        re.compile(r"(?i)(\bDELETE\b.*\bFROM\b)", re.IGNORECASE),
        re.compile(r"(?i)(\bUPDATE\b.*\bSET\b)", re.IGNORECASE),
        re.compile(
            r"(?i)(\bOR\b\s+['\"]?1['\"]?\s*=\s*['\"]?1['\"]?)", re.IGNORECASE
        ),  # OR 1=1, OR '1'='1'
        # More specific pattern: require WHERE/AND/OR context for equality checks
        re.compile(
            r"(?i)(\bWHERE\b.*?(['\"]?1['\"]?\s*=\s*['\"]?1['\"]?|['\"]?1['\"]?\s*=\s*['\"]?1['\"]?))",
            re.IGNORECASE,
        ),
        re.compile(r"(?i)((\bAND\b|\bOR\b).*?['\"]?1['\"]?\s*=\s*['\"]?1['\"]?)", re.IGNORECASE),
        # SQL comments - require SQL context (after single quotes or with SQL keywords nearby)
        re.compile(
            r"(?i)('.*?--)|(\bOR\b.*?--)|(\bAND\b.*?--)", re.IGNORECASE
        ),  # Comments after SQL patterns
        re.compile(r"(?i)(/\*.*?\*/)", re.IGNORECASE),  # /* */ style comments
    ]

    # Command injection patterns - look for shell commands combined with metacharacters
    # Note: These patterns aim to detect actual execution attempts, not code examples
    # Consider using strict_mode=False to FLAG instead of BLOCK suspicious patterns
    COMMAND_INJECTION_PATTERNS = [
        # Shell commands with chaining/redirection AND dangerous commands
        # Requires both shell metachar AND high-risk command to reduce false positives
        re.compile(
            r"(?i)(;|\|(?!\|)|&&|\|\|)\s*\b(wget|curl|nc|netcat|rm\s+-rf?|chmod|chown|kill|bash|sh|cat|ls|pwd|whoami|id|env)\b",
            re.IGNORECASE,
        ),
        # Backticks with commands (likely actual execution, not documentation)
        re.compile(r"`[^`]*\b(wget|curl|rm|nc|netcat|bash|sh|cat|ls)\b[^`]*`", re.IGNORECASE),
        # Command substitution with dangerous commands
        re.compile(r"\$\([^)]*\b(wget|curl|rm|nc|netcat|bash|sh|cat|ls)\b[^)]*\)", re.IGNORECASE),
    ]

    # XSS patterns (basic)
    XSS_PATTERNS = [
        re.compile(r"(?i)(<script[^>]*>.*?</script>)", re.IGNORECASE),
        re.compile(r"(?i)(javascript:)", re.IGNORECASE),
        re.compile(r"(?i)(on\w+\s*=)", re.IGNORECASE),  # Event handlers like onclick=
    ]

    def __init__(self, strict_mode: bool = False):
        """Initialize injection attack detector.

        Args:
            strict_mode: If True, flag suspicious patterns. If False, only block obvious attacks.
        """
        self.strict_mode = strict_mode

    def moderate(self, content: str, context: dict[str, Any] | None = None) -> ModerationResult:
        """Check for injection attack patterns.

        Args:
            content: Input text to check
            context: Additional context (unused)

        Returns:
            ModerationResult indicating if content should be blocked
        """
        if not content or not isinstance(content, str):
            return ModerationResult(
                decision=ModerationDecision.ALLOW,
                reason="Empty or non-string content",
            )

        # Check SQL injection
        for pattern in self.SQL_INJECTION_PATTERNS:
            if pattern.search(content):
                logger.warning("Potential SQL injection detected: pattern=%s", pattern.pattern)
                return ModerationResult(
                    decision=ModerationDecision.BLOCK,
                    reason="Potential SQL injection attempt detected",
                    confidence=0.9,
                    metadata={"pattern": pattern.pattern, "type": "sql_injection"},
                )

        # Check command injection
        for pattern in self.COMMAND_INJECTION_PATTERNS:
            if pattern.search(content):
                logger.warning("Potential command injection detected: pattern=%s", pattern.pattern)
                decision = ModerationDecision.BLOCK if self.strict_mode else ModerationDecision.FLAG
                return ModerationResult(
                    decision=decision,
                    reason="Potential command injection attempt detected",
                    confidence=0.7,
                    metadata={"pattern": pattern.pattern, "type": "command_injection"},
                )

        # Check XSS
        for pattern in self.XSS_PATTERNS:
            if pattern.search(content):
                logger.warning("Potential XSS attack detected: pattern=%s", pattern.pattern)
                return ModerationResult(
                    decision=ModerationDecision.BLOCK,
                    reason="Potential XSS attack detected",
                    confidence=0.8,
                    metadata={"pattern": pattern.pattern, "type": "xss"},
                )

        return ModerationResult(
            decision=ModerationDecision.ALLOW,
            reason="No injection patterns detected",
        )


class ContentLengthHook(ModerationHook):
    """Enforce content length limits to prevent abuse."""

    def __init__(self, max_length: int = 50000, warn_length: int = 10000):
        """Initialize length validator.

        Args:
            max_length: Maximum allowed content length (hard limit)
            warn_length: Length threshold for warnings (soft limit)
        """
        self.max_length = max_length
        self.warn_length = warn_length

    def moderate(self, content: str, context: dict[str, Any] | None = None) -> ModerationResult:
        """Check content length.

        Args:
            content: Input text to check
            context: Additional context (unused)

        Returns:
            ModerationResult indicating if content exceeds limits
        """
        if not content or not isinstance(content, str):
            return ModerationResult(
                decision=ModerationDecision.ALLOW,
                reason="Empty or non-string content",
            )

        length = len(content)

        if length > self.max_length:
            return ModerationResult(
                decision=ModerationDecision.BLOCK,
                reason=f"Content exceeds maximum length ({length} > {self.max_length})",
                confidence=1.0,
                metadata={"length": length, "max_length": self.max_length},
            )

        if length > self.warn_length:
            return ModerationResult(
                decision=ModerationDecision.FLAG,
                reason=f"Content is unusually long ({length} > {self.warn_length})",
                confidence=0.5,
                metadata={"length": length, "warn_length": self.warn_length},
            )

        return ModerationResult(
            decision=ModerationDecision.ALLOW,
            reason="Content length is acceptable",
        )


class BlockedPatternHook(ModerationHook):
    """Block content matching custom patterns.

    This hook allows for flexible content filtering based on regex patterns
    or exact string matches.
    """

    def __init__(
        self,
        blocked_patterns: list[re.Pattern] | None = None,
        blocked_strings: list[str] | None = None,
        case_sensitive: bool = False,
    ):
        """Initialize pattern-based filter.

        Args:
            blocked_patterns: List of regex patterns to block
            blocked_strings: List of exact strings to block
            case_sensitive: Whether string matching is case-sensitive
        """
        self.blocked_patterns = blocked_patterns or []
        self.blocked_strings = blocked_strings or []
        self.case_sensitive = case_sensitive

    def moderate(self, content: str, context: dict[str, Any] | None = None) -> ModerationResult:
        """Check for blocked patterns or strings.

        Args:
            content: Input text to check
            context: Additional context (unused)

        Returns:
            ModerationResult indicating if content should be blocked
        """
        if not content or not isinstance(content, str):
            return ModerationResult(
                decision=ModerationDecision.ALLOW,
                reason="Empty or non-string content",
            )

        # Check regex patterns
        for pattern in self.blocked_patterns:
            if pattern.search(content):
                return ModerationResult(
                    decision=ModerationDecision.BLOCK,
                    reason="Content matches blocked pattern",
                    confidence=1.0,
                    metadata={"pattern": pattern.pattern},
                )

        # Check exact strings
        compare_content = content if self.case_sensitive else content.lower()
        for blocked in self.blocked_strings:
            compare_blocked = blocked if self.case_sensitive else blocked.lower()
            if compare_blocked in compare_content:
                return ModerationResult(
                    decision=ModerationDecision.BLOCK,
                    reason="Content contains blocked string",
                    confidence=1.0,
                    metadata={"blocked_string": blocked},
                )

        return ModerationResult(
            decision=ModerationDecision.ALLOW,
            reason="No blocked patterns found",
        )


class ModerationService:
    """Service for moderating content through a chain of hooks.

    This service orchestrates multiple moderation hooks and aggregates
    their results into a final decision.

    Example:
        service = ModerationService()
        service.add_hook(InjectionAttackHook())
        service.add_hook(ContentLengthHook(max_length=10000))

        result = service.moderate("User input text")
        if result.decision == ModerationDecision.BLOCK:
            raise ValueError(result.reason)
    """

    def __init__(self, enabled: bool = True):
        """Initialize moderation service.

        Args:
            enabled: Master switch for moderation (bypasses all checks if False)
        """
        self.enabled = enabled
        self.hooks: list[ModerationHook] = []

    def add_hook(self, hook: ModerationHook) -> None:
        """Add a moderation hook to the chain.

        Args:
            hook: ModerationHook instance to add
        """
        self.hooks.append(hook)
        logger.debug("Added moderation hook: %s", hook.__class__.__name__)

    def moderate(self, content: str, context: dict[str, Any] | None = None) -> ModerationResult:
        """Run content through all moderation hooks.

        Hooks are evaluated in order. First BLOCK decision wins.
        FLAG decisions are accumulated but don't stop evaluation.

        Args:
            content: Input text to moderate
            context: Additional context (user_id, session_id, etc.)

        Returns:
            Aggregated ModerationResult from all hooks
        """
        if not self.enabled:
            return ModerationResult(
                decision=ModerationDecision.ALLOW,
                reason="Moderation is disabled",
            )

        if not content:
            return ModerationResult(
                decision=ModerationDecision.ALLOW,
                reason="Empty content",
            )

        flags: list[ModerationResult] = []

        for hook in self.hooks:
            try:
                result = hook.moderate(content, context)

                if result.decision == ModerationDecision.BLOCK:
                    # First block wins - stop evaluation
                    logger.warning(
                        "Content blocked by %s: %s", hook.__class__.__name__, result.reason
                    )
                    return result

                if result.decision == ModerationDecision.FLAG:
                    flags.append(result)

            except Exception as e:
                logger.error(
                    "Moderation hook %s raised exception: %s",
                    hook.__class__.__name__,
                    str(e),
                    exc_info=True,
                )
                # Continue to next hook - don't let one broken hook block everything

        # If we got here, no blocks occurred
        if flags:
            # Return aggregated flag result
            reasons = [f.reason for f in flags]
            return ModerationResult(
                decision=ModerationDecision.FLAG,
                reason=f"Content flagged by {len(flags)} hook(s): {'; '.join(reasons)}",
                confidence=sum(f.confidence for f in flags) / len(flags),
                metadata={"flags": [f.metadata for f in flags]},
            )

        return ModerationResult(
            decision=ModerationDecision.ALLOW,
            reason="Content passed all moderation checks",
        )


# Global singleton service instance
_default_service: ModerationService | None = None


def get_default_service() -> ModerationService:
    """Get the default global moderation service.

    Returns:
        Global ModerationService instance
    """
    global _default_service
    if _default_service is None:
        _default_service = ModerationService(enabled=True)
    return _default_service


def configure_default_service(
    enabled: bool = True,
    enable_injection_check: bool = True,
    enable_length_check: bool = True,
    max_content_length: int = 50000,
    strict_mode: bool = False,
    blocked_patterns: list[re.Pattern] | None = None,
    blocked_strings: list[str] | None = None,
) -> None:
    """Configure the global default moderation service.

    Should be called once during application startup.

    Args:
        enabled: Master switch for moderation
        enable_injection_check: Enable injection attack detection
        enable_length_check: Enable content length validation
        max_content_length: Maximum allowed content length
        strict_mode: Enable strict injection detection (more false positives)
        blocked_patterns: Custom regex patterns to block
        blocked_strings: Custom strings to block
    """
    global _default_service
    _default_service = ModerationService(enabled=enabled)

    if enabled:
        if enable_injection_check:
            _default_service.add_hook(InjectionAttackHook(strict_mode=strict_mode))

        if enable_length_check:
            _default_service.add_hook(ContentLengthHook(max_length=max_content_length))

        if blocked_patterns or blocked_strings:
            _default_service.add_hook(
                BlockedPatternHook(
                    blocked_patterns=blocked_patterns,
                    blocked_strings=blocked_strings,
                )
            )

    logger.info(
        "Default moderation service configured: enabled=%s, hooks=%d",
        enabled,
        len(_default_service.hooks),
    )


def moderate_content(content: str, context: dict[str, Any] | None = None) -> ModerationResult:
    """Moderate content using the global service.

    Convenience function for quick moderation checks.

    Args:
        content: Input text to moderate
        context: Additional context

    Returns:
        ModerationResult from the global service
    """
    return get_default_service().moderate(content, context)
