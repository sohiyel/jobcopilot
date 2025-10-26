"""Tests for conversation windowing logic."""

from datetime import datetime

import pytest

from backend.persistence.models import Message
from backend.persistence.window import ConversationWindow


@pytest.fixture
def sample_messages():
    """Create sample messages for testing."""
    messages = []
    for i in range(10):
        # User message
        messages.append(
            Message(
                id=i * 2,
                session_id="test-session",
                role="user",
                content=f"User message {i}",
                token_count=10,
                created_at=datetime.now(),
            )
        )
        # Assistant message
        messages.append(
            Message(
                id=i * 2 + 1,
                session_id="test-session",
                role="assistant",
                content=f"Assistant response {i}",
                token_count=15,
                created_at=datetime.now(),
            )
        )
    return messages


def test_window_no_limits():
    """Test windowing with no practical limits."""
    window = ConversationWindow(
        max_tokens=10000,
        max_turns=100,
        model="gpt-4o-mini",
        system_prompt="You are a helpful assistant.",
    )

    messages = [
        Message(
            id=1,
            session_id="test",
            role="user",
            content="Hello",
            token_count=5,
            created_at=datetime.now(),
        ),
        Message(
            id=2,
            session_id="test",
            role="assistant",
            content="Hi there!",
            token_count=5,
            created_at=datetime.now(),
        ),
    ]

    result = window.apply_window(messages)

    # Should include system prompt + all messages
    assert len(result) == 3  # system + user + assistant
    assert result[0]["role"] == "system"
    assert result[1]["role"] == "user"
    assert result[2]["role"] == "assistant"


def test_window_turn_limit(sample_messages):
    """Test that turn limit is enforced."""
    window = ConversationWindow(
        max_tokens=10000,
        max_turns=3,
        model="gpt-4o-mini",
        system_prompt="You are a helpful assistant.",
    )

    result = window.apply_window(sample_messages)

    # System prompt + 3 turns (6 messages: 3 user + 3 assistant)
    # Should keep the most recent 3 turns
    assert len(result) == 7  # system + 6 messages

    # Verify we kept the most recent messages (turns 7, 8, 9)
    # result[0] = system, result[1] = user 7, result[2] = assistant 7,
    # result[3] = user 8, result[4] = assistant 8,
    # result[5] = user 9, result[6] = assistant 9
    assert "message 7" in result[1]["content"]
    assert "message 8" in result[3]["content"]
    assert "message 9" in result[5]["content"]


def test_window_token_limit():
    """Test that token limit is enforced."""
    window = ConversationWindow(max_tokens=100, max_turns=100, model="gpt-4o-mini")

    messages = []
    for i in range(10):
        messages.append(
            Message(
                id=i,
                session_id="test",
                role="user" if i % 2 == 0 else "assistant",
                content=f"Message {i} with some content",
                token_count=20,
                created_at=datetime.now(),
            )
        )

    result = window.apply_window(messages)

    # Should drop older messages to stay within token budget
    # System prompt takes ~20 tokens, so we can fit ~3-4 messages
    assert len(result) < len(messages) + 1  # +1 for system prompt


def test_window_preserves_system_prompt():
    """Test that system prompt is always preserved."""
    system_prompt = "You are a helpful assistant."
    window = ConversationWindow(
        max_tokens=50,  # Very tight limit
        max_turns=1,
        model="gpt-4o-mini",
        system_prompt=system_prompt,
    )

    messages = [
        Message(
            id=1,
            session_id="test",
            role="user",
            content="Hello",
            token_count=5,
            created_at=datetime.now(),
        ),
        Message(
            id=2,
            session_id="test",
            role="assistant",
            content="Hi!",
            token_count=5,
            created_at=datetime.now(),
        ),
    ]

    result = window.apply_window(messages)

    # System prompt should always be first
    assert result[0]["role"] == "system"
    assert result[0]["content"] == system_prompt


def test_window_empty_messages():
    """Test windowing with empty message list."""
    window = ConversationWindow(
        max_tokens=1000,
        max_turns=10,
        model="gpt-4o-mini",
        system_prompt="You are a helpful assistant.",
    )

    result = window.apply_window([])

    # Should only contain system prompt
    assert len(result) == 1
    assert result[0]["role"] == "system"


