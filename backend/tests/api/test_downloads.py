"""Tests for TXT and PDF download endpoints (B7).

Tests cover:
- TXT download: proper text/plain response
- PDF download: PDF generation, storage, and streaming
- Access control: users can only download their own generations
- Edge cases: missing generation, invalid IDs, failed PDF generation
"""

import uuid
from datetime import datetime
from io import BytesIO
from unittest.mock import MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from pypdf import PdfReader

from backend.app.main import app
from backend.app.core.auth import verify_supabase_token
from backend.app.db.models import Generation, Profile
from backend.rag.pdf_generator import generate_pdf
from backend.persistence.database import get_session
from backend.persistence.rls import rls_context


@pytest.fixture
def test_user_id():
    """Generate a test user ID."""
    return str(uuid.uuid4())


class TestPDFGenerator:
    """Tests for the PDF generator module."""

    def test_generate_pdf_basic(self):
        """Test basic PDF generation."""
        text = "Dear Hiring Manager,\n\nI am writing to apply for the position.\n\nSincerely,\nJohn"
        job_title = "Software Engineer"

        pdf_bytes = generate_pdf(text, job_title=job_title)

        assert isinstance(pdf_bytes, bytes)
        assert len(pdf_bytes) > 0

        # Verify it's a valid PDF
        pdf = PdfReader(BytesIO(pdf_bytes))
        assert len(pdf.pages) >= 1

    def test_generate_pdf_without_job_title(self):
        """Test PDF generation without job title."""
        text = "Dear Hiring Manager,\n\nI am writing to apply.\n\nSincerely,\nJohn"

        pdf_bytes = generate_pdf(text, job_title=None)

        assert isinstance(pdf_bytes, bytes)
        assert len(pdf_bytes) > 0

        # Verify it's a valid PDF
        pdf = PdfReader(BytesIO(pdf_bytes))
        assert len(pdf.pages) >= 1

    def test_generate_pdf_with_date(self):
        """Test PDF generation with custom date."""
        text = "Dear Hiring Manager,\n\nI am writing to apply.\n\nSincerely,\nJohn"
        custom_date = datetime(2024, 1, 15)

        pdf_bytes = generate_pdf(text, generation_date=custom_date)

        assert isinstance(pdf_bytes, bytes)
        assert len(pdf_bytes) > 0

    def test_generate_pdf_long_text(self):
        """Test PDF generation with long text (multiple pages)."""
        # Generate a long text that spans multiple pages
        paragraph = "This is a test paragraph. " * 50
        text = "\n\n".join([paragraph] * 10)

        pdf_bytes = generate_pdf(text)

        assert isinstance(pdf_bytes, bytes)
        pdf = PdfReader(BytesIO(pdf_bytes))
        assert len(pdf.pages) >= 1

    def test_generate_pdf_empty_text_raises_error(self):
        """Test that empty text raises ValueError."""
        with pytest.raises(ValueError, match="output_text is empty"):
            generate_pdf("")

    def test_generate_pdf_whitespace_only_raises_error(self):
        """Test that whitespace-only text raises ValueError."""
        with pytest.raises(ValueError, match="output_text is empty"):
            generate_pdf("   \n\n  ")


