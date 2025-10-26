# API Integration Tests

This directory contains integration tests for the LLM Agent Template API, organized by functionality.

## Structure

```
api_integration/
├── conftest.py                    # Pytest configuration and shared fixtures
├── test_status.py                 # Health check endpoint tests
├── test_chat_basic.py             # Basic chat functionality and validation
├── test_chat_memory.py            # Session memory and context tests
├── test_rag_ingestion.py          # RAG document ingestion tests
├── test_rag_search.py             # RAG search functionality tests
├── test_chat_with_rag.py          # Chat with RAG enabled
├── test_chat_with_tools.py        # Chat with web search tools
└── test_chat_hybrid.py            # Chat with both RAG and tools
```

## Test Categories

### 1. Status Tests ([test_status.py](test_status.py))
- Health check endpoint validation

### 2. Basic Chat Tests ([test_chat_basic.py](test_chat_basic.py))
- Basic chat without RAG or tools
- Optional parameters (temperature, max_tokens)
- Input validation (empty messages, invalid parameters)
- Streaming validation

### 3. Chat Memory Tests ([test_chat_memory.py](test_chat_memory.py))
- Session-based memory recall
- Context isolation between sessions
- Multi-turn conversations

### 4. RAG Ingestion Tests ([test_rag_ingestion.py](test_rag_ingestion.py))
- Text ingestion
- File upload ingestion
- URL ingestion
- Multiple document ingestion
- Input validation

### 5. RAG Search Tests ([test_rag_search.py](test_rag_search.py))
- Basic search functionality
- Search with document filters
- MMR diversity search
- Search validation

### 6. Chat with RAG Tests ([test_chat_with_rag.py](test_chat_with_rag.py))
- RAG-enabled chat queries
- Citation generation
- Fallback behavior without relevant context

### 7. Chat with Tools Tests ([test_chat_with_tools.py](test_chat_with_tools.py))
- Web search tool execution
- Current events queries
- Multi-turn conversations with tools
- Tools disabled behavior

### 8. Hybrid Tests ([test_chat_hybrid.py](test_chat_hybrid.py))
- Combined RAG and tools usage
- Internal knowledge + external information
- Priority handling between sources

## Running Tests

### Prerequisites

1. **Start the API server**:
   ```bash
   make up
   ```

2. **Set environment variables**:
   ```bash
   export OPENAI_API_KEY=your-api-key
   export TEST_API_BASE_URL=http://localhost:8001  # Optional, defaults to this
   ```

### Run All Integration Tests

```bash
# From backend directory
pytest tests/api_integration/ -v

# With coverage
pytest tests/api_integration/ -v --cov=backend --cov-report=html
```

### Run Specific Test Files

```bash
# Status tests
pytest tests/api_integration/test_status.py -v

# Chat tests
pytest tests/api_integration/test_chat_basic.py -v

# RAG tests
pytest tests/api_integration/test_rag_ingestion.py -v
pytest tests/api_integration/test_rag_search.py -v

# Integration tests
pytest tests/api_integration/test_chat_with_rag.py -v
pytest tests/api_integration/test_chat_with_tools.py -v
pytest tests/api_integration/test_chat_hybrid.py -v
```

### Run Specific Test Cases

```bash
pytest tests/api_integration/test_chat_basic.py::test_basic_chat_no_rag_no_tools -v
```

## Configuration

### Rate Limiting

Integration tests disable rate limiting by default (see [conftest.py](conftest.py)). If you need to test with rate limits enabled:

```bash
export RATE_LIMIT_ENABLED=true
```

### Test Delays

Tests include small delays between requests to avoid overwhelming the API. Adjust in `conftest.py` if needed.

### Test Database

Integration tests use the same database as the development environment. For isolated testing:

1. Create a separate test database
2. Set `DATABASE_URL` environment variable
3. Run migrations: `make migrate`

## Notes

- **API Must Be Running**: These are integration tests that require a running API instance
- **Real API Calls**: Tests make real calls to OpenAI (or configured LLM provider)
- **Cost Considerations**: Running all tests may incur API costs
- **Rate Limits**: Be mindful of API rate limits when running tests
- **Test Isolation**: Tests attempt to use unique session IDs to avoid conflicts

## Comparison with Shell Script

These pytest-based tests complement the manual test script ([scripts/test-api.sh](../../../scripts/test-api.sh)) with:
- ✅ Better assertion capabilities
- ✅ Proper test isolation
- ✅ Parallel execution support
- ✅ Coverage reporting
- ✅ CI/CD integration
- ✅ Better error reporting
- ✅ Reusable fixtures
- ✅ Type checking support

## Best Practices

1. **Use Fixtures**: Share common setup via fixtures (see `ingested_documents`, `ingested_policy_content`)
2. **Unique Session IDs**: Use unique session IDs per test to avoid cross-test pollution
3. **Clean Assertions**: Use descriptive assertion messages
4. **Test Independence**: Each test should be runnable independently
5. **Mock External Calls**: Consider mocking external services for faster tests

## Troubleshooting

### Tests Fail to Connect

- Ensure API is running: `make up`
- Check API is accessible: `curl http://localhost:8001/status`
- Verify `TEST_API_BASE_URL` environment variable

### Rate Limit Errors

- Reduce test concurrency: `pytest -n 1`
- Add delays in `conftest.py`
- Check API rate limit settings

### Database Errors

- Ensure database is running: `make db-status`
- Run migrations: `make migrate`
- Check database connection settings

## Future Enhancements

- [ ] Add performance benchmarks
- [ ] Add load testing scenarios
- [ ] Mock external API calls for faster tests
- [ ] Add test data factories
- [ ] Add contract testing
- [ ] Add API versioning tests
