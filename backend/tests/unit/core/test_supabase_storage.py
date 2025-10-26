"""Tests for Supabase Storage client operations."""

import pytest
import requests
import requests_mock

from backend.app.core.supabase import SupabaseStorageClient


class TestSupabaseStorageClient:
    """Test SupabaseStorageClient methods."""

    def test_init(self):
        """Test client initialization."""
        client = SupabaseStorageClient(
            supabase_url="https://test.supabase.co",
            service_role_key="test-key",
        )

        assert client.supabase_url == "https://test.supabase.co"
        assert client.service_role_key == "test-key"
        assert client.storage_url == "https://test.supabase.co/storage/v1"

    def test_init_trailing_slash(self):
        """Test client initialization with trailing slash in URL."""
        client = SupabaseStorageClient(
            supabase_url="https://test.supabase.co/",
            service_role_key="test-key",
        )

        assert client.supabase_url == "https://test.supabase.co"
        assert client.storage_url == "https://test.supabase.co/storage/v1"

    def test_create_signed_download_url_success(self):
        """Test creating signed download URL successfully."""
        client = SupabaseStorageClient(
            supabase_url="https://test.supabase.co",
            service_role_key="test-key",
        )

        with requests_mock.Mocker() as m:
            m.post(
                "https://test.supabase.co/storage/v1/object/sign/letters/user123/file.pdf",
                json={"signedURL": "/storage/v1/object/sign/letters/user123/file.pdf?token=xyz"},
            )

            signed_url = client.create_signed_download_url("letters", "user123/file.pdf")

            assert signed_url == "https://test.supabase.co/storage/v1/object/sign/letters/user123/file.pdf?token=xyz"

    def test_create_signed_download_url_with_custom_expiry(self):
        """Test creating signed download URL with custom expiry."""
        client = SupabaseStorageClient(
            supabase_url="https://test.supabase.co",
            service_role_key="test-key",
        )

        with requests_mock.Mocker() as m:
            m.post(
                "https://test.supabase.co/storage/v1/object/sign/letters/user123/file.pdf",
                json={"signedURL": "/storage/v1/object/sign/letters/user123/file.pdf?token=xyz"},
            )

            signed_url = client.create_signed_download_url("letters", "user123/file.pdf", expires_in=7200)

            assert signed_url == "https://test.supabase.co/storage/v1/object/sign/letters/user123/file.pdf?token=xyz"
            # Verify expires_in was sent in request
            assert m.last_request.json()["expiresIn"] == 7200

    def test_create_signed_download_url_failure(self):
        """Test handling of signed URL creation failure."""
        client = SupabaseStorageClient(
            supabase_url="https://test.supabase.co",
            service_role_key="test-key",
        )

        with requests_mock.Mocker() as m:
            m.post(
                "https://test.supabase.co/storage/v1/object/sign/letters/user123/file.pdf",
                status_code=403,
            )

            with pytest.raises(RuntimeError, match="Failed to create signed URL"):
                client.create_signed_download_url("letters", "user123/file.pdf")

    def test_download_file_success(self):
        """Test downloading file successfully."""
        client = SupabaseStorageClient(
            supabase_url="https://test.supabase.co",
            service_role_key="test-key",
        )

        with requests_mock.Mocker() as m:
            m.get(
                "https://test.supabase.co/storage/v1/object/letters/user123/file.pdf",
                content=b"file content",
            )

            content = client.download_file("letters", "user123/file.pdf", user_id="user123")

            assert content == b"file content"

    def test_download_file_access_denied(self):
        """Test download access denied when path doesn't match user_id."""
        client = SupabaseStorageClient(
            supabase_url="https://test.supabase.co",
            service_role_key="test-key",
        )

        with pytest.raises(RuntimeError, match="Access denied: File path does not match user ID"):
            client.download_file("letters", "user456/file.pdf", user_id="user123")

    def test_download_file_failure(self):
        """Test handling of file download failure."""
        client = SupabaseStorageClient(
            supabase_url="https://test.supabase.co",
            service_role_key="test-key",
        )

        with requests_mock.Mocker() as m:
            m.get(
                "https://test.supabase.co/storage/v1/object/letters/user123/file.pdf",
                status_code=404,
            )

            with pytest.raises(RuntimeError, match="Failed to download file"):
                client.download_file("letters", "user123/file.pdf", user_id="user123")

    def test_delete_file_success(self):
        """Test deleting file successfully."""
        client = SupabaseStorageClient(
            supabase_url="https://test.supabase.co",
            service_role_key="test-key",
        )

        with requests_mock.Mocker() as m:
            m.delete(
                "https://test.supabase.co/storage/v1/object/letters/user123/file.pdf",
                status_code=200,
            )

            # Should not raise exception
            client.delete_file("letters", "user123/file.pdf", user_id="user123")

            # Verify request was made
            assert m.called
            assert m.last_request.method == "DELETE"
            assert "Authorization" in m.last_request.headers
            assert "Bearer test-key" in m.last_request.headers["Authorization"]

    def test_delete_file_access_denied(self):
        """Test delete access denied when path doesn't match user_id."""
        client = SupabaseStorageClient(
            supabase_url="https://test.supabase.co",
            service_role_key="test-key",
        )

        with pytest.raises(RuntimeError, match="Access denied: File path does not match user ID"):
            client.delete_file("letters", "user456/file.pdf", user_id="user123")

    def test_delete_file_without_user_validation(self):
        """Test deleting file without user_id validation."""
        client = SupabaseStorageClient(
            supabase_url="https://test.supabase.co",
            service_role_key="test-key",
        )

        with requests_mock.Mocker() as m:
            m.delete(
                "https://test.supabase.co/storage/v1/object/letters/any/path/file.pdf",
                status_code=200,
            )

            # Should succeed without user_id validation
            client.delete_file("letters", "any/path/file.pdf", user_id=None)
            assert m.called

    def test_delete_file_failure(self):
        """Test handling of file deletion failure."""
        client = SupabaseStorageClient(
            supabase_url="https://test.supabase.co",
            service_role_key="test-key",
        )

        with requests_mock.Mocker() as m:
            m.delete(
                "https://test.supabase.co/storage/v1/object/letters/user123/file.pdf",
                status_code=404,
            )

            with pytest.raises(RuntimeError, match="Failed to delete file"):
                client.delete_file("letters", "user123/file.pdf", user_id="user123")

    def test_delete_file_network_error(self):
        """Test handling of network error during deletion."""
        client = SupabaseStorageClient(
            supabase_url="https://test.supabase.co",
            service_role_key="test-key",
        )

        with requests_mock.Mocker() as m:
            m.delete(
                "https://test.supabase.co/storage/v1/object/letters/user123/file.pdf",
                exc=requests.exceptions.ConnectTimeout,
            )

            with pytest.raises(RuntimeError, match="Failed to delete file"):
                client.delete_file("letters", "user123/file.pdf", user_id="user123")