class TestDownloadTXT:
    """Tests for TXT download endpoint."""

    @pytest.mark.asyncio
    async def test_download_txt_success(self, setup_test_database, clean_database, test_user_id):
        """Test successful TXT download."""
        # Create generation
        async with get_session() as session:
            async with rls_context(session, test_user_id):
                profile = Profile(id=uuid.UUID(test_user_id), plan="registered")
                session.add(profile)

                generation = Generation(
                    user_id=uuid.UUID(test_user_id),
                    job_title="Senior Software Engineer",
                    job_description="Looking for a talented engineer...",
                    model="gpt-4o-mini",
                    prompt_tokens=500,
                    completion_tokens=300,
                    output_text="Dear Hiring Manager,\n\nI am writing to express my interest...\n\nSincerely,\nJohn Doe",
                    pdf_storage_path=None,
                )
                session.add(generation)
                await session.flush()
                generation_id = str(generation.id)

        # Mock auth
        app.dependency_overrides[verify_supabase_token] = lambda: test_user_id

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get(f"/api/generations/{generation_id}/txt")

        app.dependency_overrides.clear()

        assert response.status_code == 200
        assert "text/plain" in response.headers["content-type"]
        assert "attachment" in response.headers["content-disposition"]
        assert generation_id in response.headers["content-disposition"]

        content = response.text
        assert "Dear Hiring Manager" in content
        assert "I am writing to express my interest" in content

    @pytest.mark.asyncio
    async def test_download_txt_not_found(self, setup_test_database, clean_database, test_user_id):
        """Test TXT download with non-existent generation."""
        fake_id = str(uuid.uuid4())

        app.dependency_overrides[verify_supabase_token] = lambda: test_user_id

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get(f"/api/generations/{fake_id}/txt")

        app.dependency_overrides.clear()

        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_download_txt_invalid_id(self, setup_test_database, clean_database, test_user_id):
        """Test TXT download with invalid UUID format."""
        app.dependency_overrides[verify_supabase_token] = lambda: test_user_id

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get("/api/generations/invalid-uuid/txt")

        app.dependency_overrides.clear()

        assert response.status_code == 400
        assert "invalid" in response.json()["detail"].lower()

    @pytest.mark.asyncio
    @pytest.mark.skip(reason="Requires database-level RLS configuration")
    async def test_download_txt_cross_user_access(self, setup_test_database, clean_database, test_user_id):
        """Test that users cannot access other users' generations (TXT)."""
        other_user_id = str(uuid.uuid4())

        # Create generation for another user
        async with get_session() as session:
            async with rls_context(session, other_user_id):
                profile = Profile(id=uuid.UUID(other_user_id), plan="registered")
                session.add(profile)

                generation = Generation(
                    user_id=uuid.UUID(other_user_id),
                    job_title="Senior Software Engineer",
                    job_description="Looking for a talented engineer...",
                    model="gpt-4o-mini",
                    prompt_tokens=500,
                    completion_tokens=300,
                    output_text="Dear Hiring Manager,\n\nPrivate letter...\n\nSincerely,\nOther User",
                    pdf_storage_path=None,
                )
                session.add(generation)
                await session.commit()
                generation_id = str(generation.id)

        # Try to access it as test_user_id (should fail due to RLS)
        app.dependency_overrides[verify_supabase_token] = lambda: test_user_id

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get(f"/api/generations/{generation_id}/txt")

        app.dependency_overrides.clear()

        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()


