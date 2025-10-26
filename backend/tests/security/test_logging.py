"""Tests for secure logging functionality."""

import logging


from backend.security.logging import PIIRedactingFilter, SecureFormatter, configure_secure_logging


class TestPIIRedactingFilter:
    """Tests for PIIRedactingFilter."""

    def test_filter_redacts_email_in_message(self, caplog):
        """Test that filter redacts emails from log messages."""
        logger = logging.getLogger("test_pii_filter")
        logger.setLevel(logging.INFO)
        logger.addFilter(PIIRedactingFilter())

        with caplog.at_level(logging.INFO, logger="test_pii_filter"):
            logger.info("User email: john@example.com")

        assert "john@example.com" not in caplog.text
        assert "[EMAIL]" in caplog.text

    def test_filter_redacts_phone_in_message(self, caplog):
        """Test that filter redacts phone numbers."""
        logger = logging.getLogger("test_phone_filter")
        logger.setLevel(logging.INFO)
        logger.addFilter(PIIRedactingFilter())

        with caplog.at_level(logging.INFO, logger="test_phone_filter"):
            logger.info("Contact: 555-123-4567")

        assert "555-123-4567" not in caplog.text
        assert "[PHONE]" in caplog.text

    def test_filter_redacts_formatted_args(self, caplog):
        """Test that filter redacts PII in format arguments."""
        logger = logging.getLogger("test_args_filter")
        logger.setLevel(logging.INFO)
        logger.addFilter(PIIRedactingFilter())

        with caplog.at_level(logging.INFO, logger="test_args_filter"):
            logger.info("User: %s, Email: %s", "John", "john@example.com")

        assert "john@example.com" not in caplog.text
        assert "[EMAIL]" in caplog.text

    def test_filter_always_returns_true(self):
        """Test that filter always returns True (allows all records)."""
        pii_filter = PIIRedactingFilter()
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="",
            lineno=0,
            msg="Test message",
            args=(),
            exc_info=None,
        )

        # Filter should always return True
        assert pii_filter.filter(record) is True


class TestSecureFormatter:
    """Tests for SecureFormatter."""

    def test_formatter_redacts_pii(self):
        """Test that formatter redacts PII."""
        formatter = SecureFormatter()
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="test.py",
            lineno=10,
            msg="Email: john@example.com",
            args=(),
            exc_info=None,
        )

        formatted = formatter.format(record)
        assert "john@example.com" not in formatted
        assert "[EMAIL]" in formatted

    def test_formatter_preserves_format(self):
        """Test that formatter preserves format string."""
        formatter = SecureFormatter(fmt="%(levelname)s - %(message)s")
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="test.py",
            lineno=10,
            msg="Test message",
            args=(),
            exc_info=None,
        )

        formatted = formatter.format(record)
        assert "INFO - Test message" in formatted


class TestConfigureSecureLogging:
    """Tests for configure_secure_logging function."""

    def test_configure_adds_filter(self):
        """Test that configuration adds PII filter."""
        logger = logging.getLogger("test_configure")
        logger.handlers.clear()  # Clear any existing handlers

        # Add a handler
        handler = logging.StreamHandler()
        logger.addHandler(handler)

        # Configure secure logging
        configure_secure_logging(logger, enable_pii_filter=True)

        # Check that filter was added
        filters = [f for f in logger.filters if isinstance(f, PIIRedactingFilter)]
        assert len(filters) > 0

    def test_configure_adds_secure_formatter(self):
        """Test that configuration adds secure formatter."""
        logger = logging.getLogger("test_configure_formatter")
        logger.handlers.clear()

        # Add a handler with regular formatter
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(handler)

        # Configure secure logging
        configure_secure_logging(logger, enable_secure_formatter=True)

        # Check that formatter was replaced
        assert isinstance(handler.formatter, SecureFormatter)

    def test_configure_default_logger(self):
        """Test configuring root logger by default."""
        # This should not raise
        configure_secure_logging(enable_pii_filter=True, enable_secure_formatter=True)


class TestIntegration:
    """Integration tests for secure logging."""

    def test_end_to_end_logging(self, caplog):
        """Test complete logging flow with PII redaction."""
        # Create a fresh logger
        logger = logging.getLogger("test_e2e")
        logger.handlers.clear()
        logger.setLevel(logging.INFO)

        # Configure secure logging
        handler = logging.StreamHandler()
        handler.setFormatter(SecureFormatter())
        logger.addHandler(handler)
        logger.addFilter(PIIRedactingFilter())

        # Log messages with PII
        with caplog.at_level(logging.INFO, logger="test_e2e"):
            logger.info("User john@example.com logged in from 192.168.1.1")
            logger.warning("Credit card 4532-1234-5678-9010 declined")
            logger.error("SSN 123-45-6789 not found")

        # Verify PII is redacted
        log_text = caplog.text
        assert "john@example.com" not in log_text
        assert "4532-1234-5678-9010" not in log_text
        assert "123-45-6789" not in log_text

        # Verify placeholders are present
        assert "[EMAIL]" in log_text
        assert "[CREDIT_CARD]" in log_text
        assert "[SSN]" in log_text

    def test_logging_without_pii(self, caplog):
        """Test that normal logging works without PII."""
        logger = logging.getLogger("test_normal")
        logger.handlers.clear()
        logger.setLevel(logging.INFO)

        handler = logging.StreamHandler()
        handler.setFormatter(SecureFormatter())
        logger.addHandler(handler)
        logger.addFilter(PIIRedactingFilter())

        with caplog.at_level(logging.INFO, logger="test_normal"):
            logger.info("User logged in successfully")
            logger.warning("Rate limit exceeded")

        log_text = caplog.text
        assert "User logged in successfully" in log_text
        assert "Rate limit exceeded" in log_text
