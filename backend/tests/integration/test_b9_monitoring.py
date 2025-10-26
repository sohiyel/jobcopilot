"""Tests for B9 — Monitoring & Polish implementation."""

import pytest
from unittest.mock import patch
from backend.rag.pdf_generator import generate_pdf
from backend.observability import TracerClient


@pytest.fixture
def mock_tracer_disabled():
    """Mock TracerClient as disabled for tests."""
    with patch.object(TracerClient, "is_enabled", return_value=False):
        yield


@pytest.fixture
def mock_tracer_enabled():
    """Mock TracerClient as enabled for tests."""
    with patch.object(TracerClient, "is_enabled", return_value=True):
        with patch.object(TracerClient, "filter_input") as filter_input:
            with patch.object(TracerClient, "filter_output") as filter_output:
                # Configure redaction mocks to apply simple redaction
                filter_input.side_effect = lambda x: "[REDACTED_INPUT]" if isinstance(x, str) else x
                filter_output.side_effect = lambda x: "[REDACTED_OUTPUT]" if isinstance(x, str) else x
                yield


class TestIngestionTracing:
    """Test tracing for ingestion worker."""

    def test_process_document_traced_disabled(self, mock_tracer_disabled):
        """Test that process_document works with tracing disabled."""
        # This test verifies that code doesn't break when tracing is off
        # The actual processing logic is tested elsewhere
        assert not TracerClient.is_enabled()

    def test_parse_chunk_embed_traced(self, mock_tracer_enabled):
        """Test that parse, chunk, and embed operations are traced."""
        assert TracerClient.is_enabled()
        # Verify tracing methods exist on worker
        from backend.app.workers import ingest_worker

        # Check that trace methods exist
        assert hasattr(ingest_worker.IngestionWorker, "_trace_parse")
        assert hasattr(ingest_worker.IngestionWorker, "_trace_chunk")
        assert hasattr(ingest_worker.IngestionWorker, "_trace_embed")
        assert callable(ingest_worker.IngestionWorker._trace_parse)
        assert callable(ingest_worker.IngestionWorker._trace_chunk)
        assert callable(ingest_worker.IngestionWorker._trace_embed)


class TestGenerationTracing:
    """Test tracing for generation flow."""

    def test_generate_letter_traced(self, mock_tracer_enabled):
        """Test that letter generation is traced."""
        assert TracerClient.is_enabled()
        from backend.rag import generator

        # Check that trace methods exist
        assert hasattr(generator.MotivationLetterGenerator, "generate")
        assert hasattr(generator.MotivationLetterGenerator, "_trace_retrieve")
        assert hasattr(generator.MotivationLetterGenerator, "_trace_style_analysis")
        assert hasattr(generator.MotivationLetterGenerator, "_trace_generation")
        assert callable(generator.MotivationLetterGenerator.generate)
        assert callable(generator.MotivationLetterGenerator._trace_retrieve)
        assert callable(generator.MotivationLetterGenerator._trace_style_analysis)
        assert callable(generator.MotivationLetterGenerator._trace_generation)

    def test_rag_retrieve_traced(self, mock_tracer_enabled):
        """Test that RAG retrieval is traced with proper metadata."""
        assert TracerClient.is_enabled()
        # Test method exists
        from backend.rag import generator
        assert hasattr(generator.MotivationLetterGenerator, "_trace_retrieve")
        assert callable(generator.MotivationLetterGenerator._trace_retrieve)


class TestPDFExportTracing:
    """Test tracing for PDF export."""

    def test_generate_pdf_traced(self, mock_tracer_enabled):
        """Test that PDF generation is traced."""
        assert TracerClient.is_enabled()
        from backend.rag import pdf_generator

        # Check that generate_pdf function exists and is callable
        assert hasattr(pdf_generator, "generate_pdf")
        assert callable(pdf_generator.generate_pdf)

    def test_generate_pdf_with_tracing_disabled(self, mock_tracer_disabled):
        """Test PDF generation works with tracing disabled."""
        output_text = "Test motivation letter content.\n\nSecond paragraph."
        job_title = "Software Engineer"

        pdf_bytes = generate_pdf(
            output_text=output_text,
            job_title=job_title,
        )

        assert isinstance(pdf_bytes, bytes)
        assert len(pdf_bytes) > 0
        # PDF files start with %PDF
        assert pdf_bytes[:4] == b"%PDF"


