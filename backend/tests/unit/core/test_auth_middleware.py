"""Tests for Supabase JWT authentication middleware.

This test suite verifies:
- JWT token verification
- User ID extraction from tokens
- Error handling for invalid/expired tokens
- Missing token scenarios
"""

import pytest
from fastapi import HTTPException
from jose import jwt

from backend.app.core.auth import get_supabase_jwt_secret, verify_supabase_token


class TestSupabaseJWTSecret:
    """Test Supabase JWT secret retrieval."""

    def test_get_jwt_secret_success(self, monkeypatch):
        """Test successful JWT secret retrieval."""
        test_secret = "test-jwt-secret-key"
        monkeypatch.setenv("SUPABASE_JWT_SECRET", test_secret)

        secret = get_supabase_jwt_secret()
        assert secret == test_secret

    def test_get_jwt_secret_missing(self, monkeypatch):
        """Test error when JWT secret is not set."""
        # Remove env var if it exists
        monkeypatch.delenv("SUPABASE_JWT_SECRET", raising=False)

        with pytest.raises(
            RuntimeError, match="SUPABASE_JWT_SECRET environment variable is required"
        ):
            get_supabase_jwt_secret()


@pytest.mark.asyncio
class TestVerifySupabaseToken:
    """Test JWT token verification."""

    @pytest.fixture
    def jwt_secret(self):
        """Provide a test JWT secret (minimum 32 characters)."""
        return "test-secret-key-minimum-32-characters-long-for-hs256"

    @pytest.fixture
    def valid_user_id(self):
        """Provide a valid test user ID."""
        return "123e4567-e89b-12d3-a456-426614174000"

    @pytest.fixture
    def mock_credentials(self):
        """Mock HTTPAuthorizationCredentials."""

        class MockCredentials:
            def __init__(self, token):
                self.credentials = token

        return MockCredentials

    def create_valid_token(self, user_id: str, secret: str) -> str:
        """Create a valid JWT token for testing."""
        payload = {
            "sub": user_id,
            "aud": "authenticated",
            "role": "authenticated",
        }
        return jwt.encode(payload, secret, algorithm="HS256")

    async def test_verify_valid_token(
        self, jwt_secret, valid_user_id, mock_credentials, monkeypatch
    ):
        """Test verification of a valid JWT token."""
        monkeypatch.setenv("SUPABASE_JWT_SECRET", jwt_secret)

        # Create valid token
        token = self.create_valid_token(valid_user_id, jwt_secret)
        credentials = mock_credentials(token)

        # Verify token
        extracted_user_id = await verify_supabase_token(credentials)

        assert extracted_user_id == valid_user_id

    async def test_verify_token_missing_sub(self, jwt_secret, mock_credentials, monkeypatch):
        """Test error when token is missing 'sub' claim."""
        monkeypatch.setenv("SUPABASE_JWT_SECRET", jwt_secret)

        # Create token without 'sub' claim
        payload = {"aud": "authenticated", "role": "authenticated"}
        token = jwt.encode(payload, jwt_secret, algorithm="HS256")
        credentials = mock_credentials(token)

        # Should raise HTTPException
        with pytest.raises(HTTPException) as exc_info:
            await verify_supabase_token(credentials)

        assert exc_info.value.status_code == 401
        assert "missing user identifier" in exc_info.value.detail.lower()

    async def test_verify_token_invalid_signature(
        self, jwt_secret, valid_user_id, mock_credentials, monkeypatch
    ):
        """Test error when token has invalid signature."""
        monkeypatch.setenv("SUPABASE_JWT_SECRET", jwt_secret)

        # Create token with different secret
        wrong_secret = "wrong-secret-key-minimum-32-characters-long-for-hs256"
        token = self.create_valid_token(valid_user_id, wrong_secret)
        credentials = mock_credentials(token)

        # Should raise HTTPException
        with pytest.raises(HTTPException) as exc_info:
            await verify_supabase_token(credentials)

        assert exc_info.value.status_code == 401
        assert "invalid or expired" in exc_info.value.detail.lower()

    async def test_verify_token_malformed(self, jwt_secret, mock_credentials, monkeypatch):
        """Test error when token is malformed."""
        monkeypatch.setenv("SUPABASE_JWT_SECRET", jwt_secret)

        # Use malformed token
        credentials = mock_credentials("not-a-valid-jwt-token")

        # Should raise HTTPException
        with pytest.raises(HTTPException) as exc_info:
            await verify_supabase_token(credentials)

        assert exc_info.value.status_code == 401
        assert "invalid or expired" in exc_info.value.detail.lower()

    async def test_verify_token_expired(
        self, jwt_secret, valid_user_id, mock_credentials, monkeypatch
    ):
        """Test error when token is expired."""
        import time

        monkeypatch.setenv("SUPABASE_JWT_SECRET", jwt_secret)

        # Create expired token (exp in past)
        payload = {
            "sub": valid_user_id,
            "exp": int(time.time()) - 3600,  # Expired 1 hour ago
        }
        token = jwt.encode(payload, jwt_secret, algorithm="HS256")
        credentials = mock_credentials(token)

        # Should raise HTTPException
        with pytest.raises(HTTPException) as exc_info:
            await verify_supabase_token(credentials)

        assert exc_info.value.status_code == 401
        assert "invalid or expired" in exc_info.value.detail.lower()

    async def test_verify_token_missing_secret(self, valid_user_id, mock_credentials, monkeypatch):
        """Test error when SUPABASE_JWT_SECRET is not configured."""
        monkeypatch.delenv("SUPABASE_JWT_SECRET", raising=False)

        # Any token
        credentials = mock_credentials("any-token")

        # Should raise HTTPException with 500 status
        with pytest.raises(HTTPException) as exc_info:
            await verify_supabase_token(credentials)

        assert exc_info.value.status_code == 500
        assert "misconfigured" in exc_info.value.detail.lower()


