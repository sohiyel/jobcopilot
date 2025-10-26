# Memory & RAG Guide

This guide covers the conversation memory system and retrieval-augmented generation (RAG) capabilities.

## Short-Term Memory (S3) ✅

The short-term memory system provides PostgreSQL-backed conversation storage with session isolation, windowing, and comprehensive security features.

### Architecture

The memory system consists of three main components:

1. **Database Layer** (`backend/persistence/database.py`)
   - AsyncEngine with connection pooling
   - Session factory management
   - Lifecycle management (init/close)

2. **Data Models** (`backend/persistence/models.py`)
   - `Session`: Stores user sessions with metadata
   - `Message`: Stores individual messages with role, content, tokens

3. **Memory Store** (`backend/persistence/store.py`)
   - Session management (create, retrieve, validate)
   - Message storage and retrieval
   - Conversation windowing
   - Token counting

### Database Schema

#### Sessions Table
```sql
CREATE TABLE sessions (
    id VARCHAR(255) PRIMARY KEY,
    user_id VARCHAR(255) NULL,
    started_at TIMESTAMP NOT NULL DEFAULT NOW(),
    last_active TIMESTAMP NOT NULL DEFAULT NOW(),
    settings JSONB NULL
);

CREATE INDEX ix_sessions_user_id ON sessions(user_id);
```

#### Messages Table
```sql
CREATE TABLE messages (
    id SERIAL PRIMARY KEY,
    session_id VARCHAR(255) NOT NULL REFERENCES sessions(id) ON DELETE CASCADE,
    role VARCHAR(20) NOT NULL CHECK (role IN ('system', 'user', 'assistant', 'tool')),
    content TEXT NOT NULL,
    token_count INTEGER NOT NULL DEFAULT 0,
    model VARCHAR(100) NULL,
    finish_reason VARCHAR(50) NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE INDEX ix_messages_session_id ON messages(session_id);
CREATE INDEX ix_messages_created_at ON messages(created_at);
CREATE INDEX ix_messages_session_created ON messages(session_id, created_at);
```

### Core Features

#### 1. Session Management

**Creating or retrieving a session:**
```python
from backend.persistence.store import MemoryStore

store = MemoryStore()
session = await store.get_or_create_session(
    session_id="user-session-123",
    user_id="user-456"  # Optional
)
```

The `get_or_create_session()` method uses atomic PostgreSQL upsert to prevent race conditions:
- If session exists: Updates `last_active` timestamp
- If session doesn't exist: Creates new session atomically
- Thread-safe with `ON CONFLICT` clause

#### 2. Message Storage

**Adding messages to a session:**
```python
message = await store.add_message(
    session_id="user-session-123",
    role="user",
    content="Hello, how are you?",
    model="gpt-4o-mini",
    finish_reason="stop"
)
```

Messages are automatically token-counted using tiktoken and stored with metadata.

#### 3. Conversation Windowing

**Retrieving messages with windowing:**
```python
messages = await store.get_messages(
    session_id="user-session-123",
    max_tokens=4000,   # Token limit (default: 4000)
    max_turns=10       # Turn limit (default: 10)
)
```

The windowing algorithm:
1. Fetches recent messages in reverse chronological order
2. Applies turn limit (max_turns * 2 for user+assistant pairs)
3. Applies token limit by counting tokens until threshold
4. Returns messages in chronological order for LLM context

#### 4. Input Validation

All inputs are validated before database operations:

- **session_id**: 1-255 characters
- **user_id**: 1-255 characters (optional)
- **role**: Must be one of {system, user, assistant, tool}
- **content**: 1 byte to 1MB limit
- **token_count**: 0-1,000,000

Validation prevents SQL injection, oversized payloads, and malformed data.

#### 5. Session Isolation

Each session maintains completely isolated conversation history:

```python
# Session 1
await store.add_message("session-1", "user", "My name is Alice")

# Session 2
await store.add_message("session-2", "user", "My name is Bob")

# Sessions don't leak data
messages_1 = await store.get_messages("session-1")  # Only sees Alice
messages_2 = await store.get_messages("session-2")  # Only sees Bob
```

