# Tooling Guide

## Overview

The LLM Agent Template supports MCP-style tools that allow the LLM to perform actions beyond text generation. Currently, the template includes a **Web Search Tool** that enables the agent to search the web for current information.

## Tool Architecture

### Tool Contract

All tools implement the `BaseTool` abstract base class, which defines a standard interface:

- **name**: Unique identifier for the tool (used by LLM for function calling)
- **description**: Human-readable description explaining what the tool does
- **input_schema**: JSON Schema defining the tool's input parameters
- **output_schema**: JSON Schema defining the tool's output format
- **max_runtime_ms**: Maximum execution time in milliseconds before timeout
- **execute**: Async method that performs the tool action

### Tool Result

Tool execution returns a `ToolResult` object with:
- `success`: Boolean indicating if execution succeeded
- `data`: Tool-specific output data (or None on failure)
- `error`: Error message (if success=False)
- `metadata`: Optional metadata about execution

## Web Search Tool

### Features

The Web Search Tool provides web search capabilities with the following features:

1. **Multiple Provider Support**
   - DuckDuckGo (default, no API key required)
   - SerpAPI (requires API key, more reliable results)

2. **Safety Guardrails**
   - Input sanitization to prevent injection attacks
   - Domain blocklist for filtering unwanted sources
   - Rate limiting to prevent abuse
   - Timeout enforcement for graceful handling

3. **Output Normalization**
   - Consistent result format regardless of provider
   - Includes title, snippet, URL, and optional publish date

### Configuration

Configure the Web Search Tool via environment variables:

```bash
# Enable/disable tools system
TOOLS_ENABLED=true
WEB_SEARCH_ENABLED=true

# Provider selection ('duckduckgo' or 'serpapi')
WEB_SEARCH_PROVIDER=duckduckgo

# API key (required only for SerpAPI)
WEB_SEARCH_API_KEY=your-serpapi-key-here

# Timeout in seconds (default: 10)
WEB_SEARCH_TIMEOUT=10

# Maximum results to return (1-10, default: 5)
WEB_SEARCH_MAX_RESULTS=5

# Rate limit (requests per minute, default: 10)
WEB_SEARCH_RATE_LIMIT=10

# Blocked domains (comma-separated list)
WEB_SEARCH_BLOCKED_DOMAINS=spam.com,ads.example.com
```

### Usage in Chat Requests

Enable tools in your chat requests:

```json
{
  "message": "What are the latest AI developments?",
  "enable_tools": true
}
```

When `enable_tools` is `true`, the LLM can choose to call the web search tool if it needs current information.

### How It Works

1. **Tool Preparation**: When `enable_tools=True`, the orchestrator initializes the tool registry and formats tool definitions for the LLM
2. **LLM Decision**: The LLM decides whether to call a tool based on the user's query
3. **Tool Execution**: If the LLM requests a tool call, the orchestrator:
   - Parses tool arguments
   - Executes the tool with timeout enforcement
   - Formats results for the LLM
4. **Second LLM Call**: The orchestrator calls the LLM again with tool results to generate the final response

### Input Schema

```json
{
  "query": "Search query string (1-500 characters)",
  "num_results": 5  // Optional: number of results (1-10)
}
```

### Output Schema

```json
{
  "results": [
    {
      "title": "Result title",
      "snippet": "Brief excerpt from the page",
      "url": "https://example.com/page",
      "published_at": "2024-01-01"  // Optional, provider-dependent
    }
  ],
  "query": "The sanitized search query",
  "total_results": 5
}
```

## Rate Limiting

Rate limiting is enforced per tool instance to prevent abuse:

- **Default Limit**: 10 requests per minute
- **Enforcement**: Sliding window counter
- **Behavior**: Requests exceeding the limit return an error result

Configure via `WEB_SEARCH_RATE_LIMIT` environment variable.

## Domain Blocklist

The domain blocklist filters unwanted sources from search results:

### Configuration

Set blocked domains via environment variable (comma-separated):

```bash
WEB_SEARCH_BLOCKED_DOMAINS=spam.com,ads.example.com,untrusted.net
```

### Blocking Rules

- Exact domain match: `example.com` blocks `https://example.com/page`
- Subdomain match: `example.com` also blocks `https://sub.example.com/page`
- Case-insensitive matching

## Input Sanitization

The web search tool sanitizes queries to prevent injection attacks:

### Removed Characters