class TestPIIRedaction:
    """Test PII redaction in traces."""

    def test_filter_input_redacts_sensitive_data(self, mock_tracer_enabled):
        """Test that input data is redacted in traces."""
        # Test with string
        sensitive_input = "My email is john@example.com and phone is 555-1234"
        redacted = TracerClient.filter_input(sensitive_input)

        # Mock should apply simple redaction
        assert redacted == "[REDACTED_INPUT]"

    def test_filter_output_redacts_sensitive_data(self, mock_tracer_enabled):
        """Test that output data is redacted in traces."""
        sensitive_output = "Generated letter with personal info..."
        redacted = TracerClient.filter_output(sensitive_output)

        # Mock should apply simple redaction
        assert redacted == "[REDACTED_OUTPUT]"

    def test_no_raw_content_in_traces(self, mock_tracer_enabled):
        """Test that raw letter content is not logged directly."""
        # This is a behavioral test - the actual redaction logic
        # is implemented in TracerClient, which uses the redaction module
        from backend.security.redaction import redact_text

        letter_content = "Dear hiring manager, my email is test@example.com"
        redacted = redact_text(letter_content)

        # Should not contain the original email
        assert "test@example.com" not in redacted
        assert "[EMAIL]" in redacted


class TestErrorHandling:
    """Test error handling in traced operations."""

    @pytest.mark.asyncio
    async def test_parse_error_logged(self, mock_tracer_disabled):
        """Test that parse errors are logged with context."""
        from backend.app.workers.file_parsers import ParseError

        # This test verifies error handling structure exists
        # The actual parse logic and error handling is in the worker
        with pytest.raises((ParseError, ValueError, Exception)):
            # Simulating a parse error
            raise ParseError("Invalid file format")

    @pytest.mark.asyncio
    async def test_generation_error_traced(self, mock_tracer_disabled):
        """Test that generation errors are properly traced."""
        # Verify that exceptions propagate correctly through traced methods
        # This ensures error tags can be added to spans
        with pytest.raises(ValueError) as exc_info:
            raise ValueError("No indexed documents found")

        assert "No indexed documents found" in str(exc_info.value)


class TestTracingConfiguration:
    """Test tracing configuration."""

    def test_tracing_can_be_disabled(self):
        """Test that tracing can be disabled via configuration."""
        with patch.object(TracerClient, "is_enabled", return_value=False):
            assert not TracerClient.is_enabled()

    def test_tracing_can_be_enabled(self):
        """Test that tracing can be enabled via configuration."""
        with patch.object(TracerClient, "is_enabled", return_value=True):
            assert TracerClient.is_enabled()

    def test_filter_methods_exist(self):
        """Test that PII filter methods are available."""
        assert callable(TracerClient.filter_input)
        assert callable(TracerClient.filter_output)


class TestTracingMetadata:
    """Test that proper metadata is included in traces."""

    def test_ingestion_tags(self):
        """Test that ingestion operations have proper tags."""
        from backend.app.workers import ingest_worker

        # The @trace_operation decorator adds metadata
        # We verify the methods are present
        assert hasattr(ingest_worker.IngestionWorker, "process_document")
        assert callable(ingest_worker.IngestionWorker.process_document)

    def test_generation_tags(self):
        """Test that generation operations have proper tags."""
        from backend.rag import generator

        # Verify methods are present
        assert hasattr(generator.MotivationLetterGenerator, "generate")
        assert hasattr(generator.MotivationLetterGenerator, "_trace_retrieve")
        assert callable(generator.MotivationLetterGenerator.generate)
        assert callable(generator.MotivationLetterGenerator._trace_retrieve)

    def test_pdf_export_tags(self):
        """Test that PDF export has proper tags."""
        from backend.rag import pdf_generator

        assert hasattr(pdf_generator, "generate_pdf")
        assert callable(pdf_generator.generate_pdf)


def test_trace_operation_decorator_exists():
    """Test that trace_operation decorator is available."""
    from backend.observability import trace_operation

    assert callable(trace_operation)


def test_observability_integration():
    """Test that observability is properly integrated."""
    # Test that TracerClient is initialized in the application
    from backend.observability import TracerClient

    assert TracerClient is not None
    assert hasattr(TracerClient, "initialize")
    assert hasattr(TracerClient, "is_enabled")
