"""PII redaction utilities for protecting sensitive information in logs and traces.

This module provides utilities for detecting and redacting personally identifiable
information (PII) and other sensitive data before it reaches logs, traces, or
external systems.

Security Note:
    While these patterns cover common PII types, they are NOT foolproof.
    Always combine with:
    - Proper access controls
    - Encryption at rest and in transit
    - Regular security audits
    - User consent and compliance with privacy regulations (GDPR, CCPA, etc.)
"""

import logging
import re
from typing import Any

logger = logging.getLogger(__name__)


class PIIPattern:
    """Common PII patterns for detection and redaction.

    These patterns are designed to balance detection accuracy with false positives.
    Adjust sensitivity based on your use case and regulatory requirements.
    """

    # Email addresses (RFC 5322 simplified)
    EMAIL = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b", re.IGNORECASE)

    # Phone numbers (US, international formats with common separators)
    PHONE = re.compile(
        r"\b(?:\+?1[-.]?)?\(?([0-9]{3})\)?[-.]?([0-9]{3})[-.]?([0-9]{4})\b|"
        r"\b\+?[1-9]\d{0,3}[-.\s]?\(?\d{1,4}\)?[-.\s]?\d{1,4}[-.\s]?\d{1,9}\b"
    )

    # US Social Security Numbers (XXX-XX-XXXX)
    SSN = re.compile(r"\b\d{3}-\d{2}-\d{4}\b")

    # Credit card numbers (13-19 digits with optional spaces/dashes)
    CREDIT_CARD = re.compile(r"\b(?:\d{4}[-\s]?){3}\d{4}(?:\d{3})?\b|" r"\b\d{13,19}\b")

    # API keys and tokens (common patterns)
    # Matches: "api_key=...", "token: ...", "bearer ...", etc.
    API_KEY = re.compile(
        r'(?i)(?:api[_-]?key|token|bearer|auth(?:orization)?)["\s:=]+([A-Za-z0-9_\-]{20,})',
        re.IGNORECASE,
    )

    # AWS Access Keys
    AWS_ACCESS_KEY = re.compile(r"\b(AKIA[0-9A-Z]{16})\b")

    # OpenAI API keys (sk- prefix followed by 48+ alphanumeric characters)
    OPENAI_KEY = re.compile(r"\b(sk-[A-Za-z0-9]{20,})\b")

    # IP Addresses (IPv4)
    IP_ADDRESS = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")

    # Street addresses (simplified US format)
    STREET_ADDRESS = re.compile(
        r"\b\d{1,5}\s+[A-Za-z0-9\s]{3,30}(?:street|st|avenue|ave|road|rd|boulevard|blvd|lane|ln|drive|dr|court|ct|circle|cir)\b",
        re.IGNORECASE,
    )