class TestGetSupabaseStorageClient:
    """Test get_supabase_storage_client factory function."""

    def test_missing_url(self, monkeypatch):
        """Test error when SUPABASE_URL is missing."""
        from backend.app.core.supabase import get_supabase_storage_client

        monkeypatch.delenv("SUPABASE_URL", raising=False)
        monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "test-key")

        # Clear the lru_cache
        get_supabase_storage_client.cache_clear()

        with pytest.raises(RuntimeError, match="SUPABASE_URL environment variable is required"):
            get_supabase_storage_client()

    def test_missing_service_role_key(self, monkeypatch):
        """Test error when SUPABASE_SERVICE_ROLE_KEY is missing."""
        from backend.app.core.supabase import get_supabase_storage_client

        monkeypatch.setenv("SUPABASE_URL", "https://test.supabase.co")
        monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY", raising=False)

        # Clear the lru_cache
        get_supabase_storage_client.cache_clear()

        with pytest.raises(RuntimeError, match="SUPABASE_SERVICE_ROLE_KEY environment variable is required"):
            get_supabase_storage_client()

    def test_successful_creation(self, monkeypatch):
        """Test successful client creation."""
        from backend.app.core.supabase import get_supabase_storage_client

        monkeypatch.setenv("SUPABASE_URL", "https://test.supabase.co")
        monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "test-key")

        # Clear the lru_cache
        get_supabase_storage_client.cache_clear()

        client = get_supabase_storage_client()

        assert isinstance(client, SupabaseStorageClient)
        assert client.supabase_url == "https://test.supabase.co"
        assert client.service_role_key == "test-key"
