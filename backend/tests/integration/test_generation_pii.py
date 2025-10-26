"""Test PII redaction in letter generation traces."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from backend.observability import TracerClient
from backend.security import configure_default_redactor


@pytest.fixture(autouse=True)
def setup_security():
    """Configure security for all tests."""
    configure_default_redactor(
        enabled=True,
        redact_emails=True,
        redact_phones=True,
        redact_ssn=True,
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
    TracerClient.initialize(enabled=False)


class TestGenerationPIIRedaction:
    """Test that job descriptions with PII are redacted in traces."""

    def test_job_description_with_phone_redacted(self, enable_tracing):
        """Test that phone numbers in job descriptions are redacted in traces."""
        from backend.rag.generator import MotivationLetterGenerator
        from backend.observability import trace_operation

        captured_metadata = []

        def capture_traceable(*args, **kwargs):
            captured_metadata.append(kwargs.get("metadata", {}))

            def decorator(func):
                return func

            return decorator

        with patch("backend.observability.tracer.langsmith_traceable", side_effect=capture_traceable):

            # Create a mock LLM provider
            mock_provider = MagicMock()
            mock_response = MagicMock()
            mock_response.content = "Dear Hiring Manager,\n\nI am writing to apply..."
            mock_response.usage = MagicMock()
            mock_response.usage.prompt_tokens = 100
            mock_response.usage.completion_tokens = 200
            mock_provider.generate = AsyncMock(return_value=mock_response)

            # Create generator with mock provider
            generator = MotivationLetterGenerator(
                openai_api_key="test-key",
                embedding_model="text-embedding-3-small",
                chat_model="gpt-4o-mini",
            )
            generator.llm_provider = mock_provider

            # Simulate tracing the generation with PII in job description
            @trace_operation(
                name="test_generation",
                run_type="llm",
                tags=["test"],
            )
            async def test_generate_with_pii(job_desc: str, email: str):
                """Simulate generation with PII."""
                return f"Processed: {job_desc}, {email}"

            import asyncio

            job_description_with_pii = """
            Senior Software Engineer position.
            Contact us at jobs@company.com or call 555-123-4567.
            Located at 123 Main Street, San Francisco.
            """

            asyncio.run(
                test_generate_with_pii(
                    job_desc=job_description_with_pii,
                    email="applicant@example.com",
                )
            )

            # Verify captured metadata has PII redacted
            assert len(captured_metadata) > 0

            for metadata in captured_metadata:
                inputs = metadata.get("inputs", {})

                # Check job_desc was redacted
                job_desc_value = inputs.get("job_desc", "")
                assert "555-123-4567" not in job_desc_value, f"Phone leaked: {job_desc_value}"
                assert "jobs@company.com" not in job_desc_value, f"Email leaked: {job_desc_value}"
                assert "[PHONE]" in job_desc_value or job_desc_value == "[PHONE]"
                assert "[EMAIL]" in job_desc_value or "[EMAIL]" in str(inputs.get("email", ""))

                # Check email param was redacted
                email_value = inputs.get("email", "")
                assert "applicant@example.com" not in email_value
                assert email_value == "[EMAIL]" or "[EMAIL]" in email_value

    def test_retrieved_chunks_with_pii_redacted(self, enable_tracing):
        """Test that retrieved chunks with PII are redacted."""
        from backend.observability import trace_operation

        captured_metadata = []

        def capture_traceable(*args, **kwargs):
            captured_metadata.append(kwargs.get("metadata", {}))

            def decorator(func):
                return func

            return decorator

        with patch("backend.observability.tracer.langsmith_traceable", side_effect=capture_traceable):

            @trace_operation(
                name="test_retrieve",
                run_type="retriever",
                tags=["test"],
            )
            async def test_retrieve_with_pii(chunks: list[str]):
                """Simulate retrieval with PII in chunks."""
                return chunks

            import asyncio

            chunks_with_pii = [
                "Previous experience at XYZ Corp. Contact: john@xyz.com",
                "Worked on project ABC. Phone: 555-999-8888",
                "Skills: Python, React. Email me at dev@email.com",
            ]

            asyncio.run(test_retrieve_with_pii(chunks=chunks_with_pii))

            # Verify no PII in captured metadata
            assert len(captured_metadata) > 0

            for metadata in captured_metadata:
                inputs = metadata.get("inputs", {})
                chunks_value = str(inputs.get("chunks", []))

                # Check all PII was redacted
                assert "john@xyz.com" not in chunks_value
                assert "555-999-8888" not in chunks_value
                assert "dev@email.com" not in chunks_value

                # Should contain redaction markers
                assert "[EMAIL]" in chunks_value
                assert "[PHONE]" in chunks_value

    def test_style_notes_with_personal_info_redacted(self, enable_tracing):
        """Test that style notes with personal info are redacted."""
        from backend.observability import trace_operation

        captured_metadata = []

        def capture_traceable(*args, **kwargs):
            captured_metadata.append(kwargs.get("metadata", {}))

            def decorator(func):
                return func

            return decorator

        with patch("backend.observability.tracer.langsmith_traceable", side_effect=capture_traceable):

            @trace_operation(
                name="test_style_analysis",
                run_type="llm",
                tags=["test"],
            )
            async def test_analyze_style(text: str, user_contact: str):
                """Simulate style analysis with PII."""
                return "Formal tone, professional"

            import asyncio

            text_with_pii = "Contact me at user@example.com for references. My SSN is 123-45-6789."

            asyncio.run(
                test_analyze_style(text=text_with_pii, user_contact="555-777-9999")
            )

            # Verify PII redacted
            assert len(captured_metadata) > 0

            for metadata in captured_metadata:
                inputs = metadata.get("inputs", {})

                text_value = inputs.get("text", "")
                assert "user@example.com" not in text_value
                assert "123-45-6789" not in text_value
                assert "[EMAIL]" in text_value or text_value == "[EMAIL]"
                assert "[SSN]" in text_value or text_value == "[SSN]"

                contact_value = inputs.get("user_contact", "")
                assert "555-777-9999" not in contact_value
                assert contact_value == "[PHONE]" or "[PHONE]" in contact_value
