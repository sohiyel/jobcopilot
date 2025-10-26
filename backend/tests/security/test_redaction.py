"""Tests for PII redaction functionality."""

from backend.security.redaction import PIIRedactor, check_for_pii, redact_dict, redact_text


class TestPIIRedactor:
    """Tests for PIIRedactor class."""

    def test_redact_email(self):
        """Test email redaction."""
        redactor = PIIRedactor(enabled=True, redact_emails=True)
        text = "Contact me at john@example.com for more info"
        result = redactor.redact_text(text)
        assert result == "Contact me at [EMAIL] for more info"

    def test_redact_multiple_emails(self):
        """Test multiple email redaction."""
        redactor = PIIRedactor(enabled=True, redact_emails=True)
        text = "Email john@example.com or jane@test.org"
        result = redactor.redact_text(text)
        assert result == "Email [EMAIL] or [EMAIL]"

    def test_redact_phone(self):
        """Test phone number redaction."""
        redactor = PIIRedactor(enabled=True, redact_phones=True)

        # Test various phone formats
        result1 = redactor.redact_text("Call 555-123-4567")
        assert "[PHONE]" in result1

        result2 = redactor.redact_text("Call (555) 123-4567")
        assert "[PHONE]" in result2

        result3 = redactor.redact_text("Call +1-555-123-4567")
        assert "[PHONE]" in result3

    def test_redact_ssn(self):
        """Test SSN redaction."""
        redactor = PIIRedactor(enabled=True, redact_ssn=True)
        text = "My SSN is 123-45-6789"
        result = redactor.redact_text(text)
        assert result == "My SSN is [SSN]"

    def test_redact_credit_card(self):
        """Test credit card redaction."""
        redactor = PIIRedactor(enabled=True, redact_credit_cards=True)

        # Test various card formats
        assert redactor.redact_text("Card: 4532-1234-5678-9010") == "Card: [CREDIT_CARD]"
        assert redactor.redact_text("Card: 4532123456789010") == "Card: [CREDIT_CARD]"

    def test_redact_api_keys(self):
        """Test API key redaction."""
        redactor = PIIRedactor(enabled=True, redact_api_keys=True)

        # OpenAI key
        text = "Use key sk-abc123def456ghi789jkl012mno345pqr678stu901vwx234"
        result = redactor.redact_text(text)
        assert "sk-" not in result
        assert "[OPENAI_KEY]" in result

        # AWS key
        text = "AWS key: AKIAIOSFODNN7EXAMPLE"
        result = redactor.redact_text(text)
        assert "AKIA" not in result
        assert "[AWS_KEY]" in result

    def test_redact_ip_address(self):
        """Test IP address redaction."""
        # Need to disable phone redaction as IP addresses can match phone patterns
        redactor = PIIRedactor(
            enabled=True,
            redact_ip_addresses=True,
            redact_phones=False,
            redact_emails=False,
            redact_ssn=False,
            redact_credit_cards=False,
            redact_api_keys=False,
        )
        text = "Server at 192.168.1.100"
        result = redactor.redact_text(text)
        assert "[IP_ADDRESS]" in result

    def test_redact_disabled(self):
        """Test that redaction can be disabled."""
        redactor = PIIRedactor(enabled=False)
        text = "Email: john@example.com, Phone: 555-1234"
        result = redactor.redact_text(text)
        assert result == text  # Unchanged

    def test_redact_none_input(self):
        """Test redaction with None input."""
        redactor = PIIRedactor(enabled=True)
        assert redactor.redact_text(None) is None
        assert redactor.redact_dict(None) is None
        assert redactor.redact_list(None) is None

    def test_redact_empty_string(self):
        """Test redaction with empty string."""
        redactor = PIIRedactor(enabled=True)
        assert redactor.redact_text("") == ""

    def test_redact_dict_simple(self):
        """Test dictionary redaction."""
        redactor = PIIRedactor(enabled=True, redact_emails=True, redact_phones=True)
        data = {"email": "john@example.com", "phone": "555-123-4567", "name": "John Doe"}
        result = redactor.redact_dict(data)
        assert result["email"] == "[EMAIL]"
        assert result["phone"] == "[PHONE]"
        assert result["name"] == "John Doe"

    def test_redact_dict_nested(self):
        """Test nested dictionary redaction."""
        redactor = PIIRedactor(enabled=True, redact_emails=True)
        data = {
            "user": {
                "email": "john@example.com",
                "profile": {"contact": "reach me at jane@test.org"},
            }
        }
        result = redactor.redact_dict(data)
        assert result["user"]["email"] == "[EMAIL]"
        assert "[EMAIL]" in result["user"]["profile"]["contact"]

    def test_redact_dict_with_list(self):
        """Test dictionary with list values."""
        redactor = PIIRedactor(enabled=True, redact_emails=True)
        data = {"emails": ["john@example.com", "jane@test.org"], "message": "Contact us"}
        result = redactor.redact_dict(data)
        assert result["emails"] == ["[EMAIL]", "[EMAIL]"]
        assert result["message"] == "Contact us"

    def test_redact_list(self):
        """Test list redaction."""
        redactor = PIIRedactor(enabled=True, redact_emails=True)
        data = ["john@example.com", "plain text", "jane@test.org"]
        result = redactor.redact_list(data)
        assert result == ["[EMAIL]", "plain text", "[EMAIL]"]

    def test_check_for_pii(self):
        """Test PII detection without redaction."""
        redactor = PIIRedactor(enabled=True, redact_emails=True, redact_phones=True)
        text = "Email: john@example.com, Phone: 555-1234, Another email: jane@test.org"
        result = redactor.check_for_pii(text)

        assert "EMAIL" in result
        assert result["EMAIL"] == 2  # Two emails found
        assert "PHONE" in result
        assert result["PHONE"] >= 1  # At least one phone

    def test_check_for_pii_no_pii(self):
        """Test PII check with no PII present."""
        redactor = PIIRedactor(enabled=True)
        text = "This is clean text with no PII"
        result = redactor.check_for_pii(text)
        assert result == {}

    def test_selective_redaction(self):
        """Test selective redaction of only certain PII types."""
        # Only redact emails, not phones
        redactor = PIIRedactor(enabled=True, redact_emails=True, redact_phones=False)
        text = "Email: john@example.com, Phone: 555-1234"
        result = redactor.redact_text(text)
        assert "[EMAIL]" in result
        assert "555-1234" in result  # Phone not redacted

    def test_pattern_priority_ssn_before_phone(self):
        """Test that SSN pattern takes priority over phone pattern."""
        # SSN format can match phone patterns, so SSN must be checked first
        redactor = PIIRedactor(enabled=True, redact_ssn=True, redact_phones=True)
        text = "SSN: 123-45-6789"
        result = redactor.redact_text(text)
        assert result == "SSN: [SSN]"  # Should be SSN, not PHONE


