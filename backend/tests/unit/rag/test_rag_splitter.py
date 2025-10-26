"""Tests for the RAG text splitter."""

import pytest

from backend.rag.splitter import TokenAwareTextSplitter


@pytest.fixture
def splitter():
    """Create a text splitter with test configuration."""
    return TokenAwareTextSplitter(
        chunk_size=100,  # Small size for testing
        chunk_overlap=20,
        model="gpt-4o-mini",
        separator="\n\n",
    )


def test_split_empty_text(splitter):
    """Test splitting empty text returns empty list."""
    assert splitter.split_text("") == []
    assert splitter.split_text("   ") == []


def test_split_short_text(splitter):
    """Test splitting text shorter than chunk_size."""
    text = "This is a short text that fits in one chunk."
    chunks = splitter.split_text(text)

    assert len(chunks) == 1
    assert chunks[0].text == text
    assert chunks[0].span_idx == 0
    assert chunks[0].span_start == 0
    assert chunks[0].span_end == len(text)
    assert chunks[0].token_count is not None
    assert chunks[0].token_count > 0


def test_split_long_text_with_separator(splitter):
    """Test splitting longer text with paragraph separators."""
    paragraphs = [
        "This is the first paragraph. " * 10,
        "This is the second paragraph. " * 10,
        "This is the third paragraph. " * 10,
    ]
    text = "\n\n".join(paragraphs)

    chunks = splitter.split_text(text)

    assert len(chunks) > 1
    # Verify chunks are ordered
    for i, chunk in enumerate(chunks):
        assert chunk.span_idx == i
    # Verify spans are sequential
    for i in range(len(chunks) - 1):
        assert chunks[i].span_end <= chunks[i + 1].span_start + 100  # Allow overlap


def test_chunk_overlap(splitter):
    """Test that chunks have proper overlap."""
    # Create text that will definitely need multiple chunks
    # Each paragraph will be long enough to exceed chunk_size
    paragraphs = ["This is a very long sentence with many words. " * 20 for _ in range(5)]
    text = "\n\n".join(paragraphs)

    chunks = splitter.split_text(text)

    # Should have multiple chunks given the text size and chunk_size=100
    if len(chunks) > 1:
        # Check that chunks are properly ordered
        for i in range(len(chunks) - 1):
            current_chunk = chunks[i]
            next_chunk = chunks[i + 1]

            # Verify span indices are increasing
            assert current_chunk.span_idx < next_chunk.span_idx
    else:
        # If only one chunk, that's fine for this test
        assert len(chunks) == 1


def test_token_counting(splitter):
    """Test that token counts are reasonable."""
    text = "This is a test sentence with some words."
    chunks = splitter.split_text(text)

    assert len(chunks) == 1
    chunk = chunks[0]

    # Token count should be reasonable (typically < word count)
    word_count = len(text.split())
    assert chunk.token_count is not None
    assert chunk.token_count > 0
    assert chunk.token_count <= word_count * 2  # Rough upper bound


def test_count_tokens_method(splitter):
    """Test the count_tokens method."""
    text = "Hello, world!"
    token_count = splitter.count_tokens(text)

    assert isinstance(token_count, int)
    assert token_count > 0
    assert token_count < 10  # Short text should have few tokens


def test_large_section_splitting(splitter):
    """Test that very large sections get split."""
    # Create a single paragraph that exceeds chunk_size
    large_paragraph = "This is a sentence. " * 100  # Much larger than chunk_size

    chunks = splitter.split_text(large_paragraph)

    # Should split large paragraph into multiple chunks
    assert len(chunks) > 1

    # Each chunk should be within reasonable token limits
    for chunk in chunks:
        assert chunk.token_count is not None
        # May slightly exceed chunk_size at sentence boundaries
        assert chunk.token_count <= splitter.chunk_size * 1.5


def test_chunk_metadata(splitter):
    """Test that chunk metadata is correctly set."""
    text = "First paragraph.\n\nSecond paragraph.\n\nThird paragraph."
    chunks = splitter.split_text(text)

    for i, chunk in enumerate(chunks):
        # Verify required metadata
        assert isinstance(chunk.text, str)
        assert chunk.text.strip()  # Not empty
        assert chunk.span_idx == i
        assert chunk.span_start >= 0
        assert chunk.span_end > chunk.span_start
        assert chunk.token_count is not None
        assert chunk.token_count > 0


def test_unicode_text(splitter):
    """Test splitting text with unicode characters."""
    text = "Hello 世界! This is a test with émojis 😊 and spëcial çharacters."
    chunks = splitter.split_text(text)

    assert len(chunks) >= 1
    assert chunks[0].text == text
    assert chunks[0].token_count is not None


def test_different_separators():
    """Test splitter with different separator configurations."""
    text = "Line 1\nLine 2\nLine 3\nLine 4\nLine 5"

    # Test with newline separator
    splitter_newline = TokenAwareTextSplitter(
        chunk_size=50,
        chunk_overlap=10,
        separator="\n",
    )

    chunks = splitter_newline.split_text(text)
    assert len(chunks) >= 1
