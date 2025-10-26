"""Integration tests for security features (logging, tracing, moderation)."""

import logging

from backend.security import (
    PIIRedactingFilter,
    configure_default_redactor,
    configure_moderation,
    moderate_content,
    redact_text,
)
from backend.security.moderation import ModerationDecision


class TestPIIRedactionIntegration:
    """Integration tests for PII redaction across the system."""

    def test_redaction_in_logging(self, caplog):
        """Test that PII is redacted in log messages."""
        # Configure redaction
        configure_default_redactor(enabled=True, redact_emails=True)

        # Create logger with PII filter
        logger = logging.getLogger("test_pii_logging")
        logger.setLevel(logging.INFO)
        logger.addFilter(PIIRedactingFilter())

        # Log message with PII
        with caplog.at_level(logging.INFO, logger="test_pii_logging"):
            logger.info("User email: user@example.com")

        # Check that PII was redacted in the log
        assert "user@example.com" not in caplog.text
        assert "[EMAIL]" in caplog.text

    def test_redaction_with_formatted_messages(self, caplog):
        """Test PII redaction with formatted log messages."""
        configure_default_redactor(enabled=True)

        logger = logging.getLogger("test_formatted")
        logger.setLevel(logging.INFO)
        logger.addFilter(PIIRedactingFilter())

        with caplog.at_level(logging.INFO, logger="test_formatted"):
            logger.info("Contact %s at %s", "John", "john@example.com")

        assert "john@example.com" not in caplog.text
        assert "[EMAIL]" in caplog.text

    def test_multiple_pii_types_in_logging(self, caplog):
        """Test redaction of multiple PII types in single log."""
        configure_default_redactor(
            enabled=True,
            redact_emails=True,
            redact_phones=True,
            redact_ssn=True,
        )

        logger = logging.getLogger("test_multiple_pii")
        logger.setLevel(logging.INFO)
        logger.addFilter(PIIRedactingFilter())

        with caplog.at_level(logging.INFO, logger="test_multiple_pii"):
            logger.info("User: john@example.com, Phone: 555-1234, SSN: 123-45-6789")

        log_text = caplog.text
        assert "john@example.com" not in log_text
        assert "555-1234" not in log_text
        assert "123-45-6789" not in log_text
        assert "[EMAIL]" in log_text
        assert "[PHONE]" in log_text
        assert "[SSN]" in log_text

    def test_redaction_disabled_logging(self, caplog):
        """Test that logging works normally when redaction is disabled."""
        configure_default_redactor(enabled=False)

        logger = logging.getLogger("test_disabled")
        logger.setLevel(logging.INFO)
        logger.addFilter(PIIRedactingFilter())

        with caplog.at_level(logging.INFO, logger="test_disabled"):
            logger.info("Email: user@example.com")

        # When disabled, original content should appear
        assert "user@example.com" in caplog.text

        # Re-enable for other tests
        configure_default_redactor(enabled=True)


class TestModerationIntegration:
    """Integration tests for input moderation."""

    def test_moderate_clean_input(self):
        """Test moderation allows clean input."""
        configure_moderation(
            enabled=True,
            enable_injection_check=True,
            enable_length_check=True,
        )

        content = "This is a normal, safe message"
        result = moderate_content(content)
        assert result.decision == ModerationDecision.ALLOW

    def test_moderate_sql_injection(self):
        """Test moderation blocks SQL injection."""
        configure_moderation(enabled=True, enable_injection_check=True)

        content = "admin' OR '1'='1'--"
        result = moderate_content(content)
        assert result.decision == ModerationDecision.BLOCK
        assert "injection" in result.reason.lower()

    def test_moderate_excessive_length(self):
        """Test moderation blocks excessive length."""
        configure_moderation(
            enabled=True,
            enable_length_check=True,
            max_content_length=100,
        )

        content = "x" * 200  # Exceeds limit
        result = moderate_content(content)
        assert result.decision == ModerationDecision.BLOCK
        assert "length" in result.reason.lower()

    def test_moderation_with_context(self):
        """Test moderation with additional context."""
        configure_moderation(enabled=True)

        content = "Test message"
        context = {"user_id": "user123", "session_id": "session456"}
        result = moderate_content(content, context=context)
        assert result.decision == ModerationDecision.ALLOW

    def test_moderation_disabled(self):
        """Test that moderation can be disabled."""
        configure_moderation(enabled=False)

        content = "' OR 1=1--"  # Would normally be blocked
        result = moderate_content(content)
        assert result.decision == ModerationDecision.ALLOW

        # Re-enable for other tests
        configure_moderation(enabled=True)


