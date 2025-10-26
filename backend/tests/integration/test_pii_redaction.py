"""Unit tests for PII redaction functionality."""

import re

from backend.security.redaction import (
    PIIPattern,
    PIIRedactor,
    configure_default_redactor,
    redact_text,
)


class TestPIIPatterns:
    """Test individual PII detection patterns."""

    def test_email_pattern(self):
        """Test email pattern detection."""
        test_cases = [
            ("Contact me at john.doe@example.com", True),
            ("Email: user+tag@subdomain.example.co.uk", True),
            ("No email here", False),
            ("invalid@email", False),
        ]

        for text, should_match in test_cases:
            match = PIIPattern.EMAIL.search(text)
            assert (match is not None) == should_match, f"Failed for: {text}"

    def test_phone_pattern(self):
        """Test phone number pattern detection."""
        test_cases = [
            ("Call me at 555-123-4567", True),
            ("Phone: (555) 123-4567", True),
            ("Mobile: 5551234567", True),
            ("International: +1-555-123-4567", True),
            ("No phone here", False),
        ]

        for text, should_match in test_cases:
            match = PIIPattern.PHONE.search(text)
            assert (match is not None) == should_match, f"Failed for: {text}"

    def test_ssn_pattern(self):
        """Test SSN pattern detection."""
        test_cases = [
            ("SSN: 123-45-6789", True),
            ("Social security: 987-65-4321", True),
            ("No SSN here", False),
            ("Invalid: 12-345-6789", False),
        ]

        for text, should_match in test_cases:
            match = PIIPattern.SSN.search(text)
            assert (match is not None) == should_match, f"Failed for: {text}"

    def test_credit_card_pattern(self):
        """Test credit card pattern detection."""
        test_cases = [
            ("Card: 4532-1234-5678-9010", True),
            ("Card: 4532123456789010", True),
            ("Card: 4532 1234 5678 9010", True),
            ("No card here", False),
        ]

        for text, should_match in test_cases:
            match = PIIPattern.CREDIT_CARD.search(text)
            assert (match is not None) == should_match, f"Failed for: {text}"

    def test_api_key_pattern(self):
        """Test API key pattern detection."""
        test_cases = [
            ("api_key=sk_test_1234567890abcdefghij", True),
            ("Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9", True),
            ("No API key here", False),
        ]

        for text, should_match in test_cases:
            match = PIIPattern.API_KEY.search(text)
            assert (match is not None) == should_match, f"Failed for: {text}"

    def test_openai_key_pattern(self):
        """Test OpenAI API key pattern detection."""
        test_cases = [
            ("OPENAI_API_KEY=sk-abcdefghijklmnopqrstuvwxyz1234567890ABCDEFGH", True),
            ("sk-1234567890abcdefghijklmnopqrstuvwxyzABCDEFGH", True),
            ("No OpenAI key here", False),
        ]

        for text, should_match in test_cases:
            match = PIIPattern.OPENAI_KEY.search(text)
            assert (match is not None) == should_match, f"Failed for: {text}"

    def test_ip_address_pattern(self):
        """Test IP address pattern detection."""
        test_cases = [
            ("Server IP: 192.168.1.1", True),
            ("Connect to 10.0.0.1", True),
            ("No IP here", False),
            ("Invalid: 999.999.999.999", True),  # Pattern matches, validation is separate
        ]

        for text, should_match in test_cases:
            match = PIIPattern.IP_ADDRESS.search(text)
            assert (match is not None) == should_match, f"Failed for: {text}"


