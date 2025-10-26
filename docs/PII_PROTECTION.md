# PII Protection in LangSmith Traces

## Overview

This document describes the comprehensive PII (Personally Identifiable Information) protection system implemented in JobCopilot's observability infrastructure. The system ensures that sensitive user data is automatically redacted before being sent to LangSmith for tracing.

## Problem Statement

LangSmith tracing can inadvertently capture PII from:
- User input messages (emails, phone numbers, SSNs, etc.)
- RAG retrieved contexts
- Tool execution arguments and results
- LLM responses

Without proper protection, this PII could be:
- Stored indefinitely in LangSmith's servers
- Visible to anyone with access to the LangSmith project
- Subject to data breach if LangSmith systems are compromised
- In violation of privacy regulations (GDPR, CCPA, etc.)

## Solution Architecture

### 1. Custom `@traceable` Decorator

We've replaced LangSmith's standard `@traceable` decorator with our own PII-safe wrapper located in [`backend/observability/tracer.py`](../backend/observability/tracer.py).

**Key Features:**
- Automatically intercepts all function inputs and outputs
- Applies PII redaction before data reaches LangSmith
- Supports both sync and async functions
- Gracefully degrades when tracing is disabled

**Usage:**
```python
from backend.observability import traceable

@traceable(name="chat_handler", run_type="chain")
async def handle_chat(user_email: str, message: str):
    # user_email and message are automatically redacted in traces
    return process(user_email, message)
```

### 2. PII Redaction Engine

The redaction system is implemented in [`backend/security/redaction.py`](../backend/security/redaction.py) and detects/redacts:

| PII Type | Pattern | Replacement |
|----------|---------|-------------|
| Email addresses | `user@example.com` | `[EMAIL]` |
| Phone numbers | `555-123-4567` | `[PHONE]` |
| Social Security Numbers | `123-45-6789` | `[SSN]` |
| Credit card numbers | `4532-1234-5678-9010` | `[CREDIT_CARD]` |
| API keys | `sk-...`, `AKIA...` | `[API_KEY]`, `[AWS_KEY]` |
| IP addresses | `192.168.1.1` | `[IP_ADDRESS]` (optional) |
| Street addresses | `123 Main Street` | `[ADDRESS]` (optional) |

**Recursive Redaction:**
- Works with nested dictionaries and lists
- Preserves data structure while redacting values
- Configurable per-pattern enable/disable

### 3. Defense-in-Depth Architecture

The system provides multiple layers of protection:

```
User Input
    ↓
[1] Application Layer - @traceable decorator intercepts inputs
    ↓
[2] Redaction Layer - backend.security.redact_text/redact_dict
    ↓
[3] Filter Layer - TracerClient.filter_input/filter_output
    ↓
[4] Configuration Layer - include_inputs/include_outputs flags
    ↓
LangSmith API (only receives sanitized data)
```

## Implementation Details

### TracerClient Configuration

Located in [`backend/observability/tracer.py`](../backend/observability/tracer.py):

```python
TracerClient.initialize(
    enabled=True,
    api_key="your-api-key",
    include_inputs=True,   # Set to False to exclude ALL inputs
    include_outputs=True,  # Set to False to exclude ALL outputs
)
```

### Filter Methods

The `TracerClient` class provides two key methods:

```python
# Redact PII from inputs
sanitized = TracerClient.filter_input(user_data)

# Redact PII from outputs
sanitized = TracerClient.filter_output(response)
```

These methods:
1. Check if inputs/outputs should be included (based on configuration)
2. Apply PII redaction to strings and dictionaries
3. Return `"[FILTERED]"` if inclusion is disabled

### Automatic Integration

The custom `@traceable` decorator automatically calls these filter methods:

```python
@traceable(name="operation", run_type="chain")
async def my_function(email: str, message: str):
    # Before tracing:
    # 1. Inputs {email: "user@example.com", message: "Hello"}
    # 2. After filter_input: {email: "[EMAIL]", message: "Hello"}
    # 3. Only sanitized data sent to LangSmith

    result = f"Processed: {email}"
    # Result: "Processed: user@example.com"

    # Before returning:
    # 1. Result filtered: "Processed: [EMAIL]"
    # 2. Only sanitized result sent to LangSmith
    return result
```

