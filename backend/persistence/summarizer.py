"""Conversation summarization for long-term context."""

import logging
from typing import Optional

from backend.providers.base import LLMProvider, LLMProviderOptions

logger = logging.getLogger(__name__)


class ConversationSummarizer:
    """Creates summaries of conversation history for context compression."""

    SUMMARIZATION_PROMPT = """Summarize the following conversation history concisely, preserving key information, decisions, and context that would be important for continuing the conversation.

Focus on:
- Main topics discussed
- Important facts or decisions
- User preferences or requirements
- Any ongoing tasks or issues

Keep the summary brief (under 200 words) but informative.

Conversation history:
{history}

Summary:"""

    def __init__(self, provider: LLMProvider, model: Optional[str] = None):
        """Initialize summarizer.

        Args:
            provider: LLM provider to use for summarization
            model: Optional model override for summarization
        """
        self.provider = provider
        self.model = model

    async def summarize(
        self, messages: list[dict[str, str]], max_tokens: int = 500
    ) -> Optional[str]:
        """Summarize a conversation history.

        Args:
            messages: List of message dicts with 'role' and 'content'
            max_tokens: Maximum tokens for summary

        Returns:
            Summary text or None if summarization fails
        """
        if not messages:
            return None

        try:
            # Format conversation history
            history_lines = []
            for msg in messages:
                role = msg["role"].capitalize()
                content = msg["content"]
                history_lines.append(f"{role}: {content}")

            history_text = "\n\n".join(history_lines)

            # Create summarization prompt
            prompt = self.SUMMARIZATION_PROMPT.format(history=history_text)

            # Call LLM for summary
            options = LLMProviderOptions(
                model=self.model or self.provider.config.get("model"),
                temperature=0.3,  # Lower temperature for more focused summaries
                max_tokens=max_tokens,
                timeout=self.provider.config.get("timeout", 30),
            )

            response = await self.provider.generate(prompt, options)
            summary = response.content.strip()

            logger.info(
                "Generated conversation summary: %d messages -> %d chars",
                len(messages),
                len(summary),
            )

            return summary

        except Exception as e:
            logger.error("Failed to generate conversation summary: %s", e)
            return None

    def create_summary_message(self, summary: str) -> dict[str, str]:
        """Create a system message containing the conversation summary.

        Args:
            summary: Summary text

        Returns:
            Message dict for inclusion in conversation
        """
        return {
            "role": "system",
            "content": f"[Previous conversation summary]: {summary}",
        }