### Security Features

#### 1. Race Condition Prevention
Atomic upsert prevents duplicate session creation during concurrent requests:
```python
stmt = (
    insert(Session)
    .values(id=session_id, user_id=user_id)
    .on_conflict_do_update(
        index_elements=["id"],
        set_={"last_active": func.now()},
    )
)
```

#### 2. Session Ownership Validation
Validate that users can only access their own sessions:
```python
has_access = await store.validate_session_access(
    session_id="session-123",
    user_id="user-456"
)
if not has_access:
    raise HTTPException(status_code=403, detail="Access denied")
```

#### 3. Foreign Key Constraints
CASCADE delete prevents orphaned messages:
```python
session_id: Mapped[str] = mapped_column(
    String(255),
    ForeignKey("sessions.id", ondelete="CASCADE"),
    nullable=False,
    index=True
)
```

When a session is deleted, all associated messages are automatically removed.

#### 4. Database Credential Protection
Database URLs are sanitized before logging:
```python
parsed = urlparse(settings.database_url)
safe_info = f"{parsed.hostname}:{parsed.port or 'default'}{parsed.path}"
logger.info("Database engine created: %s", safe_info)
```

### Configuration

Memory behavior is configured via environment variables:

```bash
# Database
DATABASE_URL=postgresql+asyncpg://user:pass@localhost:5432/dbname

# Memory limits
MEMORY_MAX_TOKENS=4000      # Max tokens in conversation window
MEMORY_MAX_TURNS=10         # Max conversation turns (user+assistant pairs)
```

### Usage in Chat API

The chat endpoint integrates memory automatically:

```python
@router.post("/chat")
async def chat(request: ChatRequest):
    store = MemoryStore()

    # Get conversation history
    messages = await store.get_messages(
        session_id=request.session_id,
        max_tokens=settings.memory_max_tokens,
        max_turns=settings.memory_max_turns
    )

    # Add user message
    await store.add_message(
        session_id=request.session_id,
        role="user",
        content=request.message
    )

    # Call LLM with history
    response = await llm.generate(messages + [{"role": "user", "content": request.message}])

    # Store assistant response
    await store.add_message(
        session_id=request.session_id,
        role="assistant",
        content=response.content,
        model=response.model,
        finish_reason=response.finish_reason
    )

    return response
```

### Database Migrations

Migrations are managed with Alembic:

```bash
# Create a new migration
make migration MESSAGE="description of changes"

# Apply migrations
make migrate

# Rollback one migration
make rollback
```

Current migrations:
- `001_initial_schema.py`: Creates sessions and messages tables
- `002_add_indexes.py`: Adds composite indexes for performance
- `003_add_foreign_key.py`: Adds CASCADE foreign key constraint

### Performance Considerations

1. **Indexes**: Composite index on `(session_id, created_at)` optimizes message retrieval
2. **Connection Pooling**: AsyncEngine manages connection pool automatically
3. **SQL LIMIT**: Windowing uses SQL LIMIT instead of Python filtering
4. **Token Counting**: Cached tiktoken encoder for performance

### Testing

The memory system has 59 comprehensive tests covering:
- Session creation and retrieval
- Message storage and retrieval
- Windowing by tokens and turns
- Input validation
- Race condition handling
- Foreign key constraints
- Error handling
- Database lifecycle

Run tests:
```bash
make test  # Run all tests
pytest backend/tests/test_memory/ -v  # Memory tests only
```

### Monitoring

Monitor memory operations via logs:
```python
logger.info("Session created/updated: %s", session_id)
logger.info("Message added to session %s: %s (%d tokens)", session_id, role, token_count)
logger.warning("Failed to count tokens: %s", error)
```

---

## RAG (S4) ✅

The RAG (Retrieval-Augmented Generation) system provides document ingestion, embedding generation, vector search, and context retrieval for enhancing LLM responses with relevant information.

### Architecture

The RAG system consists of five main components:

1. **Document Ingestion** (`backend/rag/ingestion.py`)
   - File upload handling (PDF, text)
   - URL content fetching
   - Checksum-based deduplication