class TestSecurityEndToEnd:
    """End-to-end tests combining multiple security features."""

    def test_redact_and_moderate_workflow(self, caplog):
        """Test complete workflow: moderate input, then redact in logs."""
        # Configure both systems
        configure_moderation(enabled=True, enable_injection_check=True)
        configure_default_redactor(enabled=True, redact_emails=True)

        logger = logging.getLogger("test_e2e")
        logger.setLevel(logging.INFO)
        logger.addFilter(PIIRedactingFilter())

        # Test 1: Clean input with PII
        content = "Please email me at support@example.com"

        # Moderate
        moderation_result = moderate_content(content)
        assert moderation_result.decision == ModerationDecision.ALLOW

        # Log (should redact PII)
        with caplog.at_level(logging.INFO, logger="test_e2e"):
            logger.info("Processing: %s", content)

        assert "support@example.com" not in caplog.text
        assert "[EMAIL]" in caplog.text
        caplog.clear()

        # Test 2: Malicious input
        malicious_content = "admin' OR 1=1--"

        # Moderate (should block)
        moderation_result = moderate_content(malicious_content)
        assert moderation_result.decision == ModerationDecision.BLOCK

        # Would not be logged in real scenario since it's blocked
        with caplog.at_level(logging.WARNING, logger="test_e2e"):
            logger.warning("Blocked content: %s", moderation_result.reason)

        assert "injection" in caplog.text.lower()

    def test_api_key_redaction_in_logs(self, caplog):
        """Test that API keys are redacted from logs."""
        configure_default_redactor(enabled=True, redact_api_keys=True)

        logger = logging.getLogger("test_api_key")
        logger.setLevel(logging.INFO)
        logger.addFilter(PIIRedactingFilter())

        api_key = "sk-abcdefghijklmnopqrstuvwxyz1234567890ABCDEFGH"

        with caplog.at_level(logging.INFO, logger="test_api_key"):
            logger.info("Using API key: %s", api_key)

        assert api_key not in caplog.text
        assert "[OPENAI_KEY]" in caplog.text or "[API_KEY]" in caplog.text

    def test_credit_card_redaction(self, caplog):
        """Test credit card number redaction."""
        configure_default_redactor(enabled=True, redact_credit_cards=True)

        logger = logging.getLogger("test_cc")
        logger.setLevel(logging.INFO)
        logger.addFilter(PIIRedactingFilter())

        with caplog.at_level(logging.INFO, logger="test_cc"):
            logger.info("Payment card: 4532-1234-5678-9010")

        assert "4532-1234-5678-9010" not in caplog.text
        assert "[CREDIT_CARD]" in caplog.text

    def test_performance_with_long_content(self):
        """Test performance of security features with long content."""
        import time

        configure_moderation(
            enabled=True,
            enable_length_check=True,
            max_content_length=100000,  # High enough to not block the test
        )
        configure_default_redactor(enabled=True)

        # Create long content
        content = "This is a test message. " * 1000
        content += " Contact: user@example.com"

        # Measure moderation time
        start = time.time()
        result = moderate_content(content)
        moderation_time = time.time() - start

        # Should allow or flag (not block) for long content within limits
        assert result.decision in [ModerationDecision.ALLOW, ModerationDecision.FLAG]
        assert moderation_time < 1.0  # Should complete in under 1 second

        # Measure redaction time
        start = time.time()
        redacted = redact_text(content)
        redaction_time = time.time() - start

        assert "user@example.com" not in redacted
        assert redaction_time < 1.0  # Should complete in under 1 second