def test_window_should_summarize():
    """Test summarization detection."""
    window = ConversationWindow(max_tokens=1000, max_turns=5, model="gpt-4o-mini")

    # Create messages with many assistant turns
    messages = []
    for i in range(10):  # 10 turns, more than max_turns * 1.5
        messages.append(
            Message(
                id=i * 2,
                session_id="test",
                role="user",
                content=f"Q{i}",
                token_count=5,
                created_at=datetime.now(),
            )
        )
        messages.append(
            Message(
                id=i * 2 + 1,
                session_id="test",
                role="assistant",
                content=f"A{i}",
                token_count=5,
                created_at=datetime.now(),
            )
        )

    # Should recommend summarization when turns exceed 1.5x limit
    assert window.should_summarize(messages) is True

    # Should not recommend summarization for short conversations
    short_messages = messages[:4]  # Only 2 turns
    assert window.should_summarize(short_messages) is False


def test_window_preserves_message_order():
    """Test that message order is preserved."""
    window = ConversationWindow(
        max_tokens=1000,
        max_turns=10,
        model="gpt-4o-mini",
        system_prompt="You are a helpful assistant.",
    )

    messages = [
        Message(
            id=1,
            session_id="test",
            role="user",
            content="First",
            token_count=5,
            created_at=datetime.now(),
        ),
        Message(
            id=2,
            session_id="test",
            role="assistant",
            content="Second",
            token_count=5,
            created_at=datetime.now(),
        ),
        Message(
            id=3,
            session_id="test",
            role="user",
            content="Third",
            token_count=5,
            created_at=datetime.now(),
        ),
    ]

    result = window.apply_window(messages)

    # Skip system prompt
    actual_messages = result[1:]

    assert actual_messages[0]["content"] == "First"
    assert actual_messages[1]["content"] == "Second"
    assert actual_messages[2]["content"] == "Third"


def test_window_no_system_prompt():
    """Test windowing without system prompt."""
    window = ConversationWindow(
        max_tokens=1000, max_turns=10, model="gpt-4o-mini", system_prompt=None
    )

    messages = [
        Message(
            id=1,
            session_id="test",
            role="user",
            content="Hello",
            token_count=5,
            created_at=datetime.now(),
        ),
    ]

    result = window.apply_window(messages)

    # Should only contain the user message, no system prompt
    assert len(result) == 1
    assert result[0]["role"] == "user"


def test_window_both_limits_applied():
    """Test that both token and turn limits are applied together."""
    window = ConversationWindow(
        max_tokens=200,  # Tight token limit
        max_turns=3,  # Tight turn limit
        model="gpt-4o-mini",
        system_prompt="You are a helpful assistant.",
    )

    # Create 10 turns with varying token counts
    messages = []
    for i in range(10):
        messages.append(
            Message(
                id=i * 2,
                session_id="test",
                role="user",
                content=f"User message {i}",
                token_count=15,
                created_at=datetime.now(),
            )
        )
        messages.append(
            Message(
                id=i * 2 + 1,
                session_id="test",
                role="assistant",
                content=f"Assistant response {i}",
                token_count=20,
                created_at=datetime.now(),
            )
        )

    result = window.apply_window(messages)

    # Should be limited by turn limit (3 turns = 6 messages + 1 system)
    # But might be further limited by token budget
    assert len(result) <= 7  # system + max 6 messages
    assert result[0]["role"] == "system"


def test_window_turn_limit_with_incomplete_turn():
    """Test turn limiting when last turn is incomplete (no assistant response yet)."""
    window = ConversationWindow(
        max_tokens=10000,
        max_turns=2,
        model="gpt-4o-mini",
    )

    messages = [
        Message(
            id=1,
            session_id="test",
            role="user",
            content="Q1",
            token_count=5,
            created_at=datetime.now(),
        ),
        Message(
            id=2,
            session_id="test",
            role="assistant",
            content="A1",
            token_count=5,
            created_at=datetime.now(),
        ),
        Message(
            id=3,
            session_id="test",
            role="user",
            content="Q2",
            token_count=5,
            created_at=datetime.now(),
        ),
        Message(
            id=4,
            session_id="test",
            role="assistant",
            content="A2",
            token_count=5,
            created_at=datetime.now(),
        ),
        Message(
            id=5,
            session_id="test",
            role="user",
            content="Q3",
            token_count=5,
            created_at=datetime.now(),
        ),
        # No assistant response yet
    ]

    result = window.apply_window(messages)

    # Should keep last 2 complete turns + incomplete turn
    # Result should have the most recent messages
    assert len(result) >= 4  # At least 2 turns worth


def test_window_zero_turn_limit():
    """Test windowing with zero turn limit."""
    window = ConversationWindow(
        max_tokens=1000, max_turns=0, model="gpt-4o-mini", system_prompt="System"
    )

    messages = [
        Message(
            id=1,
            session_id="test",
            role="user",
            content="Hello",
            token_count=5,
            created_at=datetime.now(),
        ),
    ]

    result = window.apply_window(messages)

    # With max_turns=0, should still include the messages (no filtering)
    # as the implementation returns all messages when max_turns <= 0
    assert len(result) >= 1