2. **Text Splitting** (`backend/rag/splitter.py`)
   - Token-aware chunking
   - Configurable chunk size and overlap
   - Sentence boundary preservation

3. **Embeddings** (`backend/rag/embeddings.py`)
   - OpenAI embedding generation (text-embedding-3-small)
   - Batch processing
   - Swappable embedding providers

4. **Vector Store** (`backend/rag/store.py`)
   - PostgreSQL + pgvector for storage
   - Cosine similarity search
   - Document and chunk CRUD operations

5. **Retrieval** (`backend/rag/retrieval.py`)
   - Top-k similarity search
   - MMR (Maximal Marginal Relevance) for diversity
   - Citation formatting

### Database Schema

#### Documents Table
```sql
CREATE TABLE documents (
    id VARCHAR(255) PRIMARY KEY,
    owner VARCHAR(255) NULL,
    title VARCHAR(500) NULL,
    source_type VARCHAR(50) NOT NULL,  -- 'file', 'url', 'text'
    source_uri TEXT NULL,
    storage_uri TEXT NULL,
    checksum VARCHAR(64) NOT NULL,
    metadata_json TEXT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE INDEX ix_documents_owner ON documents(owner);
CREATE INDEX ix_documents_checksum ON documents(checksum);
CREATE INDEX ix_documents_created_at ON documents(created_at);
```

#### Chunks Table
```sql
CREATE TABLE chunks (
    id SERIAL PRIMARY KEY,
    document_id VARCHAR(255) NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    text TEXT NOT NULL,
    embedding VECTOR(1536) NULL,  -- OpenAI text-embedding-3-small (recommended) or ada-002
    span_start INTEGER NOT NULL DEFAULT 0,
    span_end INTEGER NOT NULL DEFAULT 0,
    span_idx INTEGER NOT NULL DEFAULT 0,
    token_count INTEGER NULL,
    created_at TIMESTAMP NOT NULL DEFAULT NOW()
);

CREATE INDEX ix_chunks_document_id ON chunks(document_id);
CREATE INDEX ix_chunks_document_span ON chunks(document_id, span_idx);
CREATE INDEX ix_chunks_embedding ON chunks USING ivfflat (embedding vector_cosine_ops) WITH (lists = 100);
```

### Document Ingestion

#### Ingesting Plain Text

```python
from backend.rag import DocumentIngestionPipeline, OpenAIEmbeddingProvider, TokenAwareTextSplitter, VectorStore

# Initialize components
embedding_provider = OpenAIEmbeddingProvider()
vector_store = VectorStore()
text_splitter = TokenAwareTextSplitter(chunk_size=512, chunk_overlap=50)

pipeline = DocumentIngestionPipeline(
    embedding_provider=embedding_provider,
    vector_store=vector_store,
    text_splitter=text_splitter
)

# Ingest text
document_id = await pipeline.ingest_text(
    text="Your document content here...",
    title="My Document",
    metadata={"source": "user_upload", "category": "technical"},
    owner="user-123"
)
```

#### Ingesting PDF Files

```python
# Ingest PDF
document_id = await pipeline.ingest_pdf_file(
    file=uploaded_file,  # BinaryIO
    filename="document.pdf",
    title="Technical Manual",
    metadata={"type": "manual", "version": "1.0"},
    owner="user-123"
)
```

#### Ingesting from URL

```python
# Ingest webpage
document_id = await pipeline.ingest_url(
    url="https://example.com/article",
    title="Article Title",
    metadata={"source": "web"},
    owner="user-123"
)
```

### Text Chunking

The `TokenAwareTextSplitter` splits documents into overlapping chunks:

**Configuration:**
```python
splitter = TokenAwareTextSplitter(
    chunk_size=512,        # Target tokens per chunk
    chunk_overlap=50,      # Overlap between chunks (tokens)
    encoding_name="cl100k_base"  # tiktoken encoding
)
```

**Features:**
- Token-based splitting (not character-based)
- Sentence boundary preservation
- Configurable overlap for context continuity
- Handles long sentences gracefully

