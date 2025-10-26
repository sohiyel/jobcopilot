"""Chat endpoint for LLM interactions."""

import logging

from fastapi import APIRouter, HTTPException, Request

from backend.app.api.errors import handle_provider_errors
from backend.app.api.schemas.chat import ChatRequest, ChatResponse
from backend.app.exceptions import ModerationError
from backend.orchestrator.chat import process_chat_request
from backend.security import ModerationDecision, moderate_content

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post("/chat", response_model=ChatResponse, summary="Process chat message")
@handle_provider_errors("POST /chat")
async def chat(request: Request, chat_request: ChatRequest) -> ChatResponse:
    """Process a chat message through the LLM pipeline.

    This endpoint:
    1. Validates the input request
    2. Orchestrates LLM call with optional RAG/tools
    3. Returns structured response with timing and usage

    Note: Rate limiting is applied at the application level via SlowAPI middleware.

    Args:
        request: FastAPI request object
        chat_request: Validated chat request

    Returns:
        ChatResponse with generated message and metadata

    Raises:
        HTTPException: For validation errors, provider errors, or rate limits
    """
    logger.info(
        "Chat request received: message_length=%d, session_id=%s",
        len(chat_request.message),
        chat_request.session_id,
    )

    # S8: Input moderation check
    try:
        moderation_result = moderate_content(
            chat_request.message, context={"session_id": chat_request.session_id}
        )

        if moderation_result.decision == ModerationDecision.BLOCK:
            logger.warning(
                "Chat request blocked by moderation: session_id=%s, reason=%s",
                chat_request.session_id,
                moderation_result.reason,
            )
            raise ModerationError(
                message=f"Content moderation failed: {moderation_result.reason}",
                reason=moderation_result.reason,
            )

        if moderation_result.decision == ModerationDecision.FLAG:
            logger.warning(
                "Chat request flagged by moderation: session_id=%s, reason=%s",
                chat_request.session_id,
                moderation_result.reason,
            )
            # Allow but log the flag for monitoring
    except ModerationError as e:
        # Convert to HTTP exception for API response
        raise HTTPException(status_code=400, detail=e.message) from e
    except Exception as e:
        # Fail closed: if moderation check fails, block the request
        logger.error(
            "Moderation check failed: session_id=%s, error=%s",
            chat_request.session_id,
            e,
            exc_info=True,
        )
        raise HTTPException(status_code=500, detail="Security check failed") from e

    response = await process_chat_request(
        message=chat_request.message,
        session_id=chat_request.session_id,
        enable_rag=chat_request.enable_rag,
        enable_tools=chat_request.enable_tools,
        temperature=chat_request.temperature,
        max_tokens=chat_request.max_tokens,
        stream=chat_request.stream,
    )

    return response
