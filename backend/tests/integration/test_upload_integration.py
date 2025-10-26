"""Integration tests for B5 upload and ingestion functionality.

Note: Some tests require a running server, database, and valid JWT token.

Usage:
    # Run unit tests only (file parsers)
    pytest backend/tests/test_upload_integration.py -m "not integration" -v

    # Run all tests (requires server and database)
    pytest backend/tests/test_upload_integration.py -v

    # Run only integration tests
    pytest backend/tests/test_upload_integration.py -m integration -v

Tests marked as @pytest.mark.integration require:
    - Running backend server
    - Valid database connection
    - Properly configured JWT authentication
"""

import hashlib
import uuid

import pytest
from fastapi import status

from backend.app.db.models import Document


@pytest.mark.integration
class TestFileUploadRegistration:
    """Test upload registration endpoint.

    These tests require a running server and valid JWT authentication.
    """

    @pytest.mark.asyncio
    async def test_register_upload_success(self, async_client, mock_auth_header):
        """Test successful file upload registration."""
        request_data = {
            "file_name": "motivation_letter.pdf",
            "storage_path": "user123/motivation_letter.pdf",
            "mime": "application/pdf",
            "size_bytes": 50000,
        }

        response = await async_client.post(
            "/api/upload/register",
            json=request_data,
            headers=mock_auth_header,
        )

        assert response.status_code == status.HTTP_201_CREATED
        data = response.json()
        assert "document_id" in data
        assert data["file_name"] == "motivation_letter.pdf"
        assert data["status"] == "uploaded"

    @pytest.mark.asyncio
    async def test_register_upload_file_size_exceeded(self, async_client, mock_auth_header):
        """Test upload rejection when file size exceeds limit."""
        request_data = {
            "file_name": "large_file.pdf",
            "storage_path": "user123/large_file.pdf",
            "mime": "application/pdf",
            "size_bytes": 10 * 1024 * 1024,  # 10 MB (exceeds default 5 MB limit)
        }

        response = await async_client.post(
            "/api/upload/register",
            json=request_data,
            headers=mock_auth_header,
        )

        assert response.status_code == status.HTTP_413_REQUEST_ENTITY_TOO_LARGE
        assert "exceeds maximum allowed size" in response.json()["detail"]

    @pytest.mark.asyncio
    async def test_register_upload_invalid_mime_type(self, async_client, mock_auth_header):
        """Test upload rejection with invalid MIME type."""
        request_data = {
            "file_name": "document.exe",
            "storage_path": "user123/document.exe",
            "mime": "application/x-msdownload",
            "size_bytes": 1000,
        }

        response = await async_client.post(
            "/api/upload/register",
            json=request_data,
            headers=mock_auth_header,
        )

        # Should be rejected by Pydantic validation
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY

    @pytest.mark.asyncio
    async def test_register_upload_quota_exceeded(self, async_client, mock_auth_header, db_session):
        """Test upload rejection when user quota is exceeded."""
        # Create 5 indexed documents for user (registered plan limit)
        user_id = uuid.UUID("12345678-1234-1234-1234-123456789012")

        for i in range(5):
            doc = Document(
                user_id=user_id,
                file_name=f"letter_{i}.pdf",
                storage_path=f"user/{i}.pdf",
                mime="application/pdf",
                size_bytes=1000,
                sha256=hashlib.sha256(f"file{i}".encode()).hexdigest(),
                status="indexed",
            )
            db_session.add(doc)

        await db_session.commit()

        # Try to upload 6th file
        request_data = {
            "file_name": "letter_6.pdf",
            "storage_path": "user/letter_6.pdf",
            "mime": "application/pdf",
            "size_bytes": 1000,
        }

        response = await async_client.post(
            "/api/upload/register",
            json=request_data,
            headers=mock_auth_header,
        )

        assert response.status_code == status.HTTP_403_FORBIDDEN
        assert "quota exceeded" in response.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_register_upload_duplicate_detection(
        self, async_client, mock_auth_header, db_session
    ):
        """Test duplicate file detection."""
        # Upload first file
        request_data = {
            "file_name": "duplicate.pdf",
            "storage_path": "user/duplicate.pdf",
            "mime": "application/pdf",
            "size_bytes": 1000,
        }

        response1 = await async_client.post(
            "/api/upload/register",
            json=request_data,
            headers=mock_auth_header,
        )
        assert response1.status_code == status.HTTP_201_CREATED
        doc_id_1 = response1.json()["document_id"]

        # Upload same file again
        response2 = await async_client.post(
            "/api/upload/register",
            json=request_data,
            headers=mock_auth_header,
        )
        assert response2.status_code == status.HTTP_201_CREATED
        doc_id_2 = response2.json()["document_id"]

        # Should return same document ID
        assert doc_id_1 == doc_id_2
        assert "duplicate" in response2.json()["message"].lower()


