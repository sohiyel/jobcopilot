"""Upload API routes for file registration and document management."""

import logging
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import JSONResponse

from backend.app.api.schemas.upload import (
    DocumentDeleteResponse,
    DocumentListResponse,
    UploadRegisterRequest,
    UploadRegisterResponse,
)
from backend.app.core.auth import AuthenticatedUser
from backend.app.core.config import JobCopilotConfig, get_jobcopilot_config, get_plan_config
from backend.app.db import get_user_files_count, get_user_generations_count, ensure_user_profile
from backend.app.exceptions import DatabaseError, QuotaExceededError, StorageError
from backend.persistence.database import get_session

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["upload"])


@router.post(
    "/upload/register",
    response_model=UploadRegisterResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register a file upload",
    description="Register a file that has been uploaded to Supabase Storage. Validates file size, type, and user quotas.",
)
async def register_upload(
    request: UploadRegisterRequest,
    user_id: AuthenticatedUser,
    config: Annotated[JobCopilotConfig, Depends(get_jobcopilot_config)],
) -> UploadRegisterResponse:
    """Register a file upload with backend validation.

    This endpoint:
    1. Validates file size against configured max_upload_mb
    2. Validates MIME type against allowed types
    3. Checks user's file quota based on plan
    4. Creates a document record in database with status='uploaded'
    5. Calculates SHA256 hash for deduplication

    Args:
        request: Upload registration request with file metadata
        user_id: Authenticated user ID from JWT token
        config: JobCopilot configuration with upload limits

    Returns:
        UploadRegisterResponse with document ID and status

    Raises:
        HTTPException: If validation fails or quota exceeded
    """
    import hashlib

    from backend.app.db.models import Document
    from sqlalchemy import select

    # Validate file size
    max_size_bytes = config.uploads.max_upload_mb * 1024 * 1024
    if request.size_bytes > max_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File size {request.size_bytes} bytes exceeds maximum allowed size of {config.uploads.max_upload_mb}MB",
        )

    # Validate MIME type
    if request.mime not in config.uploads.allowed_mime:
        logger.warning(
            "Invalid MIME type attempt: %s for file %s by user %s",
            request.mime,
            request.file_name,
            user_id,
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid file type. Allowed types: {', '.join(config.uploads.allowed_mime)}",
        )

    try:
        from backend.persistence.rls import rls_context

        async with get_session() as session:
            async with rls_context(session, user_id):
                logger.debug("RLS context set for user_id: %s", user_id)

                # Ensure user profile exists and get plan
                profile = await ensure_user_profile(session, user_id)
                plan_name = profile.plan

                # Get plan configuration
                try:
                    plan_config = get_plan_config(config, plan_name)
                except ValueError as e:
                    raise HTTPException(
                        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                        detail=str(e),
                    ) from e

                # Check file quota
                files_used = await get_user_files_count(session, user_id)
                if files_used >= plan_config.file_cap:
                    raise HTTPException(
                        status_code=status.HTTP_403_FORBIDDEN,
                        detail=f"File quota exceeded. Your {plan_name} plan allows {plan_config.file_cap} files, you have {files_used}.",
                    )

                # Calculate SHA256 hash from file path for deduplication
                # Note: We use a combination of user_id + storage_path as the "content" for hash
                # In a real scenario, we'd download and hash the actual file content in the worker
                hash_input = f"{user_id}:{request.storage_path}".encode("utf-8")
                sha256 = hashlib.sha256(hash_input).hexdigest()

                # Check for duplicates by SHA256
                existing_doc = await session.execute(
                    select(Document).where(
                        Document.user_id == uuid.UUID(user_id), Document.sha256 == sha256
                    )
                )
                existing = existing_doc.scalar_one_or_none()

                if existing:
                    logger.info(
                        "Duplicate file detected for user %s: %s (existing doc: %s)",
                        user_id,
                        request.file_name,
                        existing.id,
                    )
                    return UploadRegisterResponse(
                        document_id=str(existing.id),
                        file_name=existing.file_name,
                        status=existing.status,
                        message="File already exists (duplicate detected)",
                    )

                # Create document record
                document = Document(
                    user_id=uuid.UUID(user_id),
                    file_name=request.file_name,
                    storage_path=request.storage_path,
                    mime=request.mime,
                    size_bytes=request.size_bytes,
                    sha256=sha256,
                    status="uploaded",
                )

                session.add(document)
                await session.flush()

                logger.info(
                    "Upload registered: %s (%d bytes, %s) for user %s, document_id=%s",
                    request.file_name,
                    request.size_bytes,
                    request.mime,
                    user_id,
                    document.id,
                )

                return UploadRegisterResponse(
                    document_id=str(document.id),
                    file_name=document.file_name,
                    status=document.status,
                    message="Upload registered successfully. Ingestion will begin shortly.",
                )

    except HTTPException:
        raise
    except QuotaExceededError as e:
        logger.warning("Quota exceeded for user %s: %s", user_id, str(e))
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=e.message) from e
    except DatabaseError as e:
        logger.error("Database error during upload registration for user %s: %s", user_id, str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database operation failed",
        ) from e
    except Exception as e:
        logger.exception("Failed to register upload for user %s: %s", user_id, str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to register upload",
        ) from e