class PIIRedactor:
    """Service for detecting and redacting PII from text and structured data.

    This class provides methods to scan and redact various types of PII
    before logging or tracing. It supports both string and dictionary inputs.

    Example:
        >>> redactor = PIIRedactor()
        >>> text = "Contact me at john@example.com or 555-123-4567"
        >>> redactor.redact_text(text)
        "Contact me at [EMAIL] or [PHONE]"

        >>> data = {"email": "john@example.com", "message": "My SSN is 123-45-6789"}
        >>> redactor.redact_dict(data)
        {"email": "[EMAIL]", "message": "My SSN is [SSN]"}
    """

    def __init__(
        self,
        enabled: bool = True,
        redact_emails: bool = True,
        redact_phones: bool = True,
        redact_ssn: bool = True,
        redact_credit_cards: bool = True,
        redact_api_keys: bool = True,
        redact_ip_addresses: bool = False,
        redact_addresses: bool = False,
        custom_patterns: dict[str, re.Pattern] | None = None,
    ):
        """Initialize PII redactor with configurable patterns.

        Args:
            enabled: Master switch for all redaction
            redact_emails: Redact email addresses
            redact_phones: Redact phone numbers
            redact_ssn: Redact social security numbers
            redact_credit_cards: Redact credit card numbers
            redact_api_keys: Redact API keys and tokens
            redact_ip_addresses: Redact IP addresses (disabled by default - may cause false positives)
            redact_addresses: Redact street addresses (disabled by default - may cause false positives)
            custom_patterns: Additional custom regex patterns {label: pattern}
        """
        self.enabled = enabled
        self.patterns: list[tuple[str, re.Pattern]] = []

        if not enabled:
            logger.info("PII redaction is disabled")
            return

        # Build active pattern list based on configuration
        # Order matters! More specific patterns should come first to avoid conflicts
        # SSN must come before PHONE because PHONE pattern can match SSN format
        if redact_ssn:
            self.patterns.append(("[SSN]", PIIPattern.SSN))
        if redact_credit_cards:
            self.patterns.append(("[CREDIT_CARD]", PIIPattern.CREDIT_CARD))
        if redact_api_keys:
            self.patterns.append(("[AWS_KEY]", PIIPattern.AWS_ACCESS_KEY))
            self.patterns.append(("[OPENAI_KEY]", PIIPattern.OPENAI_KEY))
            self.patterns.append(("[API_KEY]", PIIPattern.API_KEY))
        if redact_emails:
            self.patterns.append(("[EMAIL]", PIIPattern.EMAIL))
        if redact_phones:
            self.patterns.append(("[PHONE]", PIIPattern.PHONE))
        if redact_ip_addresses:
            self.patterns.append(("[IP_ADDRESS]", PIIPattern.IP_ADDRESS))
        if redact_addresses:
            self.patterns.append(("[ADDRESS]", PIIPattern.STREET_ADDRESS))

        # Add custom patterns at the beginning (highest priority)
        if custom_patterns:
            custom_list = [
                (f"[{label.upper()}]", pattern) for label, pattern in custom_patterns.items()
            ]
            self.patterns = custom_list + self.patterns

        logger.info("PII redactor initialized with %d patterns", len(self.patterns))

    def redact_text(self, text: str | None) -> str | None:
        """Redact PII from a text string.

        Args:
            text: Input text to scan and redact

        Returns:
            Text with PII replaced by placeholder labels, or None if input is None
        """
        if not self.enabled or text is None:
            return text

        if not isinstance(text, str):
            logger.warning("redact_text received non-string input: %s", type(text))
            return text

        redacted = text
        for label, pattern in self.patterns:
            redacted = pattern.sub(label, redacted)

        return redacted

    def redact_dict(self, data: dict[str, Any] | None) -> dict[str, Any] | None:
        """Redact PII from dictionary values recursively.

        This method traverses nested dictionaries and lists, redacting PII
        from all string values while preserving structure.

        Args:
            data: Dictionary to scan and redact

        Returns:
            Dictionary with PII redacted from all string values
        """
        if not self.enabled or data is None:
            return data

        if not isinstance(data, dict):
            logger.warning("redact_dict received non-dict input: %s", type(data))
            return data

        return {key: self._redact_value(value) for key, value in data.items()}

    def redact_list(self, data: list[Any] | None) -> list[Any] | None:
        """Redact PII from list items recursively.

        Args:
            data: List to scan and redact

        Returns:
            List with PII redacted from all string values
        """
        if not self.enabled or data is None:
            return data

        if not isinstance(data, list):
            logger.warning("redact_list received non-list input: %s", type(data))
            return data

        return [self._redact_value(item) for item in data]

    def check_for_pii(self, text: str | None) -> dict[str, int]:
        """Check if text contains PII without redacting.

        Useful for logging/alerting when PII is detected without modifying the original.

        Args:
            text: Text to scan for PII

        Returns:
            Dictionary mapping PII type labels to count of occurrences

        Example:
            >>> redactor.check_for_pii("Email: john@test.com, Phone: 555-1234")
            {"EMAIL": 1, "PHONE": 1}
        """
        if not self.enabled or text is None or not isinstance(text, str):
            return {}

        results: dict[str, int] = {}
        for label, pattern in self.patterns:
            matches = pattern.findall(text)
            if matches:
                clean_label = label.strip("[]")
                results[clean_label] = len(matches)

        return results

    def _redact_value(self, value: Any) -> Any:
        """Redact arbitrary values, including custom objects."""
        if isinstance(value, str):
            return self.redact_text(value)
        if isinstance(value, dict):
            return self.redact_dict(value)
        if isinstance(value, list):
            return self.redact_list(value)
        return self._redact_object(value)

    def _redact_object(self, value: Any) -> Any:
        """Redact custom objects by serializing safe attributes."""
        if value is None:
            return None

        try:
            from backend.rag.splitter import TextChunk  # Local import to avoid circular dependency
        except Exception:  # pragma: no cover - defensive import
            TextChunk = None  # type: ignore

        if TextChunk is not None and isinstance(value, TextChunk):
            return {
                "type": "TextChunk",
                "span_idx": value.span_idx,
                "span_start": value.span_start,
                "span_end": value.span_end,
                "token_count": value.token_count,
                "text": self.redact_text(value.text),
            }

        return repr(value)


