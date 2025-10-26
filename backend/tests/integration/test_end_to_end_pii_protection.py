"""End-to-end test to verify PII protection in LangSmith traces.

This test simulates a complete tracing workflow and verifies that no PII
reaches LangSmith at any level of the application.
"""

import pytest
from unittest.mock import patch

from backend.observability import TracerClient, traceable
from backend.security import configure_default_redactor


@pytest.fixture(autouse=True)
def setup_security():
    """Configure security for all tests."""
    configure_default_redactor(
        enabled=True,
        redact_emails=True,
        redact_phones=True,
        redact_ssn=True,
        redact_api_keys=True,
    )


@pytest.fixture
def enable_tracing():
    """Enable tracing for tests."""
    TracerClient.initialize(
        enabled=True,
        api_key="test-api-key",
        include_inputs=True,
        include_outputs=True,
    )
    yield
    # Reset after test
    TracerClient.initialize(enabled=False)


class TestEndToEndPIIProtection:
    """Test complete PII protection across the tracing pipeline."""

    def test_no_pii_leaked_in_chat_workflow(self, enable_tracing):
        """Simulate a chat request with PII and verify it's all redacted."""

        # Track all calls to LangSmith's traceable decorator
        captured_metadata = []

        def capture_traceable(*args, **kwargs):
            """Capture metadata passed to LangSmith."""
            captured_metadata.append(kwargs.get("metadata", {}))

            def decorator(func):
                return func

            return decorator

        with patch("backend.observability.tracer.langsmith_traceable", side_effect=capture_traceable):

            @traceable(name="chat_handler", run_type="chain")
            async def handle_chat(session_id: str, message: str, user_email: str):
                """Simulated chat handler with PII."""
                return {
                    "response": f"Hello {user_email}, your message was: {message}",
                    "contact": "555-123-4567",
                }

            import asyncio

            result = asyncio.run(
                handle_chat(
                    session_id="session-123",
                    message="What's my email?",
                    user_email="alice@example.com",
                )
            )

            # Result should contain ORIGINAL (unredacted) data for the caller
            # Only traces sent to LangSmith should be redacted
            assert "alice@example.com" in result["response"]
            assert "555-123-4567" in result["contact"]

            # Verify captured metadata has no PII
            assert len(captured_metadata) > 0
            for metadata in captured_metadata:
                metadata_str = str(metadata)
                # Check no email leaked
                assert "alice@example.com" not in metadata_str
                # Should have redaction marker instead
                if "user_email" in str(metadata.get("inputs", {})):
                    inputs = metadata.get("inputs", {})
                    assert inputs.get("user_email") == "[EMAIL]"

    def test_nested_traced_functions_redact_pii(self, enable_tracing):
        """Test that nested traced functions all apply PII redaction."""
        captured_calls = []

        def capture_traceable(*args, **kwargs):
            captured_calls.append(kwargs)

            def decorator(func):
                return func

            return decorator

        with patch("backend.observability.tracer.langsmith_traceable", side_effect=capture_traceable):

            @traceable(name="outer_function", run_type="chain")
            async def outer(user_data: dict):
                inner_result = await inner(user_data["email"])
                return f"Processed: {inner_result}"

            @traceable(name="inner_function", run_type="chain")
            async def inner(email: str):
                return f"Email validated: {email}"

            import asyncio

            user_data = {"name": "Bob", "email": "bob@secret.com", "phone": "555-999-8888"}

            result = asyncio.run(outer(user_data=user_data))

            # Output should contain ORIGINAL (unredacted) data for the caller
            # Only traces sent to LangSmith should be redacted
            assert "bob@secret.com" in result

            # Check all captured calls have PII redacted
            assert len(captured_calls) >= 2  # At least outer and inner

            for call_kwargs in captured_calls:
                metadata = call_kwargs.get("metadata", {})
                inputs = metadata.get("inputs", {})

                # Check no raw email in any input
                inputs_str = str(inputs)
                assert "bob@secret.com" not in inputs_str
                assert "555-999-8888" not in inputs_str

    def test_real_world_rag_scenario(self, enable_tracing):
        """Test a realistic RAG retrieval scenario with user queries containing PII."""
        captured_metadata = []

        def capture_traceable(*args, **kwargs):
            captured_metadata.append(kwargs.get("metadata", {}))

            def decorator(func):
                return func

            return decorator

        with patch("backend.observability.tracer.langsmith_traceable", side_effect=capture_traceable):

            @traceable(name="rag_retrieve", run_type="retriever")
            async def retrieve_context(query: str, user_id: str):
                """Simulate RAG retrieval with PII in query."""
                # Simulate retrieval returning docs with PII
                return [
                    {"text": "Found document mentioning email@example.com", "score": 0.95},
                    {"text": "Another doc with phone 555-111-2222", "score": 0.87},
                ]

            import asyncio

            # User asks a question with their email
            asyncio.run(
                retrieve_context(
                    query="My email is john.doe@company.com, can you find my documents?",
                    user_id="user-456",
                )
            )

            # Verify metadata sent to LangSmith has no PII in inputs
            # Note: Output redaction happens inside langsmith_traceable wrapper,
            # but since we're mocking it, we can't test that here. The key is
            # that inputs are sanitized before being passed to LangSmith.
            assert len(captured_metadata) > 0
            for metadata in captured_metadata:
                inputs = metadata.get("inputs", {})
                query_value = inputs.get("query", "")

                # Original email in query should be redacted
                assert "john.doe@company.com" not in str(query_value)
                assert "[EMAIL]" in str(query_value) or query_value == "[EMAIL]"

    def test_pii_patterns_comprehensive_coverage(self, enable_tracing):
        """Test that all common PII patterns are caught."""
        captured_metadata = []

        def capture_traceable(*args, **kwargs):
            captured_metadata.append(kwargs.get("metadata", {}))

            def decorator(func):
                return func

            return decorator

        with patch("backend.observability.tracer.langsmith_traceable", side_effect=capture_traceable):

            @traceable(name="test_all_pii", run_type="chain")
            async def process_sensitive_data(data: dict):
                return data

            import asyncio

            sensitive_data = {
                "email": "test@example.com",
                "phone": "555-867-5309",
                "ssn": "123-45-6789",
                "message": "Call me at 555-123-4567 or email user@test.com",
                "credit_card": "4532-1234-5678-9010",
            }

            result = asyncio.run(process_sensitive_data(data=sensitive_data))

            # Result should contain ORIGINAL (unredacted) data for the caller
            # Only traces sent to LangSmith should be redacted
            assert result["email"] == "test@example.com"
            assert result["phone"] == "555-867-5309"
            assert result["ssn"] == "123-45-6789"
            assert "555-123-4567" in result["message"]
            assert "user@test.com" in result["message"]
            assert "4532-1234-5678-9010" in str(result)

            # Verify no PII in captured metadata
            for metadata in captured_metadata:
                inputs = metadata.get("inputs", {})
                data_str = str(inputs.get("data", {}))

                # None of the original PII should be present
                assert "test@example.com" not in data_str
                assert "555-867-5309" not in data_str
                assert "123-45-6789" not in data_str
                assert "user@test.com" not in data_str

    def test_tracing_disabled_preserves_pii(self):
        """When tracing is disabled, PII should NOT be redacted in function results."""
        # Disable tracing
        TracerClient.initialize(enabled=False)

        @traceable(name="test_disabled", run_type="chain")
        async def get_user_email():
            return "user@example.com"

        import asyncio

        result = asyncio.run(get_user_email())

        # When tracing disabled, original value should be preserved
        assert result == "user@example.com"
        assert "[EMAIL]" not in result