@pytest.mark.asyncio
class TestAuthenticatedUserDependency:
    """Test the AuthenticatedUser dependency injection."""

    async def test_authenticated_user_type_alias(self):
        """Test that AuthenticatedUser is properly defined as a type alias."""
        from backend.app.core.auth import AuthenticatedUser
        from typing import get_args, get_origin

        # AuthenticatedUser should be an Annotated type
        assert get_origin(AuthenticatedUser).__name__ == "Annotated"

        # First argument should be str (user_id type)
        args = get_args(AuthenticatedUser)
        assert args[0] is str


class TestAuthIntegration:
    """Integration tests for auth middleware with FastAPI routes."""

    @pytest.fixture
    def test_app(self):
        """Create a minimal test FastAPI app."""
        from fastapi import FastAPI
        from backend.app.core.auth import AuthenticatedUser

        app = FastAPI()

        @app.get("/test-protected")
        async def test_protected_route(user_id: AuthenticatedUser):
            return {"user_id": user_id}

        return app

    @pytest.fixture
    def jwt_secret(self, monkeypatch):
        """Set up JWT secret for testing."""
        secret = "test-secret-key-minimum-32-characters-long-for-hs256"
        monkeypatch.setenv("SUPABASE_JWT_SECRET", secret)
        return secret

    def create_token(self, user_id: str, secret: str) -> str:
        """Helper to create a test token."""
        payload = {"sub": user_id}
        return jwt.encode(payload, secret, algorithm="HS256")

    def test_protected_route_without_token(self, test_app):
        """Test protected route returns 403 without token."""
        from fastapi.testclient import TestClient

        client = TestClient(test_app)
        response = client.get("/test-protected")

        assert response.status_code == 403  # No Authorization header

    def test_protected_route_with_valid_token(self, test_app, jwt_secret):
        """Test protected route succeeds with valid token."""
        from fastapi.testclient import TestClient

        client = TestClient(test_app)
        user_id = "123e4567-e89b-12d3-a456-426614174000"
        token = self.create_token(user_id, jwt_secret)

        response = client.get("/test-protected", headers={"Authorization": f"Bearer {token}"})

        assert response.status_code == 200
        assert response.json()["user_id"] == user_id

    def test_protected_route_with_invalid_token(self, test_app, jwt_secret):
        """Test protected route returns 401 with invalid token."""
        from fastapi.testclient import TestClient

        client = TestClient(test_app)

        response = client.get("/test-protected", headers={"Authorization": "Bearer invalid-token"})

        assert response.status_code == 401
