# API Testing Guide

This guide covers manual and automated testing of the LLM Agent Template API endpoints using curl.

## Table of Contents

1. [Prerequisites](#prerequisites)
2. [Quick Start](#quick-start)
3. [API Endpoints Reference](#api-endpoints-reference)
4. [Testing Workflows](#testing-workflows)
5. [Debugging](#debugging)
6. [Performance Testing](#performance-testing)
7. [Troubleshooting](#troubleshooting)

---

## Prerequisites

- Backend running on `http://localhost:8001`
- `curl` installed
- `jq` installed (optional, for JSON formatting)
- Valid OpenAI API key configured in `.env`

**Set base URL**:
```bash
export API_BASE_URL="http://localhost:8001"
```

---

## Quick Start

### Option 1: Run Automated Test Suite

The automated test script runs all tests with colored output:

```bash
./scripts/test-api.sh
```

This script will:
- Test all API endpoints
- Validate input/output
- Test error handling
- Show pass/fail status with colors
- Generate sample data automatically

### Option 2: Manual Step-by-Step Testing

Follow the examples in this guide for manual testing with curl.

---

## API Endpoints Reference

### 1. Health Check

Verify the backend is running:

```bash
curl -X GET "${API_BASE_URL}/status"
```

**Expected Response**:
```json
{
  "status": "healthy",
  "version": "0.1.0",
  "environment": "development"
}
```

---

### 2. Basic Chat (No RAG, No Tools)

Send a simple chat message:

```bash
curl -X POST "${API_BASE_URL}/chat" \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Hello! What is 2+2?"
  }'
```

**Expected Response**:
```json
{
  "message": "4",
  "session_id": "auto-generated-uuid",
  "model": "gpt-4o-mini",
  "finish_reason": "stop",
  "usage": {
    "prompt_tokens": 15,
    "completion_tokens": 5,
    "total_tokens": 20
  },
  "latency_ms": 450.2,
  "provider": "openai",
  "citations": null
}
```

---

### 3. Chat with Session Memory

#### First Message (Establish Context)

```bash
curl -X POST "${API_BASE_URL}/chat" \
  -H "Content-Type: application/json" \
  -d '{
    "message": "My name is Alice and I love Python programming.",
    "session_id": "my-test-session-123"
  }'
```

#### Second Message (Test Memory Recall)

```bash
curl -X POST "${API_BASE_URL}/chat" \
  -H "Content-Type: application/json" \
  -d '{
    "message": "What is my name?",
    "session_id": "my-test-session-123"
  }'
```

The assistant should remember "Alice" from the previous message in the same session.

---

### 4. Chat with Optional Parameters

Control temperature and max tokens:

```bash
curl -X POST "${API_BASE_URL}/chat" \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Tell me a short joke",
    "temperature": 0.9,
    "max_tokens": 50
  }'
```

**Parameters**:
- `temperature`: 0.0-2.0 (default: 0.7) - Controls randomness
- `max_tokens`: 1-16000 (default: model default) - Maximum response length

---

### 5. RAG - Ingest Plain Text

Add text content to the knowledge base:

```bash
curl -X POST "${API_BASE_URL}/rag/ingest/text" \
  -H "Content-Type: application/json" \
  -d '{
    "text": "Python is a high-level, interpreted programming language created by Guido van Rossum in 1991.",
    "title": "Python Programming Language",
    "metadata": {
      "source": "manual_input",
      "category": "programming"
    }
  }'
```

**Expected Response**:
```json
{
  "document_id": "uuid-of-document",
  "title": "Python Programming Language",
  "source_type": "text",
  "chunks_created": 1,
  "message": "Successfully ingested text document with 1 chunks"
}
```

**💡 Tip**: Save the `document_id` for later tests!

---

### 6. RAG - Ingest URL

Fetch and ingest content from a URL:

```bash
curl -X POST "${API_BASE_URL}/rag/ingest/url" \
  -H "Content-Type: application/json" \
  -d '{
    "url": "https://example.com",
    "timeout": 30
  }'
```

---

### 7. RAG - Ingest File

Upload a text or PDF file:

```bash
# Create a test file first
cat > /tmp/test.txt << 'EOF'
RAG (Retrieval-Augmented Generation) combines LLMs with knowledge retrieval.
It helps reduce hallucinations and provides more accurate, contextual responses.
EOF

# Upload the file
curl -X POST "${API_BASE_URL}/rag/ingest/file" \
  -F "file=@/tmp/test.txt"
```

**For PDF files**:
```bash
curl -X POST "${API_BASE_URL}/rag/ingest/file" \
  -F "file=@/path/to/document.pdf"
```

---

### 8. RAG - Search Documents

Search the vector store directly:

```bash
curl -X POST "${API_BASE_URL}/rag/search" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "Who created Python?",
    "top_k": 5,
    "use_mmr": true
  }'
```

**Parameters**:
- `query`: Search text (required)
- `top_k`: Number of results (1-50, default: 5)
- `use_mmr`: Use Maximal Marginal Relevance for diversity (default: true)
- `document_ids`: Optional array to filter by specific documents

**Expected Response**:
```json
{
  "query": "Who created Python?",
  "results": [
    {
      "text": "Python is a high-level, interpreted programming language created by Guido van Rossum in 1991.",
      "document_id": "uuid",
      "document_title": "Python Programming Language",
      "source_uri": null,
      "chunk_id": 1,
      "span_idx": 0,
      "similarity_score": 0.89
    }
  ],
  "total_results": 1
}
```

---

### 9. RAG - Search with Document Filter

Search only within specific documents:

```bash
curl -X POST "${API_BASE_URL}/rag/search" \
  -H "Content-Type: application/json" \
  -d '{
    "query": "programming language",
    "top_k": 3,
    "use_mmr": false,
    "document_ids": ["your-document-id-here"]
  }'
```

---

### 10. Chat with RAG Enabled

Ask a question that uses ingested knowledge:

```bash
curl -X POST "${API_BASE_URL}/chat" \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Who created Python and when?",
    "enable_rag": true
  }'
```

**Response includes citations**:
```json
{
  "message": "Python was created by Guido van Rossum in 1991.",
  "citations": [
    {
      "document_id": "uuid",
      "title": "Python Programming Language",
      "uri": null
    }
  ]
}
```

---

### 11. Chat with RAG and Memory

Combine session memory with RAG retrieval:

```bash
# First, ingest some knowledge
curl -X POST "${API_BASE_URL}/rag/ingest/text" \
  -H "Content-Type: application/json" \
  -d '{
    "text": "FastAPI is a modern web framework for building APIs with Python 3.7+. It is very fast and includes automatic API documentation.",
    "title": "FastAPI Overview"
  }'

# Start a conversation with RAG enabled
curl -X POST "${API_BASE_URL}/chat" \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Tell me about FastAPI",
    "session_id": "combined-test",
    "enable_rag": true
  }'

# Follow-up question using session memory
curl -X POST "${API_BASE_URL}/chat" \
  -H "Content-Type: application/json" \
  -d '{
    "message": "What version of Python does it require?",
    "session_id": "combined-test",
    "enable_rag": true
  }'
```

---

### 12. Chat with Tools (Web Search)

Enable tools to allow the LLM to search the web:

```bash
curl -X POST "${API_BASE_URL}/chat" \
  -H "Content-Type: application/json" \
  -d '{
    "message": "What are the latest developments in AI in 2025?",
    "enable_tools": true
  }'
```

The LLM will decide if it needs to use the web search tool.

---

### 13. Chat with Tools - Specific Query

Ask a question that clearly requires current information:

```bash
curl -X POST "${API_BASE_URL}/chat" \
  -H "Content-Type: application/json" \
  -d '{
    "message": "What is the current weather in San Francisco?",
    "enable_tools": true,
    "session_id": "tools-test"
  }'
```

---

### 14. Chat with Tools and RAG

Combine web search with RAG for hybrid knowledge retrieval:

```bash
# First, ingest some local knowledge
curl -X POST "${API_BASE_URL}/rag/ingest/text" \
  -H "Content-Type: application/json" \
  -d '{
    "text": "Our company policy requires all AI tools to be approved by the security team before deployment.",
    "title": "Internal AI Policy"
  }'

# Ask a question that combines internal knowledge with current web info
curl -X POST "${API_BASE_URL}/chat" \
  -H "Content-Type: application/json" \
  -d '{
    "message": "What are the latest AI tools available, and do we have any policies about using them?",
    "enable_rag": true,
    "enable_tools": true,
    "session_id": "hybrid-test"
  }'
```

---

## Testing Workflows

### Complete End-to-End Test

```bash
# 1. Check health
curl -X GET "${API_BASE_URL}/status"

# 2. Ingest knowledge
RESPONSE=$(curl -s -X POST "${API_BASE_URL}/rag/ingest/text" \
  -H "Content-Type: application/json" \
  -d '{
    "text": "Your knowledge here...",
    "title": "My Document"
  }')

# 3. Extract document ID
DOC_ID=$(echo $RESPONSE | jq -r '.document_id')
echo "Document ID: $DOC_ID"

# 4. Test search
curl -X POST "${API_BASE_URL}/rag/search" \
  -H "Content-Type: application/json" \
  -d "{
    \"query\": \"your query\",
    \"document_ids\": [\"$DOC_ID\"]
  }" | jq '.'

# 5. Chat with RAG
curl -X POST "${API_BASE_URL}/chat" \
  -H "Content-Type: application/json" \
  -d '{
    "message": "Your question about the ingested content",
    "enable_rag": true
  }' | jq '.'
```

### Test Session Isolation

Verify sessions don't leak data:

```bash
# Session 1
curl -X POST "${API_BASE_URL}/chat" \
  -H "Content-Type: application/json" \
  -d '{"message": "My name is Alice", "session_id": "session-1"}'

# Session 2 (should not know about Alice)
curl -X POST "${API_BASE_URL}/chat" \
  -H "Content-Type: application/json" \
  -d '{"message": "What is my name?", "session_id": "session-2"}'
```

---

## Debugging

### View Full Request/Response

```bash
curl -v -X POST "${API_BASE_URL}/chat" \
  -H "Content-Type: application/json" \
  -d '{"message": "Hello"}'
```

Look for:
- HTTP status codes
- CORS headers
- Security headers
- Response timing

### Check Database State

If tests fail, inspect the database:

```bash
# Connect to the database
docker exec -it db psql -U postgres -d agent

# Check sessions
SELECT * FROM sessions;

# Check messages
SELECT * FROM messages ORDER BY created_at DESC LIMIT 10;

# Check documents
SELECT id, title, source_type, created_at FROM documents;

# Check chunks count
SELECT document_id, COUNT(*) as chunk_count
FROM chunks
GROUP BY document_id;
```

### Check Logs

```bash
# Backend logs
docker compose logs backend -f

# Database logs
docker compose logs db -f

# Vector database logs
docker compose logs vector-db -f
```

---

## Performance Testing

### Measure Response Time

```bash
time curl -s "${API_BASE_URL}/chat" \
  -H "Content-Type: application/json" \
  -d '{"message": "Hello"}' > /dev/null
```

### Test Concurrent Requests

```bash
# Send 5 concurrent requests
for i in {1..5}; do
  (curl -s "${API_BASE_URL}/chat" \
    -H "Content-Type: application/json" \
    -d "{\"message\": \"Request $i\"}" \
    -o response_$i.json) &
done
wait

# Check responses
for i in {1..5}; do
  echo "=== Response $i ==="
  cat response_$i.json | jq '.message'
done
```

### Compare RAG vs Non-RAG Latency

```bash
# Without RAG
time curl -s "${API_BASE_URL}/chat" \
  -H "Content-Type: application/json" \
  -d '{"message": "What is Python?"}' > /dev/null

# With RAG
time curl -s "${API_BASE_URL}/chat" \
  -H "Content-Type: application/json" \
  -d '{"message": "What is Python?", "enable_rag": true}' > /dev/null
```

**Expected Latency (p95)**:
- Without RAG: ≤ 3.5s
- With RAG: ≤ 6.0s

### Test Rate Limiting

Send multiple requests quickly:

```bash
for i in {1..15}; do
  curl -s "${API_BASE_URL}/chat" \
    -H "Content-Type: application/json" \
    -d '{"message": "Test '$i'"}' &
done
wait
```

Default limit: 10 requests per 60 seconds

---

## Troubleshooting

### 1. Connection Refused

**Problem**: `curl: (7) Failed to connect to localhost port 8001`

**Solutions**:
```bash
# Check if backend is running
docker compose ps

# Check port mapping (should see 0.0.0.0:8001->8000/tcp)
docker compose ps backend

# Start services
make dev
```

### 2. 500 Internal Server Error

**Problem**: Server error on `/chat` endpoint

**Common Causes**:
- Missing or invalid OpenAI API key
- Database connection issues
- Provider timeout

**Debug**:
```bash
# Check environment variables
docker compose exec backend env | grep OPENAI

# Check logs
docker compose logs backend

# Test database connection
docker compose exec db psql -U postgres -d agent -c "SELECT 1"
```

### 3. RAG Returns No Results

**Problem**: `/rag/search` returns empty results

**Solutions**:
- Verify documents were ingested successfully
- Check if embeddings were generated
- Lower `min_similarity` threshold
- Check vector DB: `docker compose logs vector-db`

### 4. Rate Limit Errors

**Problem**: `429 Too Many Requests`

**Solutions**:
- Wait 60 seconds between test runs
- Adjust `RATE_LIMIT_REQUESTS` and `RATE_LIMIT_PERIOD` in settings
- Use different session IDs

### 5. Memory Not Working

**Problem**: Assistant doesn't remember previous messages

**Solutions**:
- Ensure same `session_id` is used across requests
- Check if messages are being saved: `SELECT * FROM messages`
- Verify `MEMORY_MAX_TOKENS` and `MEMORY_MAX_TURNS` settings

### 6. Empty Message Validation Error

**Expected**: `422 Validation Error`

```bash
curl -X POST "${API_BASE_URL}/chat" \
  -H "Content-Type: application/json" \
  -d '{"message": ""}'
```

### 7. Invalid Temperature

**Expected**: `422 Validation Error`

```bash
curl -X POST "${API_BASE_URL}/chat" \
  -H "Content-Type: application/json" \
  -d '{"message": "Hello", "temperature": 3.0}'
```

---

## Useful Tips

### 1. Pretty Print JSON with jq

```bash
curl -s "${API_BASE_URL}/status" | jq '.'
```

### 2. View Response Headers

```bash
curl -i "${API_BASE_URL}/status"
```

### 3. Save Response to File

```bash
curl "${API_BASE_URL}/chat" \
  -H "Content-Type: application/json" \
  -d '{"message": "Hello"}' \
  -o response.json
```

### 4. Measure Response Time

```bash
curl -w "\nTime: %{time_total}s\n" \
  -o /dev/null -s \
  "${API_BASE_URL}/status"
```

### 5. Test with Different Environments

```bash
# Development
API_BASE_URL=http://localhost:8001 ./scripts/test-api.sh

# Staging
API_BASE_URL=https://staging-api.example.com ./scripts/test-api.sh

# Production (use with caution!)
API_BASE_URL=https://api.example.com ./scripts/test-api.sh
```

---

## CI/CD Integration

Use the test script in CI pipelines:

```bash
# Run tests and capture exit code
./scripts/test-api.sh
EXIT_CODE=$?

if [ $EXIT_CODE -eq 0 ]; then
  echo "✅ All tests passed!"
else
  echo "❌ Tests failed with code $EXIT_CODE"
  exit 1
fi
```

---

## Quick Reference

### Endpoints

| Endpoint | Method | Purpose |
|----------|--------|---------|
| `/status` | GET | Health check |
| `/chat` | POST | Chat with LLM |
| `/rag/ingest/text` | POST | Ingest plain text |
| `/rag/ingest/url` | POST | Ingest from URL |
| `/rag/ingest/file` | POST | Upload file |
| `/rag/search` | POST | Search knowledge base |

### Common Chat Parameters

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `message` | string | required | User message |
| `session_id` | string | auto-generated | Session for memory |
| `enable_rag` | boolean | false | Enable RAG retrieval |
| `enable_tools` | boolean | false | Enable web search |
| `temperature` | float | 0.7 | Sampling temperature (0-2) |
| `max_tokens` | int | model default | Max response tokens |

---

## Next Steps

After manual testing:

1. **Automated Tests**: Run `make test` for unit/integration tests
2. **Frontend Testing**: Open http://localhost:5173 to test UI
3. **Evaluation**: Run `make eval` for LLM quality metrics
4. **Documentation**: Check `/docs` for detailed architecture guides

---

## Related Documentation

- [Setup Guide](./Setup.md) - Installation and configuration
- [Memory & RAG Guide](./Memory-RAG.md) - Memory and RAG architecture
- [Tools Guide](./Tools.md) - Web search tool documentation
- [Observability Guide](./Observability.md) - LangSmith monitoring
