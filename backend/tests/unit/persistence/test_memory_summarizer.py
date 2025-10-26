"""Tests for conversation summarization."""

from unittest.mock import AsyncMock

import pytest

from backend.persistence.summarizer import ConversationSummarizer
from backend.providers.base import LLMResponse, LLMUsage


@pytest.fixture
def mock_provider():
    """Create mock LLM provider for testing."""
    provider = AsyncMock()
    provider.config = {
        "model": "gpt-4o-mini",
        "timeout": 30,
    }
    return provider


@pytest.mark.asyncio
async def test_summarize_conversation(mock_provider):
    """Test basic conversation summarization."""
    mock_provider.generate = AsyncMock(
        return_value=LLMResponse(
            content="User asked about the weather. Assistant provided current conditions.",
            model="gpt-4o-mini",
            finish_reason="stop",
            usage=LLMUsage(prompt_tokens=100, completion_tokens=20, total_tokens=120),
            provider="openai",
            latency_ms=150.0,
        )
    )

    summarizer = ConversationSummarizer(mock_provider)

    messages = [
        {"role": "user", "content": "What's the weather like?"},
        {"role": "assistant", "content": "It's sunny and 72°F today."},
    ]

    summary = await summarizer.summarize(messages)

    assert summary is not None
    assert "weather" in summary.lower()
    mock_provider.generate.assert_called_once()


@pytest.mark.asyncio
async def test_summarize_empty_messages(mock_provider):
    """Test summarization with empty message list."""
    summarizer = ConversationSummarizer(mock_provider)

    summary = await summarizer.summarize([])

    assert summary is None
    mock_provider.generate.assert_not_called()


@pytest.mark.asyncio
async def test_summarize_with_custom_model(mock_provider):
    """Test summarization with custom model."""
    mock_provider.generate = AsyncMock(
        return_value=LLMResponse(
            content="Summary of the conversation.",
            model="gpt-4o",
            finish_reason="stop",
            usage=LLMUsage(prompt_tokens=100, completion_tokens=20, total_tokens=120),
            provider="openai",
            latency_ms=150.0,
        )
    )

    summarizer = ConversationSummarizer(mock_provider, model="gpt-4o")

    messages = [
        {"role": "user", "content": "Hello"},
        {"role": "assistant", "content": "Hi there!"},
    ]

    await summarizer.summarize(messages)

    # Verify the custom model was passed to generate
    call_args = mock_provider.generate.call_args
    options = call_args[0][1]  # Second positional argument is options
    assert options.model == "gpt-4o"


@pytest.mark.asyncio
async def test_summarize_with_max_tokens(mock_provider):
    """Test summarization with custom max_tokens."""
    mock_provider.generate = AsyncMock(
        return_value=LLMResponse(
            content="Brief summary.",
            model="gpt-4o-mini",
            finish_reason="stop",
            usage=LLMUsage(prompt_tokens=100, completion_tokens=10, total_tokens=110),
            provider="openai",
            latency_ms=150.0,
        )
    )

    summarizer = ConversationSummarizer(mock_provider)

    messages = [
        {"role": "user", "content": "Test"},
        {"role": "assistant", "content": "Response"},
    ]

    await summarizer.summarize(messages, max_tokens=200)

    # Verify max_tokens was set correctly
    call_args = mock_provider.generate.call_args
    options = call_args[0][1]  # Second positional argument is options
    assert options.max_tokens == 200


@pytest.mark.asyncio
async def test_summarize_formats_conversation_correctly(mock_provider):
    """Test that conversation is formatted correctly for summarization."""
    captured_prompt = None

    async def capture_prompt(prompt, options):
        nonlocal captured_prompt
        captured_prompt = prompt
        return LLMResponse(
            content="Summary",
            model="gpt-4o-mini",
            finish_reason="stop",
            usage=LLMUsage(prompt_tokens=100, completion_tokens=10, total_tokens=110),
            provider="openai",
            latency_ms=150.0,
        )

    mock_provider.generate = capture_prompt

    summarizer = ConversationSummarizer(mock_provider)

    messages = [
        {"role": "user", "content": "First message"},
        {"role": "assistant", "content": "Second message"},
        {"role": "user", "content": "Third message"},
    ]

    await summarizer.summarize(messages)

    assert captured_prompt is not None
    assert "User: First message" in captured_prompt
    assert "Assistant: Second message" in captured_prompt
    assert "User: Third message" in captured_prompt


