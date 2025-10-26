"""Tests for /api/usage endpoint with authentication and usage calculations.

This test suite verifies:
- JWT authentication is required
- Usage calculations work correctly for all plan types (registered, subscribed, premium)
- File counting (only indexed documents)
- Generation counting (lifetime, monthly, none)
- Profile creation for new users
"""

import uuid
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from backend.app.main import app
from backend.app.db.models import Document, Generation, Profile
from backend.persistence.database import get_session


@pytest.fixture
def client():
    """Create test client."""
    return TestClient(app)


@pytest.fixture
def mock_jwt_secret(monkeypatch):
    """Mock Supabase JWT secret."""
    monkeypatch.setenv("SUPABASE_JWT_SECRET", "test-secret-key-minimum-32-characters-long")


@pytest.fixture
def valid_token():
    """Create a valid JWT token for testing.

    In production, this would be a real Supabase JWT.
    For testing, we'll use a simple mock token.
    """
    # This is a mock token - in real tests, you'd generate a proper JWT
    # For now, we'll mock the verify_supabase_token dependency
    return "Bearer mock-valid-token"


@pytest.fixture
def test_user_id():
    """Generate a test user ID."""
    return str(uuid.uuid4())


class TestUsageEndpointAuthentication:
    """Test authentication requirements for /api/usage endpoint."""

    def test_usage_requires_authentication(self, client):
        """Test that /api/usage requires authentication."""
        response = client.get("/api/usage")
        assert response.status_code == 403  # FastAPI returns 403 for missing auth

    def test_usage_with_invalid_token(self, client, mock_jwt_secret):
        """Test /api/usage with invalid token."""
        response = client.get("/api/usage", headers={"Authorization": "Bearer invalid-token"})
        # Should get 401 for invalid token
        assert response.status_code == 401


