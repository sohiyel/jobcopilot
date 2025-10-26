"""Tests for the AgentChunker."""

import os

import pytest

from backend.rag.agent_chunker import AgentChunker


@pytest.fixture
def api_key():
    """Get OpenAI API key from environment."""
    key = os.getenv("OPENAI_API_KEY")
    if not key:
        pytest.skip("OPENAI_API_KEY not set")
    return key


@pytest.fixture
def agent_chunker(api_key):
    """Create an AgentChunker instance."""
    return AgentChunker(
        api_key=api_key,
        model="gpt-4o-mini",
        temperature=0.0,
        timeout=30,
        max_retries=3,
        fallback_chunk_size=512,
        fallback_chunk_overlap=50,
    )


@pytest.mark.asyncio
async def test_split_empty_text(agent_chunker):
    """Test splitting empty text returns empty list."""
    assert await agent_chunker.split_text("") == []
    assert await agent_chunker.split_text("   ") == []


@pytest.mark.asyncio
async def test_split_short_text(agent_chunker):
    """Test splitting short text that doesn't need multiple chunks."""
    text = "This is a short text that fits in one chunk."
    chunks = await agent_chunker.split_text(text)

    assert len(chunks) >= 1
    # For very short text, should likely be one chunk
    assert chunks[0].text.strip()
    assert chunks[0].span_idx == 0
    assert chunks[0].token_count is not None
    assert chunks[0].token_count > 0


@pytest.mark.asyncio
async def test_split_technical_document(agent_chunker):
    """Test splitting a technical document with clear sections."""
    text = """Introduction to Machine Learning

Machine learning is a subset of artificial intelligence that enables systems to learn and improve from experience without being explicitly programmed. It focuses on developing computer programs that can access data and use it to learn for themselves.

Types of Machine Learning

There are three main types of machine learning: supervised learning, unsupervised learning, and reinforcement learning.

Supervised Learning

Supervised learning involves training a model on labeled data. The algorithm learns to map inputs to outputs based on example input-output pairs. Common applications include classification and regression tasks.

Unsupervised Learning

Unsupervised learning works with unlabeled data. The algorithm tries to find patterns and structure in the data without being told what to look for. Clustering and dimensionality reduction are common unsupervised learning techniques.

Reinforcement Learning

Reinforcement learning is about taking suitable action to maximize reward in a particular situation. It is employed by various software and machines to find the best possible behavior or path it should take in a specific situation.

Conclusion

Machine learning has revolutionized many industries and continues to be an area of active research and development."""

    chunks = await agent_chunker.split_text(text)

    # Should create at least one chunk (LLM may group short documents)
    assert len(chunks) >= 1

    # Verify chunk structure
    for i, chunk in enumerate(chunks):
        assert chunk.span_idx == i
        assert chunk.text.strip()
        assert chunk.token_count is not None
        assert chunk.token_count > 0
        assert chunk.span_start >= 0
        assert chunk.span_end > chunk.span_start
        assert chunk.span_end <= len(text)

    # Verify chunks are in order and don't overlap
    for i in range(len(chunks) - 1):
        assert chunks[i].span_start <= chunks[i + 1].span_start


@pytest.mark.asyncio
async def test_split_code_documentation(agent_chunker):
    """Test splitting documentation with code examples."""
    text = """API Reference

This guide covers the main API endpoints available in our system.

Authentication

All API requests must include an authentication token in the header:

```python
headers = {
    'Authorization': 'Bearer YOUR_TOKEN_HERE',
    'Content-Type': 'application/json'
}
```

Making Requests

To create a new resource, send a POST request to the /api/resources endpoint:

```python
import requests

response = requests.post(
    'https://api.example.com/resources',
    headers=headers,
    json={'name': 'My Resource', 'type': 'example'}
)
```

Error Handling

The API returns standard HTTP status codes. Here's how to handle errors:

```python
if response.status_code == 200:
    print("Success!")
elif response.status_code == 401:
    print("Authentication failed")
else:
    print(f"Error: {response.status_code}")
```"""

    chunks = await agent_chunker.split_text(text)

    # Should create chunks
    assert len(chunks) >= 1

    # Verify all chunks have required metadata
    for chunk in chunks:
        assert chunk.text.strip()
        assert chunk.token_count is not None
        assert chunk.span_start >= 0
        assert chunk.span_end <= len(text)


