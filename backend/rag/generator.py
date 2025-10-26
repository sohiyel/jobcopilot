"""Motivation letter generator using RAG and OpenAI.

This module implements the core generation logic for JobCopilot, including:
- Retrieval of relevant chunks from user's prior letters
- Style analysis
- Generation with guardrails to prevent fabrication
"""

import logging
import os
import uuid
from dataclasses import dataclass
from typing import Any

from backend.observability import trace_operation
from backend.providers.factory import get_provider
from backend.providers.base import LLMProviderOptions
from backend.rag.embeddings import OpenAIEmbeddingProvider
from backend.rag.retrieval import RAGRetriever
from backend.rag.store import VectorStore
from backend.rag.prompts import build_generation_prompt, build_style_analysis_prompt

logger = logging.getLogger(__name__)


@dataclass
class GenerationResult:
    """Result of motivation letter generation."""

    output_text: str
    model: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    retrieved_chunk_ids: list[int]
    style_notes: str | None = None


class MotivationLetterGenerator:
    """Generator for motivation letters using RAG."""

    def __init__(
        self,
        openai_api_key: str,
        embedding_model: str,
        chat_model: str,
        top_k: int = 12,
        temperature: float = 0.7,
    ):
        """Initialize motivation letter generator.

        Args:
            openai_api_key: OpenAI API key
            embedding_model: Embedding model name (e.g., text-embedding-3-small)
            chat_model: Chat model name (e.g., gpt-4o-mini)
            top_k: Number of chunks to retrieve
            temperature: Generation temperature
        """
        self.openai_api_key = openai_api_key
        self.chat_model = chat_model
        self.temperature = temperature
        self.top_k = top_k

        # Initialize embedding provider
        self.embedding_provider = OpenAIEmbeddingProvider(
            api_key=openai_api_key,
            model=embedding_model,
        )

        # Initialize LLM provider
        self.llm_provider = get_provider(
            provider_name="openai",
            config={
                "api_key": openai_api_key,
                "model": chat_model,
                "temperature": temperature,
            },
        )

    @trace_operation(
        name="gen.generate_letter",
        run_type="chain",
        tags=["jobcopilot", "generation"],
    )
    async def generate(
        self,
        user_id: str | uuid.UUID,
        job_title: str | None,
        job_description: str,
        vector_store: VectorStore,
    ) -> GenerationResult:
        """Generate a motivation letter for a job application.

        Args:
            user_id: User ID for filtering documents
            job_title: Optional job title
            job_description: Job description text
            vector_store: Vector store with user's documents

        Returns:
            GenerationResult with output text and metadata

        Raises:
            ValueError: If no indexed documents found for user
            Exception: If generation fails
        """
        user_id_str = str(user_id)

        # Step 1: Retrieve relevant chunks
        contexts = await self._trace_retrieve(
            user_id_str,
            job_title,
            job_description,
            vector_store,
        )

        if not contexts:
            raise ValueError(
                "No indexed documents found. Please upload and index at least one motivation letter."
            )

        retrieved_chunks = [ctx.text for ctx in contexts]
        chunk_ids = [ctx.chunk_id for ctx in contexts]
        avg_similarity = sum(ctx.similarity_score for ctx in contexts) / len(contexts)

        logger.info(
            "Retrieved %d chunks for user %s (avg similarity: %.3f)",
            len(contexts),
            user_id_str,
            avg_similarity,
        )

        # Step 2: Analyze writing style
        style_notes, style_usage = await self._trace_style_analysis(retrieved_chunks, user_id_str)

        logger.info("Style analysis completed for user %s", user_id_str)

        # Step 3: Generate motivation letter
        output_text, generation_response = await self._trace_generation(
            job_title,
            job_description,
            style_notes,
            retrieved_chunks,
            user_id_str,
        )

        # Calculate tokens (include both style analysis and generation)
        style_tokens = style_usage.total_tokens if style_usage else 0
        if generation_response.usage:
            prompt_tokens = generation_response.usage.prompt_tokens + (style_usage.prompt_tokens if style_usage else 0)
            completion_tokens = generation_response.usage.completion_tokens + (style_usage.completion_tokens if style_usage else 0)
            total_tokens = generation_response.usage.total_tokens + style_tokens
        else:
            prompt_tokens = style_usage.prompt_tokens if style_usage else 0
            completion_tokens = style_usage.completion_tokens if style_usage else 0
            total_tokens = style_tokens

        logger.info(
            "Generated motivation letter for user %s (%d words, %d tokens)",
            user_id_str,
            len(output_text.split()),
            total_tokens,
        )

        return GenerationResult(
            output_text=output_text,
            model=self.chat_model,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            retrieved_chunk_ids=chunk_ids,
            style_notes=style_notes,
        )

    @trace_operation(
        name="gen.rag_retrieve",
        run_type="retriever",
        tags=["jobcopilot", "generation", "rag"],
    )
    async def _trace_retrieve(
        self,
        user_id: str,
        job_title: str | None,
        job_description: str,
        vector_store: VectorStore,
    ) -> list:
        """Retrieve relevant chunks with tracing.

        Args:
            user_id: User ID for filtering
            job_title: Optional job title
            job_description: Job description
            vector_store: Vector store

        Returns:
            List of retrieved contexts
        """
        try:
            retriever = RAGRetriever(
                embedding_provider=self.embedding_provider,
                vector_store=vector_store,
                top_k=self.top_k,
            )

            query = f"{job_title}: {job_description}" if job_title else job_description

            contexts = await retriever.retrieve(
                query=query,
                user_id=user_id,  # CRITICAL: Pass user_id for filtering
                top_k=self.top_k,
                use_mmr=True,
            )

            logger.debug("Retrieved %d contexts for user %s", len(contexts), user_id)
            return contexts
        except Exception as e:
            logger.error("RAG retrieval error for user %s: %s", user_id, str(e))
            raise

    @trace_operation(
        name="gen.style_analysis",
        run_type="llm",
        tags=["jobcopilot", "generation", "style"],
    )
    async def _trace_style_analysis(self, retrieved_chunks: list[str], user_id: str) -> tuple[str, Any]:
        """Analyze writing style with tracing.

        Args:
            retrieved_chunks: List of retrieved text chunks
            user_id: User ID for logging

        Returns:
            Tuple of (style notes string, usage info)
        """
        try:
            style_prompt = build_style_analysis_prompt(retrieved_chunks)

            style_response = await self.llm_provider.generate(
                prompt=style_prompt,
                options=LLMProviderOptions(
                    model=self.chat_model,
                    temperature=0.3,
                    max_tokens=200,
                ),
            )

            style_notes = style_response.content.strip()
            logger.debug("Style analysis complete for user %s", user_id)
            return style_notes, style_response.usage
        except Exception as e:
            logger.error("Style analysis error for user %s: %s", user_id, str(e))
            raise

    @trace_operation(
        name="gen.llm_generate",
        run_type="llm",
        tags=["jobcopilot", "generation", "openai"],
    )
    async def _trace_generation(
        self,
        job_title: str | None,
        job_description: str,
        style_notes: str,
        retrieved_chunks: list[str],
        user_id: str,
    ) -> tuple[str, Any]:
        """Generate letter with tracing.

        Args:
            job_title: Optional job title
            job_description: Job description
            style_notes: Style analysis notes
            retrieved_chunks: Retrieved chunks
            user_id: User ID for logging

        Returns:
            Tuple of (output_text, generation_response)
        """
        try:
            generation_prompt = build_generation_prompt(
                job_title=job_title,
                job_description=job_description,
                style_notes=style_notes,
                retrieved_chunks=retrieved_chunks,
            )

            generation_response = await self.llm_provider.generate(
                prompt=generation_prompt,
                options=LLMProviderOptions(
                    model=self.chat_model,
                    temperature=self.temperature,
                    max_tokens=1200,
                ),
            )

            output_text = generation_response.content.strip()
            logger.debug(
                "Letter generation complete for user %s (%d words)",
                user_id,
                len(output_text.split()),
            )
            return output_text, generation_response
        except Exception as e:
            logger.error("Letter generation error for user %s: %s", user_id, str(e))
            raise


def create_generator_from_config() -> MotivationLetterGenerator:
    """Create generator from environment configuration.

    Returns:
        Configured MotivationLetterGenerator instance

    Raises:
        RuntimeError: If required environment variables are missing
    """
    from backend.app.core.config import get_jobcopilot_config

    openai_api_key = os.environ.get("OPENAI_API_KEY")
    if not openai_api_key:
        raise RuntimeError("OPENAI_API_KEY environment variable is required")

    config = get_jobcopilot_config()

    return MotivationLetterGenerator(
        openai_api_key=openai_api_key,
        embedding_model=config.models.embed,
        chat_model=config.models.chat,
        top_k=config.rag.top_k,
        temperature=0.7,  # Default for generation
    )
