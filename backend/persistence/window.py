"""Conversation windowing logic for memory management."""

import logging
from typing import Optional

from backend.persistence.models import Message
from backend.persistence.tokens import count_message_tokens, estimate_conversation_tokens

logger = logging.getLogger(__name__)


class ConversationWindow:
    """Manages conversation history with token and turn limits."""

    def __init__(
        self,
        max_tokens: int = 4000,
        max_turns: int = 10,
        model: str = "gpt-4o-mini",
        system_prompt: Optional[str] = None,
    ):
        """Initialize conversation window.

        Args:
            max_tokens: Maximum tokens to keep in window
            max_turns: Maximum number of conversation turns (user+assistant pairs)
            model: Model name for token counting
            system_prompt: Optional system prompt (always kept)
        """
        self.max_tokens = max_tokens
        self.max_turns = max_turns
        self.model = model
        self.system_prompt = system_prompt

    def apply_window(self, messages: list[Message]) -> list[dict[str, str]]:
        """Apply windowing to conversation history.

        Strategy:
        1. Always keep system prompt (if provided)
        2. Keep most recent messages within token/turn limits
        3. Drop older messages first when exceeding limits

        Args:
            messages: List of Message objects ordered by creation time

        Returns:
            List of message dicts ready for LLM provider
        """
        result = []

        # Add system prompt if provided
        system_tokens = 0
        if self.system_prompt:
            result.append({"role": "system", "content": self.system_prompt})
            system_tokens = count_message_tokens("system", self.system_prompt, self.model)

        # Convert messages to dict format for processing
        conversation_msgs = [{"role": msg.role, "content": msg.content} for msg in messages]

        # Apply turn limit first (more straightforward)
        # Count user/assistant pairs from the end
        turn_limited = self._apply_turn_limit(conversation_msgs)

        # Then apply token limit
        token_limited = self._apply_token_limit(turn_limited, system_tokens)

        result.extend(token_limited)

        logger.debug(
            "Applied window: %d messages (from %d), ~%d tokens",
            len(result),
            len(messages) + (1 if self.system_prompt else 0),
            estimate_conversation_tokens(result, self.model),
        )

        return result

    def _apply_turn_limit(self, messages: list[dict[str, str]]) -> list[dict[str, str]]:
        """Apply turn limit to messages.

        A turn is a user+assistant pair. We keep the most recent N turns.

        Args:
            messages: List of message dicts

        Returns:
            Messages within turn limit
        """
        if not messages or self.max_turns <= 0:
            return messages

        # Count turns from the end (most recent)
        turn_count = 0
        cutoff_idx = 0  # Start from beginning, we'll keep messages from cutoff_idx onwards

        # Iterate backwards through messages
        for i in range(len(messages) - 1, -1, -1):
            role = messages[i]["role"]

            # Count assistant messages as turn markers
            if role == "assistant":
                turn_count += 1
                if turn_count > self.max_turns:
                    cutoff_idx = i + 1
                    break

        result = messages[cutoff_idx:]
        if cutoff_idx > 0:
            logger.debug("Turn limit applied: dropped %d messages", cutoff_idx)

        return result

    def _apply_token_limit(
        self, messages: list[dict[str, str]], reserved_tokens: int = 0
    ) -> list[dict[str, str]]:
        """Apply token limit to messages.

        Keeps most recent messages that fit within token budget.

        Args:
            messages: List of message dicts
            reserved_tokens: Tokens already reserved (e.g., system prompt)

        Returns:
            Messages within token limit
        """
        if not messages or self.max_tokens <= reserved_tokens:
            return []

        available_tokens = self.max_tokens - reserved_tokens
        current_tokens = 0
        cutoff_idx = 0  # Start from beginning, we'll keep messages from cutoff_idx onwards

        # Iterate backwards, accumulating tokens
        for i in range(len(messages) - 1, -1, -1):
            msg = messages[i]
            msg_tokens = count_message_tokens(msg["role"], msg["content"], self.model)

            if current_tokens + msg_tokens > available_tokens:
                cutoff_idx = i + 1
                break

            current_tokens += msg_tokens

        result = messages[cutoff_idx:]
        if cutoff_idx > 0:
            logger.debug(
                "Token limit applied: dropped %d messages, kept ~%d tokens",
                cutoff_idx,
                current_tokens,
            )

        return result

    def should_summarize(self, messages: list[Message]) -> bool:
        """Check if conversation should be summarized.

        Summarization is recommended when we're consistently hitting limits.

        Args:
            messages: Current message list

        Returns:
            True if summarization is recommended
        """
        # Simple heuristic: if we have significantly more messages than max_turns
        turn_count = sum(1 for msg in messages if msg.role == "assistant")
        return turn_count > self.max_turns * 1.5
