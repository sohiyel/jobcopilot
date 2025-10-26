"""Constants for RAG operations."""

# Token limits for LLM operations
AGENT_CHUNKER_MAX_TOKENS = 4000
"""Maximum tokens for agent chunker LLM calls"""

AGENT_CHUNKER_MAX_TEXT_LENGTH = 8000
"""Maximum text length for agent chunker input"""

STYLE_ANALYSIS_MAX_TOKENS = 200
"""Maximum tokens for writing style analysis"""

GENERATION_MAX_TOKENS = 1200
"""Maximum tokens for motivation letter generation"""

# Chunk size defaults (if not specified in settings/config)
DEFAULT_CHUNK_SIZE = 512
"""Default chunk size for text splitting"""

DEFAULT_CHUNK_OVERLAP = 50
"""Default chunk overlap for text splitting"""

# Memory and content limits
MAX_CONTENT_LENGTH = 1_000_000
"""Maximum content length for conversation memory"""

MAX_SESSION_ID_LENGTH = 255
"""Maximum session ID length"""

# Agent chunker snippet lengths for matching
SNIPPET_LENGTHS = [200, 160, 120, 80, 60, 40, 20, 10]
"""Progressive snippet lengths for boundary matching in agent chunker"""