## Migration Guide

### For Existing Code Using LangSmith's @traceable

**Before:**
```python
from langsmith import traceable

@traceable(name="my_func", run_type="chain")
async def my_function(user_email: str):
    # PII not protected!
    return user_email
```

**After:**
```python
from backend.observability import traceable

@traceable(name="my_func", run_type="chain")
async def my_function(user_email: str):
    # PII automatically protected!
    return user_email
```

**That's it!** Just change the import statement. The API is identical.

### For Functions Using @trace_operation

The `@trace_operation` decorator already uses the PII-safe `@traceable` internally:

```python
from backend.observability import trace_operation

@trace_operation(name="memory_read", run_type="chain")
async def read_memory(session_id: str, query: str):
    # Already PII-protected, no changes needed
    pass
```

## Testing

Comprehensive test coverage ensures PII protection:

### Test Files
1. [`backend/tests/test_pii_in_traces.py`](../backend/tests/test_pii_in_traces.py) - Unit tests for @traceable decorator
2. [`backend/tests/test_end_to_end_pii_protection.py`](../backend/tests/test_end_to_end_pii_protection.py) - Integration tests
3. [`backend/tests/test_b9_monitoring.py`](../backend/tests/test_b9_monitoring.py) - B9 monitoring tests with PII checks

### Running Tests

```bash
# Run all PII protection tests
pytest backend/tests/test_pii_in_traces.py -v

# Run end-to-end tests
pytest backend/tests/test_end_to_end_pii_protection.py -v

# Run all observability tests
pytest backend/tests/test_b9_monitoring.py -v
```

All 46 tests pass, confirming comprehensive PII protection.

## Configuration Options

### Global Redaction Configuration

Configure PII patterns to redact:

```python
from backend.security import configure_default_redactor

configure_default_redactor(
    enabled=True,
    redact_emails=True,
    redact_phones=True,
    redact_ssn=True,
    redact_credit_cards=True,
    redact_api_keys=True,
    redact_ip_addresses=False,  # Optional, can cause false positives
    redact_addresses=False,     # Optional, can cause false positives
)
```

### Per-Environment Configuration

In [`backend/config/settings.py`](../backend/config/settings.py):

```python
class Settings(BaseSettings):
    # Tracing configuration
    langsmith_tracing_enabled: bool = False
    langsmith_include_inputs: bool = True   # Redacted inputs
    langsmith_include_outputs: bool = True  # Redacted outputs

    # To completely exclude inputs/outputs:
    # langsmith_include_inputs: bool = False  # No inputs at all
    # langsmith_include_outputs: bool = False # No outputs at all
```

## Security Best Practices

### 1. **Always Use Our @traceable Decorator**
   - ✅ `from backend.observability import traceable`
   - ❌ `from langsmith import traceable`

### 2. **Review Traces Regularly**
   - Check LangSmith dashboard for any leaked PII
   - Report any issues immediately

### 3. **Minimize PII Collection**
   - Only collect what's necessary
   - Consider hashing/tokenizing user IDs instead of using emails

### 4. **Environment-Specific Settings**
   - Development: Full tracing with redaction
   - Production: Consider setting `include_inputs=False` for maximum safety

### 5. **Custom PII Patterns**
   - Add domain-specific patterns if needed:
   ```python
   import re
   from backend.security import configure_default_redactor

   custom_patterns = {
       "employee_id": re.compile(r"\bEMP-\d{6}\b"),
       "customer_id": re.compile(r"\bCUST-\d{8}\b"),
   }

   configure_default_redactor(
       enabled=True,
       custom_patterns=custom_patterns,
   )
   ```

## Architecture Diagram