**Example:**
```python
chunks = splitter.split_text("Your long document text...")

for chunk in chunks:
    print(f"Chunk {chunk.span_idx}: {len(chunk.text)} chars, {chunk.token_count} tokens")
    print(f"  Span: [{chunk.span_start}:{chunk.span_end}]")
    print(f"  Text: {chunk.text[:100]}...")
```

### Embeddings

#### OpenAI Embedding Provider

Uses OpenAI's `text-embedding-3-small` model (1536 dimensions):

```python
provider = OpenAIEmbeddingProvider()

# Embed single text
embedding = await provider.embed_text("Hello, world!")
# Returns: List[float] with 1536 dimensions

# Embed multiple texts (batched)
embeddings = await provider.embed_texts([
    "First document",
    "Second document",
    "Third document"
])
# Returns: List[List[float]]
```

**Features:**
- Automatic batching for efficiency
- Retry logic with exponential backoff
- Cost tracking
- Swappable provider interface

#### Custom Embedding Providers

Implement the `EmbeddingProvider` interface:

```python
from backend.rag.embeddings import EmbeddingProvider

class CustomEmbeddingProvider(EmbeddingProvider):
    async def embed_text(self, text: str) -> List[float]:
        # Your embedding logic
        pass

    async def embed_texts(self, texts: List[str]) -> List[List[float]]:
        # Batch embedding logic
        pass

    @property
    def dimension(self) -> int:
        return 768  # Your embedding dimension
```

### Vector Search

#### Similarity Search (Top-K)

```python
from backend.rag import RAGRetriever

retriever = RAGRetriever(
    embedding_provider=embedding_provider,
    vector_store=vector_store,
    top_k=5,
    min_similarity=0.7
)

# Retrieve relevant contexts
contexts = await retriever.retrieve(
    query="What is machine learning?",
    top_k=5,
    use_mmr=False  # Use simple top-k
)

for ctx in contexts:
    print(f"Score: {ctx.similarity_score:.3f}")
    print(f"Document: {ctx.document_title}")
    print(f"Text: {ctx.text[:200]}...")
    print(f"Citation: {ctx.to_citation()}")
```

#### MMR (Maximal Marginal Relevance)

MMR balances relevance and diversity to avoid redundant results:

```python
contexts = await retriever.retrieve(
    query="What is machine learning?",
    top_k=5,
    use_mmr=True  # Enable MMR for diversity
)
```

**MMR Formula:**
```
MMR = λ * sim(q, d) - (1-λ) * max[sim(d, d_i) for d_i in selected]
```

Where:
- `λ` (mmr_diversity): 0 = max diversity, 1 = max relevance
- `sim(q, d)`: Query-document similarity
- `sim(d, d_i)`: Document-document similarity

**Configuration:**
```python
retriever = RAGRetriever(
    embedding_provider=embedding_provider,
    vector_store=vector_store,
    top_k=5,
    mmr_diversity=0.3,  # Balance relevance (70%) and diversity (30%)
    min_similarity=0.7
)
```

### Document Filtering

Filter by specific documents:

```python
contexts = await retriever.retrieve(
    query="What is the API endpoint?",
    document_ids=["doc-readme", "doc-api-spec"],  # Only search these docs
    top_k=3
)
```

### Citation Formatting

Retrieved contexts include citation information:

```python
contexts = await retriever.retrieve(query="example query")

# Format citations
for ctx in contexts:
    citation = ctx.to_citation()
    # Returns: "[Document Title](source_uri)"
    print(f"Source: {citation}")

# Build response with citations
response_text = "Based on the documentation..."
citations = [ctx.to_citation() for ctx in contexts]
response_with_citations = f"{response_text}\n\nSources:\n" + "\n".join(f"- {c}" for c in citations)
```

### RAG API Endpoints

#### Ingest Document

**Endpoint:** `POST /rag/ingest`

**Request:**
```bash
curl -X POST http://localhost:8001/rag/ingest \
  -H "Content-Type: multipart/form-data" \
  -F "file=@document.pdf" \
  -F "title=Technical Manual" \
  -F "metadata={\"category\":\"docs\"}"
```

**Response:**
```json
{
  "document_id": "123e4567-e89b-12d3-a456-426614174000",
  "title": "Technical Manual",
  "chunk_count": 42,
  "message": "Document ingested successfully"
}
```

