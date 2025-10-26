"""API route registrations for JobCopilot."""

from fastapi import APIRouter

from backend.app.api.routes.chat import router as chat_router
from backend.app.api.routes.downloads import router as downloads_router
from backend.app.api.routes.generate import router as generate_router
from backend.app.api.routes.rag import router as rag_router
from backend.app.api.routes.status import router as status_router
from backend.app.api.routes.upload import router as upload_router

api_router = APIRouter()

# Core routes
api_router.include_router(status_router, prefix="", tags=["status"])
api_router.include_router(chat_router, prefix="", tags=["chat"])
api_router.include_router(rag_router, prefix="", tags=["rag"])

# JobCopilot routes
api_router.include_router(upload_router, prefix="", tags=["upload"])
api_router.include_router(generate_router, prefix="", tags=["generation"])
api_router.include_router(downloads_router, prefix="", tags=["downloads"])
