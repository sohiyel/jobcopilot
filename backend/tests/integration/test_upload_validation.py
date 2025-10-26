"""Tests for upload validation endpoint."""

import uuid

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from backend.app.main import app
from backend.app.core.auth import verify_supabase_token
from backend.app.core.config import JobCopilotConfig


# Test user ID for mocking authentication
TEST_USER_ID = str(uuid.uuid4())


@pytest_asyncio.fixture
async def client(setup_test_database, clean_database):
    """Create an async HTTP client for testing with mocked authentication."""
    # Mock authentication to bypass JWT verification
    app.dependency_overrides[verify_supabase_token] = lambda: TEST_USER_ID

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as c:
        yield c

    # Cleanup
    app.dependency_overrides.clear()


@pytest.fixture
def test_config():
    """Create a test configuration."""
    return JobCopilotConfig(
        plans={
            "registered": {
                "file_cap": 5,
                "generation_cap_type": "lifetime",
                "generation_cap": 3,
                "rpm": 0,
            },
            "subscribed": {
                "file_cap": 10,
                "generation_cap_type": "monthly",
                "generation_cap": 30,
                "rpm": 0,
            },
            "premium": {
                "file_cap": 20,
                "generation_cap_type": "none",
                "generation_cap": None,
                "rpm": 1,
            },
        },
        uploads={
            "max_upload_mb": 5,
            "allowed_mime": [
                "application/pdf",
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                "text/plain",
            ],
        },
        rag={"chunk_size": 800, "chunk_overlap": 120, "top_k": 12},
        models={"embed": "text-embedding-3-small", "chat": "gpt-4o-mini"},
    )


@pytest.mark.asyncio
async def test_register_upload_valid_pdf(client: AsyncClient):
    """Test registering a valid PDF upload."""
    response = await client.post(
        "/api/upload/register",
        headers={"Authorization": "Bearer test-token"},
        json={
            "file_name": "resume.pdf",
            "storage_path": f"{TEST_USER_ID}/resume.pdf",
            "mime": "application/pdf",
            "size_bytes": 1024 * 1024,  # 1MB
        },
    )

    assert response.status_code == 201
    data = response.json()
    assert data["file_name"] == "resume.pdf"
    assert data["status"] == "uploaded"
    assert "document_id" in data


@pytest.mark.asyncio
async def test_register_upload_valid_docx(client: AsyncClient):
    """Test registering a valid DOCX upload."""
    response = await client.post(
        "/api/upload/register",
        headers={"Authorization": "Bearer test-token"},
        json={
            "file_name": "cover_letter.docx",
            "storage_path": f"{TEST_USER_ID}/cover_letter.docx",
            "mime": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "size_bytes": 512 * 1024,  # 512KB
        },
    )

    assert response.status_code == 201
    data = response.json()
    assert data["file_name"] == "cover_letter.docx"
    assert data["status"] == "uploaded"


@pytest.mark.asyncio
async def test_register_upload_valid_txt(client: AsyncClient):
    """Test registering a valid TXT upload."""
    response = await client.post(
        "/api/upload/register",
        headers={"Authorization": "Bearer test-token"},
        json={
            "file_name": "motivation.txt",
            "storage_path": f"{TEST_USER_ID}/motivation.txt",
            "mime": "text/plain",
            "size_bytes": 10 * 1024,  # 10KB
        },
    )

    assert response.status_code == 201
    data = response.json()
    assert data["file_name"] == "motivation.txt"
    assert data["status"] == "uploaded"


@pytest.mark.asyncio
async def test_register_upload_file_too_large(client: AsyncClient):
    """Test that files exceeding size limit are rejected."""
    # 6MB file when limit is 5MB
    response = await client.post(
        "/api/upload/register",
        headers={"Authorization": "Bearer test-token"},
        json={
            "file_name": "large_file.pdf",
            "storage_path": f"{TEST_USER_ID}/large_file.pdf",
            "mime": "application/pdf",
            "size_bytes": 6 * 1024 * 1024,  # 6MB
        },
    )

    assert response.status_code == 413  # Request Entity Too Large
    data = response.json()
    assert "exceeds maximum allowed size" in data["detail"]


@pytest.mark.asyncio
async def test_register_upload_invalid_mime_type(client: AsyncClient):
    """Test that invalid MIME types are rejected."""
    response = await client.post(
        "/api/upload/register",
        headers={"Authorization": "Bearer test-token"},
        json={
            "file_name": "image.jpg",
            "storage_path": f"{TEST_USER_ID}/image.jpg",
            "mime": "image/jpeg",  # Not allowed
            "size_bytes": 1024,
        },
    )

    assert response.status_code == 422  # Unprocessable Entity (Pydantic validation)
    data = response.json()
    assert "detail" in data


