"""Simple tests for usage calculations - for B4 verification."""

import uuid

import pytest
from httpx import ASGITransport, AsyncClient

from backend.app.main import app
from backend.app.core.auth import verify_supabase_token
from backend.app.db.models import Document, Generation, Profile
from backend.persistence.database import get_session


@pytest.fixture
def test_user_id():
    """Generate a test user ID."""
    return str(uuid.uuid4())


@pytest.mark.asyncio
async def test_usage_endpoint_with_new_user(setup_test_database, clean_database, test_user_id):
    """Test /api/usage creates default profile for new users."""
    # Override authentication
    app.dependency_overrides[verify_supabase_token] = lambda: test_user_id

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/usage", headers={"Authorization": "Bearer test-token"})

    # Cleanup
    app.dependency_overrides.clear()

    # Assertions
    assert response.status_code == 200
    data = response.json()

    assert data["plan"] == "registered"
    assert data["file_cap"] == 5
    assert data["files_used"] == 0
    assert data["generation_cap"] == 3
    assert data["generation_cap_type"] == "lifetime"
    assert data["generations_used"] == 0

    # Verify profile was created in database
    async with get_session() as session:
        from sqlalchemy import select

        result = await session.execute(select(Profile).where(Profile.id == uuid.UUID(test_user_id)))
        profile = result.scalar_one_or_none()
        assert profile is not None
        assert profile.plan == "registered"


@pytest.mark.asyncio
async def test_usage_counts_indexed_documents_only(
    setup_test_database, clean_database, test_user_id
):
    """Test that only indexed documents are counted in files_used."""
    # Create profile
    async with get_session() as session:
        profile = Profile(id=uuid.UUID(test_user_id), plan="registered")
        session.add(profile)
        await session.flush()

        # Create 2 indexed, 1 uploaded, 1 failed
        for status in ["indexed", "indexed", "uploaded", "failed"]:
            doc = Document(
                user_id=uuid.UUID(test_user_id),
                file_name="test.pdf",
                storage_path="/test/path.pdf",
                mime="application/pdf",
                size_bytes=1024,
                sha256=f"sha-{status}",
                status=status,
            )
            session.add(doc)
        await session.commit()

    # Make request
    app.dependency_overrides[verify_supabase_token] = lambda: test_user_id
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/usage", headers={"Authorization": "Bearer test-token"})
    app.dependency_overrides.clear()

    # Check
    assert response.status_code == 200
    data = response.json()
    assert data["files_used"] == 2  # Only indexed


@pytest.mark.asyncio
async def test_usage_lifetime_generations(setup_test_database, clean_database, test_user_id):
    """Test lifetime generation counting for registered plan."""
    # Create profile
    async with get_session() as session:
        profile = Profile(id=uuid.UUID(test_user_id), plan="registered")
        session.add(profile)
        await session.flush()

        # Create 2 generations
        for _ in range(2):
            gen = Generation(
                user_id=uuid.UUID(test_user_id),
                job_description="Test",
                model="gpt-4o-mini",
                output_text="Output",
            )
            session.add(gen)
        await session.commit()

    # Make request
    app.dependency_overrides[verify_supabase_token] = lambda: test_user_id
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/api/usage", headers={"Authorization": "Bearer test-token"})
    app.dependency_overrides.clear()

    # Check
    assert response.status_code == 200
    data = response.json()
    assert data["plan"] == "registered"
    assert data["generations_used"] == 2
    assert data["generation_cap_type"] == "lifetime"
