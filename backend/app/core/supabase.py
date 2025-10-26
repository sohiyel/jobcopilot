"""Supabase client for Storage operations.

This module provides a client for interacting with Supabase Storage,
specifically for managing file uploads and generating signed URLs for
document ingestion.
"""

import logging
import os
from functools import lru_cache

import requests

logger = logging.getLogger(__name__)


class SupabaseStorageClient:
    """Client for Supabase Storage operations."""

    def __init__(self, supabase_url: str, service_role_key: str):
        """Initialize Supabase Storage client.

        Args:
            supabase_url: Supabase project URL (e.g., https://xxx.supabase.co)
            service_role_key: Service role key for authenticated operations
        """
        self.supabase_url = supabase_url.rstrip("/")
        self.service_role_key = service_role_key
        self.storage_url = f"{self.supabase_url}/storage/v1"

    def create_signed_download_url(self, bucket: str, path: str, expires_in: int = 3600) -> str:
        """Create a signed URL for downloading a file from storage.

        Args:
            bucket: Storage bucket name
            path: File path within bucket
            expires_in: URL expiration time in seconds (default: 1 hour)

        Returns:
            Signed URL for file download

        Raises:
            RuntimeError: If signed URL creation fails
        """
        try:
            url = f"{self.storage_url}/object/sign/{bucket}/{path}"
            headers = {
                "Authorization": f"Bearer {self.service_role_key}",
                "apikey": self.service_role_key,
                "Content-Type": "application/json",
            }
            data = {"expiresIn": expires_in}

            response = requests.post(url, json=data, headers=headers, timeout=10)
            response.raise_for_status()

            result = response.json()
            signed_path = result.get("signedURL")

            if not signed_path:
                raise RuntimeError("No signed URL in response")

            # Construct full URL
            signed_url = f"{self.supabase_url}{signed_path}"

            logger.debug("Created signed URL for %s/%s (expires in %ds)", bucket, path, expires_in)
            return signed_url

        except requests.RequestException as e:
            logger.error("Failed to create signed URL for %s/%s: %s", bucket, path, str(e))
            raise RuntimeError(f"Failed to create signed URL: {str(e)}") from e

    def create_signed_upload_url(self, bucket: str, path: str, expires_in: int = 3600) -> str:
        """Create a signed URL for uploading a file to storage.

        Args:
            bucket: Storage bucket name
            path: File path within bucket
            expires_in: URL expiration time in seconds (default: 1 hour)

        Returns:
            Signed URL for file upload

        Raises:
            RuntimeError: If signed URL creation fails
        """
        try:
            url = f"{self.storage_url}/object/upload/sign/{bucket}/{path}"
            headers = {
                "Authorization": f"Bearer {self.service_role_key}",
                "apikey": self.service_role_key,
                "Content-Type": "application/json",
            }
            data = {"expiresIn": expires_in}

            response = requests.post(url, json=data, headers=headers, timeout=10)
            response.raise_for_status()

            result = response.json()
            signed_url = result.get("url")

            if not signed_url:
                raise RuntimeError("No signed URL in response")

            logger.debug(
                "Created upload signed URL for %s/%s (expires in %ds)", bucket, path, expires_in
            )
            return signed_url

        except requests.RequestException as e:
            logger.error("Failed to create upload signed URL for %s/%s: %s", bucket, path, str(e))
            raise RuntimeError(f"Failed to create upload signed URL: {str(e)}") from e

    def download_file(self, bucket: str, path: str, user_id: str | None = None) -> bytes:
        """Download a file from Supabase Storage.

        This method uses the service role to download files on behalf of users
        for background processing. The user_id is used for audit logging only -
        the service role has access to download from the bucket, but we maintain
        the user context for security auditing.

        Args:
            bucket: Storage bucket name
            path: File path within bucket
            user_id: Optional user ID for audit logging

        Returns:
            File content as bytes

        Raises:
            RuntimeError: If download fails
        """
        try:
            # Validate that path starts with user_id if provided (security check)
            if user_id and not path.startswith(f"{user_id}/"):
                logger.warning(
                    "Security: Attempted to download file %s not owned by user %s",
                    path,
                    user_id,
                )
                raise RuntimeError("Access denied: File path does not match user ID")

            # Use direct download with service role (not signed URL)
            # Service role bypasses RLS but we validate user ownership above
            download_url = f"{self.storage_url}/object/{bucket}/{path}"
            headers = {
                "Authorization": f"Bearer {self.service_role_key}",
                "apikey": self.service_role_key,
            }

            # Download file
            response = requests.get(download_url, headers=headers, timeout=30)
            response.raise_for_status()

            logger.info(
                "Downloaded file %s/%s (%d bytes) for user %s",
                bucket,
                path,
                len(response.content),
                user_id or "unknown",
            )
            return response.content

        except requests.RequestException as e:
            logger.error("Failed to download file %s/%s: %s", bucket, path, str(e))
            raise RuntimeError(f"Failed to download file: {str(e)}") from e

    def delete_file(self, bucket: str, path: str, user_id: str | None = None) -> None:
        """Delete a file from Supabase Storage.

        This method uses the service role to delete files. For security, it validates
        that the path starts with the user_id if provided (user files should be
        organized by user_id prefix in storage).

        Args:
            bucket: Storage bucket name
            path: File path within bucket
            user_id: Optional user ID for validation (ensures user owns the file)

        Raises:
            RuntimeError: If deletion fails or access is denied
        """
        try:
            # Validate that path starts with user_id if provided (security check)
            if user_id and not path.startswith(f"{user_id}/"):
                logger.warning(
                    "Security: Attempted to delete file %s not owned by user %s",
                    path,
                    user_id,
                )
                raise RuntimeError("Access denied: File path does not match user ID")

            # Delete file using service role
            delete_url = f"{self.storage_url}/object/{bucket}/{path}"
            headers = {
                "Authorization": f"Bearer {self.service_role_key}",
                "apikey": self.service_role_key,
            }

            response = requests.delete(delete_url, headers=headers, timeout=10)
            response.raise_for_status()

            logger.info(
                "Deleted file %s/%s for user %s",
                bucket,
                path,
                user_id or "unknown",
            )

        except requests.RequestException as e:
            logger.error("Failed to delete file %s/%s: %s", bucket, path, str(e))
            raise RuntimeError(f"Failed to delete file: {str(e)}") from e


@lru_cache
def get_supabase_storage_client() -> SupabaseStorageClient:
    """Get cached Supabase Storage client.

    Returns:
        SupabaseStorageClient instance

    Raises:
        RuntimeError: If required environment variables are not set
    """
    supabase_url = os.environ.get("SUPABASE_URL")
    service_role_key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY")

    if not supabase_url:
        raise RuntimeError(
            "SUPABASE_URL environment variable is required. "
            "Get this from your Supabase project settings."
        )

    if not service_role_key:
        raise RuntimeError(
            "SUPABASE_SERVICE_ROLE_KEY environment variable is required. "
            "Get this from your Supabase project settings under API > service_role key."
        )

    return SupabaseStorageClient(supabase_url, service_role_key)