# Global singleton instance (initialized on first import)
_default_redactor: PIIRedactor | None = None


def get_default_redactor() -> PIIRedactor:
    """Get the default global PII redactor instance.

    This function returns a singleton redactor that can be configured
    once and used throughout the application.

    Returns:
        Global PIIRedactor instance
    """
    global _default_redactor
    if _default_redactor is None:
        # Initialize with safe defaults
        # Configuration will be updated by settings during app startup
        _default_redactor = PIIRedactor(enabled=True)
    return _default_redactor


def configure_default_redactor(
    enabled: bool = True,
    redact_emails: bool = True,
    redact_phones: bool = True,
    redact_ssn: bool = True,
    redact_credit_cards: bool = True,
    redact_api_keys: bool = True,
    redact_ip_addresses: bool = False,
    redact_addresses: bool = False,
    custom_patterns: dict[str, re.Pattern] | None = None,
) -> None:
    """Configure the global default redactor.

    Should be called once during application startup with settings from config.

    Args:
        enabled: Master switch for all redaction
        redact_emails: Redact email addresses
        redact_phones: Redact phone numbers
        redact_ssn: Redact social security numbers
        redact_credit_cards: Redact credit card numbers
        redact_api_keys: Redact API keys and tokens
        redact_ip_addresses: Redact IP addresses
        redact_addresses: Redact street addresses
        custom_patterns: Additional custom regex patterns
    """
    global _default_redactor
    _default_redactor = PIIRedactor(
        enabled=enabled,
        redact_emails=redact_emails,
        redact_phones=redact_phones,
        redact_ssn=redact_ssn,
        redact_credit_cards=redact_credit_cards,
        redact_api_keys=redact_api_keys,
        redact_ip_addresses=redact_ip_addresses,
        redact_addresses=redact_addresses,
        custom_patterns=custom_patterns,
    )
    logger.info("Default PII redactor configured: enabled=%s", enabled)


# Convenience functions using the global redactor
def redact_text(text: str | None) -> str | None:
    """Redact PII from text using the global redactor."""
    return get_default_redactor().redact_text(text)


def redact_dict(data: dict[str, Any] | None) -> dict[str, Any] | None:
    """Redact PII from dictionary using the global redactor."""
    return get_default_redactor().redact_dict(data)


def redact_list(data: list[Any] | None) -> list[Any] | None:
    """Redact PII from list using the global redactor."""
    return get_default_redactor().redact_list(data)


def check_for_pii(text: str | None) -> dict[str, int]:
    """Check for PII in text using the global redactor."""
    return get_default_redactor().check_for_pii(text)