@pytest.mark.asyncio
async def test_register_upload_invalid_extension(client: AsyncClient):
    """Test that invalid file extensions are rejected."""
    response = await client.post(
        "/api/upload/register",
        headers={"Authorization": "Bearer test-token"},
        json={
            "file_name": "script.py",  # Not allowed extension
            "storage_path": f"{TEST_USER_ID}/script.py",
            "mime": "text/plain",
            "size_bytes": 1024,
        },
    )

    assert response.status_code == 422  # Unprocessable Entity (Pydantic validation)
    data = response.json()
    assert "detail" in data


@pytest.mark.asyncio
async def test_register_upload_missing_fields(client: AsyncClient):
    """Test that missing required fields are rejected."""
    response = await client.post(
        "/api/upload/register",
        headers={"Authorization": "Bearer test-token"},
        json={
            "file_name": "test.pdf",
            # Missing storage_path, mime, size_bytes
        },
    )

    assert response.status_code == 422  # Unprocessable Entity
    data = response.json()
    assert "detail" in data


@pytest.mark.asyncio
async def test_register_upload_zero_size(client: AsyncClient):
    """Test that zero-size files are rejected."""
    response = await client.post(
        "/api/upload/register",
        headers={"Authorization": "Bearer test-token"},
        json={
            "file_name": "empty.pdf",
            "storage_path": f"{TEST_USER_ID}/empty.pdf",
            "mime": "application/pdf",
            "size_bytes": 0,  # Invalid: must be positive
        },
    )

    assert response.status_code == 422  # Unprocessable Entity
    data = response.json()
    assert "detail" in data


@pytest.mark.asyncio
async def test_register_upload_negative_size(client: AsyncClient):
    """Test that negative file sizes are rejected."""
    response = await client.post(
        "/api/upload/register",
        headers={"Authorization": "Bearer test-token"},
        json={
            "file_name": "test.pdf",
            "storage_path": f"{TEST_USER_ID}/test.pdf",
            "mime": "application/pdf",
            "size_bytes": -100,  # Invalid
        },
    )

    assert response.status_code == 422  # Unprocessable Entity


@pytest.mark.asyncio
async def test_list_documents(client: AsyncClient):
    """Test listing documents endpoint."""
    response = await client.get("/api/documents", headers={"Authorization": "Bearer test-token"})

    assert response.status_code == 200
    data = response.json()
    assert "documents" in data
    assert isinstance(data["documents"], list)
    # Currently returns empty list for new user
    assert len(data["documents"]) == 0


@pytest.mark.asyncio
async def test_get_usage(setup_test_database, clean_database):
    """Test get usage endpoint returns data for new user."""
    from backend.app.core.auth import verify_supabase_token
    from httpx import ASGITransport, AsyncClient
    import uuid

    test_user_id = str(uuid.uuid4())

    # Override authentication
    app.dependency_overrides[verify_supabase_token] = lambda: test_user_id

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/usage", headers={"Authorization": "Bearer test-token"})

    # Cleanup
    app.dependency_overrides.clear()

    assert response.status_code == 200
    data = response.json()
    assert "plan" in data
    assert "file_cap" in data
    assert "files_used" in data
    assert "generation_cap" in data
    assert "generation_cap_type" in data
    assert "generations_used" in data
    # Default values for registered plan (new user)
    assert data["plan"] == "registered"
    assert data["file_cap"] == 5
    assert data["files_used"] == 0


@pytest.mark.asyncio
async def test_path_traversal_attack_storage_path(client: AsyncClient):
    """Test that path traversal in storage_path is blocked."""
    response = await client.post(
        "/api/upload/register",
        headers={"Authorization": "Bearer test-token"},
        json={
            "file_name": "test.pdf",
            "storage_path": "../../../etc/passwd",
            "mime": "application/pdf",
            "size_bytes": 1024,
        },
    )

    assert response.status_code == 422
    data = response.json()
    assert "detail" in data


@pytest.mark.asyncio
async def test_path_traversal_attack_file_name(client: AsyncClient):
    """Test that path traversal in file_name is blocked."""
    response = await client.post(
        "/api/upload/register",
        headers={"Authorization": "Bearer test-token"},
        json={
            "file_name": "../../../evil.pdf",
            "storage_path": f"{TEST_USER_ID}/file.pdf",
            "mime": "application/pdf",
            "size_bytes": 1024,
        },
    )

    assert response.status_code == 422
    data = response.json()
    assert "detail" in data