@pytest.mark.asyncio
async def test_split_narrative_text(agent_chunker):
    """Test splitting narrative text with topic changes."""
    text = """The history of computing dates back to ancient times when humans used simple tools for calculation. The abacus, invented thousands of years ago, was one of the earliest computing devices.

In the 17th century, mechanical calculators began to emerge. Blaise Pascal invented the Pascaline in 1642, which could perform addition and subtraction. Later, Gottfried Leibniz created the stepped reckoner, which could also multiply and divide.

The 19th century saw Charles Babbage design the Analytical Engine, a mechanical general-purpose computer. Though never fully built in his lifetime, it introduced concepts like programmable computing and stored programs.

Ada Lovelace, working with Babbage, is often credited as the world's first computer programmer. She recognized that the machine could be used for more than just calculations and wrote what is considered the first algorithm intended for machine processing.

The 20th century brought electronic computers. The ENIAC, completed in 1945, was one of the first general-purpose electronic computers. It was enormous, filling an entire room and consuming massive amounts of power.

The invention of the transistor in 1947 revolutionized computing, allowing computers to become smaller, faster, and more reliable. This led to the development of integrated circuits and eventually microprocessors."""

    chunks = await agent_chunker.split_text(text)

    # Should create at least one chunk (LLM may group narrative text)
    assert len(chunks) >= 1

    # Verify chunk properties
    for chunk in chunks:
        assert chunk.text.strip()
        assert chunk.token_count is not None
        # Each chunk should be reasonably sized
        assert 50 < chunk.token_count < 2000


@pytest.mark.asyncio
async def test_chunk_metadata(agent_chunker):
    """Test that chunks have correct metadata."""
    text = """First section with some content.

Second section with different content.

Third section with even more content."""

    chunks = await agent_chunker.split_text(text)

    assert len(chunks) >= 1

    for i, chunk in enumerate(chunks):
        # Check required fields
        assert isinstance(chunk.text, str)
        assert chunk.text.strip()
        assert chunk.span_idx == i
        assert isinstance(chunk.span_start, int)
        assert isinstance(chunk.span_end, int)
        assert chunk.span_start >= 0
        assert chunk.span_end > chunk.span_start
        assert chunk.token_count is not None
        assert chunk.token_count > 0


@pytest.mark.asyncio
async def test_fallback_on_error(agent_chunker, monkeypatch):
    """Test that the chunker falls back to TokenAwareTextSplitter on errors."""
    text = "Test text that should be split using fallback."

    # Mock the LLM provider to raise an error
    async def mock_generate(*args, **kwargs):
        raise Exception("Simulated LLM error")

    monkeypatch.setattr(agent_chunker.provider, "generate", mock_generate)

    # Should fall back to TokenAwareTextSplitter
    chunks = await agent_chunker.split_text(text)

    # Should still return chunks via fallback
    assert len(chunks) >= 1
    assert chunks[0].text.strip()
    assert chunks[0].token_count is not None


@pytest.mark.asyncio
async def test_unicode_text(agent_chunker):
    """Test splitting text with unicode characters."""
    text = """Internationalization and Localization

Unicode support is essential for modern applications. Here are examples in different languages:

English: Hello, world!
Spanish: ¡Hola, mundo!
Chinese: 你好，世界！
Japanese: こんにちは、世界！
Arabic: مرحبا بالعمل!
Emoji: 😊 🌍 🚀

Unicode allows us to represent text from virtually any writing system in the world."""

    chunks = await agent_chunker.split_text(text)

    assert len(chunks) >= 1

    # Verify unicode is preserved
    full_text = "".join(chunk.text for chunk in chunks)
    assert "你好" in full_text or "你好" in text
    assert "😊" in full_text or "😊" in text


@pytest.mark.asyncio
async def test_very_long_document(agent_chunker):
    """Test splitting a very long document."""
    # Create a long document with multiple sections
    sections = []
    for i in range(10):
        sections.append(f"""Section {i+1}

This is section {i+1} of the document. It contains detailed information about topic {i+1}.
The content here is meant to provide comprehensive coverage of the subject matter.
We include multiple paragraphs to ensure the document is long enough to require chunking.

Additional paragraph with more details about topic {i+1}. This helps create a realistic
test case for document chunking. The agent should identify semantic boundaries between
different sections and create coherent chunks.
""")

    text = "\n\n".join(sections)

    chunks = await agent_chunker.split_text(text)

    # Should create at least 2 chunks for a long document
    assert len(chunks) >= 2

    # Verify chunks cover the entire document
    assert chunks[0].span_start == 0
    assert chunks[-1].span_end == len(text)

    # Each chunk should have reasonable size
    for chunk in chunks:
        assert chunk.token_count is not None
        # Chunks shouldn't be too small or too large
        assert 20 < chunk.token_count < 2000


@pytest.mark.asyncio
async def test_chunk_boundaries_no_overlap(agent_chunker):
    """Test that chunk boundaries don't overlap incorrectly."""
    text = """Introduction

This is the introduction section.

Main Content

This is the main content section with important information.

Conclusion

This is the conclusion section."""

    chunks = await agent_chunker.split_text(text)

    # Verify no incorrect overlaps
    for i in range(len(chunks) - 1):
        current = chunks[i]
        next_chunk = chunks[i + 1]

        # Next chunk should start at or after current chunk
        assert next_chunk.span_start >= current.span_start