@router.get(
    "/documents",
    response_model=DocumentListResponse,
    summary="List user documents",
    description="Get list of documents uploaded by the authenticated user.",
)
async def list_documents(user_id: AuthenticatedUser) -> DocumentListResponse:
    """List documents for authenticated user.

    Returns user's documents with metadata including status, file name,
    size, upload date, and ingestion status.

    Args:
        user_id: Authenticated user ID from JWT token

    Returns:
        DocumentListResponse with list of documents

    Raises:
        HTTPException: If database query fails
    """
    from backend.app.db.models import Document
    from backend.persistence.rls import rls_context
    from sqlalchemy import select

    try:
        async with get_session() as session:
            async with rls_context(session, user_id):
                # Query documents for user
                result = await session.execute(
                    select(Document)
                    .where(Document.user_id == uuid.UUID(user_id))
                    .order_by(Document.created_at.desc())
                )
                documents = result.scalars().all()

                # Convert to response format
                document_list = [
                    {
                        "id": str(doc.id),
                        "file_name": doc.file_name,
                        "mime": doc.mime,
                        "size_bytes": doc.size_bytes,
                        "status": doc.status,
                        "created_at": doc.created_at.isoformat(),
                    }
                    for doc in documents
                ]

            logger.info("Returning %d documents for user %s", len(document_list), user_id)
            return DocumentListResponse(documents=document_list)

    except DatabaseError as e:
        logger.error("Database error listing documents for user %s: %s", user_id, str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database operation failed",
        ) from e
    except Exception as e:
        logger.exception("Failed to list documents for user %s: %s", user_id, str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to list documents",
        ) from e


