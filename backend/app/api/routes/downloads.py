"""Download API routes for TXT and PDF generation exports.

This endpoint implements B7 requirements:
- Download generated motivation letters as plain text
- Generate and download PDFs on-demand
- Secure access via JWT authentication and RLS
"""

import logging
import uuid
from io import BytesIO

import httpx
from fastapi import APIRouter, HTTPException, status
from fastapi.responses import Response, StreamingResponse

from backend.app.core.auth import AuthenticatedUser
from backend.app.core.supabase import get_supabase_storage_client
from backend.app.db.models import Generation
from backend.rag.pdf_generator import generate_pdf
from backend.persistence.database import get_session
from backend.persistence.rls import rls_context
from sqlalchemy import select

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/generations", tags=["downloads"])


@router.get(
    "/{generation_id}/txt",
    response_class=Response,
    status_code=status.HTTP_200_OK,
    summary="Download motivation letter as TXT",
    description="Download a generated motivation letter as plain text file.",
)
async def download_txt(
    generation_id: str,
    user_id: AuthenticatedUser,
) -> Response:
    """Download a motivation letter as plain text.

    Args:
        generation_id: UUID of the generation record
        user_id: Authenticated user ID from JWT

    Returns:
        Plain text file with motivation letter content

    Raises:
        HTTPException 404: Generation not found or user doesn't have access
        HTTPException 500: Download failed
    """
    try:
        async with get_session() as session:
            async with rls_context(session, user_id):
                # Fetch generation record with RLS enforcement
                stmt = select(Generation).where(Generation.id == uuid.UUID(generation_id))
                result = await session.execute(stmt)
                generation = result.scalar_one_or_none()

                if not generation:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Generation not found or you don't have access to it",
                    )

                # Return text as downloadable file
                filename = f"motivation-letter-{generation_id}.txt"
                return Response(
                    content=generation.output_text,
                    media_type="text/plain",
                    headers={
                        "Content-Disposition": f'attachment; filename="{filename}"',
                        "Content-Type": "text/plain; charset=utf-8",
                    },
                )

    except HTTPException:
        raise
    except ValueError as e:
        logger.warning("Invalid generation_id format: %s", generation_id)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid generation ID format",
        ) from e
    except Exception as e:
        logger.exception("Failed to download TXT for generation %s: %s", generation_id, str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to download text file",
        ) from e


@router.get(
    "/{generation_id}/pdf",
    response_class=StreamingResponse,
    status_code=status.HTTP_200_OK,
    summary="Download motivation letter as PDF",
    description="Generate and download a motivation letter as PDF. PDF is generated on-demand and cached in storage.",
)
async def download_pdf(
    generation_id: str,
    user_id: AuthenticatedUser,
) -> StreamingResponse:
    """Download a motivation letter as PDF.

    This endpoint:
    1. Checks if user has access to the generation
    2. Checks if PDF already exists in storage
    3. If not: generates PDF, uploads to storage, updates record
    4. Streams PDF to client

    Args:
        generation_id: UUID of the generation record
        user_id: Authenticated user ID from JWT

    Returns:
        PDF file stream

    Raises:
        HTTPException 404: Generation not found or user doesn't have access
        HTTPException 500: PDF generation/download failed
    """
    try:
        async with get_session() as session:
            async with rls_context(session, user_id):
                # Fetch generation record with RLS enforcement
                stmt = select(Generation).where(Generation.id == uuid.UUID(generation_id))
                result = await session.execute(stmt)
                generation = result.scalar_one_or_none()

                if not generation:
                    raise HTTPException(
                        status_code=status.HTTP_404_NOT_FOUND,
                        detail="Generation not found or you don't have access to it",
                    )

                # Check if PDF already exists
                pdf_bytes = None
                if generation.pdf_storage_path:
                    # Try to download existing PDF from storage
                    try:
                        storage_client = get_supabase_storage_client()
                        pdf_bytes = storage_client.download_file(
                            bucket="letters",
                            path=generation.pdf_storage_path,
                            user_id=user_id,
                        )
                        logger.info(
                            "Downloaded existing PDF for generation %s from storage",
                            generation_id,
                        )
                    except Exception as e:
                        logger.warning(
                            "Failed to download existing PDF from storage, will regenerate: %s",
                            str(e),
                        )
                        pdf_bytes = None

                # Generate PDF if not exists or download failed
                if not pdf_bytes:
                    logger.info("Generating new PDF for generation %s", generation_id)

                    # Generate PDF
                    pdf_bytes = generate_pdf(
                        output_text=generation.output_text,
                        job_title=generation.job_title,
                        generation_date=generation.created_at,
                    )

                    # Upload to storage
                    try:
                        storage_client = get_supabase_storage_client()
                        storage_path = f"{user_id}/pdfs/{generation_id}.pdf"

                        # Upload using direct API (not signed URL for simplicity)
                        upload_url = f"{storage_client.storage_url}/object/letters/{storage_path}"
                        headers = {
                            "Authorization": f"Bearer {storage_client.service_role_key}",
                            "apikey": storage_client.service_role_key,
                            "Content-Type": "application/pdf",
                        }

                        async with httpx.AsyncClient() as client:
                            response = await client.post(
                                upload_url, content=pdf_bytes, headers=headers, timeout=30.0
                            )
                            response.raise_for_status()

                        # Update generation record with storage path
                        generation.pdf_storage_path = storage_path
                        await session.commit()

                        logger.info(
                            "Uploaded PDF for generation %s to storage at %s",
                            generation_id,
                            storage_path,
                        )

                    except Exception as e:
                        logger.error(
                            "Failed to upload PDF to storage for generation %s: %s",
                            generation_id,
                            str(e),
                        )
                        # Continue anyway - we can still return the PDF bytes

                # Stream PDF to client
                pdf_stream = BytesIO(pdf_bytes)
                filename = f"motivation-letter-{generation_id}.pdf"

                return StreamingResponse(
                    pdf_stream,
                    media_type="application/pdf",
                    headers={
                        "Content-Disposition": f'attachment; filename="{filename}"',
                        "Content-Type": "application/pdf",
                    },
                )

    except HTTPException:
        raise
    except ValueError as e:
        logger.warning("Invalid generation_id format or PDF generation failed: %s", str(e))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e
    except Exception as e:
        logger.exception("Failed to download PDF for generation %s: %s", generation_id, str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to generate or download PDF",
        ) from e