@pytest.mark.integration
class TestDocumentList:
    """Test document listing endpoint.

    These tests require a running server and valid JWT authentication.
    """

    @pytest.mark.asyncio
    async def test_list_documents_empty(self, async_client, mock_auth_header):
        """Test listing documents when user has none."""
        response = await async_client.get(
            "/api/documents",
            headers=mock_auth_header,
        )

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert "documents" in data
        assert isinstance(data["documents"], list)

    @pytest.mark.asyncio
    async def test_list_documents_with_data(self, async_client, mock_auth_header, db_session):
        """Test listing documents with existing data."""
        user_id = uuid.UUID("12345678-1234-1234-1234-123456789012")

        # Create test documents
        for i in range(3):
            doc = Document(
                user_id=user_id,
                file_name=f"letter_{i}.pdf",
                storage_path=f"user/letter_{i}.pdf",
                mime="application/pdf",
                size_bytes=1000 * (i + 1),
                sha256=hashlib.sha256(f"content{i}".encode()).hexdigest(),
                status="indexed" if i < 2 else "uploaded",
            )
            db_session.add(doc)

        await db_session.commit()

        response = await async_client.get(
            "/api/documents",
            headers=mock_auth_header,
        )

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert len(data["documents"]) == 3

        # Check document structure
        for doc in data["documents"]:
            assert "id" in doc
            assert "file_name" in doc
            assert "mime" in doc
            assert "size_bytes" in doc
            assert "status" in doc
            assert "created_at" in doc