The following characters are stripped from queries:
- `<` `>` (HTML/XML tags)
- `{` `}` `[` `]` (JSON/code injection)
- `\` `|` (Command injection)

### Whitespace Normalization

- Leading/trailing whitespace trimmed
- Multiple consecutive spaces collapsed to single space

## Timeout Handling

Tool execution enforces timeouts to prevent hanging:

- **Default Timeout**: 10 seconds
- **Enforcement**: Via `asyncio.wait_for`
- **Behavior**: Returns error result on timeout

Configure via `WEB_SEARCH_TIMEOUT` environment variable (1-60 seconds).

## Error Handling

Tool execution errors are handled gracefully:

1. **Tool Not Found**: Logged as error, execution skipped
2. **Rate Limit Exceeded**: Returns error result with message
3. **Search API Failure**: Returns error result, logs exception
4. **Timeout**: Returns error result indicating timeout
5. **Invalid Arguments**: Pydantic validation error

All errors are logged but don't crash the request. The LLM receives a response even if tools fail.

## Provider Comparison

| Feature | DuckDuckGo | SerpAPI |
|---------|------------|---------|
| API Key Required | No | Yes |
| Cost | Free | Paid (per search) |
| Rate Limits | Built-in (generous) | Based on plan |
| Publish Dates | No | Yes |
| Reliability | Good | Excellent |
| Best For | Development/Low volume | Production/High volume |

## Testing

### Unit Tests

Run tool-specific tests:

```bash
# Test tool base contract
pytest backend/tests/test_tool_base.py

# Test web search tool
pytest backend/tests/test_web_search_tool.py

# Test tool registry
pytest backend/tests/test_tool_registry.py
```

### Integration Tests

Test tools via chat endpoint:

```bash
pytest backend/tests/test_chat_with_tools.py
```

### Test Coverage

Tool modules maintain ≥80% test coverage including:
- Happy path execution
- Error handling (timeouts, API failures)
- Input sanitization (injection attacks)
- Rate limiting enforcement
- Domain blocking
- Multiple providers

## Extending with New Tools

To add a new tool:

1. **Create Tool Class**: Implement `BaseTool` interface
2. **Define Schemas**: Input/output JSON schemas via Pydantic
3. **Implement Execute**: Async method with timeout handling
4. **Register Tool**: Add to `initialize_tools()` in `registry.py`
5. **Add Tests**: Unit and integration tests
6. **Document**: Update this file with tool documentation

See `backend/tools/web_search.py` as a reference implementation.

## Security Considerations

### Input Validation
- All tool inputs validated via Pydantic schemas
- Query sanitization removes dangerous characters
- Length limits on input fields

### Output Safety
- Domain blocklist prevents unwanted sources
- Rate limiting prevents abuse
- Timeouts prevent resource exhaustion

### Logging
- All tool executions logged with query and result count
- Errors logged with full stack traces (in development)
- No sensitive data (API keys) in logs

## Troubleshooting

### Tools Not Available

**Symptoms**: LLM doesn't call tools even when appropriate

**Solutions**:
- Check `TOOLS_ENABLED=true` in environment
- Verify `enable_tools=true` in request payload
- Check logs for tool initialization errors

### Search Returns No Results

**Symptoms**: Tool executes but returns empty results

**Solutions**:
- Check if domains are blocked unintentionally
- Verify search provider is accessible
- Check API key for SerpAPI if using that provider
- Review logs for sanitization removing too much

### Rate Limit Errors

**Symptoms**: "Rate limit exceeded" errors in responses

**Solutions**:
- Increase `WEB_SEARCH_RATE_LIMIT` value
- Implement caching for repeated queries
- Use SerpAPI with higher rate limits

### Timeout Errors

**Symptoms**: "timed out" in error messages

**Solutions**:
- Increase `WEB_SEARCH_TIMEOUT` value
- Check network connectivity to search providers
- Switch providers if one is consistently slow

## Best Practices

1. **Provider Selection**
   - Use DuckDuckGo for development and testing
   - Use SerpAPI for production with monitoring

2. **Rate Limiting**
   - Set conservative limits initially
   - Monitor actual usage and adjust
   - Consider per-user limits for multi-tenant

3. **Domain Blocking**
   - Block known spam/low-quality domains
   - Review results periodically and update list
   - Consider allowlist approach for sensitive use cases

4. **Monitoring**
   - Track tool call frequency
   - Monitor timeout rate
   - Alert on elevated error rates
   - Review blocked domain hits

5. **Cost Management** (for SerpAPI)
   - Set budgets and alerts
   - Cache results when possible
   - Limit max_results to reduce costs