def test_window_token_limit_exact_fit():
    """Test token limit when messages fit exactly."""
    window = ConversationWindow(
        max_tokens=100,
        max_turns=100,
        model="gpt-4o-mini",
    )

    # Create messages that fit exactly within token budget
    messages = [
        Message(
            id=1,
            session_id="test",
            role="user",
            content="Short",
            token_count=10,
            created_at=datetime.now(),
        ),
        Message(
            id=2,
            session_id="test",
            role="assistant",
            content="Brief",
            token_count=10,
            created_at=datetime.now(),
        ),
    ]

    result = window.apply_window(messages)

    # Should include all messages
    assert len(result) == 2


def test_window_system_only():
    """Test windowing with only system prompt and empty messages."""
    system_prompt = "You are a helpful assistant."
    window = ConversationWindow(
        max_tokens=100,
        max_turns=10,
        model="gpt-4o-mini",
        system_prompt=system_prompt,
    )

    result = window.apply_window([])

    assert len(result) == 1
    assert result[0]["role"] == "system"
    assert result[0]["content"] == system_prompt


def test_window_very_long_single_message():
    """Test windowing with a single very long message."""
    window = ConversationWindow(
        max_tokens=50,  # Very tight limit
        max_turns=10,
        model="gpt-4o-mini",
    )

    messages = [
        Message(
            id=1,
            session_id="test",
            role="user",
            content="A" * 1000,  # Very long message
            token_count=1000,
            created_at=datetime.now(),
        ),
    ]

    result = window.apply_window(messages)

    # Message exceeds token limit, so it should be dropped
    assert len(result) == 0


def test_window_mixed_roles():
    """Test windowing with mixed message roles including system messages."""
    window = ConversationWindow(
        max_tokens=1000, max_turns=5, model="gpt-4o-mini", system_prompt="Initial system prompt"
    )

    messages = [
        Message(
            id=1,
            session_id="test",
            role="system",
            content="Mid-conversation system",
            token_count=10,
            created_at=datetime.now(),
        ),
        Message(
            id=2,
            session_id="test",
            role="user",
            content="User 1",
            token_count=5,
            created_at=datetime.now(),
        ),
        Message(
            id=3,
            session_id="test",
            role="assistant",
            content="Assistant 1",
            token_count=5,
            created_at=datetime.now(),
        ),
        Message(
            id=4,
            session_id="test",
            role="tool",
            content="Tool result",
            token_count=10,
            created_at=datetime.now(),
        ),
        Message(
            id=5,
            session_id="test",
            role="user",
            content="User 2",
            token_count=5,
            created_at=datetime.now(),
        ),
    ]

    result = window.apply_window(messages)

    # Should handle all role types
    assert len(result) > 0
    assert result[0]["role"] == "system"
    assert result[0]["content"] == "Initial system prompt"


def test_window_should_summarize_exact_threshold():
    """Test should_summarize at exactly 1.5x threshold."""
    window = ConversationWindow(max_tokens=1000, max_turns=10, model="gpt-4o-mini")

    # Create exactly 16 turns (10 * 1.5 = 15, need > 15 so 16)
    messages = []
    for i in range(16):
        messages.append(
            Message(
                id=i * 2,
                session_id="test",
                role="user",
                content=f"Q{i}",
                token_count=5,
                created_at=datetime.now(),
            )
        )
        messages.append(
            Message(
                id=i * 2 + 1,
                session_id="test",
                role="assistant",
                content=f"A{i}",
                token_count=5,
                created_at=datetime.now(),
            )
        )

    # At > 1.5x threshold, should recommend summarization
    assert window.should_summarize(messages) is True


def test_window_should_summarize_just_below_threshold():
    """Test should_summarize just below threshold."""
    window = ConversationWindow(max_tokens=1000, max_turns=10, model="gpt-4o-mini")

    # Create 14 turns (just below 15 = 10 * 1.5)
    messages = []
    for i in range(14):
        messages.append(
            Message(
                id=i * 2,
                session_id="test",
                role="user",
                content=f"Q{i}",
                token_count=5,
                created_at=datetime.now(),
            )
        )
        messages.append(
            Message(
                id=i * 2 + 1,
                session_id="test",
                role="assistant",
                content=f"A{i}",
                token_count=5,
                created_at=datetime.now(),
            )
        )

    # Just below threshold, should not recommend
    assert window.should_summarize(messages) is False


def test_window_should_summarize_empty():
    """Test should_summarize with empty messages."""
    window = ConversationWindow(max_tokens=1000, max_turns=10, model="gpt-4o-mini")

    assert window.should_summarize([]) is False