class TestPIIRedactor:
    """Test PIIRedactor class functionality."""

    def test_initialization_default(self):
        """Test redactor with default settings."""
        redactor = PIIRedactor()
        assert redactor.enabled is True
        assert len(redactor.patterns) > 0

    def test_initialization_disabled(self):
        """Test redactor when disabled."""
        redactor = PIIRedactor(enabled=False)
        assert redactor.enabled is False
        assert len(redactor.patterns) == 0

    def test_initialization_selective(self):
        """Test redactor with selective patterns."""
        redactor = PIIRedactor(
            redact_emails=True,
            redact_phones=False,
            redact_ssn=False,
            redact_credit_cards=False,
            redact_api_keys=False,
        )
        # Should only have email pattern
        assert len(redactor.patterns) == 1
        assert redactor.patterns[0][0] == "[EMAIL]"

    def test_redact_email(self):
        """Test email redaction."""
        redactor = PIIRedactor()
        text = "Contact me at john.doe@example.com for details"
        redacted = redactor.redact_text(text)
        assert "john.doe@example.com" not in redacted
        assert "[EMAIL]" in redacted

    def test_redact_phone(self):
        """Test phone number redaction."""
        redactor = PIIRedactor()
        text = "Call me at 555-123-4567 tomorrow"
        redacted = redactor.redact_text(text)
        assert "555-123-4567" not in redacted
        assert "[PHONE]" in redacted

    def test_redact_ssn(self):
        """Test SSN redaction."""
        redactor = PIIRedactor()
        text = "My SSN is 123-45-6789"
        redacted = redactor.redact_text(text)
        assert "123-45-6789" not in redacted
        assert "[SSN]" in redacted

    def test_redact_multiple_pii_types(self):
        """Test redaction of multiple PII types."""
        redactor = PIIRedactor()
        text = "Contact john@example.com at 555-1234. SSN: 123-45-6789"
        redacted = redactor.redact_text(text)
        assert "john@example.com" not in redacted
        assert "555-1234" not in redacted
        assert "123-45-6789" not in redacted
        assert "[EMAIL]" in redacted
        assert "[PHONE]" in redacted
        assert "[SSN]" in redacted

    def test_redact_dict(self):
        """Test dictionary redaction."""
        redactor = PIIRedactor()
        data = {
            "email": "user@example.com",
            "phone": "555-1234",
            "message": "My email is contact@test.com",
        }
        redacted = redactor.redact_dict(data)
        assert "user@example.com" not in redacted["email"]
        assert "555-1234" not in redacted["phone"]
        assert "contact@test.com" not in redacted["message"]
        assert "[EMAIL]" in redacted["email"]
        assert "[PHONE]" in redacted["phone"]

    def test_redact_nested_dict(self):
        """Test nested dictionary redaction."""
        redactor = PIIRedactor()
        data = {"user": {"email": "user@example.com", "contact": {"phone": "555-1234"}}}
        redacted = redactor.redact_dict(data)
        assert "user@example.com" not in redacted["user"]["email"]
        assert "555-1234" not in redacted["user"]["contact"]["phone"]

    def test_redact_list(self):
        """Test list redaction."""
        redactor = PIIRedactor()
        data = ["Email: user@example.com", "Phone: 555-1234", {"email": "contact@test.com"}]
        redacted = redactor.redact_list(data)
        assert "user@example.com" not in redacted[0]
        assert "555-1234" not in redacted[1]
        assert "contact@test.com" not in redacted[2]["email"]

    def test_redact_none_input(self):
        """Test redaction with None input."""
        redactor = PIIRedactor()
        assert redactor.redact_text(None) is None
        assert redactor.redact_dict(None) is None
        assert redactor.redact_list(None) is None

    def test_redact_empty_string(self):
        """Test redaction with empty string."""
        redactor = PIIRedactor()
        assert redactor.redact_text("") == ""

    def test_redact_disabled(self):
        """Test that disabled redactor returns original text."""
        redactor = PIIRedactor(enabled=False)
        text = "Email: user@example.com"
        assert redactor.redact_text(text) == text

    def test_check_for_pii(self):
        """Test PII detection without redaction."""
        redactor = PIIRedactor()
        text = "Contact john@example.com and jane@test.com at 555-1234"
        results = redactor.check_for_pii(text)
        assert "EMAIL" in results
        assert "PHONE" in results
        assert results["EMAIL"] == 2  # Two emails found
        assert results["PHONE"] >= 1  # At least one phone found

    def test_check_for_pii_no_matches(self):
        """Test PII check with no matches."""
        redactor = PIIRedactor()
        text = "This is a clean message"
        results = redactor.check_for_pii(text)
        assert results == {}

    def test_custom_patterns(self):
        """Test custom pattern addition."""
        custom_pattern = re.compile(r"\b[A-Z]{2,3}-\d{4}\b")  # Project codes like "ABC-1234"
        redactor = PIIRedactor(custom_patterns={"PROJECT_CODE": custom_pattern})
        text = "Working on project ABC-1234"
        redacted = redactor.redact_text(text)
        assert "ABC-1234" not in redacted
        assert "[PROJECT_CODE]" in redacted


class TestGlobalRedactor:
    """Test global redactor singleton functionality."""

    def test_configure_and_use_global_redactor(self):
        """Test configuring and using the global redactor."""
        configure_default_redactor(
            enabled=True,
            redact_emails=True,
            redact_phones=True,
        )
        text = "Email: user@example.com, Phone: 555-1234"
        redacted = redact_text(text)
        assert "user@example.com" not in redacted
        assert "555-1234" not in redacted

    def test_disabled_global_redactor(self):
        """Test disabled global redactor."""
        configure_default_redactor(enabled=False)
        text = "Email: user@example.com"
        redacted = redact_text(text)
        # When disabled, should return original
        assert redacted == text

        # Re-enable for other tests
        configure_default_redactor(enabled=True)


class TestEdgeCases:
    """Test edge cases and error handling."""

    def test_non_string_input(self):
        """Test handling of non-string input."""
        redactor = PIIRedactor()
        # Should handle gracefully without crashing
        assert redactor.redact_text(123) == 123
        assert redactor.redact_dict("not a dict") == "not a dict"
        assert redactor.redact_list("not a list") == "not a list"

    def test_very_long_text(self):
        """Test performance with very long text."""
        redactor = PIIRedactor()
        # Create a long text with scattered PII
        text = ("This is a test message. " * 1000) + "Contact: user@example.com"
        redacted = redactor.redact_text(text)
        assert "user@example.com" not in redacted
        assert "[EMAIL]" in redacted

    def test_special_characters(self):
        """Test handling of special characters."""
        redactor = PIIRedactor()
        text = "Email: user+test@example.com, Phone: +1-555-123-4567"
        redacted = redactor.redact_text(text)
        assert "user+test@example.com" not in redacted
        assert "+1-555-123-4567" not in redacted

    def test_unicode_text(self):
        """Test handling of unicode text."""
        redactor = PIIRedactor()
        text = "Contact: user@example.com. Message: Hello 世界 🌍"
        redacted = redactor.redact_text(text)
        assert "user@example.com" not in redacted
        assert "世界" in redacted  # Non-PII unicode should remain
        assert "🌍" in redacted  # Emojis should remain

    def test_boundary_cases(self):
        """Test PII at text boundaries."""
        redactor = PIIRedactor()
        # Email at start
        text = "user@example.com is my email"
        redacted = redactor.redact_text(text)
        assert "user@example.com" not in redacted

        # Email at end
        text = "My email is user@example.com"
        redacted = redactor.redact_text(text)
        assert "user@example.com" not in redacted

        # Only email
        text = "user@example.com"
        redacted = redactor.redact_text(text)
        assert redacted == "[EMAIL]"