class TestSecurityConfiguration:
    """Test security configuration and initialization."""

    def test_configure_redactor_all_options(self):
        """Test configuring redactor with all options."""
        configure_default_redactor(
            enabled=True,
            redact_emails=True,
            redact_phones=True,
            redact_ssn=True,
            redact_credit_cards=True,
            redact_api_keys=True,
            redact_ip_addresses=True,
            redact_addresses=True,
        )

        text = (
            "Email: user@example.com, "
            "Phone: 555-1234, "
            "SSN: 123-45-6789, "
            "Card: 4532-1234-5678-9010, "
            "IP: 192.168.1.1, "
            "Address: 123 Main Street"
        )

        redacted = redact_text(text)
        assert "user@example.com" not in redacted
        assert "555-1234" not in redacted
        assert "123-45-6789" not in redacted
        assert "4532-1234-5678-9010" not in redacted
        assert "192.168.1.1" not in redacted

    def test_configure_moderation_all_options(self):
        """Test configuring moderation with all options."""
        configure_moderation(
            enabled=True,
            enable_injection_check=True,
            enable_length_check=True,
            max_content_length=10000,
            strict_mode=True,
            blocked_strings=["spam", "forbidden"],
        )

        # Test injection blocking
        result = moderate_content("' OR 1=1")
        assert result.decision == ModerationDecision.BLOCK

        # Test length blocking
        result = moderate_content("x" * 20000)
        assert result.decision == ModerationDecision.BLOCK

        # Test blocked string
        result = moderate_content("This is spam")
        assert result.decision == ModerationDecision.BLOCK

    def test_selective_pii_redaction(self):
        """Test enabling only specific PII types."""
        configure_default_redactor(
            enabled=True,
            redact_emails=True,
            redact_phones=False,
            redact_ssn=False,
        )

        text = "Email: user@example.com, Phone: 555-1234"
        redacted = redact_text(text)

        # Email should be redacted
        assert "user@example.com" not in redacted
        assert "[EMAIL]" in redacted

        # Phone should NOT be redacted
        assert "555-1234" in redacted

    def test_selective_moderation_checks(self):
        """Test enabling only specific moderation checks."""
        configure_moderation(
            enabled=True,
            enable_injection_check=False,  # Disabled
            enable_length_check=True,
            max_content_length=100,
        )

        # Injection should NOT be blocked (check disabled)
        result = moderate_content("' OR 1=1")
        assert result.decision == ModerationDecision.ALLOW

        # Length should still be blocked
        result = moderate_content("x" * 200)
        assert result.decision == ModerationDecision.BLOCK


class TestErrorHandling:
    """Test error handling in security features."""

    def test_redaction_with_malformed_input(self):
        """Test redaction handles malformed input gracefully."""
        configure_default_redactor(enabled=True)

        # Should not crash
        assert redact_text(None) is None
        assert redact_text(123) == 123
        assert redact_text([]) == []

    def test_moderation_with_malformed_input(self):
        """Test moderation handles malformed input gracefully."""
        configure_moderation(enabled=True)

        # Should not crash
        result = moderate_content(None)
        assert result.decision == ModerationDecision.ALLOW

        result = moderate_content("")
        assert result.decision == ModerationDecision.ALLOW

    def test_logging_filter_with_non_string_message(self, caplog):
        """Test logging filter handles non-string messages."""
        configure_default_redactor(enabled=True)

        logger = logging.getLogger("test_non_string")
        logger.setLevel(logging.INFO)
        logger.addFilter(PIIRedactingFilter())

        # Log with dict (should not crash)
        with caplog.at_level(logging.INFO, logger="test_non_string"):
            logger.info({"key": "value"})

        # Should have logged something
        assert len(caplog.records) > 0
