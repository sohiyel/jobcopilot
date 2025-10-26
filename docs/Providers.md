# Provider Adapter Guide

The LLM Agent Template uses an abstract provider interface that allows you to swap LLM providers (OpenAI, Anthropic, local models, etc.) by changing only configuration—no code changes required.

## Overview

The provider system consists of:
- **Abstract Interface** (`LLMProvider`) - Defines `generate()` and `generate_stream()` methods
- **Provider Implementations** - Currently: `OpenAIProvider`
- **Factory** (`get_provider()`) - Creates provider instances based on configuration
- **Error Hierarchy** - Structured errors for auth, rate limits, timeouts, and API failures

## Configuration

Configure your LLM provider via environment variables in `.env`:

```bash
# Provider Selection
LLM_PROVIDER=openai           # Currently only 'openai' is implemented

# Model Configuration
LLM_MODEL=gpt-4o-mini         # Default model to use
LLM_TEMPERATURE=0.7           # Sampling temperature (0-2)
LLM_TIMEOUT=30                # Request timeout in seconds
LLM_MAX_RETRIES=3             # Number of retry attempts

# Optional
LLM_MAX_TOKENS=               # Max tokens in response (unset = model default)

# API Keys
OPENAI_API_KEY=sk-...         # Required for OpenAI provider
```

These are loaded automatically by `backend/config/settings.py`.

## Using Providers

### Basic Usage

```python
from backend.providers import get_provider, LLMProviderOptions
from backend.config.settings import get_settings

# Get configured provider
settings = get_settings()
provider = get_provider(
    provider_name=settings.llm_provider,
    config={
        "api_key": settings.openai_api_key.get_secret_value(),
        "model": settings.llm_model,
        "temperature": settings.llm_temperature,
        "timeout": settings.llm_timeout,
        "max_retries": settings.llm_max_retries,
    }
)

# Generate a completion
response = await provider.generate("What is the capital of France?")
print(response.content)  # "Paris is the capital of France."
print(f"Used {response.usage.total_tokens} tokens")
```

### With Custom Options

Override default configuration per request:

```python
from backend.providers import LLMProviderOptions

# Override model and temperature for this request
options = LLMProviderOptions(
    model="gpt-4",
    temperature=0.3,
    max_tokens=500,
    top_p=0.9,
)

response = await provider.generate(
    "Write a haiku about coding",
    options=options
)
```

### Streaming Responses

```python
# Stream tokens as they arrive
async for chunk in provider.generate_stream("Tell me a story"):
    print(chunk, end="", flush=True)
```

## OpenAI Provider

### Features

- ✅ Exponential backoff retry logic (configurable, default: 3 attempts)
- ✅ Timeout handling (configurable, default: 30s)
- ✅ Rate limit detection and automatic retry
- ✅ Structured error handling
- ✅ Token usage tracking
- ✅ Streaming support

### Error Handling

The OpenAI provider raises specific exceptions:

```python
from backend.providers import (
    ProviderAuthError,      # Invalid API key
    ProviderRateLimitError, # Rate limit exceeded
    ProviderTimeoutError,   # Request timeout
    ProviderAPIError,       # General API errors
)

try:
    response = await provider.generate("Hello")
except ProviderAuthError:
    print("Check your OPENAI_API_KEY")
except ProviderRateLimitError as e:
    print(f"Rate limited. Retry after {e.retry_after}s")
except ProviderTimeoutError as e:
    print(f"Request timed out after {e.timeout_seconds}s")
except ProviderAPIError as e:
    print(f"API error: {e}")
```

### Supported Models

Any OpenAI chat completion model:
- `gpt-4o` - Latest GPT-4 Omni
- `gpt-4o-mini` - Fast, cost-effective (default)
- `gpt-4-turbo` - GPT-4 Turbo
- `gpt-4` - Original GPT-4
- `gpt-3.5-turbo` - GPT-3.5 Turbo

## Adding New Providers

To add a new provider (e.g., Anthropic, local Ollama):

1. **Create provider implementation**:
   ```python
   # backend/providers/anthropic_provider.py
   from backend.providers.base import LLMProvider, LLMResponse, LLMProviderOptions

   class AnthropicProvider(LLMProvider):
       @property
       def name(self) -> str:
           return "anthropic"

       async def generate(self, prompt: str, options: LLMProviderOptions | None = None) -> LLMResponse:
           # Implementation here
           pass

       async def generate_stream(self, prompt: str, options: LLMProviderOptions | None = None):
           # Streaming implementation here
           pass
   ```

2. **Register in factory**:
   ```python
   # backend/providers/factory.py
   from backend.providers.anthropic_provider import AnthropicProvider

   def get_provider(provider_name: str, config: dict[str, Any]) -> LLMProvider:
       providers = {
           "openai": OpenAIProvider,
           "anthropic": AnthropicProvider,  # Add here
       }
       # ...
   ```

3. **Update configuration**:
   ```python
   # backend/config/settings.py
   class Settings(BaseSettings):
       anthropic_api_key: SecretStr | None = None
       # ...
   ```

4. **Add tests**:
   ```python
   # backend/tests/test_anthropic_provider.py
   # Follow the pattern in test_openai_provider.py
   ```

## Response Structure

All providers return a structured `LLMResponse`:

```python
@dataclass
class LLMResponse:
    content: str                    # Generated text
    model: str                      # Model used (e.g., "gpt-4o-mini")
    finish_reason: str | None       # "stop", "length", etc.
    usage: LLMUsage | None          # Token counts
    provider: str | None            # Provider name (e.g., "openai")
    raw_response: Any | None        # Original API response
    latency_ms: float | None        # Request latency

@dataclass
class LLMUsage:
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
```

## Testing Providers

Run provider tests:

```bash
# All provider tests
pytest backend/tests/test_provider*.py

# Specific provider
pytest backend/tests/test_openai_provider.py

# With coverage
pytest backend/tests/test_provider*.py --cov=backend/providers
```

Current test coverage: **94%** (exceeds 80% target)
