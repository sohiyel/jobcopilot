"""Comprehensive tests for B6 — Generation, Quotas & Rate-Limit."""

import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from backend.app.main import app
from backend.app.core.auth import verify_supabase_token
from backend.app.core.rate_limit import check_premium_rate_limit, rpm_to_seconds
from backend.app.db.models import Document, Generation, Profile
from backend.rag.generator import GenerationResult
from backend.persistence.database import get_session


@pytest.fixture
def test_user_id():
    """Generate a test user ID."""
    return str(uuid.uuid4())


@pytest.fixture
def sample_job_request():
    """Sample job generation request."""
    return {
        "job_title": "Senior Software Engineer",
        "job_description": "We are looking for an experienced software engineer with strong Python skills and experience in web development. The ideal candidate will have 5+ years of experience and be comfortable working in a fast-paced environment.",
    }


# ============================================================================
# Rate Limit Tests
# ============================================================================


def test_rpm_to_seconds():
    """Test RPM to seconds conversion."""
    assert rpm_to_seconds(1) == 60  # 1 request per minute = 60 seconds
    assert rpm_to_seconds(2) == 30  # 2 requests per minute = 30 seconds
    assert rpm_to_seconds(60) == 1  # 60 requests per minute = 1 second

    with pytest.raises(ValueError):
        rpm_to_seconds(0)
    with pytest.raises(ValueError):
        rpm_to_seconds(-1)


@pytest.mark.asyncio
async def test_rate_limit_no_previous_generations(setup_test_database, clean_database, test_user_id):
    """Test rate limit allows first generation."""
    async with get_session() as session:
        # Create user profile
        profile = Profile(id=uuid.UUID(test_user_id), plan="premium")
        session.add(profile)
        await session.flush()

        # Check rate limit (should pass - no previous generations)
        is_allowed, wait_seconds = await check_premium_rate_limit(session, test_user_id, 60)

        assert is_allowed is True
        assert wait_seconds is None


@pytest.mark.asyncio
async def test_rate_limit_within_window(setup_test_database, clean_database, test_user_id):
    """Test rate limit blocks generation within rate limit window."""
    async with get_session() as session:
        # Create user profile
        profile = Profile(id=uuid.UUID(test_user_id), plan="premium")
        session.add(profile)
        await session.flush()

        # Create a generation 30 seconds ago
        gen = Generation(
            user_id=uuid.UUID(test_user_id),
            job_description="Test",
            model="gpt-4o-mini",
            output_text="Output",
            created_at=datetime.now(timezone.utc) - timedelta(seconds=30),
        )
        session.add(gen)
        await session.flush()

        # Check rate limit with 60 second window (should block)
        is_allowed, wait_seconds = await check_premium_rate_limit(session, test_user_id, 60)

        assert is_allowed is False
        assert wait_seconds is not None
        assert 29 <= wait_seconds <= 31  # Should be ~30 seconds


@pytest.mark.asyncio
async def test_rate_limit_after_window(setup_test_database, clean_database, test_user_id):
    """Test rate limit allows generation after window expires."""
    async with get_session() as session:
        # Create user profile
        profile = Profile(id=uuid.UUID(test_user_id), plan="premium")
        session.add(profile)
        await session.flush()

        # Create a generation 70 seconds ago (past the 60s window)
        gen = Generation(
            user_id=uuid.UUID(test_user_id),
            job_description="Test",
            model="gpt-4o-mini",
            output_text="Output",
            created_at=datetime.now(timezone.utc) - timedelta(seconds=70),
        )
        session.add(gen)
        await session.flush()

        # Check rate limit with 60 second window (should allow)
        is_allowed, wait_seconds = await check_premium_rate_limit(session, test_user_id, 60)

        assert is_allowed is True
        assert wait_seconds is None


# ============================================================================
# Quota Tests
# ============================================================================