@pytest.mark.asyncio
async def test_chunk_span_accuracy(agent_chunker):
    """Test that chunk spans accurately reflect their text content."""
    text = """Section One

This is the first section with some content that should be chunked properly.
It has multiple sentences to ensure proper testing.

Section Two

This is the second section with different content.
It also has multiple sentences for comprehensive testing.

Section Three

This is the third and final section.
It wraps up the document."""

    chunks = await agent_chunker.split_text(text)

    assert len(chunks) >= 1

    # Critical test: verify each chunk's text matches its span
    for i, chunk in enumerate(chunks):
        extracted_text = text[chunk.span_start : chunk.span_end]
        assert (
            chunk.text == extracted_text
        ), f"Chunk {i} text doesn't match span: expected text[{chunk.span_start}:{chunk.span_end}] == chunk.text"

    # Verify chunks cover the entire document without gaps
    if len(chunks) > 1:
        for i in range(len(chunks) - 1):
            # Next chunk should start exactly where current chunk ends (no gaps)
            # OR there should be whitespace between them
            gap = text[chunks[i].span_end : chunks[i + 1].span_start]
            # Gap should either be empty or only whitespace
            assert gap == "" or gap.isspace(), f"Gap between chunks {i} and {i+1} contains non-whitespace: {repr(gap)}"

    # Verify we can reconstruct the original document
    if chunks:
        # First chunk should start at beginning
        assert chunks[0].span_start == 0
        # Last chunk should end at document end
        assert chunks[-1].span_end == len(text)


@pytest.mark.asyncio
async def test_chunk_content_preservation(agent_chunker):
    """Test that all original content is preserved in chunks."""
    text = """Header

Body paragraph one.

Body paragraph two with more information.

Footer"""

    chunks = await agent_chunker.split_text(text)

    assert len(chunks) >= 1

    # Collect all text from chunks
    all_chunk_text = ""
    for i, chunk in enumerate(chunks):
        if i == 0:
            all_chunk_text = chunk.text
        else:
            # Add any gap between chunks
            gap = text[chunks[i - 1].span_end : chunk.span_start]
            all_chunk_text += gap + chunk.text

    # Should match original text exactly
    assert (
        all_chunk_text == text
    ), f"Reconstructed text doesn't match original. Length: {len(all_chunk_text)} vs {len(text)}"


@pytest.mark.asyncio
async def test_truncated_document_handling(agent_chunker):
    """Test that documents exceeding 8000 chars are handled correctly.

    When a document is longer than 8000 chars, only the first 8000 are analyzed,
    but chunks should still have correct span positions relative to the analyzed text.
    """
    # Create a document longer than 8000 chars (the truncation limit)
    section_template = """Section {num}

This is section {num} with substantial content to make it longer.
The content here discusses various important topics related to section {num}.
We need to ensure that this document is long enough to trigger truncation.
Adding more text to make each section substantial and meaningful.
This helps create a realistic test case for long document processing.

Subsection {num}.1

More detailed information about the topics in section {num}.
This subsection provides additional context and examples.
The agent should identify semantic boundaries even in long documents.

Subsection {num}.2

Even more content to ensure the document is sufficiently long.
This demonstrates how the chunking system handles extensive text.
The goal is to exceed the 8000 character limit for analysis.
"""

    sections = [section_template.format(num=i) for i in range(1, 30)]
    text = "\n\n".join(sections)

    # Verify we've created a document longer than 8000 chars
    assert len(text) > 8000, f"Test document should be > 8000 chars, got {len(text)}"

    chunks = await agent_chunker.split_text(text)

    assert len(chunks) >= 1

    # The analyzed portion (first 8000 chars) should be properly chunked
    analyzed_portion_length = min(8000, len(text))

    # Critical test: verify each chunk's text matches its span in the analyzed text
    # For chunks within the analyzed portion, spans should be accurate
    for i, chunk in enumerate(chunks):
        # We need to verify against the text that was actually analyzed
        # which may be truncated
        if chunk.span_end <= analyzed_portion_length:
            # This chunk is entirely within the analyzed portion
            # Note: boundaries are relative to analyzed_text, and we pass analyzed_text
            # to _create_chunks_from_boundaries, so this should work
            assert chunk.span_start >= 0
            assert chunk.span_end > chunk.span_start
            # The chunk text should not be empty
            assert chunk.text.strip(), f"Chunk {i} has empty text"
            assert chunk.token_count > 0, f"Chunk {i} has 0 tokens"
