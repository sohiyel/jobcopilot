"""Agent-based intelligent text chunking using LLM analysis."""

import json
import logging
from typing import List

from langsmith.run_helpers import get_current_run_tree

from backend.app.exceptions import LLMProviderError, RAGError
from backend.observability import traceable
from backend.providers.base import LLMProviderOptions
from backend.providers.factory import get_provider
from backend.rag.constants import (
    AGENT_CHUNKER_MAX_TEXT_LENGTH,
    AGENT_CHUNKER_MAX_TOKENS,
    SNIPPET_LENGTHS,
)
from backend.rag.splitter import TextChunk, TokenAwareTextSplitter

logger = logging.getLogger(__name__)


class AgentChunker:
    """LLM-powered chunker that intelligently splits documents based on semantic boundaries."""

    _NORMALIZE_TRANSLATION = str.maketrans(
        {
            "\u2018": "'",
            "\u2019": "'",
            "\u201C": '"',
            "\u201D": '"',
            "\u2013": "-",
            "\u2014": "-",
            "\u00A0": " ",
            "\r": "\n",
        }
    )

    def __init__(
        self,
        api_key: str,
        model: str = "gpt-4o-mini",
        temperature: float = 0.0,
        timeout: int = 30,
        max_retries: int = 3,
        fallback_chunk_size: int = 512,
        fallback_chunk_overlap: int = 50,
    ):
        """Initialize the agent-based chunker.

        Args:
            api_key: OpenAI API key
            model: Model to use for chunking analysis
            temperature: LLM temperature (0.0 for deterministic)
            timeout: Request timeout in seconds
            max_retries: Maximum retry attempts
            fallback_chunk_size: Fallback chunk size if agent fails
            fallback_chunk_overlap: Fallback overlap if agent fails
        """
        self.api_key = api_key
        self.model = model
        self.temperature = temperature
        self.timeout = timeout
        self.max_retries = max_retries

        # Initialize fallback splitter
        self.fallback_splitter = TokenAwareTextSplitter(
            chunk_size=fallback_chunk_size,
            chunk_overlap=fallback_chunk_overlap,
            model=model,
        )

        # Initialize LLM provider
        provider_config = {
            "api_key": api_key,
            "model": model,
            "temperature": temperature,
            "timeout": timeout,
            "max_retries": max_retries,
        }
        self.provider = get_provider("openai", provider_config)

        logger.debug(
            "Initialized AgentChunker: model=%s, fallback_chunk_size=%d",
            model,
            fallback_chunk_size,
        )

    @traceable(name="agent_chunking", run_type="chain")
    async def split_text(self, text: str) -> List[TextChunk]:
        """Split text into intelligent chunks using LLM analysis.

        This method:
        1. Analyzes document structure using LLM
        2. Identifies semantic boundaries (sections, topics, logical breaks)
        3. Creates chunks that preserve coherent meaning
        4. Falls back to token-based splitting on error

        Args:
            text: Text to split into chunks

        Returns:
            List of TextChunk objects with semantic boundaries
        """
        if not text or not text.strip():
            return []

        try:
            # Analyze document and get chunk boundaries
            # Note: _analyze_document may truncate text for analysis
            chunk_boundaries, analyzed_text = await self._analyze_document(text)

            if not chunk_boundaries:
                logger.warning("No chunk boundaries identified by agent, using fallback")
                return self.fallback_splitter.split_text(text)

            # Create TextChunk objects from boundaries
            # Use analyzed_text (which boundaries refer to), not full text
            logger.debug("Converting %d boundaries to chunks", len(chunk_boundaries))
            chunks = self._create_chunks_from_boundaries(analyzed_text, chunk_boundaries)

            if not chunks:
                logger.warning("Failed to create chunks from boundaries, using fallback")
                return self.fallback_splitter.split_text(text)

            # Log if boundaries and chunks counts differ
            if len(chunks) != len(chunk_boundaries):
                logger.warning(
                    "Boundary/chunk count mismatch: %d boundaries -> %d chunks. "
                    "Some boundaries may have been skipped or merged during chunk creation.",
                    len(chunk_boundaries),
                    len(chunks),
                )

            logger.info(
                "Successfully created %d semantic chunks from %d boundaries",
                len(chunks),
                len(chunk_boundaries),
            )

            # Add trace information
            run_tree = get_current_run_tree()
            if run_tree:
                # Add inputs
                run_tree.inputs = {
                    "text_length": len(text),
                    "text_preview": text[:300] + "..." if len(text) > 300 else text,
                }

                # Add outputs - show ALL chunks (not just first 5)
                chunk_summaries = [
                    {
                        "chunk_idx": c.span_idx,
                        "text_preview": c.text[:100] + "..." if len(c.text) > 100 else c.text,
                        "token_count": c.token_count,
                        "span_start": c.span_start,
                        "span_end": c.span_end,
                    }
                    for c in chunks  # All chunks
                ]
                run_tree.outputs = {
                    "num_chunks": len(chunks),
                    "chunks": chunk_summaries,
                    "total_tokens": sum(c.token_count or 0 for c in chunks),
                }

                # Add metadata
                run_tree.extra = {
                    **(run_tree.extra or {}),
                    "num_chunks": len(chunks),
                    "num_boundaries": len(chunk_boundaries),
                    "boundaries_to_chunks_ratio": f"{len(chunk_boundaries)}:{len(chunks)}",
                    "chunks_match_boundaries": len(chunks) == len(chunk_boundaries),
                    "text_length": len(text),
                    "chunking_method": "agent",
                    "model": self.model,
                    "avg_chunk_size": sum(c.token_count or 0 for c in chunks) // len(chunks) if chunks else 0,
                }

            return chunks

        except (LLMProviderError, RAGError) as e:
            logger.warning("LLM/RAG error during chunking: %s, using fallback splitter", str(e))
        except Exception as e:
            logger.error("Agent chunking failed: %s, using fallback splitter", str(e), exc_info=True)

        # Use fallback splitter (common path for all exceptions)
        fallback_chunks = self.fallback_splitter.split_text(text)

        # Add error to trace
        run_tree = get_current_run_tree()
        if run_tree:
            run_tree.inputs = {
                "text_length": len(text),
                "text_preview": text[:300] + "..." if len(text) > 300 else text,
            }
            run_tree.outputs = {
                "num_chunks": len(fallback_chunks),
                "chunking_method": "fallback",
            }
            run_tree.extra = {
                **(run_tree.extra or {}),
                "chunking_method": "fallback",
                "num_chunks": len(fallback_chunks),
            }

        return fallback_chunks

    @traceable(name="analyze_document_structure", run_type="llm")
    async def _analyze_document(self, text: str) -> tuple[List[dict], str]:
        """Analyze document structure and identify chunk boundaries.

        Args:
            text: Document text to analyze

        Returns:
            Tuple of (boundaries, analyzed_text) where:
            - boundaries: List of dictionaries with 'start', 'end', 'summary' keys
              (positions are relative to analyzed_text, not original text)
            - analyzed_text: The text that was actually analyzed (may be truncated)
        """
        # Prepare prompt for LLM (this may truncate text)
        prompt, analyzed_text = self._create_analysis_prompt(text)

        # Call LLM
        options = LLMProviderOptions(
            model=self.model,
            temperature=self.temperature,
            max_tokens=AGENT_CHUNKER_MAX_TOKENS,
            timeout=self.timeout,
        )

        response = await self.provider.generate(prompt, options)

        # Log response details for debugging
        logger.info(
            "LLM analysis complete: model=%s, finish_reason=%s, content_length=%d, tokens=%s",
            response.model,
            response.finish_reason,
            len(response.content) if response.content else 0,
            f"prompt={response.usage.prompt_tokens}, completion={response.usage.completion_tokens}"
            if response.usage
            else "unknown",
        )

        if not response.content or not response.content.strip():
            logger.error(
                "LLM returned empty content. Model: %s, Finish reason: %s. This may indicate model unavailability or API issues.",
                response.model,
                response.finish_reason,
            )
            return [], analyzed_text

        # Parse LLM response - IMPORTANT: search in the same text the LLM saw
        boundaries = self._parse_boundaries(response.content, analyzed_text)

        logger.debug("Identified %d chunk boundaries from LLM analysis", len(boundaries))

        # Add detailed trace information
        run_tree = get_current_run_tree()
        if run_tree:
            # Add inputs to trace
            run_tree.inputs = {
                "text_length": len(text),
                "analyzed_text_length": len(analyzed_text),
                "text_was_truncated": len(analyzed_text) < len(text),
                "text_preview": text[:500] + "..." if len(text) > 500 else text,
                "prompt": prompt,
            }

            # Add outputs to trace with better formatting
            # Include text preview from each boundary so we can compare with final chunks
            # IMPORTANT: Use analyzed_text (not full text) since boundaries are positions in analyzed_text
            boundaries_summary = [
                {
                    "boundary_idx": idx,
                    "start": b["start"],
                    "end": b["end"],
                    "length": b["end"] - b["start"],
                    "text_preview": analyzed_text[b["start"] : b["end"]][:100] + "..."
                    if b["end"] - b["start"] > 100
                    else analyzed_text[b["start"] : b["end"]],
                    "summary": b["summary"],
                }
                for idx, b in enumerate(boundaries)
            ]
            run_tree.outputs = {
                "boundaries": boundaries_summary,
                "num_boundaries": len(boundaries),
                "llm_response_preview": response.content[:500] if response.content else "",
                "llm_response_full": response.content if len(response.content) < 2000 else response.content[:2000] + "...",
            }

            # Add metadata
            run_tree.extra = {
                **(run_tree.extra or {}),
                "num_boundaries": len(boundaries),
                "text_length": len(text),
                "model": self.model,
                "temperature": self.temperature,
                "prompt_tokens": response.usage.prompt_tokens if response.usage else None,
                "completion_tokens": response.usage.completion_tokens if response.usage else None,
            }

        return boundaries, analyzed_text

    def _create_analysis_prompt(self, text: str) -> tuple[str, str]:
        """Create prompt for document analysis.

        Args:
            text: Document text

        Returns:
            Tuple of (prompt, analyzed_text) where analyzed_text is what the LLM will see
        """
        # Truncate text if too long (keep full text if under limit)
        max_length = AGENT_CHUNKER_MAX_TEXT_LENGTH
        analyzed_text = text[:max_length] if len(text) > max_length else text

        # Add note if truncated
        truncation_note = ""
        if len(text) > max_length:
            truncation_note = f"\n\n[NOTE: This is the first {max_length} characters of a {len(text)} character document. Focus on chunking this portion.]"

        prompt = f"""You are an expert document analyzer. Your task is to identify the best places to split a document into coherent, semantically meaningful chunks for a retrieval system.

Analyze the following document and identify natural semantic boundaries where the content can be split. Consider:
- Section headings and subheadings
- Topic changes and transitions
- Logical breaks in the narrative or argument
- Paragraph groupings that form complete thoughts
- Code blocks or examples (keep them together)
- Lists or enumerations (keep related items together)

Guidelines:
- Each chunk should be self-contained and meaningful on its own
- Chunks should be roughly 200-800 tokens each (aim for 400-600 when possible)
- Preserve context by keeping related information together
- Avoid splitting in the middle of sentences or code blocks
- If the document is short, it may only need 1-2 chunks

Document to analyze:{truncation_note}
```
{analyzed_text}
```

Return your analysis as a JSON array of chunks. Each chunk should have:
- "text": The actual text content of the chunk (copy it directly from the document)
- "reason": Brief explanation of why this is a good semantic boundary (1 sentence)

Example format:
```json
[
  {{
    "text": "Dear Members of the Selection Committee,\\n\\nI am writing to express my strong interest...\\n\\nMy background includes...",
    "reason": "Opening section with introduction and background"
  }},
  {{
    "text": "Throughout my academic and professional journey...\\n\\nI have developed expertise in...",
    "reason": "Core section covering qualifications and experience"
  }},
  {{
    "text": "In conclusion, I am excited about...\\n\\nThank you for considering my application.",
    "reason": "Closing section expressing enthusiasm and gratitude"
  }}
]
```

IMPORTANT:
- Copy the actual text from the document for each chunk
- Ensure all chunks together cover the entire document
- Preserve the original text exactly as it appears
- Return ONLY the JSON array, no other text."""

        return prompt, analyzed_text

    def _parse_boundaries(self, llm_response: str, original_text: str) -> List[dict]:
        """Parse LLM response to extract chunk boundaries.

        The LLM returns chunks with actual text content, which we convert to boundaries.

        Args:
            llm_response: Raw LLM response containing JSON array of chunks
            original_text: Original document text

        Returns:
            List of boundary dictionaries with 'start', 'end', 'summary' keys
        """
        try:
            # Extract JSON from response
            json_str = llm_response.strip()

            # Remove markdown code blocks if present
            if json_str.startswith("```"):
                lines = json_str.split("\n")
                if lines[0].startswith("```"):
                    lines = lines[1:]
                if lines and lines[-1].startswith("```"):
                    lines = lines[:-1]
                json_str = "\n".join(lines)

            # Parse JSON
            chunks_data = json.loads(json_str)

            if not isinstance(chunks_data, list):
                logger.error("LLM response is not a JSON array")
                return []

            boundaries = []
            current_pos = 0  # Track position in document
            normalized_original = self._normalize_for_matching(original_text)

            for idx, chunk_data in enumerate(chunks_data):
                chunk_text = chunk_data.get("text", "")
                reason = chunk_data.get("reason", "")

                if not chunk_text or not chunk_text.strip():
                    logger.warning("Chunk %d has empty text, skipping", idx)
                    continue

                normalized_chunk = self._normalize_for_matching(chunk_text)
                trimmed_chunk = normalized_chunk.strip()

                if not trimmed_chunk:
                    logger.warning("Chunk %d contains only whitespace after normalization, skipping", idx)
                    continue

                start_pos = self._find_chunk_start(normalized_original, trimmed_chunk, current_pos)

                if start_pos == -1:
                    logger.warning(
                        "Could not precisely locate chunk %d, using approximate position. Preview: '%s'",
                        idx,
                        chunk_text[:50],
                    )
                    start_pos = current_pos

                leading_ws = len(normalized_chunk) - len(normalized_chunk.lstrip())
                adjusted_start = max(0, start_pos - leading_ws)
                end_pos = min(len(original_text), adjusted_start + len(normalized_chunk))

                # Validate positions
                if adjusted_start < 0 or end_pos > len(original_text) or adjusted_start >= end_pos:
                    logger.warning(
                        "Invalid positions for chunk %d: start=%d, end=%d (text length=%d)",
                        idx,
                        adjusted_start,
                        end_pos,
                        len(original_text),
                    )
                    continue

                boundaries.append(
                    {
                        "start": adjusted_start,
                        "end": end_pos,
                        "summary": reason,
                    }
                )

                # Update current position for next chunk
                current_pos = max(current_pos, end_pos)
                logger.debug(
                    "Parsed chunk %d: start=%d, end=%d, length=%d",
                    idx,
                    adjusted_start,
                    end_pos,
                    end_pos - adjusted_start,
                )

            logger.info("Successfully parsed %d boundaries from LLM response", len(boundaries))

            # Ensure the final boundary covers the remainder of the document to avoid stray leftovers
            if boundaries and boundaries[-1]["end"] < len(original_text):
                logger.debug(
                    "Extending final boundary to end of document (was %d, doc length %d)",
                    boundaries[-1]["end"],
                    len(original_text),
                )
                boundaries[-1]["end"] = len(original_text)

            return boundaries

        except json.JSONDecodeError as e:
            logger.error("Failed to parse LLM response as JSON: %s", str(e))
            return []
        except LLMProviderError as e:
            logger.error("LLM provider error parsing boundaries: %s", str(e))
            return []
        except Exception as e:
            logger.error("Error parsing boundaries: %s", str(e), exc_info=True)
            return []

    def _normalize_for_matching(self, text: str) -> str:
        """Normalize text for substring matching without altering length."""
        if not text:
            return ""
        return text.translate(self._NORMALIZE_TRANSLATION)

    def _find_chunk_start(self, original: str, chunk: str, search_from: int) -> int:
        """Locate the best matching start index for chunk within original text."""
        if not chunk:
            return -1

        search_from = max(0, min(search_from, len(original)))

        # Exact match from expected position onward
        pos = original.find(chunk, search_from)
        if pos != -1:
            return pos

        trimmed_chunk = chunk.strip()
        if not trimmed_chunk:
            return -1

        # Try searching with progressively shorter snippets
        snippet_lengths = [min(len(trimmed_chunk), length) for length in SNIPPET_LENGTHS]
        for length in snippet_lengths:
            if length <= 0:
                continue
            snippet = trimmed_chunk[:length]
            pos = original.find(snippet, search_from)
            if pos != -1:
                return pos

        # Try word-based snippets for additional robustness
        words = trimmed_chunk.split()
        for count in (8, 6, 4, 3, 2, 1):
            snippet = " ".join(words[:count])
            if not snippet:
                continue
            pos = original.find(snippet, search_from)
            if pos != -1:
                return pos

        # Allow a small lookback in case of minor drift from previous chunk
        lookback_start = max(0, search_from - 50)
        pos = original.find(trimmed_chunk, lookback_start)
        if pos != -1:
            return pos

        return -1

    def _create_chunks_from_boundaries(
        self,
        text: str,
        boundaries: List[dict],
    ) -> List[TextChunk]:
        """Create TextChunk objects from identified boundaries.

        Args:
            text: Original document text
            boundaries: List of boundary dictionaries

        Returns:
            List of TextChunk objects
        """
        chunks = []

        logger.debug(
            "Creating chunks from %d boundaries for text of length %d",
            len(boundaries),
            len(text),
        )

        for idx, boundary in enumerate(boundaries):
            start = boundary["start"]
            end = boundary["end"]

            logger.debug(
                "Processing boundary %d: start=%d, end=%d, length=%d",
                idx,
                start,
                end,
                end - start,
            )

            # Validate boundary positions
            if start < 0 or end > len(text) or start >= end:
                logger.warning(
                    "Invalid boundary %d: start=%d, end=%d (text length=%d), skipping",
                    idx,
                    start,
                    end,
                    len(text),
                )
                continue

            # Extract chunk text - preserve original text without stripping
            # to maintain accurate span positions
            chunk_text = text[start:end]

            # Validate chunk has content (after stripping whitespace for check)
            if not chunk_text.strip():
                logger.warning(
                    "Boundary %d resulted in empty text (original length=%d), skipping",
                    idx,
                    end - start,
                )
                continue

            # Calculate token count
            token_count = self.fallback_splitter.count_tokens(chunk_text)

            logger.debug(
                "Created chunk %d: tokens=%d, text_preview='%s...'",
                idx,
                token_count,
                chunk_text[:50],
            )

            # Create TextChunk
            chunk = TextChunk(
                text=chunk_text,
                span_start=start,
                span_end=end,
                span_idx=idx,
                token_count=token_count,
            )

            chunks.append(chunk)

        # If we didn't cover the whole text being chunked, add remaining text as final chunk
        if chunks and chunks[-1].span_end < len(text):
            remaining_text = text[chunks[-1].span_end :]
            # Only add if there's actual content (not just whitespace)
            if remaining_text.strip():
                logger.debug(
                    "Adding remaining text as final chunk: %d characters from position %d to %d",
                    len(remaining_text),
                    chunks[-1].span_end,
                    len(text),
                )
                token_count = self.fallback_splitter.count_tokens(remaining_text)
                chunk = TextChunk(
                    text=remaining_text,
                    span_start=chunks[-1].span_end,
                    span_end=len(text),
                    span_idx=len(chunks),
                    token_count=token_count,
                )
                chunks.append(chunk)

        # If no chunks were created, create one chunk with entire text
        if not chunks and text.strip():
            logger.warning(
                "No chunks created from boundaries, creating single chunk with entire text (%d chars)",
                len(text),
            )
            token_count = self.fallback_splitter.count_tokens(text)
            chunk = TextChunk(
                text=text,
                span_start=0,
                span_end=len(text),
                span_idx=0,
                token_count=token_count,
            )
            chunks.append(chunk)

        logger.info("Created %d total chunks from boundaries", len(chunks))
        return chunks