#### Ingest URL

**Endpoint:** `POST /rag/ingest/url`

**Request:**
```bash
curl -X POST http://localhost:8001/rag/ingest/url \
  -H "Content-Type: application/json" \
  -d '{
    "url": "https://example.com/article",
    "title": "Article Title"
  }'
```

#### Ingest Text

**Endpoint:** `POST /rag/ingest/text`

**Request:**
```bash
curl -X POST http://localhost:8001/rag/ingest/text \
  -H "Content-Type: application/json" \
  -d '{
    "text": "Your document content...",
    "title": "My Notes"
  }'
```

#### Search Documents

**Endpoint:** `GET /rag/search?query=machine+learning&top_k=5`

**Response:**
```json
{
  "query": "machine learning",
  "results": [
    {
      "document_id": "doc-123",
      "document_title": "ML Tutorial",
      "text": "Machine learning is...",
      "similarity_score": 0.89,
      "chunk_id": 42,
      "source_uri": "https://example.com/ml-tutorial"
    }
  ],
  "count": 5
}
```

#### List Documents

**Endpoint:** `GET /rag/documents?owner=user-123&limit=10`

**Response:**
```json
{
  "documents": [
    {
      "id": "doc-123",
      "title": "Technical Manual",
      "source_type": "file",
      "chunk_count": 42,
      "created_at": "2025-10-12T14:00:00Z"
    }
  ],
  "total": 10
}
```

#### Delete Document

**Endpoint:** `DELETE /rag/documents/{document_id}`

**Response:**
```json
{
  "message": "Document deleted successfully"
}
```

### Using RAG in Chat

Enable RAG for chat requests:

```bash
curl -X POST http://localhost:8001/chat \
  -H "Content-Type: application/json" \
  -d '{
    "message": "What are the API endpoints?",
    "session_id": "user-session-123",
    "use_rag": true,
    "rag_top_k": 5
  }'
```

**Response with Citations:**
```json
{
  "message": "The API provides the following endpoints: /chat, /status, /rag/ingest...",
  "session_id": "user-session-123",
  "citations": [
    {
      "document_title": "API Documentation",
      "source_uri": "https://example.com/api-docs",
      "similarity_score": 0.92
    }
  ],
  "latency_ms": 1250,
  "cost_usd": 0.003
}
```

### Configuration

RAG behavior is configured via environment variables:

```bash
# RAG Feature Toggle
RAG_ENABLED=true

# Retrieval Settings
RAG_TOP_K=5                      # Number of chunks to retrieve
RAG_MIN_SIMILARITY=0.7           # Minimum similarity threshold (0-1)
RAG_MMR_DIVERSITY=0.3            # MMR diversity parameter (0-1)

# Chunking Settings
RAG_CHUNK_SIZE=512               # Target tokens per chunk
RAG_CHUNK_OVERLAP=50             # Overlap between chunks (tokens)

# Embedding Settings
RAG_EMBEDDING_MODEL=text-embedding-3-small  # OpenAI embedding model
RAG_EMBEDDING_DIMENSION=1536     # Embedding dimension

# Vector Database
VECTOR_DATABASE_URL=postgresql://postgres:postgres@localhost:6432/vector

# OpenAI (for embeddings)
OPENAI_API_KEY=sk-...
```

### Deduplication

Documents are automatically deduplicated by content checksum:

```python
# First ingestion
doc_id_1 = await pipeline.ingest_text(text="Same content")

# Second ingestion with same content
doc_id_2 = await pipeline.ingest_text(text="Same content")

# doc_id_1 == doc_id_2 (returns existing document)
```

**Checksum Calculation:**
```python
checksum = hashlib.sha256(text.encode("utf-8")).hexdigest()
```

### Performance Optimization

#### 1. Vector Index

The `ivfflat` index accelerates similarity search:

```sql
CREATE INDEX ix_chunks_embedding
ON chunks
USING ivfflat (embedding vector_cosine_ops)
WITH (lists = 100);
```