@pytest.mark.integration
class TestDocumentDelete:
    """Test document deletion endpoint.

    These tests require a running server and valid JWT authentication.
    """

    @pytest.mark.asyncio
    async def test_delete_document_success(self, async_client, mock_auth_header, db_session, mocker):
        """Test successful document deletion."""
        user_id = uuid.UUID("12345678-1234-1234-1234-123456789012")

        # Create test document
        doc = Document(
            user_id=user_id,
            file_name="letter.pdf",
            storage_path=f"{user_id}/letter.pdf",
            mime="application/pdf",
            size_bytes=1000,
            sha256=hashlib.sha256(b"content").hexdigest(),
            status="indexed",
        )
        db_session.add(doc)
        await db_session.commit()
        doc_id = str(doc.id)

        # Mock storage client delete_file method
        mock_storage = mocker.patch(
            "backend.api.routes.upload.get_supabase_storage_client"
        )
        mock_storage.return_value.delete_file = mocker.Mock()

        response = await async_client.delete(
            f"/api/documents/{doc_id}",
            headers=mock_auth_header,
        )

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["document_id"] == doc_id
        assert "deleted successfully" in data["message"].lower()

        # Verify storage delete was called
        mock_storage.return_value.delete_file.assert_called_once_with(
            "letters", f"{user_id}/letter.pdf", str(user_id)
        )

    @pytest.mark.asyncio
    async def test_delete_document_with_chunks_and_embeddings(
        self, async_client, mock_auth_header, db_session, mocker
    ):
        """Test document deletion cascades to chunks and embeddings."""
        from backend.app.db.models import Chunk, Embedding

        user_id = uuid.UUID("12345678-1234-1234-1234-123456789012")

        # Create document
        doc = Document(
            user_id=user_id,
            file_name="letter.pdf",
            storage_path=f"{user_id}/letter.pdf",
            mime="application/pdf",
            size_bytes=1000,
            sha256=hashlib.sha256(b"content").hexdigest(),
            status="indexed",
        )
        db_session.add(doc)
        await db_session.flush()

        # Create chunks
        chunk1 = Chunk(
            document_id=doc.id,
            user_id=user_id,
            chunk_index=0,
            text="Test chunk 1",
        )
        chunk2 = Chunk(
            document_id=doc.id,
            user_id=user_id,
            chunk_index=1,
            text="Test chunk 2",
        )
        db_session.add_all([chunk1, chunk2])
        await db_session.flush()

        # Create embeddings
        embedding1 = Embedding(
            chunk_id=chunk1.id,
            user_id=user_id,
            embedding=[0.1] * 1536,
        )
        embedding2 = Embedding(
            chunk_id=chunk2.id,
            user_id=user_id,
            embedding=[0.2] * 1536,
        )
        db_session.add_all([embedding1, embedding2])
        await db_session.commit()

        doc_id = str(doc.id)

        # Mock storage client
        mock_storage = mocker.patch(
            "backend.api.routes.upload.get_supabase_storage_client"
        )
        mock_storage.return_value.delete_file = mocker.Mock()

        # Delete document
        response = await async_client.delete(
            f"/api/documents/{doc_id}",
            headers=mock_auth_header,
        )

        assert response.status_code == status.HTTP_200_OK

        # Verify document is deleted
        from sqlalchemy import select

        result = await db_session.execute(select(Document).where(Document.id == doc.id))
        assert result.scalar_one_or_none() is None

        # Verify chunks are deleted (cascade)
        result = await db_session.execute(select(Chunk).where(Chunk.document_id == doc.id))
        assert len(result.scalars().all()) == 0

        # Verify embeddings are deleted (cascade through chunks)
        result = await db_session.execute(
            select(Embedding).where(Embedding.chunk_id.in_([chunk1.id, chunk2.id]))
        )
        assert len(result.scalars().all()) == 0

    @pytest.mark.asyncio
    async def test_delete_document_not_found(self, async_client, mock_auth_header):
        """Test deletion of non-existent document."""
        fake_id = str(uuid.uuid4())

        response = await async_client.delete(
            f"/api/documents/{fake_id}",
            headers=mock_auth_header,
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert "not found" in response.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_delete_document_invalid_uuid(self, async_client, mock_auth_header):
        """Test deletion with invalid UUID format."""
        response = await async_client.delete(
            "/api/documents/invalid-uuid",
            headers=mock_auth_header,
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "invalid" in response.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_delete_document_unauthorized(self, async_client, db_session, mocker):
        """Test deletion without authentication."""
        user_id = uuid.UUID("12345678-1234-1234-1234-123456789012")

        # Create document
        doc = Document(
            user_id=user_id,
            file_name="letter.pdf",
            storage_path=f"{user_id}/letter.pdf",
            mime="application/pdf",
            size_bytes=1000,
            sha256=hashlib.sha256(b"content").hexdigest(),
            status="indexed",
        )
        db_session.add(doc)
        await db_session.commit()

        # No auth header
        response = await async_client.delete(f"/api/documents/{doc.id}")

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    @pytest.mark.asyncio
    async def test_delete_document_storage_failure_logged(
        self, async_client, mock_auth_header, db_session, mocker
    ):
        """Test that storage deletion failure is logged but doesn't fail request."""
        user_id = uuid.UUID("12345678-1234-1234-1234-123456789012")

        # Create document
        doc = Document(
            user_id=user_id,
            file_name="letter.pdf",
            storage_path=f"{user_id}/letter.pdf",
            mime="application/pdf",
            size_bytes=1000,
            sha256=hashlib.sha256(b"content").hexdigest(),
            status="indexed",
        )
        db_session.add(doc)
        await db_session.commit()
        doc_id = str(doc.id)

        # Mock storage client to raise error
        mock_storage = mocker.patch(
            "backend.api.routes.upload.get_supabase_storage_client"
        )
        mock_storage.return_value.delete_file.side_effect = RuntimeError("Storage error")

        # Should still succeed (DB record deleted, storage error logged)
        response = await async_client.delete(
            f"/api/documents/{doc_id}",
            headers=mock_auth_header,
        )

        assert response.status_code == status.HTTP_200_OK

        # Document should be deleted from DB
        from sqlalchemy import select

        result = await db_session.execute(select(Document).where(Document.id == doc.id))
        assert result.scalar_one_or_none() is None


class TestFileParsers:
    """Test file parsing functions."""

    def test_parse_txt_utf8(self):
        """Test parsing UTF-8 text file."""
        from backend.app.workers.file_parsers import parse_txt

        content = (
            "This is a test motivation letter.\n\nI am very interested in this position.".encode(
                "utf-8"
            )
        )
        text = parse_txt(content)

        assert "motivation letter" in text
        assert len(text) > 10

    def test_parse_txt_empty(self):
        """Test parsing empty text file."""
        from backend.app.workers.file_parsers import ParseError, parse_txt

        content = b""

        with pytest.raises(ParseError, match="No text content"):
            parse_txt(content)

    def test_parse_pdf_invalid(self):
        """Test parsing invalid PDF content."""
        from backend.app.workers.file_parsers import ParseError, parse_pdf

        content = b"This is not a valid PDF"

        with pytest.raises(ParseError):
            parse_pdf(content)

    def test_parse_docx_invalid(self):
        """Test parsing invalid DOCX content."""
        from backend.app.workers.file_parsers import ParseError, parse_docx

        content = b"This is not a valid DOCX"

        with pytest.raises(ParseError):
            parse_docx(content)

    def test_parse_file_unsupported_mime(self):
        """Test parsing with unsupported MIME type."""
        from backend.app.workers.file_parsers import ParseError, parse_file

        content = b"test content"

        with pytest.raises(ParseError, match="Unsupported MIME type"):
            parse_file(content, "application/x-unknown")


@pytest.mark.integration
class TestIngestionWorker:
    """Test ingestion worker functionality.

    These tests require database access and may have async issues in test environment.
    """

    @pytest.mark.asyncio
    async def test_get_pending_documents(self, db_session):
        """Test retrieval of pending documents."""
        from backend.app.workers.ingest_worker import IngestionWorker

        # Create test documents
        user_id = uuid.UUID("12345678-1234-1234-1234-123456789012")

        for i, status_val in enumerate(["uploaded", "indexed", "uploaded"]):
            doc = Document(
                user_id=user_id,
                file_name=f"doc_{i}.pdf",
                storage_path=f"user/doc_{i}.pdf",
                mime="application/pdf",
                size_bytes=1000,
                sha256=hashlib.sha256(f"doc{i}".encode()).hexdigest(),
                status=status_val,
            )
            db_session.add(doc)

        await db_session.commit()

        worker = IngestionWorker()
        pending = await worker.get_pending_documents()

        # Should get only 'uploaded' documents
        assert len(pending) == 2
        assert all(doc.status == "uploaded" for doc in pending)

    @pytest.mark.asyncio
    async def test_mark_document_indexed(self, db_session):
        """Test marking document as indexed."""
        from backend.app.workers.ingest_worker import IngestionWorker

        # Create test document
        user_id = uuid.UUID("12345678-1234-1234-1234-123456789012")
        doc = Document(
            user_id=user_id,
            file_name="test.pdf",
            storage_path="user/test.pdf",
            mime="application/pdf",
            size_bytes=1000,
            sha256=hashlib.sha256(b"test").hexdigest(),
            status="uploaded",
        )
        db_session.add(doc)
        await db_session.commit()

        worker = IngestionWorker()
        await worker.mark_document_indexed(doc.id)

        # Refresh document
        await db_session.refresh(doc)
        assert doc.status == "indexed"

    @pytest.mark.asyncio
    async def test_mark_document_failed(self, db_session):
        """Test marking document as failed."""
        from backend.app.workers.ingest_worker import IngestionWorker

        # Create test document
        user_id = uuid.UUID("12345678-1234-1234-1234-123456789012")
        doc = Document(
            user_id=user_id,
            file_name="test.pdf",
            storage_path="user/test.pdf",
            mime="application/pdf",
            size_bytes=1000,
            sha256=hashlib.sha256(b"test").hexdigest(),
            status="uploaded",
        )
        db_session.add(doc)
        await db_session.commit()

        worker = IngestionWorker()
        await worker.mark_document_failed(doc.id)

        # Refresh document
        await db_session.refresh(doc)
        assert doc.status == "failed"


@pytest.fixture
def mock_auth_header():
    """Mock authentication header with JWT token."""
    # Mock JWT token for user
    return {"Authorization": "Bearer mock_jwt_token"}


@pytest.fixture
async def async_client(app):
    """Create async test client."""
    from httpx import ASGITransport, AsyncClient

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        yield client


@pytest.fixture
def app():
    """Create FastAPI test app."""
    from backend.app.main import app

    return app


@pytest.fixture
async def db_session():
    """Create test database session."""
    from backend.persistence.database import get_session

    async with get_session() as session:
        yield session
