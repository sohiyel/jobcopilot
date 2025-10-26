"""Token counting utilities for memory management."""

import logging
from functools import lru_cache

import tiktoken

logger = logging.getLogger(__name__)


@lru_cache(maxsize=8)
def get_encoding(model: str = "gpt-4o-mini") -> tiktoken.Encoding:
    """Get the tiktoken encoding for a model.

    Args:
        model: Model name to get encoding for

    Returns:
        Tiktoken encoding instance
    """
    try:
        # Try to get model-specific encoding
        return tiktoken.encoding_for_model(model)
    except KeyError:
        # Fallback to cl100k_base for unknown models
        logger.warning("Model %s not found, using cl100k_base encoding", model)
        return tiktoken.get_encoding("cl100k_base")


def count_tokens(text: str, model: str = "gpt-4o-mini") -> int:
    """Count the number of tokens in a text string.

    Args:
        text: Text to count tokens for
        model: Model name to use for tokenization

    Returns:
        Number of tokens
    """
    if not text:
        return 0

    encoding = get_encoding(model)
    return len(encoding.encode(text))


def count_message_tokens(role: str, content: str, model: str = "gpt-4o-mini") -> int:
    """Count tokens for a chat message including role overhead.

    OpenAI's chat format adds tokens for role markers and formatting.
    This provides an estimate based on typical overhead.

    Args:
        role: Message role (system, user, assistant)
        content: Message content
        model: Model name to use for tokenization

    Returns:
        Estimated total tokens including overhead
    """
    # Base token count for content
    content_tokens = count_tokens(content, model)

    # Add overhead tokens for message formatting
    # Typical overhead: ~4 tokens per message for role and formatting
    overhead = 4

    return content_tokens + overhead


def estimate_conversation_tokens(messages: list[dict[str, str]], model: str = "gpt-4o-mini") -> int:
    """Estimate total tokens for a conversation.

    Args:
        messages: List of message dicts with 'role' and 'content' keys
        model: Model name to use for tokenization

    Returns:
        Estimated total tokens for the conversation
    """
    total = 0
    for msg in messages:
        total += count_message_tokens(msg["role"], msg["content"], model)

    # Add priming tokens (typically ~3 for the assistant priming)
    total += 3

    return total