**Tuning `lists` parameter:**
- Small datasets (<10k chunks): `lists = 10-50`
- Medium datasets (10k-100k): `lists = 100-500`
- Large datasets (>100k): `lists = 1000+`

#### 2. Embedding Caching

Embeddings are stored in the database and reused:

```python
# First query: Generates embedding
contexts = await retriever.retrieve(query="machine learning")

# Subsequent queries: Uses cached embeddings (in DB)
contexts = await retriever.retrieve(query="machine learning")  # Faster
```

#### 3. Batch Embedding

Chunk embeddings are generated in batches:

```python
# Efficient batching
chunk_texts = [chunk.text for chunk in chunks]
embeddings = await embedding_provider.embed_texts(chunk_texts)
```

### Security Considerations

#### 1. Document Ownership

Filter by owner to enforce access control:

```python
# Only retrieve user's documents
contexts = await retriever.retrieve(
    query="example",
    owner="user-123"  # Row-level security
)
```

#### 2. Input Sanitization

URLs and file uploads are sanitized:

```python
# URL validation
if not url.startswith(("http://", "https://")):
    raise IngestionError("Invalid URL protocol")

# File type validation
allowed_types = {".pdf", ".txt", ".md"}
if file_extension not in allowed_types:
    raise IngestionError(f"Unsupported file type: {file_extension}")
```

#### 3. Content Filtering

Filter ingested content for safety:

```python
# Check content before ingestion
if contains_harmful_content(text):
    raise IngestionError("Content rejected by moderation")
```

### Error Handling

Common errors and solutions:

#### 1. No Chunks Generated

**Error:** `IngestionError: No chunks generated from text`

**Cause:** Document is too short or empty

**Solution:**
```python
if len(text.strip()) < 50:
    raise ValueError("Document must be at least 50 characters")
```

#### 2. Embedding API Errors

**Error:** `OpenAI API error: Rate limit exceeded`

**Solution:**
```python
# Retry with exponential backoff (automatic in provider)
# Or reduce batch size
provider = OpenAIEmbeddingProvider(batch_size=10)
```

#### 3. Vector Index Not Built

**Error:** Slow similarity search

**Solution:**
```sql
-- Build the index
CREATE INDEX ix_chunks_embedding
ON chunks
USING ivfflat (embedding vector_cosine_ops)
WITH (lists = 100);

-- Analyze table for query optimization
ANALYZE chunks;
```

### Testing

Run RAG tests:

```bash
# All RAG tests
pytest backend/tests/test_rag/ -v

# Specific test modules
pytest backend/tests/test_rag/test_ingestion.py -v
pytest backend/tests/test_rag/test_retrieval.py -v
pytest backend/tests/test_rag/test_splitter.py -v
```

### Monitoring

Monitor RAG operations via logs:

```python
logger.info("Document ingested: %s (%d chunks)", document_id, len(chunks))
logger.info("Generated %d embeddings in %.2fs", len(embeddings), elapsed_time)
logger.info("Retrieved %d contexts for query (similarity: %.3f-%.3f)",
            len(contexts), min_score, max_score)
logger.warning("Document already exists with checksum %s, skipping", checksum)
```

Track RAG metrics in LangSmith:
- Retrieval latency
- Embedding costs
- Citation usage
- Document ingestion success rate

### Best Practices

1. **Chunk Size:** Start with 512 tokens, adjust based on your use case
   - Smaller chunks (256-512): Better for precise retrieval
   - Larger chunks (512-1024): Better for context-heavy queries

2. **Overlap:** Use 10-20% overlap (50-100 tokens) for context continuity

3. **Top-K:** Start with 5, increase for complex queries

4. **MMR Diversity:** Use 0.2-0.4 for balanced results

5. **Deduplication:** Let the system handle it automatically via checksums

6. **Citations:** Always include source citations in responses

7. **Document Metadata:** Store rich metadata for better filtering

8. **Reindexing:** Rebuild vector index after bulk ingestion:
   ```sql
   REINDEX INDEX ix_chunks_embedding;
   ```

9. **Monitoring:** Track retrieval quality metrics (precision, recall)

10. **Cost Management:** Monitor embedding API costs via LangSmith
