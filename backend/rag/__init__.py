"""RAG module for JobCopilot motivation letter generation."""

import logging

from backend.app.exceptions import IngestionError
from backend.rag.agent_chunker import AgentChunker
from backend.rag.embeddings import EmbeddingProvider, OpenAIEmbeddingProvider
from backend.rag.generator import MotivationLetterGenerator
from backend.rag.ingestion import DocumentIngestionPipeline
from backend.rag.models import Chunk, Document, Embedding
from backend.rag.pdf_generator import MotivationLetterPDF
from backend.rag.retrieval import RAGRetriever, RetrievedContext
from backend.rag.splitter import TextChunk, TokenAwareTextSplitter
from backend.rag.store import VectorStore

logger = logging.getLogger(__name__)

__all__ = [
    "AgentChunker",
    "Chunk",
    "Document",
    "DocumentIngestionPipeline",
    "Embedding",
    "EmbeddingProvider",
    "IngestionError",
    "MotivationLetterGenerator",
    "MotivationLetterPDF",
    "OpenAIEmbeddingProvider",
    "RAGRetriever",
    "RetrievedContext",
    "TextChunk",
    "TokenAwareTextSplitter",
    "VectorStore",
    "get_embedding_provider",
    "get_retriever",
    "get_vector_store",
    "get_text_splitter",
]


def get_embedding_provider() -> OpenAIEmbeddingProvider:
    """Get configured OpenAI embedding provider.

    Returns:
        OpenAIEmbeddingProvider: Configured embedding provider

    Raises:
        ValueError: If OpenAI API key is not configured
    """
    from backend.app.core.settings import get_settings

    settings = get_settings()
    api_key = settings.openai_api_key.get_secret_value() if settings.openai_api_key else None
    if not api_key:
        raise ValueError("OpenAI API key not configured")

    return OpenAIEmbeddingProvider(
        api_key=api_key,
        model=settings.rag_embedding_model,
        timeout=settings.llm_timeout,
        max_retries=settings.llm_max_retries,
    )


def get_retriever(
    top_k: int | None = None,
    mmr_diversity: float | None = None,
    min_similarity: float | None = None,
) -> RAGRetriever:
    """Get configured RAG retriever with vector store and embedding provider.

    Args:
        top_k: Number of chunks to retrieve (defaults to settings.rag_top_k)
        mmr_diversity: MMR diversity score (defaults to settings.rag_mmr_diversity)
        min_similarity: Minimum similarity threshold (defaults to settings.rag_min_similarity)

    Returns:
        RAGRetriever: Configured retriever instance

    Raises:
        ValueError: If OpenAI API key is not configured
    """
    from backend.app.core.settings import get_settings

    settings = get_settings()
    embedding_provider = get_embedding_provider()
    vector_store = get_vector_store()

    return RAGRetriever(
        embedding_provider=embedding_provider,
        vector_store=vector_store,
        top_k=top_k or settings.rag_top_k,
        mmr_diversity=mmr_diversity if mmr_diversity is not None else settings.rag_mmr_diversity,
        min_similarity=min_similarity if min_similarity is not None else settings.rag_min_similarity,
    )


def get_vector_store() -> VectorStore:
    """Get vector store instance.

    Returns:
        VectorStore: Vector store instance for document and chunk operations
    """
    return VectorStore()


def get_text_splitter() -> TokenAwareTextSplitter | AgentChunker:
    """Get configured text splitter (agent-based or token-aware).

    Returns either AgentChunker (if enabled) or TokenAwareTextSplitter (default).

    Returns:
        TokenAwareTextSplitter | AgentChunker: Configured text splitter
    """
    from backend.app.core.settings import get_settings

    settings = get_settings()

    # Use agent-based chunking if enabled
    if settings.rag_use_agent_chunker:
        api_key = settings.openai_api_key.get_secret_value() if settings.openai_api_key else None
        if not api_key:
            logger.warning("Agent chunker enabled but no API key, falling back to token splitter")
            return TokenAwareTextSplitter(
                chunk_size=settings.rag_chunk_size,
                chunk_overlap=settings.rag_chunk_overlap,
            )

        return AgentChunker(
            api_key=api_key,
            model=settings.rag_agent_chunker_model,
            fallback_chunk_size=settings.rag_chunk_size,
            fallback_chunk_overlap=settings.rag_chunk_overlap,
            timeout=settings.llm_timeout,
            max_retries=settings.llm_max_retries,
        )

    # Default to token-aware text splitter
    return TokenAwareTextSplitter(
        chunk_size=settings.rag_chunk_size,
        chunk_overlap=settings.rag_chunk_overlap,
    )
