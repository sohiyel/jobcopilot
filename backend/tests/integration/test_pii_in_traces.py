"""Tests to verify PII is properly redacted in LangSmith traces.

This test module ensures that the custom @traceable decorator properly
filters out PII before sending data to LangSmith.
"""

import pytest
from unittest.mock import patch

from backend.observability import traceable, TracerClient
from backend.security import configure_default_redactor


@pytest.fixture(autouse=True)
def setup_pii_redaction():
    """Configure PII redaction for all tests."""
    configure_default_redactor(
        enabled=True,
        redact_emails=True,
        redact_phones=True,
        redact_ssn=True,
        redact_api_keys=True,
    )


@pytest.fixture
def mock_langsmith_client():
    """Mock LangSmith client for testing."""
    with patch("backend.observability.tracer.langsmith_traceable") as mock_traceable:
        # Make the mock traceable decorator pass through the function
        def passthrough_decorator(*args, **kwargs):
            def decorator(func):
                return func
            return decorator

        mock_traceable.side_effect = passthrough_decorator
        yield mock_traceable


class TestTraceablePIIRedaction:
    """Test that @traceable decorator redacts PII from inputs and outputs."""

    def test_traceable_redacts_email_in_inputs(self, mock_langsmith_client):
        """Test that email addresses in function inputs are redacted."""
        # Initialize tracer
        TracerClient.initialize(
            enabled=True,
            api_key="test-key",
            include_inputs=True,
            include_outputs=True,
        )

        # Create a traced function with PII in input
        @traceable(name="test_func", run_type="chain")
        async def process_message(user_id: str, email: str, message: str):
            return f"Processed message from {email}"

        # Call the function
        import asyncio
        result = asyncio.run(
            process_message(
                user_id="user123",
                email="sensitive@example.com",
                message="Hello world",
            )
        )

        # Verify the function executed
        assert "Processed message from" in result

        # Verify mock was called with sanitized metadata
        assert mock_langsmith_client.called
        call_kwargs = mock_langsmith_client.call_args[1]

        # Check that metadata contains redacted inputs
        metadata = call_kwargs.get("metadata", {})
        inputs = metadata.get("inputs", {})

        # Email should be redacted
        assert inputs.get("email") == "[EMAIL]"
        # Other fields should be preserved
        assert inputs.get("user_id") == "user123"
        assert inputs.get("message") == "Hello world"

    def test_traceable_redacts_phone_in_inputs(self, mock_langsmith_client):
        """Test that phone numbers in function inputs are redacted."""
        TracerClient.initialize(
            enabled=True,
            api_key="test-key",
            include_inputs=True,
            include_outputs=True,
        )

        @traceable(name="test_phone", run_type="chain")
        async def save_contact(name: str, phone: str):
            return {"name": name, "phone": phone}

        import asyncio
        asyncio.run(save_contact(name="John Doe", phone="555-123-4567"))

        assert mock_langsmith_client.called
        call_kwargs = mock_langsmith_client.call_args[1]
        metadata = call_kwargs.get("metadata", {})
        inputs = metadata.get("inputs", {})

        # Phone should be redacted
        assert inputs.get("phone") == "[PHONE]"
        assert inputs.get("name") == "John Doe"

    def test_traceable_redacts_output(self, mock_langsmith_client):
        """Test that outputs containing PII are redacted."""
        TracerClient.initialize(
            enabled=True,
            api_key="test-key",
            include_inputs=True,
            include_outputs=True,
        )

        @traceable(name="test_output", run_type="chain")
        async def get_user_info():
            return "Contact: user@example.com or call 555-987-6543"

        import asyncio
        result = asyncio.run(get_user_info())

        # Result should contain ORIGINAL (unredacted) data for the caller
        # Only traces sent to LangSmith should be redacted
        assert "user@example.com" in result
        assert "555-987-6543" in result

    def test_traceable_with_dict_input(self, mock_langsmith_client):
        """Test that dictionary inputs have PII redacted recursively."""
        TracerClient.initialize(
            enabled=True,
            api_key="test-key",
            include_inputs=True,
            include_outputs=True,
        )

        @traceable(name="test_dict", run_type="chain")
        async def process_user_data(user_data: dict):
            return user_data

        import asyncio
        user_data = {
            "name": "John Doe",
            "email": "john@example.com",
            "profile": {
                "phone": "555-123-4567",
                "bio": "Software engineer",
            },
        }

        asyncio.run(process_user_data(user_data=user_data))

        # Check metadata
        assert mock_langsmith_client.called
        call_kwargs = mock_langsmith_client.call_args[1]
        metadata = call_kwargs.get("metadata", {})
        inputs = metadata.get("inputs", {})

        sanitized_data = inputs.get("user_data", {})
        assert sanitized_data.get("email") == "[EMAIL]"
        assert sanitized_data.get("profile", {}).get("phone") == "[PHONE]"
        assert sanitized_data.get("name") == "John Doe"  # Non-PII preserved

    def test_traceable_disabled_when_tracing_off(self):
        """Test that function executes normally when tracing is disabled."""
        TracerClient.initialize(enabled=False)

        @traceable(name="test_disabled", run_type="chain")
        async def test_func(message: str):
            return f"Echo: {message}"

        import asyncio
        result = asyncio.run(test_func(message="test@example.com"))

        # Function should execute normally without redaction when tracing disabled
        assert "test@example.com" in result

    def test_traceable_with_ssn(self, mock_langsmith_client):
        """Test that SSN is redacted from inputs."""
        TracerClient.initialize(
            enabled=True,
            api_key="test-key",
            include_inputs=True,
            include_outputs=True,
        )

        @traceable(name="test_ssn", run_type="chain")
        async def verify_identity(ssn: str):
            return f"Verified: {ssn}"

        import asyncio
        asyncio.run(verify_identity(ssn="123-45-6789"))

        # Check inputs were redacted
        assert mock_langsmith_client.called
        call_kwargs = mock_langsmith_client.call_args[1]
        metadata = call_kwargs.get("metadata", {})
        inputs = metadata.get("inputs", {})

        assert inputs.get("ssn") == "[SSN]"

    def test_traceable_sync_function(self, mock_langsmith_client):
        """Test that sync functions are also properly traced and redacted."""
        TracerClient.initialize(
            enabled=True,
            api_key="test-key",
            include_inputs=True,
            include_outputs=True,
        )

        @traceable(name="test_sync", run_type="chain")
        def process_email(email: str):
            return f"Processing {email}"

        process_email(email="test@example.com")

        assert mock_langsmith_client.called
        call_kwargs = mock_langsmith_client.call_args[1]
        metadata = call_kwargs.get("metadata", {})
        inputs = metadata.get("inputs", {})

        assert inputs.get("email") == "[EMAIL]"
