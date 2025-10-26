"""Embedding provider interface and implementations for RAG."""

import logging
from abc import ABC, abstractmethod
from typing import List

import numpy as np
from openai import AsyncOpenAI
from tenacity import retry, stop_after_attempt, wait_exponential

logger = logging.getLogger(__name__)


class EmbeddingProvider(ABC):
    """Abstract base class for embedding providers."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Provider name."""
        pass

    @property
    @abstractmethod
    def dimension(self) -> int:
        """Embedding dimension."""
        pass

    @abstractmethod
    async def embed_texts(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings for a list of texts.

        Args:
            texts: List of text strings to embed

        Returns:
            List of embedding vectors (each vector is a list of floats)
        """
        pass

    async def embed_text(self, text: str) -> List[float]:
        """Generate embedding for a single text.

        Args:
            text: Text string to embed

        Returns:
            Embedding vector as a list of floats
        """
        embeddings = await self.embed_texts([text])
        return embeddings[0]


class OpenAIEmbeddingProvider(EmbeddingProvider):
    """OpenAI embedding provider using text-embedding-3-small (recommended) or text-embedding-ada-002."""

    def __init__(
        self,
        api_key: str,
        model: str = "text-embedding-3-small",
        timeout: int = 30,
        max_retries: int = 3,
    ):
        """Initialize OpenAI embedding provider.

        Args:
            api_key: OpenAI API key
            model: Embedding model name (default: text-embedding-3-small)
            timeout: Request timeout in seconds
            max_retries: Maximum number of retry attempts
        """
        self.client = AsyncOpenAI(api_key=api_key, timeout=timeout, max_retries=max_retries)
        self.model = model
        self._dimension = 1536  # Both ada-002 and 3-small use 1536 dimensions

    @property
    def name(self) -> str:
        """Provider name."""
        return f"openai-{self.model}"

    @property
    def dimension(self) -> int:
        """Embedding dimension."""
        return self._dimension

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=1, max=10),
        reraise=True,
    )
    async def embed_texts(self, texts: List[str]) -> List[List[float]]:
        """Generate embeddings for a list of texts using OpenAI API.

        Args:
            texts: List of text strings to embed

        Returns:
            List of embedding vectors

        Raises:
            Exception: If API call fails after retries
        """
        if not texts:
            return []

        logger.debug("Generating embeddings for %d texts with model %s", len(texts), self.model)

        try:
            # OpenAI API expects input to be list of strings
            response = await self.client.embeddings.create(
                input=texts,
                model=self.model,
            )

            # Extract embeddings from response
            embeddings = [item.embedding for item in response.data]

            logger.debug(
                "Generated %d embeddings, dimension: %d",
                len(embeddings),
                len(embeddings[0]) if embeddings else 0,
            )

            return embeddings

        except Exception as e:
            logger.error("Failed to generate embeddings: %s", str(e))
            raise


def cosine_similarity(vec1: List[float], vec2: List[float]) -> float:
    """Calculate cosine similarity between two vectors.

    Args:
        vec1: First vector
        vec2: Second vector

    Returns:
        Cosine similarity score between -1 and 1
    """
    arr1 = np.array(vec1)
    arr2 = np.array(vec2)

    dot_product = np.dot(arr1, arr2)
    norm1 = np.linalg.norm(arr1)
    norm2 = np.linalg.norm(arr2)

    if float(norm1) == 0 or float(norm2) == 0:
        return 0.0

    return float(dot_product / (norm1 * norm2))