@router.delete(
    "/documents/{document_id}",
    response_model=DocumentDeleteResponse,
    status_code=status.HTTP_200_OK,
    summary="Delete a document",
    description="Delete a document and all associated chunks, embeddings, and storage file.",
)
async def delete_document(
    document_id: str,
    user_id: AuthenticatedUser,
) -> DocumentDeleteResponse:
    """Delete a document and all associated data.

    This endpoint:
    1. Validates the document exists and belongs to the user
    2. Deletes the database record (chunks and embeddings cascade automatically)
    3. Deletes the file from Supabase Storage

    Args:
        document_id: UUID of the document to delete
        user_id: Authenticated user ID from JWT token

    Returns:
        DocumentDeleteResponse confirming deletion

    Raises:
        HTTPException: If document not found or deletion fails
    """
    from backend.app.core.supabase import get_supabase_storage_client
    from backend.app.db.models import Document
    from backend.persistence.rls import rls_context
    from sqlalchemy import select

    try:
        # Validate document_id is a valid UUID
        try:
            doc_uuid = uuid.UUID(document_id)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid document ID format",
            )

        async with get_session() as session:
            async with rls_context(session, user_id):
                # Find the document
                result = await session.execute(
                    select(Document).where(
                        Document.id == doc_uuid,
                        Document.user_id == uuid.UUID(user_id),
                    )
                )
                document = result.scalar_one_or_none()

                if not document:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Document not found or access denied",
                    )

                # Store storage path before deletion
                storage_path = document.storage_path

                # Delete database record (cascades to chunks and embeddings)
                await session.delete(document)
                await session.flush()

                logger.info(
                    "Deleted document %s (%s) for user %s",
                    document_id,
                    document.file_name,
                    user_id,
                )

        # Delete file from Supabase Storage
        try:
            storage_client = get_supabase_storage_client()
            storage_client.delete_file("letters", storage_path, user_id)
        except Exception as e:
            # Log but don't fail if storage deletion fails (DB record is already deleted)
            logger.warning(
                "Failed to delete storage file %s for document %s: %s",
                storage_path,
                document_id,
                str(e),
            )

        return DocumentDeleteResponse(
            document_id=document_id,
            message="Document deleted successfully",
        )

    except HTTPException:
        raise
    except DatabaseError as e:
        logger.error("Database error deleting document %s for user %s: %s", document_id, user_id, str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database operation failed",
        ) from e
    except StorageError as e:
        logger.error("Storage error deleting document %s for user %s: %s", document_id, user_id, str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Storage operation failed",
        ) from e
    except Exception as e:
        logger.exception("Failed to delete document %s for user %s: %s", document_id, user_id, str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to delete document",
        ) from e


@router.get(
    "/usage",
    summary="Get user usage statistics",
    description="Get current usage and quota information for authenticated user.",
)
async def get_usage(
    user_id: AuthenticatedUser,
    config: Annotated[JobCopilotConfig, Depends(get_jobcopilot_config)],
) -> JSONResponse:
    """Get usage statistics for authenticated user.

    This endpoint:
    1. Authenticates user via JWT token
    2. Retrieves user's plan from database
    3. Calculates files_used (count of indexed documents)
    4. Calculates generations_used based on plan type:
       - 'lifetime': total count
       - 'monthly': current month count
       - 'none': always 0 (unlimited)

    Args:
        user_id: Authenticated user ID from JWT token
        config: JobCopilot configuration with plan limits

    Returns:
        JSON with usage statistics including plan, quotas, and current usage

    Raises:
        HTTPException: If database query fails
    """
    try:
        async with get_session() as session:
            # Ensure profile exists (creates with default 'registered' if new user)
            profile = await ensure_user_profile(session, user_id)

            # Get plan configuration
            plan_name = profile.plan
            if plan_name == "registered":
                plan_config = config.plans.registered
            elif plan_name == "subscribed":
                plan_config = config.plans.subscribed
            elif plan_name == "premium":
                plan_config = config.plans.premium
            else:
                logger.error("Unknown plan type: %s for user: %s", plan_name, user_id)
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Invalid plan configuration",
                )

            # Calculate usage
            files_used = await get_user_files_count(session, user_id)
            generations_used = await get_user_generations_count(
                session, user_id, plan_config.generation_cap_type
            )

            logger.info(
                "Usage retrieved for user %s: plan=%s, files=%d/%d, generations=%d/%s",
                user_id,
                plan_name,
                files_used,
                plan_config.file_cap,
                generations_used,
                plan_config.generation_cap or "unlimited",
            )

            return JSONResponse(
                {
                    "plan": plan_name,
                    "file_cap": plan_config.file_cap,
                    "files_used": files_used,
                    "generation_cap": plan_config.generation_cap,
                    "generation_cap_type": plan_config.generation_cap_type,
                    "generations_used": generations_used,
                }
            )

    except HTTPException:
        raise
    except DatabaseError as e:
        logger.error("Database error retrieving usage for user %s: %s", user_id, str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database operation failed",
        ) from e
    except Exception as e:
        logger.exception("Failed to retrieve usage for user %s: %s", user_id, str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to retrieve usage statistics",
        ) from e
