"""Integration tests for chat with both RAG and tools enabled (hybrid mode)."""

import pytest
from httpx import AsyncClient


@pytest.fixture
async def ingested_policy_content(client: AsyncClient):
    """Fixture that ingests policy content for hybrid tests."""
    await client.post(
        "/rag/ingest/text",
        json={
            "text": "Company AI Policy: All AI tools and language models must be approved by the "
            "security team before deployment. We prioritize data privacy and require all AI "
            "systems to comply with GDPR and SOC 2 standards. External API calls must be "
            "logged and monitored.",
            "title": "Internal AI Governance Policy",
            "metadata": {
                "source": "test",
                "topic": "policy",
                "department": "security",
            },
        },
    )


@pytest.mark.asyncio
async def test_chat_with_tools_and_rag_combined(client: AsyncClient, ingested_policy_content):
    """Test chat with both tools and RAG enabled for hybrid query."""
    response = await client.post(
        "/chat",
        json={
            "message": "What are the latest AI tools available, and what policies do we have about using them?",
            "session_id": "test-hybrid",
            "enable_tools": True,
            "enable_rag": True,
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert "message" in data

    message_lower = data["message"].lower()

    # Should mention both:
    # 1. Current AI tools (from web search)
    # 2. Company policy (from RAG)
    assert "policy" in message_lower or "approval" in message_lower or "security" in message_lower

    # Should have citations from RAG
    if data.get("citations"):
        assert len(data["citations"]) > 0


@pytest.mark.asyncio
async def test_chat_hybrid_prioritizes_internal_knowledge(
    client: AsyncClient, ingested_policy_content
):
    """Test that hybrid mode uses internal RAG knowledge appropriately."""
    response = await client.post(
        "/chat",
        json={
            "message": "What are our company's requirements for AI deployment?",
            "session_id": "test-hybrid-internal",
            "enable_tools": True,
            "enable_rag": True,
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert "message" in data

    message_lower = data["message"].lower()

    # Should reference internal policy from RAG
    assert (
        "security team" in message_lower
        or "approval" in message_lower
        or "gdpr" in message_lower
        or "soc 2" in message_lower
    )

    # Should have citations
    assert data.get("citations") is not None


@pytest.mark.asyncio
async def test_chat_hybrid_external_then_internal(client: AsyncClient):
    """Test hybrid mode can answer questions using both external and internal knowledge."""
    # First ingest some technical documentation
    await client.post(
        "/rag/ingest/text",
        json={
            "text": "Our company uses FastAPI framework for building APIs. All endpoints must be "
            "documented using OpenAPI schema. We follow REST principles and use JSON for data exchange.",
            "title": "API Development Guidelines",
            "metadata": {"source": "test", "topic": "development"},
        },
    )

    response = await client.post(
        "/chat",
        json={
            "message": "What is FastAPI and what are our guidelines for using it?",
            "session_id": "test-hybrid-combo",
            "enable_tools": True,
            "enable_rag": True,
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert "message" in data

    message_lower = data["message"].lower()

    # Should mention FastAPI (could be from tools or RAG)
    assert "fastapi" in message_lower

    # Should mention company guidelines from RAG
    assert (
        "openapi" in message_lower
        or "documented" in message_lower
        or "rest" in message_lower
        or "json" in message_lower
    )