@pytest.mark.asyncio
class TestUsageCalculations:
    """Test usage calculations for different plan types."""

    @pytest.fixture(autouse=True)
    async def setup(self, setup_test_database, clean_database):
        """Set up test database for each test."""
        pass

    async def create_test_profile(self, user_id: str, plan: str):
        """Helper to create a test profile."""
        async with get_session() as session:
            profile = Profile(id=uuid.UUID(user_id), plan=plan)
            session.add(profile)
            await session.commit()
            return profile

    async def create_test_document(
        self, user_id: str, status: str = "indexed", created_at: datetime | None = None
    ):
        """Helper to create a test document."""
        async with get_session() as session:
            doc = Document(
                user_id=uuid.UUID(user_id),
                file_name="test.pdf",
                storage_path="/test/path.pdf",
                mime="application/pdf",
                size_bytes=1024,
                sha256="abc123",
                status=status,
                created_at=created_at or datetime.utcnow(),
            )
            session.add(doc)
            await session.commit()
            return doc

    async def create_test_generation(self, user_id: str, created_at: datetime | None = None):
        """Helper to create a test generation."""
        async with get_session() as session:
            gen = Generation(
                user_id=uuid.UUID(user_id),
                job_description="Test job description",
                model="gpt-4o-mini",
                output_text="Test output",
                created_at=created_at or datetime.utcnow(),
            )
            session.add(gen)
            await session.commit()
            return gen

    async def test_registered_plan_usage(self, test_user_id):
        """Test usage calculations for registered plan (lifetime generations)."""
        # Create profile
        await self.create_test_profile(test_user_id, "registered")

        # Create 3 indexed documents, 1 uploaded, 1 failed
        await self.create_test_document(test_user_id, "indexed")
        await self.create_test_document(test_user_id, "indexed")
        await self.create_test_document(test_user_id, "indexed")
        await self.create_test_document(test_user_id, "uploaded")  # Should not count
        await self.create_test_document(test_user_id, "failed")  # Should not count

        # Create 2 generations (lifetime count)
        await self.create_test_generation(test_user_id)
        await self.create_test_generation(test_user_id)

        # Make request
        from httpx import ASGITransport, AsyncClient
        from backend.app.main import app

        # Override dependency
        from backend.app.core.auth import verify_supabase_token

        app.dependency_overrides[verify_supabase_token] = lambda: test_user_id

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(
                "/api/usage", headers={"Authorization": "Bearer test-token"}
            )

        # Cleanup override
        app.dependency_overrides.clear()

        assert response.status_code == 200
        data = response.json()

        assert data["plan"] == "registered"
        assert data["file_cap"] == 5
        assert data["files_used"] == 3  # Only indexed
        assert data["generation_cap"] == 3
        assert data["generation_cap_type"] == "lifetime"
        assert data["generations_used"] == 2

    async def test_subscribed_plan_usage_monthly(self, test_user_id):
        """Test usage calculations for subscribed plan (monthly generations)."""
        # Create profile
        await self.create_test_profile(test_user_id, "subscribed")

        # Create 5 indexed documents
        for _ in range(5):
            await self.create_test_document(test_user_id, "indexed")

        # Create generations: 2 this month, 3 last month
        now = datetime.utcnow()
        last_month = now - timedelta(days=35)

        await self.create_test_generation(test_user_id, created_at=now)
        await self.create_test_generation(test_user_id, created_at=now)
        await self.create_test_generation(test_user_id, created_at=last_month)
        await self.create_test_generation(test_user_id, created_at=last_month)
        await self.create_test_generation(test_user_id, created_at=last_month)

        # Make request
        from httpx import ASGITransport, AsyncClient
        from backend.app.main import app
        from backend.app.core.auth import verify_supabase_token

        app.dependency_overrides[verify_supabase_token] = lambda: test_user_id

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(
                "/api/usage", headers={"Authorization": "Bearer test-token"}
            )

        app.dependency_overrides.clear()

        assert response.status_code == 200
        data = response.json()

        assert data["plan"] == "subscribed"
        assert data["file_cap"] == 10
        assert data["files_used"] == 5
        assert data["generation_cap"] == 30
        assert data["generation_cap_type"] == "monthly"
        assert data["generations_used"] == 2  # Only this month

    async def test_premium_plan_usage_unlimited(self, test_user_id):
        """Test usage calculations for premium plan (unlimited generations)."""
        # Create profile
        await self.create_test_profile(test_user_id, "premium")

        # Create 10 indexed documents
        for _ in range(10):
            await self.create_test_document(test_user_id, "indexed")

        # Create many generations (should show 0 usage for unlimited)
        for _ in range(100):
            await self.create_test_generation(test_user_id)

        # Make request
        from httpx import ASGITransport, AsyncClient
        from backend.app.main import app
        from backend.app.core.auth import verify_supabase_token

        app.dependency_overrides[verify_supabase_token] = lambda: test_user_id

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(
                "/api/usage", headers={"Authorization": "Bearer test-token"}
            )

        app.dependency_overrides.clear()

        assert response.status_code == 200
        data = response.json()

        assert data["plan"] == "premium"
        assert data["file_cap"] == 20
        assert data["files_used"] == 10
        assert data["generation_cap"] is None  # Unlimited
        assert data["generation_cap_type"] == "none"
        assert data["generations_used"] == 0  # Always 0 for unlimited

    async def test_new_user_gets_default_profile(self):
        """Test that new users automatically get a 'registered' profile."""
        new_user_id = str(uuid.uuid4())

        # Don't create profile - should be auto-created

        # Make request
        from httpx import ASGITransport, AsyncClient
        from backend.app.main import app
        from backend.app.core.auth import verify_supabase_token

        app.dependency_overrides[verify_supabase_token] = lambda: new_user_id

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(
                "/api/usage", headers={"Authorization": "Bearer test-token"}
            )

        app.dependency_overrides.clear()

        assert response.status_code == 200
        data = response.json()

        # Should get default 'registered' plan
        assert data["plan"] == "registered"
        assert data["files_used"] == 0
        assert data["generations_used"] == 0

        # Verify profile was created in database
        async with get_session() as session:
            result = await session.execute(
                select(Profile).where(Profile.id == uuid.UUID(new_user_id))
            )
            profile = result.scalar_one_or_none()
            assert profile is not None
            assert profile.plan == "registered"


@pytest.mark.asyncio
class TestUsageEndpointEdgeCases:
    """Test edge cases and error handling."""

    @pytest.fixture(autouse=True)
    async def setup(self, setup_test_database, clean_database):
        """Set up test database for each test."""
        pass

    async def test_usage_with_no_data(self, test_user_id):
        """Test usage endpoint with a user who has no documents or generations."""
        # Create profile but no documents or generations
        async with get_session() as session:
            profile = Profile(id=uuid.UUID(test_user_id), plan="registered")
            session.add(profile)
            await session.commit()

        # Make request
        from httpx import ASGITransport, AsyncClient
        from backend.app.main import app
        from backend.app.core.auth import verify_supabase_token

        app.dependency_overrides[verify_supabase_token] = lambda: test_user_id

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            response = await client.get(
                "/api/usage", headers={"Authorization": "Bearer test-token"}
            )

        app.dependency_overrides.clear()

        assert response.status_code == 200
        data = response.json()

        assert data["files_used"] == 0
        assert data["generations_used"] == 0