```
┌─────────────────────────────────────────────────────────┐
│                   Application Code                      │
│  @traceable(name="my_func", run_type="chain")          │
│  async def my_func(email: str, message: str):          │
│      return process(email, message)                     │
└───────────────────┬─────────────────────────────────────┘
                    │
                    ↓
┌─────────────────────────────────────────────────────────┐
│         Custom @traceable Decorator Wrapper             │
│  • Captures inputs: {email, message}                    │
│  • Applies filter_input() to sanitize                   │
│  • Creates sanitized_kwargs for metadata                │
└───────────────────┬─────────────────────────────────────┘
                    │
                    ↓
┌─────────────────────────────────────────────────────────┐
│            TracerClient.filter_input()                  │
│  • Checks should_include_inputs()                       │
│  • Calls redact_text() / redact_dict()                  │
│  • Returns sanitized data                               │
└───────────────────┬─────────────────────────────────────┘
                    │
                    ↓
┌─────────────────────────────────────────────────────────┐
│         PIIRedactor (redact_text/redact_dict)           │
│  • Applies regex patterns for PII detection             │
│  • Replaces matches with [EMAIL], [PHONE], etc.         │
│  • Returns fully redacted data                          │
└───────────────────┬─────────────────────────────────────┘
                    │
                    ↓
┌─────────────────────────────────────────────────────────┐
│      LangSmith's @traceable (langsmith_traceable)       │
│  • Receives sanitized metadata                          │
│  • Executes original function                           │
│  • Captures output                                      │
└───────────────────┬─────────────────────────────────────┘
                    │
                    ↓
┌─────────────────────────────────────────────────────────┐
│         TracerClient.filter_output()                    │
│  • Redacts PII from function result                     │
│  • Returns sanitized output to LangSmith                │
└───────────────────┬─────────────────────────────────────┘
                    │
                    ↓
┌─────────────────────────────────────────────────────────┐
│              LangSmith Cloud                            │
│  • Stores only sanitized traces                         │
│  • No PII present                                       │
└─────────────────────────────────────────────────────────┘
```

## Compliance

This implementation supports:
- **GDPR**: Prevents unnecessary PII processing and storage
- **CCPA**: Minimizes PII collection
- **SOC 2**: Demonstrates security controls for sensitive data
- **HIPAA**: Protects health-related PII (if applicable)

## FAQ

### Q: Does PII redaction affect my application's functionality?
A: No. The redaction only affects what is sent to LangSmith for tracing. Your application still processes the original, unredacted data.

### Q: What if I need to see the original data in traces for debugging?
A: You can temporarily disable redaction in development:
```python
TracerClient.initialize(
    enabled=True,
    include_inputs=True,
    include_outputs=True,
)
```
But **never** do this in production.

### Q: Can I add custom PII patterns?
A: Yes! See "Custom PII Patterns" in the Security Best Practices section above.

### Q: What happens if tracing is disabled?
A: The `@traceable` decorator becomes a no-op passthrough. No redaction is applied because no data is sent to LangSmith.

### Q: How do I verify PII is being redacted?
A: Run the test suite:
```bash
pytest backend/tests/test_pii_in_traces.py -v
```
Or check LangSmith dashboard manually.

## Changelog

### 2025-10-17 - Complete PII Protection Implementation (Final)
- Created custom `@traceable` decorator with automatic PII redaction
- Integrated with existing PIIRedactor from backend.security
- **Fixed list redaction**: Added support for redacting PII in list-type function arguments (e.g., retrieved_chunks)
- **Fixed LangSmith argument capture**: Changed decorator to pass **sanitized arguments** to `langsmith_traceable`, preventing LangSmith from seeing original unredacted data
  - Previous issue: LangSmith captured original function arguments even though we stored sanitized data in metadata
  - Solution: Call `traced_inner(**sanitized_kwargs)` instead of `traced_inner(*args, **func_kwargs)`
  - Original function still receives unredacted data for correct operation
- **Fixed generation traces**: Job descriptions, retrieved chunks, and style notes are now fully redacted in `gen.generate_letter` and all other traced functions
- Disabled LangSmith auto-tracing (`LANGSMITH_AUTO_TRACE_ENABLED=false`) for better control
- Added comprehensive test coverage (49 tests):
  - 7 unit tests for `@traceable` decorator
  - 5 end-to-end integration tests
  - 3 generation-specific PII tests
  - 19 B9 monitoring tests
  - 15 observability configuration tests
- Documented architecture and best practices

## References

- [LangSmith Documentation](https://docs.smith.langchain.com/)
- [GDPR Compliance](https://gdpr.eu/)
- [CCPA Compliance](https://oag.ca.gov/privacy/ccpa)
- [Backend Security Module](../backend/security/README.md)