class TestGlobalRedactionFunctions:
    """Tests for global redaction convenience functions."""

    def test_redact_text_global(self):
        """Test global redact_text function."""
        # Note: This uses the default global redactor
        text = "Email: john@example.com"
        result = redact_text(text)
        # Result depends on global redactor configuration
        assert result is not None

    def test_redact_dict_global(self):
        """Test global redact_dict function."""
        data = {"email": "john@example.com"}
        result = redact_dict(data)
        assert result is not None

    def test_check_for_pii_global(self):
        """Test global check_for_pii function."""
        text = "Email: john@example.com"
        result = check_for_pii(text)
        assert isinstance(result, dict)


class TestEdgeCases:
    """Tests for edge cases and error handling."""

    def test_non_string_input(self):
        """Test handling of non-string input."""
        redactor = PIIRedactor(enabled=True, redact_emails=True)

        # Should handle gracefully without crashing
        assert redactor.redact_text(123) == 123
        assert redactor.redact_text(None) is None

    def test_non_dict_input_to_redact_dict(self):
        """Test redact_dict with non-dict input."""
        redactor = PIIRedactor(enabled=True)

        # Should handle gracefully
        assert redactor.redact_dict("not a dict") == "not a dict"
        assert redactor.redact_dict(123) == 123

    def test_non_list_input_to_redact_list(self):
        """Test redact_list with non-list input."""
        redactor = PIIRedactor(enabled=True)

        # Should handle gracefully
        assert redactor.redact_list("not a list") == "not a list"
        assert redactor.redact_list(123) == 123

    def test_very_long_text(self):
        """Test redaction with very long text."""
        redactor = PIIRedactor(enabled=True, redact_emails=True)
        # Create a very long string with email in the middle
        long_text = "x" * 10000 + "john@example.com" + "y" * 10000
        result = redactor.redact_text(long_text)
        assert "[EMAIL]" in result
        assert "john@example.com" not in result

    def test_special_characters(self):
        """Test redaction with special characters."""
        redactor = PIIRedactor(enabled=True, redact_emails=True)
        text = "Email: john+tag@example.com (tagged)"
        result = redactor.redact_text(text)
        assert "[EMAIL]" in result