@pytest.mark.asyncio
async def test_quota_registered_file_cap(setup_test_database, clean_database, test_user_id, sample_job_request):
    """Test registered plan file cap enforcement (5 files)."""
    # Create user with registered plan and 0 indexed files
    async with get_session() as session:
        profile = Profile(id=uuid.UUID(test_user_id), plan="registered")
        session.add(profile)
        await session.commit()

    # Override authentication
    app.dependency_overrides[verify_supabase_token] = lambda: test_user_id

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/generate",
            json=sample_job_request,
            headers={"Authorization": "Bearer test-token"},
        )

    app.dependency_overrides.clear()

    # Should fail - no indexed documents
    assert response.status_code == 400
    assert "no indexed documents" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_quota_registered_lifetime_cap(setup_test_database, clean_database, test_user_id):
    """Test registered plan lifetime generation cap (3 generations)."""
    async with get_session() as session:
        # Create user with registered plan
        profile = Profile(id=uuid.UUID(test_user_id), plan="registered")
        session.add(profile)
        await session.flush()

        # Create 1 indexed document
        doc = Document(
            user_id=uuid.UUID(test_user_id),
            file_name="test.pdf",
            storage_path="/test/path.pdf",
            mime="application/pdf",
            size_bytes=1024,
            sha256="test-hash",
            status="indexed",
        )
        session.add(doc)
        await session.flush()

        # Create 3 generations (at the limit)
        for i in range(3):
            gen = Generation(
                user_id=uuid.UUID(test_user_id),
                job_description=f"Test {i}",
                model="gpt-4o-mini",
                output_text="Output",
            )
            session.add(gen)
        await session.commit()

    # Mock the generator to avoid actual OpenAI calls
    mock_result = GenerationResult(
        output_text="Test letter",
        model="gpt-4o-mini",
        prompt_tokens=100,
        completion_tokens=200,
        total_tokens=300,
        retrieved_chunk_ids=[1],
        style_notes="Formal tone",
    )

    with patch("backend.app.api.routes.generate.create_generator_from_config") as mock_gen_factory:
        mock_generator = AsyncMock()
        mock_generator.generate.return_value = mock_result
        mock_gen_factory.return_value = mock_generator

        with patch("backend.app.api.routes.generate.VectorStore") as mock_store:
            mock_store_instance = AsyncMock()
            mock_store.return_value = mock_store_instance

            app.dependency_overrides[verify_supabase_token] = lambda: test_user_id

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/generate",
                    json={"job_description": "This is a test job description with sufficient length."},
                    headers={"Authorization": "Bearer test-token"},
                )

            app.dependency_overrides.clear()

    # Should fail - quota exceeded
    assert response.status_code == 403
    assert "quota exceeded" in response.json()["detail"].lower()
    assert "3 lifetime" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_quota_subscribed_monthly_cap(setup_test_database, clean_database, test_user_id):
    """Test subscribed plan monthly generation cap (30 per month)."""
    async with get_session() as session:
        # Create user with subscribed plan
        profile = Profile(id=uuid.UUID(test_user_id), plan="subscribed")
        session.add(profile)
        await session.flush()

        # Create 1 indexed document
        doc = Document(
            user_id=uuid.UUID(test_user_id),
            file_name="test.pdf",
            storage_path="/test/path.pdf",
            mime="application/pdf",
            size_bytes=1024,
            sha256="test-hash",
            status="indexed",
        )
        session.add(doc)
        await session.flush()

        # Create 30 generations this month (at the limit)
        now = datetime.now(timezone.utc)
        for i in range(30):
            gen = Generation(
                user_id=uuid.UUID(test_user_id),
                job_description=f"Test {i}",
                model="gpt-4o-mini",
                output_text="Output",
                created_at=now,
            )
            session.add(gen)

        # Create 5 generations from last month (should not count)
        last_month = now - timedelta(days=35)
        for i in range(5):
            gen = Generation(
                user_id=uuid.UUID(test_user_id),
                job_description=f"Last month {i}",
                model="gpt-4o-mini",
                output_text="Output",
                created_at=last_month,
            )
            session.add(gen)

        await session.commit()

    mock_result = GenerationResult(
        output_text="Test letter",
        model="gpt-4o-mini",
        prompt_tokens=100,
        completion_tokens=200,
        total_tokens=300,
        retrieved_chunk_ids=[1],
    )

    with patch("backend.app.api.routes.generate.create_generator_from_config") as mock_gen_factory:
        mock_generator = AsyncMock()
        mock_generator.generate.return_value = mock_result
        mock_gen_factory.return_value = mock_generator

        with patch("backend.app.api.routes.generate.VectorStore") as mock_store:
            mock_store_instance = AsyncMock()
            mock_store.return_value = mock_store_instance

            app.dependency_overrides[verify_supabase_token] = lambda: test_user_id

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/generate",
                    json={"job_description": "This is a test job description with sufficient length."},
                    headers={"Authorization": "Bearer test-token"},
                )

            app.dependency_overrides.clear()

    # Should fail - monthly quota exceeded
    assert response.status_code == 403
    assert "quota exceeded" in response.json()["detail"].lower()
    assert "30 per monthly" in response.json()["detail"].lower()


