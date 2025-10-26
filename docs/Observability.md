# Observability Guide

This guide covers the LangSmith tracing integration for monitoring and debugging your LLM agent.

## Overview

The observability module provides comprehensive tracing for:
- **LLM provider calls** - Track model usage, latency, and costs
- **Memory operations** - Monitor conversation context reads/writes
- **RAG retrieval** - Trace document retrieval and embeddings
- **Tool execution** - Debug tool calls and results
- **End-to-end requests** - Complete request flow visibility

## Quick Start

### 1. Get a LangSmith API Key

1. Sign up at [smith.langchain.com](https://smith.langchain.com)
2. Navigate to Settings → API Keys
3. Create a new API key

### 2. Configure Environment Variables

Add to your `.env` file:

```bash
# Enable LangSmith tracing
LANGSMITH_TRACING_ENABLED=true
LANGSMITH_API_KEY=your-api-key-here
LANGSMITH_PROJECT_NAME=jobcopilot

# Optional: Sampling configuration
LANGSMITH_SAMPLING_RATE=1.0          # 1.0 = 100% of requests
LANGSMITH_SAMPLING_STRATEGY=always   # always, never, or adaptive
LANGSMITH_INCLUDE_INPUTS=true
LANGSMITH_INCLUDE_OUTPUTS=true
```

### 3. Restart the Application

```bash
make down
make up
```

### 4. View Traces

1. Send a request to `/chat` endpoint
2. Check the response for `trace_url` field
3. Click the URL to view the trace in LangSmith

## Span Taxonomy

Each `/chat` request creates a trace with the following span hierarchy:

```
chat_request (root)
├── memory_read (retriever)
│   └── Fetches conversation history
├── rag_retrieval (retriever, optional)
│   ├── Generates embedding
│   ├── Vector similarity search
│   └── Returns contexts with citations
├── llm_call (llm)
│   └── Provider API call (OpenAI, etc.)
├── tool_execution (tool, optional)
│   ├── Input validation
│   ├── Tool logic (e.g., web search)
│   └── Output sanitization
└── memory_write (chain)
    └── Persists messages to database
```

### Span Types

- **chain**: Generic orchestration logic
- **llm**: LLM provider API calls
- **retriever**: Memory or RAG retrieval operations
- **tool**: Tool execution (web search, etc.)

## Metadata Attached to Traces

### Request-Level Metadata

Every trace includes:
- `session_id` - Conversation session identifier
- `environment` - Environment name (development, production)
- `project` - LangSmith project name

### LLM Call Metadata

Provider calls include:
- `model` - Model name (e.g., "gpt-4o-mini")
- `provider` - Provider name (e.g., "openai")
- `usage.prompt_tokens` - Input token count
- `usage.completion_tokens` - Output token count
- `usage.total_tokens` - Total tokens
- `cost_usd` - Estimated cost in USD
- `latency_ms` - Request latency
- `tokens_per_second` - Throughput metric

### Tags

Traces are tagged with:
- `model:{model_name}` - Model used
- `provider:{provider_name}` - Provider used
- `rag_enabled` - RAG was used (if applicable)
- `tools_enabled` - Tools were used (if applicable)

## Cost Tracking

Cost calculation is automatic for OpenAI models. Supported models include:

| Model | Input Cost (per 1M tokens) | Output Cost (per 1M tokens) |
|-------|----------------------------|------------------------------|
| gpt-4o-mini | $0.15 | $0.60 |
| gpt-4o | $5.00 | $15.00 |
| gpt-4-turbo | $10.00 | $30.00 |
| gpt-3.5-turbo | $0.50 | $1.50 |
| text-embedding-3-small | $0.02 | N/A |
| text-embedding-ada-002 | $0.10 | N/A |

Costs are attached to each LLM span and aggregated at the request level.

## Sampling Configuration

Control which requests are traced using sampling:

### Always Sample (Default)

Trace 100% of requests:

```bash
LANGSMITH_SAMPLING_STRATEGY=always
LANGSMITH_SAMPLING_RATE=1.0
```

### Probabilistic Sampling

Trace a percentage of requests:

```bash
LANGSMITH_SAMPLING_STRATEGY=adaptive
LANGSMITH_SAMPLING_RATE=0.1  # 10% of requests
```

### Disable Tracing

```bash
LANGSMITH_SAMPLING_STRATEGY=never
# OR
LANGSMITH_TRACING_ENABLED=false
```

## Viewing Traces in LangSmith

### Dashboard Views

1. **Traces View** - List all traces with filters
   - Filter by: date range, tags, latency, cost, status
   - Sort by: timestamp, latency, cost, tokens

2. **Trace Detail View** - Inspect individual trace
   - Waterfall chart of spans
   - Input/output for each span
   - Metadata and timing information
   - Error details (if any)

3. **Analytics** - Aggregate metrics
   - P50/P90/P95 latency percentiles
   - Total costs over time
   - Token usage trends
   - Error rates

### Useful Filters

Filter traces by tags:
- `tag:rag_enabled` - Requests using RAG
- `tag:tools_enabled` - Requests using tools
- `tag:model:gpt-4o-mini` - Specific model

Filter by metadata:
- `metadata.cost_usd > 0.01` - Expensive requests
- `metadata.latency_ms > 3000` - Slow requests

## Troubleshooting

### Traces Not Appearing

1. **Check API key**:
   ```bash
   # In .env file
   LANGSMITH_API_KEY=your-key-here
   ```

2. **Verify tracing is enabled**:
   ```bash
   LANGSMITH_TRACING_ENABLED=true
   ```

3. **Check application logs**:
   ```bash
   docker logs backend-container | grep -i langsmith
   ```

   Should see:
   ```
   INFO: LangSmith tracing initialized for project: jobcopilot
   ```

### Trace URL Not in Response

If `trace_url` is `null` in the response:
- Tracing is disabled
- LangSmith client initialization failed
- Check logs for errors

### Performance Impact

Tracing adds minimal overhead:
- ~10-20ms per request
- Asynchronous trace submission
- No blocking calls in request path

Disable tracing in production if needed:
```bash
LANGSMITH_TRACING_ENABLED=false
```

## Best Practices

### Development

- Enable tracing with 100% sampling
- Use trace URLs to debug issues
- Monitor costs during development

### Staging

- Use adaptive sampling (10-50%)
- Monitor performance metrics
- Test trace quality before production

### Production

- Use adaptive sampling (1-10%)
- Set up alerts for:
  - High latency (p95 > 5s)
  - High costs (daily budget exceeded)
  - Error rates (> 5%)
- Exclude sensitive data:
  ```bash
  LANGSMITH_INCLUDE_INPUTS=false
  LANGSMITH_INCLUDE_OUTPUTS=false
  ```

## Advanced Usage

### Programmatic Access

Access traces via LangSmith SDK:

```python
from langsmith import Client

client = Client(api_key="your-key")

# List recent traces
runs = client.list_runs(
    project_name="jobcopilot",
    start_time=datetime.now() - timedelta(hours=1),
)

# Get run details
run = client.read_run(run_id="abc-123")
print(run.extra["cost_usd"])
```

### Custom Spans

Add custom spans for specific operations:

```python
from backend.observability import trace_operation

@trace_operation(name="custom_operation", run_type="chain")
async def my_custom_operation(data: str) -> str:
    # Your logic here
    return processed_data
```

### Export Traces

Export traces for analysis:

```python
import csv
from langsmith import Client

client = Client(api_key="your-key")
runs = client.list_runs(project_name="jobcopilot")

with open("traces.csv", "w") as f:
    writer = csv.DictWriter(f, fieldnames=["id", "latency_ms", "cost_usd"])
    writer.writeheader()
    for run in runs:
        writer.writerow({
            "id": run.id,
            "latency_ms": run.extra.get("latency_ms"),
            "cost_usd": run.extra.get("cost_usd"),
        })
```

## Security Considerations

### PII Protection

Exclude sensitive inputs/outputs:
```bash
LANGSMITH_INCLUDE_INPUTS=false
LANGSMITH_INCLUDE_OUTPUTS=false
```

### API Key Security

- Never commit `.env` files
- Use environment-specific keys
- Rotate keys regularly
- Use least-privilege access

### Data Retention

Configure retention in LangSmith settings:
- Default: 14 days for free tier
- Adjust per your compliance requirements

## Support and Resources

- **LangSmith Docs**: [docs.smith.langchain.com](https://docs.smith.langchain.com)
- **Issues**: Report in GitHub repository
- **Community**: LangChain Discord server

## Summary

LangSmith observability provides:
✅ Request-level tracing with spans
✅ Automatic cost and latency tracking
✅ Deep debugging capabilities
✅ Production-ready with sampling
✅ Secure and compliant data handling

Enable it today to gain full visibility into your LLM agent!
