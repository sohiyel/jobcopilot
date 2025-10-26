"""Text splitter for chunking documents with token awareness."""

import logging
from typing import List

import tiktoken

logger = logging.getLogger(__name__)


class TextChunk:
    """Represents a chunk of text with metadata."""

    def __init__(
        self,
        text: str,
        span_start: int,
        span_end: int,
        span_idx: int,
        token_count: int | None = None,
    ):
        """Initialize text chunk.

        Args:
            text: The chunk text content
            span_start: Character position where chunk starts in original document
            span_end: Character position where chunk ends in original document
            span_idx: Sequential index of this chunk in the document
            token_count: Number of tokens in the chunk
        """
        self.text = text
        self.span_start = span_start
        self.span_end = span_end
        self.span_idx = span_idx
        self.token_count = token_count

    def __repr__(self) -> str:
        """String representation."""
        preview = self.text[:50] + "..." if len(self.text) > 50 else self.text
        return f"TextChunk(idx={self.span_idx}, tokens={self.token_count}, text='{preview}')"


class TokenAwareTextSplitter:
    """Token-aware text splitter that respects token limits."""

    def __init__(
        self,
        chunk_size: int = 512,
        chunk_overlap: int = 50,
        model: str = "gpt-4o-mini",
        separator: str = "\n\n",
    ):
        """Initialize token-aware text splitter.

        Args:
            chunk_size: Maximum tokens per chunk
            chunk_overlap: Number of overlapping tokens between chunks
            model: Model name for tokenization (used to get correct tokenizer)
            separator: Preferred separator for splitting text
        """
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap
        self.separator = separator

        # Get appropriate tokenizer for the model
        try:
            self.encoding = tiktoken.encoding_for_model(model)
        except KeyError:
            logger.warning("Model %s not found, using cl100k_base encoding", model)
            self.encoding = tiktoken.get_encoding("cl100k_base")

        logger.debug(
            "Initialized TokenAwareTextSplitter: chunk_size=%d, overlap=%d",
            chunk_size,
            chunk_overlap,
        )

    def count_tokens(self, text: str) -> int:
        """Count tokens in text using the configured tokenizer.

        Args:
            text: Text to count tokens for

        Returns:
            Number of tokens
        """
        return len(self.encoding.encode(text))

    def split_text(self, text: str) -> List[TextChunk]:
        """Split text into token-aware chunks.

        This method:
        1. Splits on preferred separator (e.g., paragraphs)
        2. Combines small sections until chunk_size is reached
        3. Adds overlap between chunks for context continuity
        4. Tracks character positions and token counts

        Args:
            text: Text to split into chunks

        Returns:
            List of TextChunk objects
        """
        if not text or not text.strip():
            return []

        chunks: List[TextChunk] = []

        # First, split by the separator to get sections
        sections = text.split(self.separator)

        current_chunk_text = ""
        current_chunk_start = 0
        current_tokens = 0
        span_idx = 0

        for i, section in enumerate(sections):
            if not section.strip():
                continue

            section_with_sep = section if i == len(sections) - 1 else section + self.separator
            section_tokens = self.count_tokens(section_with_sep)

            # If a single section exceeds chunk_size, we need to split it further
            if section_tokens > self.chunk_size:
                # Save current chunk if it has content
                if current_chunk_text:
                    chunk_end = current_chunk_start + len(current_chunk_text)
                    chunks.append(
                        TextChunk(
                            text=current_chunk_text.strip(),
                            span_start=current_chunk_start,
                            span_end=chunk_end,
                            span_idx=span_idx,
                            token_count=current_tokens,
                        )
                    )
                    span_idx += 1
                    current_chunk_text = ""
                    current_tokens = 0

                # Split large section by sentences or words
                sub_chunks = self._split_large_section(
                    section_with_sep,
                    text.index(section, current_chunk_start),
                    span_idx,
                )
                chunks.extend(sub_chunks)
                span_idx += len(sub_chunks)
                current_chunk_start = chunks[-1].span_end if chunks else 0

            elif current_tokens + section_tokens > self.chunk_size:
                # Current chunk is full, save it and start new one
                if current_chunk_text:
                    chunk_end = current_chunk_start + len(current_chunk_text)
                    chunks.append(
                        TextChunk(
                            text=current_chunk_text.strip(),
                            span_start=current_chunk_start,
                            span_end=chunk_end,
                            span_idx=span_idx,
                            token_count=current_tokens,
                        )
                    )
                    span_idx += 1

                # Start new chunk with overlap from previous
                if self.chunk_overlap > 0 and chunks:
                    overlap_text = self._get_overlap_text(current_chunk_text, self.chunk_overlap)
                    current_chunk_start = chunk_end - len(overlap_text)
                    current_chunk_text = overlap_text + section_with_sep
                    current_tokens = self.count_tokens(current_chunk_text)
                else:
                    current_chunk_start = chunk_end if chunks else 0
                    current_chunk_text = section_with_sep
                    current_tokens = section_tokens
            else:
                # Add section to current chunk
                if not current_chunk_text:
                    current_chunk_start = text.index(section, current_chunk_start)
                current_chunk_text += section_with_sep
                current_tokens += section_tokens

        # Don't forget the last chunk
        if current_chunk_text.strip():
            chunk_end = current_chunk_start + len(current_chunk_text)
            chunks.append(
                TextChunk(
                    text=current_chunk_text.strip(),
                    span_start=current_chunk_start,
                    span_end=chunk_end,
                    span_idx=span_idx,
                    token_count=current_tokens,
                )
            )

        logger.debug("Split text into %d chunks", len(chunks))
        return chunks

    def _split_large_section(
        self,
        section: str,
        section_start: int,
        start_idx: int,
    ) -> List[TextChunk]:
        """Split a section that's larger than chunk_size.

        Args:
            section: Large section text
            section_start: Character position in original document
            start_idx: Starting span index

        Returns:
            List of chunks from this section
        """
        chunks: List[TextChunk] = []

        # Try to split by sentences first
        sentences = section.replace("! ", "!|").replace("? ", "?|").replace(". ", ".|").split("|")

        current_text = ""
        current_tokens = 0
        current_start = section_start
        span_idx = start_idx

        for sentence in sentences:
            sentence_tokens = self.count_tokens(sentence)

            if current_tokens + sentence_tokens > self.chunk_size and current_text:
                # Save current chunk
                chunks.append(
                    TextChunk(
                        text=current_text.strip(),
                        span_start=current_start,
                        span_end=current_start + len(current_text),
                        span_idx=span_idx,
                        token_count=current_tokens,
                    )
                )
                span_idx += 1

                # Start new chunk with overlap
                if self.chunk_overlap > 0:
                    overlap_text = self._get_overlap_text(current_text, self.chunk_overlap)
                    current_start = current_start + len(current_text) - len(overlap_text)
                    current_text = overlap_text + sentence
                    current_tokens = self.count_tokens(current_text)
                else:
                    current_start = current_start + len(current_text)
                    current_text = sentence
                    current_tokens = sentence_tokens
            else:
                current_text += sentence
                current_tokens += sentence_tokens

        # Add last chunk
        if current_text.strip():
            chunks.append(
                TextChunk(
                    text=current_text.strip(),
                    span_start=current_start,
                    span_end=current_start + len(current_text),
                    span_idx=span_idx,
                    token_count=current_tokens,
                )
            )

        return chunks

    def _get_overlap_text(self, text: str, target_tokens: int) -> str:
        """Get the last N tokens worth of text for overlap.

        Args:
            text: Source text
            target_tokens: Number of tokens to extract from end

        Returns:
            Text from the end containing approximately target_tokens
        """
        if not text or target_tokens <= 0:
            return ""

        # Encode the full text
        tokens = self.encoding.encode(text)

        # Get last N tokens
        overlap_tokens = tokens[-target_tokens:]

        # Decode back to text
        overlap_text = self.encoding.decode(overlap_tokens)

        return overlap_text
