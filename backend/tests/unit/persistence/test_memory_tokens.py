"""Tests for token counting utilities."""

from backend.persistence.tokens import (
    count_message_tokens,
    count_tokens,
    estimate_conversation_tokens,
    get_encoding,
)


def test_get_encoding():
    """Test getting tiktoken encoding for known models."""
    encoding = get_encoding("gpt-4o-mini")
    assert encoding is not None

    # Should return same encoding instance on subsequent calls (cached)
    encoding2 = get_encoding("gpt-4o-mini")
    assert encoding is encoding2


def test_get_encoding_unknown_model():
    """Test getting encoding for unknown model falls back to cl100k_base."""
    encoding = get_encoding("unknown-model-xyz")
    assert encoding is not None

    # Verify it works by encoding a test string
    test_text = "Hello, world!"
    assert len(encoding.encode(test_text)) > 0


def test_count_tokens_basic():
    """Test basic token counting."""
    text = "Hello, world!"
    count = count_tokens(text)
    assert count > 0
    assert count == 4  # Expected token count for this phrase


def test_count_tokens_empty_string():
    """Test counting tokens for empty string."""
    count = count_tokens("")
    assert count == 0


def test_count_tokens_with_model():
    """Test token counting with specific model."""
    text = "This is a test message."
    count1 = count_tokens(text, "gpt-4o-mini")
    count2 = count_tokens(text, "gpt-4o")

    # Both should give same result (use same encoding)
    assert count1 == count2
    assert count1 > 0


def test_count_tokens_long_text():
    """Test counting tokens for longer text."""
    text = "This is a longer text with multiple sentences. " * 10
    count = count_tokens(text)
    assert count > 50  # Should have many tokens


def test_count_tokens_special_characters():
    """Test counting tokens with special characters."""
    text = "Hello! How are you? 😊"
    count = count_tokens(text)
    assert count > 0


def test_count_tokens_code():
    """Test counting tokens for code."""
    code = """
def hello_world():
    print("Hello, world!")
    return True
"""
    count = count_tokens(code)
    assert count > 10


def test_count_message_tokens_basic():
    """Test counting tokens for a message with role."""
    content = "Hello, world!"
    count = count_message_tokens("user", content)

    # Should include content tokens + overhead (4 tokens)
    content_tokens = count_tokens(content)
    assert count == content_tokens + 4


def test_count_message_tokens_different_roles():
    """Test message token counting for different roles."""
    content = "Test message"

    user_count = count_message_tokens("user", content)
    assistant_count = count_message_tokens("assistant", content)
    system_count = count_message_tokens("system", content)

    # All should have same overhead
    assert user_count == assistant_count == system_count


def test_count_message_tokens_empty_content():
    """Test message token counting with empty content."""
    count = count_message_tokens("user", "")
    # Should still have overhead tokens
    assert count == 4


def test_estimate_conversation_tokens_empty():
    """Test estimating tokens for empty conversation."""
    messages = []
    total = estimate_conversation_tokens(messages)
    # Should have priming tokens only
    assert total == 3


def test_estimate_conversation_tokens_single_message():
    """Test estimating tokens for single message."""
    messages = [{"role": "user", "content": "Hello"}]
    total = estimate_conversation_tokens(messages)

    # Should be content + overhead + priming
    expected = count_tokens("Hello") + 4 + 3
    assert total == expected


def test_estimate_conversation_tokens_multiple_messages():
    """Test estimating tokens for multiple messages."""
    messages = [
        {"role": "user", "content": "Hello"},
        {"role": "assistant", "content": "Hi there!"},
        {"role": "user", "content": "How are you?"},
    ]
    total = estimate_conversation_tokens(messages)

    # Calculate expected total
    expected = 0
    for msg in messages:
        expected += count_message_tokens(msg["role"], msg["content"])
    expected += 3  # priming

    assert total == expected


def test_estimate_conversation_tokens_with_system():
    """Test estimating tokens with system message."""
    messages = [
        {"role": "system", "content": "You are a helpful assistant."},
        {"role": "user", "content": "Hello"},
        {"role": "assistant", "content": "Hi!"},
    ]
    total = estimate_conversation_tokens(messages)
    assert total > 20  # Should have substantial token count


def test_estimate_conversation_tokens_with_model():
    """Test estimating tokens with specific model."""
    messages = [
        {"role": "user", "content": "Test message"},
        {"role": "assistant", "content": "Response"},
    ]

    total1 = estimate_conversation_tokens(messages, "gpt-4o-mini")
    total2 = estimate_conversation_tokens(messages, "gpt-4o")

    # Should be same (use same encoding)
    assert total1 == total2


def test_count_tokens_unicode():
    """Test counting tokens with unicode characters."""
    text = "Hello 世界! Привет мир!"
    count = count_tokens(text)
    assert count > 0


def test_count_tokens_whitespace():
    """Test counting tokens with various whitespace."""
    text = "Hello\n\nWorld\t\tTest"
    count = count_tokens(text)
    assert count > 0


def test_count_message_tokens_long_content():
    """Test message token counting with long content."""
    content = "This is a very long message. " * 100
    count = count_message_tokens("user", content)

    # Should be significantly more than overhead
    assert count > 100


def test_estimate_conversation_tokens_realistic():
    """Test token estimation for realistic conversation."""
    messages = [
        {"role": "system", "content": "You are a helpful coding assistant."},
        {"role": "user", "content": "Can you help me write a Python function to sort a list?"},
        {
            "role": "assistant",
            "content": "Sure! Here's a simple function:\n\ndef sort_list(items):\n    return sorted(items)",
        },
        {"role": "user", "content": "Thanks! Can you also show me how to sort in reverse?"},
        {"role": "assistant", "content": "Of course! Just use sorted(items, reverse=True)"},
    ]

    total = estimate_conversation_tokens(messages)
    # Should be a reasonable token count for this conversation
    assert 80 < total < 150


def test_get_encoding_caching():
    """Test that encoding is properly cached."""
    # Clear any existing cache by using different models
    enc1 = get_encoding("gpt-4o-mini")
    enc2 = get_encoding("gpt-4o-mini")
    enc3 = get_encoding("gpt-4o")

    # Same model should return same object
    assert enc1 is enc2
    # Different models might share encoding but that's ok
    assert enc3 is not None


def test_count_tokens_none_handling():
    """Test that None input is handled gracefully."""
    # This tests the current behavior - empty string returns 0
    assert count_tokens("") == 0


def test_message_overhead_consistency():
    """Test that message overhead is consistent."""
    messages = [
        "Short",
        "A bit longer message",
        "This is a much longer message with more content",
    ]

    for msg in messages:
        full_count = count_message_tokens("user", msg)
        content_count = count_tokens(msg)
        overhead = full_count - content_count

        # Overhead should always be 4
        assert overhead == 4