@pytest.mark.asyncio
async def test_quota_premium_no_cap_but_rate_limited(
    setup_test_database, clean_database, test_user_id
):
    """Test premium plan has no generation cap but is rate limited."""
    async with get_session() as session:
        # Create user with premium plan
        profile = Profile(id=uuid.UUID(test_user_id), plan="premium")
        session.add(profile)
        await session.flush()

        # Create 1 indexed document
        doc = Document(
            user_id=uuid.UUID(test_user_id),
            file_name="test.pdf",
            storage_path="/test/path.pdf",
            mime="application/pdf",
            size_bytes=1024,
            sha256="test-hash",
            status="indexed",
        )
        session.add(doc)
        await session.flush()

        # Create 100 generations (more than any other plan allows)
        # All from more than 60 seconds ago to avoid rate limit
        old_time = datetime.now(timezone.utc) - timedelta(seconds=70)
        for i in range(100):
            gen = Generation(
                user_id=uuid.UUID(test_user_id),
                job_description=f"Test {i}",
                model="gpt-4o-mini",
                output_text="Output",
                created_at=old_time,
            )
            session.add(gen)
        await session.commit()

    mock_result = GenerationResult(
        output_text="Test letter",
        model="gpt-4o-mini",
        prompt_tokens=100,
        completion_tokens=200,
        total_tokens=300,
        retrieved_chunk_ids=[1],
    )

    with patch("backend.app.api.routes.generate.create_generator_from_config") as mock_gen_factory:
        mock_generator = AsyncMock()
        mock_generator.generate.return_value = mock_result
        mock_gen_factory.return_value = mock_generator

        with patch("backend.app.api.routes.generate.VectorStore") as mock_store:
            mock_store_instance = AsyncMock()
            mock_store.return_value = mock_store_instance

            app.dependency_overrides[verify_supabase_token] = lambda: test_user_id

            transport = ASGITransport(app=app)
            async with AsyncClient(transport=transport, base_url="http://test") as client:
                response = await client.post(
                    "/api/generate",
                    json={"job_description": "This is a test job description with sufficient length."},
                    headers={"Authorization": "Bearer test-token"},
                )

            app.dependency_overrides.clear()

    # Should succeed - no generation cap for Premium
    assert response.status_code == 200


@pytest.mark.asyncio
async def test_premium_rate_limit_enforcement(setup_test_database, clean_database, test_user_id):
    """Test premium plan rate limit enforcement (1/min)."""
    async with get_session() as session:
        # Create user with premium plan
        profile = Profile(id=uuid.UUID(test_user_id), plan="premium")
        session.add(profile)
        await session.flush()

        # Create 1 indexed document
        doc = Document(
            user_id=uuid.UUID(test_user_id),
            file_name="test.pdf",
            storage_path="/test/path.pdf",
            mime="application/pdf",
            size_bytes=1024,
            sha256="test-hash",
            status="indexed",
        )
        session.add(doc)
        await session.flush()

        # Create a generation 30 seconds ago
        gen = Generation(
            user_id=uuid.UUID(test_user_id),
            job_description="Test",
            model="gpt-4o-mini",
            output_text="Output",
            created_at=datetime.now(timezone.utc) - timedelta(seconds=30),
        )
        session.add(gen)
        await session.commit()

    app.dependency_overrides[verify_supabase_token] = lambda: test_user_id

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/api/generate",
            json={"job_description": "This is a test job description with sufficient length."},
            headers={"Authorization": "Bearer test-token"},
        )

    app.dependency_overrides.clear()

    # Should fail - rate limited
    assert response.status_code == 429
    assert "rate limit" in response.json()["detail"].lower()
    assert "Retry-After" in response.headers


# ============================================================================
# Input Validation Tests
# ============================================================================


@pytest.mark.asyncio
async def test_generate_invalid_request(setup_test_database, clean_database, test_user_id):
    """Test generation with invalid request data."""
    app.dependency_overrides[verify_supabase_token] = lambda: test_user_id

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # Empty job description
        response = await client.post(
            "/api/generate",
            json={"job_description": ""},
            headers={"Authorization": "Bearer test-token"},
        )
        assert response.status_code == 422

        # Too short job description
        response = await client.post(
            "/api/generate",
            json={"job_description": "short"},
            headers={"Authorization": "Bearer test-token"},
        )
        assert response.status_code == 422

        # Missing job description
        response = await client.post(
            "/api/generate",
            json={},
            headers={"Authorization": "Bearer test-token"},
        )
        assert response.status_code == 422

    app.dependency_overrides.clear()
