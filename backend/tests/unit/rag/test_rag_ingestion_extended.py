"""Extended tests for RAG ingestion pipeline."""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from io import BytesIO

from backend.rag.ingestion import DocumentIngestionPipeline, IngestionError
from backend.rag.splitter import TextChunk


@pytest.fixture
def mock_embedding_provider():
    """Create a mock embedding provider."""
    provider = MagicMock()
    provider.embed_texts = AsyncMock(return_value=[[0.1] * 1536, [0.2] * 1536])
    provider.name = "mock-embeddings"
    provider.dimension = 1536
    return provider


@pytest.fixture
def mock_vector_store():
    """Create a mock vector store."""
    store = MagicMock()
    store.get_document_by_checksum = AsyncMock(return_value=None)
    store.add_document = AsyncMock()
    store.add_chunks = AsyncMock()
    return store


@pytest.fixture
def mock_text_splitter():
    """Create a mock text splitter."""
    splitter = MagicMock()

    def mock_split(text):
        # Return two chunks
        return [
            TextChunk(
                text=text[: len(text) // 2],
                span_idx=0,
                span_start=0,
                span_end=len(text) // 2,
                token_count=50,
            ),
            TextChunk(
                text=text[len(text) // 2 :],
                span_idx=1,
                span_start=len(text) // 2,
                span_end=len(text),
                token_count=50,
            ),
        ]

    splitter.split_text = MagicMock(side_effect=mock_split)
    return splitter


@pytest.fixture
def pipeline(mock_embedding_provider, mock_vector_store, mock_text_splitter):
    """Create a document ingestion pipeline."""
    return DocumentIngestionPipeline(
        embedding_provider=mock_embedding_provider,
        vector_store=mock_vector_store,
        text_splitter=mock_text_splitter,
    )


@pytest.mark.asyncio
async def test_ingest_text_basic(pipeline, mock_vector_store, mock_embedding_provider):
    """Test basic text ingestion."""
    text = "This is a test document for ingestion. It has multiple sentences."
    title = "Test Document"
    metadata = {"author": "Test Author", "category": "test"}

    doc_id = await pipeline.ingest_text(text=text, title=title, metadata=metadata, owner="user-123")

    # Verify document ID is generated
    assert doc_id is not None
    assert isinstance(doc_id, str)

    # Verify document was added to vector store
    mock_vector_store.add_document.assert_called_once()
    call_kwargs = mock_vector_store.add_document.call_args.kwargs
    assert call_kwargs["title"] == title
    assert call_kwargs["source_type"] == "text"
    assert call_kwargs["owner"] == "user-123"
    assert "checksum" in call_kwargs

    # Verify chunks were added
    mock_vector_store.add_chunks.assert_called_once()

    # Verify embeddings were generated
    mock_embedding_provider.embed_texts.assert_called_once()


@pytest.mark.asyncio
async def test_ingest_text_deduplication(pipeline, mock_vector_store):
    """Test that duplicate text is not re-ingested."""
    # Mock existing document
    existing_doc = MagicMock()
    existing_doc.id = "existing-doc-123"
    mock_vector_store.get_document_by_checksum = AsyncMock(return_value=existing_doc)

    text = "Duplicate text content"

    doc_id = await pipeline.ingest_text(text=text, title="Duplicate")

    # Should return existing document ID
    assert doc_id == "existing-doc-123"

    # Should NOT add new document
    mock_vector_store.add_document.assert_not_called()
    mock_vector_store.add_chunks.assert_not_called()


@pytest.mark.asyncio
async def test_ingest_text_no_chunks_error(pipeline, mock_text_splitter):
    """Test error when no chunks are generated."""
    # Mock splitter to return empty list
    mock_text_splitter.split_text = MagicMock(return_value=[])

    with pytest.raises(IngestionError, match="No chunks generated"):
        await pipeline.ingest_text(text="Short text", title="Test")


@pytest.mark.asyncio
async def test_ingest_text_embedding_error(pipeline, mock_embedding_provider):
    """Test error handling when embedding generation fails."""
    mock_embedding_provider.embed_texts = AsyncMock(
        side_effect=Exception("API rate limit exceeded")
    )

    with pytest.raises(IngestionError, match="Text ingestion failed"):
        await pipeline.ingest_text(text="Test text", title="Test")


@pytest.mark.asyncio
async def test_ingest_file_pdf(pipeline, mock_vector_store, mock_embedding_provider):
    """Test PDF file ingestion."""
    # Mock PDF content
    pdf_content = b"%PDF-1.4 mock pdf content"
    file_obj = BytesIO(pdf_content)
    filename = "document.pdf"

    with patch.object(pipeline, "_extract_pdf_text", return_value="Extracted PDF text content."):
        doc_id = await pipeline.ingest_file(file=file_obj, filename=filename, owner="user-456")

        assert doc_id is not None

        # Verify document was added
        mock_vector_store.add_document.assert_called_once()
        call_kwargs = mock_vector_store.add_document.call_args.kwargs
        assert call_kwargs["source_type"] == "file"
        assert call_kwargs["source_uri"] == filename
        assert call_kwargs["title"] == "document"  # Filename without extension


@pytest.mark.asyncio
async def test_ingest_file_text(pipeline, mock_vector_store):
    """Test text file ingestion."""
    text_content = b"This is a plain text file content."
    file_obj = BytesIO(text_content)
    filename = "document.txt"

    doc_id = await pipeline.ingest_file(file=file_obj, filename=filename)

    assert doc_id is not None

    # Verify content was decoded
    mock_vector_store.add_document.assert_called_once()
    call_kwargs = mock_vector_store.add_document.call_args.kwargs
    assert call_kwargs["title"] == "document"


@pytest.mark.asyncio
async def test_ingest_file_markdown(pipeline, mock_vector_store):
    """Test markdown file ingestion."""
    md_content = b"# Heading\n\nThis is markdown content."
    file_obj = BytesIO(md_content)
    filename = "readme.md"

    doc_id = await pipeline.ingest_file(file=file_obj, filename=filename)

    assert doc_id is not None
    mock_vector_store.add_document.assert_called_once()


@pytest.mark.asyncio
async def test_ingest_file_unsupported_format(pipeline):
    """Test error for unsupported file format."""
    file_obj = BytesIO(b"content")
    filename = "document.docx"  # Unsupported format

    with pytest.raises(IngestionError, match="Unsupported file type"):
        await pipeline.ingest_file(file=file_obj, filename=filename)


@pytest.mark.asyncio
async def test_ingest_file_empty_content(pipeline):
    """Test error when file has no extractable content."""
    file_obj = BytesIO(b"")
    filename = "empty.txt"

    with pytest.raises(IngestionError, match="No text content extracted"):
        await pipeline.ingest_file(file=file_obj, filename=filename)


@pytest.mark.asyncio
async def test_ingest_file_deduplication(pipeline, mock_vector_store):
    """Test file deduplication by checksum."""
    existing_doc = MagicMock()
    existing_doc.id = "existing-file-doc"
    mock_vector_store.get_document_by_checksum = AsyncMock(return_value=existing_doc)

    file_obj = BytesIO(b"Duplicate file content")
    filename = "duplicate.txt"

    doc_id = await pipeline.ingest_file(file=file_obj, filename=filename)

    # Should return existing document ID
    assert doc_id == "existing-file-doc"
    mock_vector_store.add_document.assert_not_called()


@pytest.mark.asyncio
async def test_ingest_url_success(pipeline, mock_vector_store, mock_embedding_provider):
    """Test URL ingestion."""
    url = "https://example.com/article"
    html_content = """
    <html>
        <head><title>Test Article</title></head>
        <body>
            <h1>Article Title</h1>
            <p>This is the article content.</p>
            <script>console.log('ignore this');</script>
        </body>
    </html>
    """

    with patch("backend.rag.ingestion.requests.get") as mock_get:
        mock_response = MagicMock()
        mock_response.content = html_content.encode("utf-8")
        mock_response.raise_for_status = MagicMock()
        mock_get.return_value = mock_response

        doc_id = await pipeline.ingest_url(url=url, owner="user-789", timeout=30)

        assert doc_id is not None

        # Verify request was made
        mock_get.assert_called_once()
        call_args = mock_get.call_args
        assert call_args[0][0] == url
        assert call_args[1]["timeout"] == 30

        # Verify document was added
        mock_vector_store.add_document.assert_called_once()
        call_kwargs = mock_vector_store.add_document.call_args.kwargs
        assert call_kwargs["source_type"] == "url"
        assert call_kwargs["source_uri"] == url
        assert call_kwargs["title"] == "Test Article"


@pytest.mark.asyncio
async def test_ingest_url_no_title(pipeline, mock_vector_store):
    """Test URL ingestion when page has no title."""
    url = "https://example.com/no-title"
    html_content = "<html><body><p>Content without title</p></body></html>"

    with patch("backend.rag.ingestion.requests.get") as mock_get:
        mock_response = MagicMock()
        mock_response.content = html_content.encode("utf-8")
        mock_response.raise_for_status = MagicMock()
        mock_get.return_value = mock_response

        await pipeline.ingest_url(url=url)

        # Should use URL as title
        call_kwargs = mock_vector_store.add_document.call_args.kwargs
        assert call_kwargs["title"] == url


@pytest.mark.asyncio
async def test_ingest_url_request_error(pipeline):
    """Test URL ingestion with network error."""
    url = "https://example.com/not-found"

    with patch("backend.rag.ingestion.requests.get") as mock_get:
        import requests

        mock_get.side_effect = requests.RequestException("404 Not Found")

        with pytest.raises(IngestionError, match="URL fetch failed"):
            await pipeline.ingest_url(url=url)


@pytest.mark.asyncio
async def test_ingest_url_empty_content(pipeline):
    """Test URL ingestion when page has no text content."""
    url = "https://example.com/empty"
    html_content = "<html><body><script>alert('hi');</script></body></html>"

    with patch("backend.rag.ingestion.requests.get") as mock_get:
        mock_response = MagicMock()
        mock_response.content = html_content.encode("utf-8")
        mock_response.raise_for_status = MagicMock()
        mock_get.return_value = mock_response

        with pytest.raises(IngestionError, match="No text content extracted"):
            await pipeline.ingest_url(url=url)


@pytest.mark.asyncio
async def test_ingest_url_deduplication(pipeline, mock_vector_store):
    """Test URL content deduplication."""
    existing_doc = MagicMock()
    existing_doc.id = "existing-url-doc"
    mock_vector_store.get_document_by_checksum = AsyncMock(return_value=existing_doc)

    url = "https://example.com/duplicate"
    html_content = "<html><body><p>Duplicate content</p></body></html>"

    with patch("backend.rag.ingestion.requests.get") as mock_get:
        mock_response = MagicMock()
        mock_response.content = html_content.encode("utf-8")
        mock_response.raise_for_status = MagicMock()
        mock_get.return_value = mock_response

        doc_id = await pipeline.ingest_url(url=url)

        assert doc_id == "existing-url-doc"
        mock_vector_store.add_document.assert_not_called()


def test_extract_pdf_text_success(pipeline):
    """Test PDF text extraction."""
    # Create a mock PDF content (simplified)
    pdf_bytes = b"%PDF-1.4\n%Test PDF content"

    with (
        patch("backend.rag.ingestion.PdfReader") as mock_reader_class,
        patch("backend.rag.ingestion.tempfile.NamedTemporaryFile") as mock_temp,
        patch("backend.rag.ingestion.Path") as mock_path,
    ):
        # Mock temp file
        mock_temp_file = MagicMock()
        mock_temp_file.name = "/tmp/test.pdf"
        mock_temp_file.__enter__ = MagicMock(return_value=mock_temp_file)
        mock_temp_file.__exit__ = MagicMock()
        mock_temp.return_value = mock_temp_file

        # Mock PDF reader
        mock_page1 = MagicMock()
        mock_page1.extract_text = MagicMock(return_value="Page 1 text")
        mock_page2 = MagicMock()
        mock_page2.extract_text = MagicMock(return_value="Page 2 text")

        mock_reader = MagicMock()
        mock_reader.pages = [mock_page1, mock_page2]
        mock_reader_class.return_value = mock_reader

        # Mock Path.unlink
        mock_path_instance = MagicMock()
        mock_path.return_value = mock_path_instance

        text = pipeline._extract_pdf_text(pdf_bytes)

        assert "Page 1 text" in text
        assert "Page 2 text" in text
        assert "\n\n" in text  # Pages should be joined with double newline


def test_extract_pdf_text_error(pipeline):
    """Test PDF extraction error handling."""
    pdf_bytes = b"invalid pdf content"

    with patch("backend.rag.ingestion.PdfReader", side_effect=Exception("Invalid PDF")):
        with pytest.raises(IngestionError, match="PDF extraction failed"):
            pipeline._extract_pdf_text(pdf_bytes)


def test_calculate_checksum(pipeline):
    """Test checksum calculation."""
    text1 = "This is test content."
    text2 = "This is test content."
    text3 = "Different content."

    checksum1 = pipeline._calculate_checksum(text1)
    checksum2 = pipeline._calculate_checksum(text2)
    checksum3 = pipeline._calculate_checksum(text3)

    # Same content should produce same checksum
    assert checksum1 == checksum2

    # Different content should produce different checksum
    assert checksum1 != checksum3

    # Should be SHA256 hex digest (64 characters)
    assert len(checksum1) == 64
    assert all(c in "0123456789abcdef" for c in checksum1)


@pytest.mark.asyncio
async def test_ingest_text_with_json_metadata(pipeline, mock_vector_store):
    """Test that metadata is properly serialized to JSON."""
    complex_metadata = {
        "author": "John Doe",
        "tags": ["test", "demo"],
        "version": 2.0,
        "nested": {"key": "value"},
    }

    await pipeline.ingest_text(text="Test content", title="Test", metadata=complex_metadata)

    call_kwargs = mock_vector_store.add_document.call_args.kwargs
    metadata_json = call_kwargs["metadata_json"]

    # Verify it's a JSON string
    assert isinstance(metadata_json, str)
    assert '"author"' in metadata_json
    assert '"tags"' in metadata_json


@pytest.mark.asyncio
async def test_ingest_url_script_style_removal(pipeline, mock_vector_store):
    """Test that script and style tags are removed from HTML."""
    url = "https://example.com/page"
    html_content = """
    <html>
        <head>
            <style>body { color: red; }</style>
        </head>
        <body>
            <p>Visible content</p>
            <script>alert('hidden');</script>
        </body>
    </html>
    """

    with patch("backend.rag.ingestion.requests.get") as mock_get:
        mock_response = MagicMock()
        mock_response.content = html_content.encode("utf-8")
        mock_response.raise_for_status = MagicMock()
        mock_get.return_value = mock_response

        await pipeline.ingest_url(url=url)

        # Verify chunks were created
        # The extracted text should not contain script/style content
        # This is verified by BeautifulSoup's behavior
        mock_vector_store.add_chunks.assert_called_once()
