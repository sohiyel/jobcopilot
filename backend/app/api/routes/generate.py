"""Generate API route for motivation letter generation.

This endpoint implements the core JobCopilot functionality:
- Enforces plan-based quotas (files, generations)
- Applies Premium rate limiting
- Generates personalized motivation letters via RAG
- Tracks token usage
"""

import logging
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from backend.app.api.schemas.generate import GenerateRequest, GenerateResponse
from backend.app.core.auth import AuthenticatedUser
from backend.app.core.config import JobCopilotConfig, get_jobcopilot_config, get_plan_config
from backend.app.core.rate_limit import check_premium_rate_limit, rpm_to_seconds
from backend.app.db import ensure_user_profile, get_user_files_count, get_user_generations_count
from backend.app.db.models import Generation
from backend.app.exceptions import DatabaseError, QuotaExceededError, RAGError, RateLimitError
from backend.rag.generator import create_generator_from_config
from backend.persistence.database import get_session
from backend.persistence.rls import rls_context
from backend.rag.store import VectorStore

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["generation"])


@router.post(
    "/generate",
    response_model=GenerateResponse,
    status_code=status.HTTP_200_OK,
    summary="Generate motivation letter",
    description="Generate a personalized motivation letter using RAG over user's uploaded documents. Enforces plan quotas and rate limits.",
)
async def generate_motivation_letter(
    request: GenerateRequest,
    user_id: AuthenticatedUser,
    config: Annotated[JobCopilotConfig, Depends(get_jobcopilot_config)],
) -> GenerateResponse:
    """Generate a motivation letter for the authenticated user.

    This endpoint:
    1. Validates user has at least one indexed document
    2. Checks file quota is not exceeded
    3. Checks generation quota based on plan type
    4. Applies Premium rate limiting if applicable
    5. Generates letter using RAG over user's documents
    6. Persists generation record with token counts
    7. Returns generated text

    Args:
        request: Generation request with job title and description
        user_id: Authenticated user ID from JWT
        config: JobCopilot configuration

    Returns:
        GenerateResponse with generated letter and metadata

    Raises:
        HTTPException 400: No indexed documents found
        HTTPException 403: Quota exceeded or rate limited
        HTTPException 500: Generation failed
    """
    try:
        async with get_session() as session:
            async with rls_context(session, user_id):
                # Step 1: Get user profile and plan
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

                logger.info(
                    "Generation request from user %s (plan: %s)",
                    user_id,
                    plan_name,
                )

                # Step 2: Check if user has any indexed documents
                files_count = await get_user_files_count(session, user_id)
                if files_count == 0:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="No indexed documents found. Please upload and index at least one motivation letter before generating.",
                    )

                # Step 3: Check generation quota
                generations_used = await get_user_generations_count(
                    session, user_id, plan_config.generation_cap_type
                )

                # For plans with generation caps, enforce the limit
                if plan_config.generation_cap_type != "none":
                    if (
                        plan_config.generation_cap is not None
                        and generations_used >= plan_config.generation_cap
                    ):
                        cap_description = (
                            f"{plan_config.generation_cap} per {plan_config.generation_cap_type}"
                            if plan_config.generation_cap_type == "monthly"
                            else f"{plan_config.generation_cap} {plan_config.generation_cap_type}"
                        )
                        raise HTTPException(
                            status_code=status.HTTP_403_FORBIDDEN,
                            detail=f"Generation quota exceeded. Your {plan_name} plan allows {cap_description}. You have used {generations_used}.",
                        )

                # Step 4: Apply Premium rate limiting if applicable
                if plan_name == "premium" and plan_config.rpm > 0:
                    rate_limit_seconds = rpm_to_seconds(plan_config.rpm)
                    is_allowed, wait_seconds = await check_premium_rate_limit(
                        session, user_id, rate_limit_seconds
                    )

                    if not is_allowed:
                        raise HTTPException(
                            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                            detail=f"Rate limit exceeded. Please wait {wait_seconds:.0f} seconds before generating again.",
                            headers={"Retry-After": str(int(wait_seconds))},
                        )

                # Step 5: Generate motivation letter
                logger.info("Starting generation for user %s", user_id)

                # Create generator and vector store
                generator = create_generator_from_config()
                vector_store = VectorStore()

                result = await generator.generate(
                    user_id=user_id,
                    job_title=request.job_title,
                    job_description=request.job_description,
                    vector_store=vector_store,
                )

                # Step 6: Persist generation record
                generation = Generation(
                    user_id=uuid.UUID(user_id),
                    job_title=request.job_title,
                    job_description=request.job_description,
                    model=result.model,
                    prompt_tokens=result.prompt_tokens,
                    completion_tokens=result.completion_tokens,
                    output_text=result.output_text,
                    pdf_storage_path=None,  # PDF generation in B7
                )

                session.add(generation)
                await session.flush()

                generation_id = str(generation.id)
                created_at = generation.created_at.isoformat()

                logger.info(
                    "Generation completed for user %s: %s (%d tokens, %d words)",
                    user_id,
                    generation_id,
                    result.total_tokens,
                    len(result.output_text.split()),
                )

                return GenerateResponse(
                    generation_id=generation_id,
                    output_text=result.output_text,
                    job_title=request.job_title,
                    model=result.model,
                    prompt_tokens=result.prompt_tokens,
                    completion_tokens=result.completion_tokens,
                    total_tokens=result.total_tokens,
                    created_at=created_at,
                    word_count=len(result.output_text.split()),
                )

    except HTTPException:
        raise
    except QuotaExceededError as e:
        logger.warning("Quota exceeded for user %s: %s", user_id, str(e))
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=e.message) from e
    except RateLimitError as e:
        logger.warning("Rate limit exceeded for user %s: %s", user_id, str(e))
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=e.message,
            headers={"Retry-After": str(e.retry_after or 60)},
        ) from e
    except ValueError as e:
        # Handle no documents found error from generator
        logger.warning("Generation failed for user %s: %s", user_id, str(e))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        ) from e
    except RAGError as e:
        logger.error("RAG error during generation for user %s: %s", user_id, str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="RAG operation failed during generation",
        ) from e
    except DatabaseError as e:
        logger.error("Database error during generation for user %s: %s", user_id, str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database operation failed",
        ) from e
    except Exception as e:
        logger.exception("Failed to generate motivation letter for user %s: %s", user_id, str(e))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to generate motivation letter. Please try again later.",
        ) from e
