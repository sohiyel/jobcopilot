"""Tests for RAG embedding providers."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
import numpy as np

from backend.rag.embeddings import (
    EmbeddingProvider,
    OpenAIEmbeddingProvider,
    cosine_similarity,
)


class MockEmbeddingProvider(EmbeddingProvider):
    """Mock embedding provider for testing abstract base class."""

    @property
    def name(self) -> str:
        return "mock-provider"

    @property
    def dimension(self) -> int:
        return 128

    async def embed_texts(self, texts):
        # Return random embeddings
        return [[0.1] * 128 for _ in texts]


@pytest.mark.asyncio
async def test_embedding_provider_abstract():
    """Test that EmbeddingProvider enforces abstract methods."""
    # Cannot instantiate abstract class
    with pytest.raises(TypeError):
        EmbeddingProvider()


@pytest.mark.asyncio
async def test_embedding_provider_embed_text():
    """Test single text embedding via base class."""
    provider = MockEmbeddingProvider()

    embedding = await provider.embed_text("test text")

    assert len(embedding) == 128
    assert all(isinstance(x, float) for x in embedding)


@pytest.mark.asyncio
async def test_openai_provider_initialization():
    """Test OpenAI provider initialization."""
    provider = OpenAIEmbeddingProvider(
        api_key="test-key-123",
        model="text-embedding-ada-002",
        timeout=30,
        max_retries=3,
    )

    assert provider.name == "openai-text-embedding-ada-002"
    assert provider.dimension == 1536
    assert provider.model == "text-embedding-ada-002"


@pytest.mark.asyncio
async def test_openai_provider_embed_texts_success():
    """Test OpenAI embedding generation."""
    provider = OpenAIEmbeddingProvider(api_key="test-key")

    # Mock OpenAI client
    mock_response = MagicMock()
    mock_item1 = MagicMock()
    mock_item1.embedding = [0.1] * 1536
    mock_item2 = MagicMock()
    mock_item2.embedding = [0.2] * 1536
    mock_response.data = [mock_item1, mock_item2]

    with patch.object(provider.client.embeddings, "create", new_callable=AsyncMock) as mock_create:
        mock_create.return_value = mock_response

        texts = ["First text", "Second text"]
        embeddings = await provider.embed_texts(texts)

        # Verify API was called correctly
        mock_create.assert_called_once_with(input=texts, model="text-embedding-3-small")

        # Verify embeddings
        assert len(embeddings) == 2
        assert len(embeddings[0]) == 1536
        assert len(embeddings[1]) == 1536
        assert embeddings[0][0] == 0.1
        assert embeddings[1][0] == 0.2


@pytest.mark.asyncio
async def test_openai_provider_embed_text_single():
    """Test single text embedding."""
    provider = OpenAIEmbeddingProvider(api_key="test-key")

    mock_response = MagicMock()
    mock_item = MagicMock()
    mock_item.embedding = [0.5] * 1536
    mock_response.data = [mock_item]

    with patch.object(provider.client.embeddings, "create", new_callable=AsyncMock) as mock_create:
        mock_create.return_value = mock_response

        embedding = await provider.embed_text("Single text")

        assert len(embedding) == 1536
        assert embedding[0] == 0.5


@pytest.mark.asyncio
async def test_openai_provider_empty_input():
    """Test embedding with empty input."""
    provider = OpenAIEmbeddingProvider(api_key="test-key")

    embeddings = await provider.embed_texts([])

    assert embeddings == []


@pytest.mark.asyncio
async def test_openai_provider_api_error():
    """Test handling of OpenAI API errors."""
    provider = OpenAIEmbeddingProvider(api_key="test-key")

    with (
        patch.object(provider.client.embeddings, "create", new_callable=AsyncMock) as mock_create,
        patch("asyncio.sleep", new_callable=AsyncMock),
    ):  # Mock sleep to speed up retries
        mock_create.side_effect = Exception("API Error: Rate limit exceeded")

        with pytest.raises(Exception, match="API Error"):
            await provider.embed_texts(["test"])


@pytest.mark.asyncio
async def test_openai_provider_retry_behavior():
    """Test that provider retries on failure."""
    provider = OpenAIEmbeddingProvider(api_key="test-key", max_retries=3)

    call_count = 0

    async def mock_create_with_retry(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count < 3:
            raise Exception("Temporary error")
        # Success on 3rd try
        mock_response = MagicMock()
        mock_item = MagicMock()
        mock_item.embedding = [0.1] * 1536
        mock_response.data = [mock_item]
        return mock_response

    with (
        patch.object(provider.client.embeddings, "create", new_callable=AsyncMock) as mock_create,
        patch("asyncio.sleep", new_callable=AsyncMock),
    ):  # Mock sleep to speed up retries
        mock_create.side_effect = mock_create_with_retry

        embeddings = await provider.embed_texts(["test"])

        # Should succeed after retries
        assert len(embeddings) == 1
        # Verify it retried (called 3 times)
        assert call_count == 3


@pytest.mark.asyncio
async def test_openai_provider_different_models():
    """Test different OpenAI embedding models."""
    # Test ada-002
    provider_ada = OpenAIEmbeddingProvider(api_key="test-key", model="text-embedding-ada-002")
    assert provider_ada.dimension == 1536
    assert provider_ada.name == "openai-text-embedding-ada-002"

    # Test 3-small
    provider_small = OpenAIEmbeddingProvider(api_key="test-key", model="text-embedding-3-small")
    assert provider_small.dimension == 1536
    assert provider_small.name == "openai-text-embedding-3-small"


def test_cosine_similarity_identical():
    """Test cosine similarity with identical vectors."""
    vec1 = [1.0, 2.0, 3.0]
    vec2 = [1.0, 2.0, 3.0]

    similarity = cosine_similarity(vec1, vec2)

    assert similarity == pytest.approx(1.0, abs=0.001)


def test_cosine_similarity_orthogonal():
    """Test cosine similarity with orthogonal vectors."""
    vec1 = [1.0, 0.0, 0.0]
    vec2 = [0.0, 1.0, 0.0]

    similarity = cosine_similarity(vec1, vec2)

    assert similarity == pytest.approx(0.0, abs=0.001)


def test_cosine_similarity_opposite():
    """Test cosine similarity with opposite vectors."""
    vec1 = [1.0, 0.0, 0.0]
    vec2 = [-1.0, 0.0, 0.0]

    similarity = cosine_similarity(vec1, vec2)

    assert similarity == pytest.approx(-1.0, abs=0.001)


def test_cosine_similarity_general():
    """Test cosine similarity with general vectors."""
    vec1 = [1.0, 2.0, 3.0]
    vec2 = [4.0, 5.0, 6.0]

    similarity = cosine_similarity(vec1, vec2)

    # Calculate expected value
    # dot = 1*4 + 2*5 + 3*6 = 4 + 10 + 18 = 32
    # norm1 = sqrt(1 + 4 + 9) = sqrt(14)
    # norm2 = sqrt(16 + 25 + 36) = sqrt(77)
    # cosine = 32 / (sqrt(14) * sqrt(77))
    expected = 32 / (np.sqrt(14) * np.sqrt(77))

    assert similarity == pytest.approx(expected, abs=0.001)


def test_cosine_similarity_zero_vector():
    """Test cosine similarity with zero vector."""
    vec1 = [0.0, 0.0, 0.0]
    vec2 = [1.0, 2.0, 3.0]

    similarity = cosine_similarity(vec1, vec2)

    # Zero vector should return 0 similarity
    assert similarity == 0.0


def test_cosine_similarity_both_zero():
    """Test cosine similarity with both zero vectors."""
    vec1 = [0.0, 0.0, 0.0]
    vec2 = [0.0, 0.0, 0.0]

    similarity = cosine_similarity(vec1, vec2)

    assert similarity == 0.0


def test_cosine_similarity_high_dimensional():
    """Test cosine similarity with high-dimensional vectors."""
    np.random.seed(42)
    vec1 = np.random.rand(1536).tolist()
    vec2 = np.random.rand(1536).tolist()

    similarity = cosine_similarity(vec1, vec2)

    # Should be between -1 and 1
    assert -1.0 <= similarity <= 1.0

    # Random vectors should produce a valid similarity score
    # (no assertion on specific value as it depends on random seed)


def test_cosine_similarity_normalization():
    """Test that cosine similarity is scale-invariant."""
    vec1 = [1.0, 2.0, 3.0]
    vec2 = [2.0, 4.0, 6.0]  # Scaled version of vec1

    similarity = cosine_similarity(vec1, vec2)

    # Scaled vectors should have similarity of 1.0
    assert similarity == pytest.approx(1.0, abs=0.001)


def test_cosine_similarity_negative_values():
    """Test cosine similarity with negative values."""
    vec1 = [-1.0, -2.0, -3.0]
    vec2 = [1.0, 2.0, 3.0]

    similarity = cosine_similarity(vec1, vec2)

    # Opposite directions should give -1.0
    assert similarity == pytest.approx(-1.0, abs=0.001)


def test_cosine_similarity_mixed_signs():
    """Test cosine similarity with mixed positive/negative values."""
    vec1 = [1.0, -2.0, 3.0]
    vec2 = [-1.0, 2.0, 3.0]

    similarity = cosine_similarity(vec1, vec2)

    # Calculate expected value
    # dot = 1*(-1) + (-2)*2 + 3*3 = -1 - 4 + 9 = 4
    # norm1 = sqrt(1 + 4 + 9) = sqrt(14)
    # norm2 = sqrt(1 + 4 + 9) = sqrt(14)
    # cosine = 4 / 14
    expected = 4 / 14

    assert similarity == pytest.approx(expected, abs=0.001)


@pytest.mark.asyncio
async def test_openai_provider_batch_processing():
    """Test that provider can handle batch of texts."""
    provider = OpenAIEmbeddingProvider(api_key="test-key")

    # Create large batch
    texts = [f"Text {i}" for i in range(100)]

    mock_response = MagicMock()
    mock_response.data = [MagicMock(embedding=[0.1] * 1536) for _ in range(100)]

    with patch.object(provider.client.embeddings, "create", new_callable=AsyncMock) as mock_create:
        mock_create.return_value = mock_response

        embeddings = await provider.embed_texts(texts)

        assert len(embeddings) == 100
        # Verify single API call (batch processing)
        mock_create.assert_called_once()


@pytest.mark.asyncio
async def test_openai_provider_unicode_handling():
    """Test embedding with unicode characters."""
    provider = OpenAIEmbeddingProvider(api_key="test-key")

    texts = ["Hello 世界", "Émojis 😊", "Spëcial çharacters"]

    mock_response = MagicMock()
    mock_response.data = [MagicMock(embedding=[0.1] * 1536) for _ in range(3)]

    with patch.object(provider.client.embeddings, "create", new_callable=AsyncMock) as mock_create:
        mock_create.return_value = mock_response

        embeddings = await provider.embed_texts(texts)

        assert len(embeddings) == 3
        # Verify unicode texts were passed correctly
        call_args = mock_create.call_args
        assert call_args.kwargs["input"] == texts


def test_cosine_similarity_numerical_stability():
    """Test cosine similarity with very small values."""
    vec1 = [1e-10, 2e-10, 3e-10]
    vec2 = [1e-10, 2e-10, 3e-10]

    similarity = cosine_similarity(vec1, vec2)

    # Should still be 1.0 for identical vectors
    assert similarity == pytest.approx(1.0, abs=0.001)


def test_cosine_similarity_large_values():
    """Test cosine similarity with large values."""
    vec1 = [1e10, 2e10, 3e10]
    vec2 = [1e10, 2e10, 3e10]

    similarity = cosine_similarity(vec1, vec2)

    # Should still be 1.0 for identical vectors
    assert similarity == pytest.approx(1.0, abs=0.001)