@pytest.mark.asyncio
async def test_summarize_handles_provider_error(mock_provider):
    """Test that summarization handles provider errors gracefully."""
    mock_provider.generate = AsyncMock(side_effect=Exception("API Error"))

    summarizer = ConversationSummarizer(mock_provider)

    messages = [
        {"role": "user", "content": "Test"},
        {"role": "assistant", "content": "Response"},
    ]

    summary = await summarizer.summarize(messages)

    # Should return None on error, not raise exception
    assert summary is None


@pytest.mark.asyncio
async def test_summarize_uses_low_temperature(mock_provider):
    """Test that summarization uses appropriate temperature."""
    mock_provider.generate = AsyncMock(
        return_value=LLMResponse(
            content="Summary",
            model="gpt-4o-mini",
            finish_reason="stop",
            usage=LLMUsage(prompt_tokens=100, completion_tokens=10, total_tokens=110),
            provider="openai",
            latency_ms=150.0,
        )
    )

    summarizer = ConversationSummarizer(mock_provider)

    messages = [
        {"role": "user", "content": "Test"},
        {"role": "assistant", "content": "Response"},
    ]

    await summarizer.summarize(messages)

    call_args = mock_provider.generate.call_args
    options = call_args[0][1]  # Second positional argument is options
    # Should use low temperature (0.3) for focused summaries
    assert options.temperature == 0.3


@pytest.mark.asyncio
async def test_create_summary_message():
    """Test creating a summary message."""
    provider = AsyncMock()
    summarizer = ConversationSummarizer(provider)

    summary_text = (
        "User discussed project requirements. Assistant provided implementation suggestions."
    )
    message = summarizer.create_summary_message(summary_text)

    assert message["role"] == "system"
    assert "[Previous conversation summary]" in message["content"]
    assert summary_text in message["content"]


@pytest.mark.asyncio
async def test_summarize_long_conversation(mock_provider):
    """Test summarization of a long conversation."""
    mock_provider.generate = AsyncMock(
        return_value=LLMResponse(
            content="Lengthy discussion about multiple topics including technical details and requirements.",
            model="gpt-4o-mini",
            finish_reason="stop",
            usage=LLMUsage(prompt_tokens=500, completion_tokens=30, total_tokens=530),
            provider="openai",
            latency_ms=200.0,
        )
    )

    summarizer = ConversationSummarizer(mock_provider)

    # Create a long conversation
    messages = []
    for i in range(20):
        messages.append({"role": "user", "content": f"User message {i} with some content"})
        messages.append({"role": "assistant", "content": f"Assistant response {i} with details"})

    summary = await summarizer.summarize(messages)

    assert summary is not None
    assert len(summary) > 0
    mock_provider.generate.assert_called_once()


@pytest.mark.asyncio
async def test_summarize_with_system_messages(mock_provider):
    """Test summarization handles system messages correctly."""
    mock_provider.generate = AsyncMock(
        return_value=LLMResponse(
            content="Summary including system context.",
            model="gpt-4o-mini",
            finish_reason="stop",
            usage=LLMUsage(prompt_tokens=100, completion_tokens=20, total_tokens=120),
            provider="openai",
            latency_ms=150.0,
        )
    )

    summarizer = ConversationSummarizer(mock_provider)

    messages = [
        {"role": "system", "content": "You are a helpful assistant."},
        {"role": "user", "content": "Hello"},
        {"role": "assistant", "content": "Hi there!"},
    ]

    summary = await summarizer.summarize(messages)

    assert summary is not None
    mock_provider.generate.assert_called_once()

    # Check that system message was included in the prompt
    call_args = mock_provider.generate.call_args
    prompt = call_args[0][0]
    assert "System:" in prompt or "system" in prompt.lower()