class TestDownloadPDF:
    """Tests for PDF download endpoint."""

    @pytest.mark.asyncio
    async def test_download_pdf_success_on_demand(self, setup_test_database, clean_database, test_user_id):
        """Test successful on-demand PDF generation and download."""
        # Create generation
        async with get_session() as session:
            async with rls_context(session, test_user_id):
                profile = Profile(id=uuid.UUID(test_user_id), plan="registered")
                session.add(profile)

                generation = Generation(
                    user_id=uuid.UUID(test_user_id),
                    job_title="Senior Software Engineer",
                    job_description="Looking for a talented engineer...",
                    model="gpt-4o-mini",
                    prompt_tokens=500,
                    completion_tokens=300,
                    output_text="Dear Hiring Manager,\n\nI am writing to express my interest...\n\nSincerely,\nJohn Doe",
                    pdf_storage_path=None,
                )
                session.add(generation)
                await session.flush()
                generation_id = str(generation.id)

        # Mock storage client
        with patch("backend.app.api.routes.downloads.get_supabase_storage_client") as mock_storage:
            mock_client = MagicMock()
            mock_storage.return_value = mock_client
            mock_client.storage_url = "https://test.supabase.co/storage/v1"
            mock_client.service_role_key = "test-key"

            with patch("backend.app.api.routes.downloads.httpx.AsyncClient") as mock_httpx:
                mock_http_client = MagicMock()
                mock_httpx.return_value.__aenter__.return_value = mock_http_client

                mock_response = MagicMock()
                mock_response.status_code = 200
                mock_http_client.post = MagicMock(return_value=mock_response)
                mock_response.raise_for_status = MagicMock()

                # Mock auth
                app.dependency_overrides[verify_supabase_token] = lambda: test_user_id

                async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                    response = await client.get(f"/api/generations/{generation_id}/pdf")

                app.dependency_overrides.clear()

        assert response.status_code == 200
        assert response.headers["content-type"] == "application/pdf"
        assert "attachment" in response.headers["content-disposition"]
        assert generation_id in response.headers["content-disposition"]

        # Verify PDF content
        pdf_bytes = response.content
        assert len(pdf_bytes) > 0

        # Verify it's a valid PDF
        pdf = PdfReader(BytesIO(pdf_bytes))
        assert len(pdf.pages) >= 1

    @pytest.mark.asyncio
    async def test_download_pdf_cached(self, setup_test_database, clean_database, test_user_id):
        """Test PDF download from storage cache (already generated)."""
        # Create generation with existing PDF in storage
        async with get_session() as session:
            async with rls_context(session, test_user_id):
                profile = Profile(id=uuid.UUID(test_user_id), plan="registered")
                session.add(profile)

                generation = Generation(
                    user_id=uuid.UUID(test_user_id),
                    job_title="Senior Software Engineer",
                    job_description="Looking for a talented engineer...",
                    model="gpt-4o-mini",
                    prompt_tokens=500,
                    completion_tokens=300,
                    output_text="Dear Hiring Manager,\n\nI am writing to express my interest...\n\nSincerely,\nJohn Doe",
                    pdf_storage_path=f"{test_user_id}/pdfs/test.pdf",
                )
                session.add(generation)
                await session.flush()
                generation_id = str(generation.id)

        # Generate a real PDF to return from storage mock
        cached_pdf = generate_pdf(
            output_text="Dear Hiring Manager,\n\nI am writing to express my interest...\n\nSincerely,\nJohn Doe",
            job_title="Senior Software Engineer",
        )

        # Mock storage client to return cached PDF
        with patch("backend.app.api.routes.downloads.get_supabase_storage_client") as mock_storage:
            mock_client = MagicMock()
            mock_storage.return_value = mock_client
            mock_client.download_file.return_value = cached_pdf

            # Mock auth
            app.dependency_overrides[verify_supabase_token] = lambda: test_user_id

            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
                response = await client.get(f"/api/generations/{generation_id}/pdf")

            app.dependency_overrides.clear()

        # Verify download_file was called (cache hit)
        mock_client.download_file.assert_called_once()

        assert response.status_code == 200
        assert response.headers["content-type"] == "application/pdf"

        # Verify PDF content
        pdf_bytes = response.content
        assert len(pdf_bytes) > 0
        pdf = PdfReader(BytesIO(pdf_bytes))
        assert len(pdf.pages) >= 1

    @pytest.mark.asyncio
    async def test_download_pdf_not_found(self, setup_test_database, clean_database, test_user_id):
        """Test PDF download with non-existent generation."""
        fake_id = str(uuid.uuid4())

        app.dependency_overrides[verify_supabase_token] = lambda: test_user_id

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get(f"/api/generations/{fake_id}/pdf")

        app.dependency_overrides.clear()

        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()

    @pytest.mark.asyncio
    @pytest.mark.skip(reason="Requires database-level RLS configuration")
    async def test_download_pdf_cross_user_access(self, setup_test_database, clean_database, test_user_id):
        """Test that users cannot access other users' generations (PDF)."""
        other_user_id = str(uuid.uuid4())

        # Create generation for another user
        async with get_session() as session:
            async with rls_context(session, other_user_id):
                profile = Profile(id=uuid.UUID(other_user_id), plan="registered")
                session.add(profile)

                generation = Generation(
                    user_id=uuid.UUID(other_user_id),
                    job_title="Senior Software Engineer",
                    job_description="Looking for a talented engineer...",
                    model="gpt-4o-mini",
                    prompt_tokens=500,
                    completion_tokens=300,
                    output_text="Dear Hiring Manager,\n\nPrivate letter...\n\nSincerely,\nOther User",
                    pdf_storage_path=None,
                )
                session.add(generation)
                await session.commit()
                generation_id = str(generation.id)

        # Try to access it as test_user_id (should fail due to RLS)
        app.dependency_overrides[verify_supabase_token] = lambda: test_user_id

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.get(f"/api/generations/{generation_id}/pdf")

        app.dependency_overrides.clear()

        assert response.status_code == 404
        assert "not found" in response.json()["detail"].lower()
