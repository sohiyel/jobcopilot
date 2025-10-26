"""Custom exceptions for JobCopilot application.

This module defines a hierarchy of custom exceptions to replace generic
Exception handlers throughout the codebase, providing more specific error
handling and better debugging capabilities.
"""


class JobCopilotError(Exception):
    """Base exception for all JobCopilot-specific errors.

    All custom exceptions in the application should inherit from this base class.
    This allows for catching all application-specific errors with a single handler.
    """

    def __init__(self, message: str, details: dict | None = None):
        """Initialize JobCopilotError.

        Args:
            message: Human-readable error message
            details: Optional dictionary with additional error context
        """
        super().__init__(message)
        self.message = message
        self.details = details or {}


class ModerationError(JobCopilotError):
    """Content moderation check failed.

    Raised when user input or generated content violates moderation policies.
    """

    def __init__(self, message: str, reason: str | None = None, details: dict | None = None):
        """Initialize ModerationError.

        Args:
            message: Human-readable error message
            reason: Specific moderation failure reason
            details: Optional dictionary with additional context
        """
        super().__init__(message, details)
        self.reason = reason


class RAGError(JobCopilotError):
    """RAG (Retrieval-Augmented Generation) operation failed.

    Raised when RAG operations fail, including:
    - Document ingestion
    - Vector retrieval
    - Embedding generation
    - Vector store operations
    """

    pass


class IngestionError(RAGError):
    """Document ingestion failed.

    Raised when document ingestion pipeline encounters errors during:
    - File parsing
    - Text extraction
    - Chunking
    - Embedding generation
    - Vector store insertion
    """

    pass


class RetrievalError(RAGError):
    """Vector retrieval operation failed.

    Raised when vector similarity search or retrieval operations fail.
    """

    pass


class EmbeddingError(RAGError):
    """Embedding generation failed.

    Raised when embedding provider fails to generate embeddings.
    """

    pass


class ToolExecutionError(JobCopilotError):
    """Tool execution failed.

    Raised when a tool (e.g., web search) fails to execute properly.
    """

    def __init__(self, message: str, tool_name: str | None = None, details: dict | None = None):
        """Initialize ToolExecutionError.

        Args:
            message: Human-readable error message
            tool_name: Name of the tool that failed
            details: Optional dictionary with additional context
        """
        super().__init__(message, details)
        self.tool_name = tool_name


class QuotaExceededError(JobCopilotError):
    """User quota exceeded based on plan limits.

    Raised when user exceeds plan-based quotas for:
    - File uploads
    - Generations
    - Storage
    """

    def __init__(
        self,
        message: str,
        quota_type: str | None = None,
        limit: int | None = None,
        used: int | None = None,
        details: dict | None = None,
    ):
        """Initialize QuotaExceededError.

        Args:
            message: Human-readable error message
            quota_type: Type of quota (e.g., 'files', 'generations')
            limit: Quota limit
            used: Current usage
            details: Optional dictionary with additional context
        """
        super().__init__(message, details)
        self.quota_type = quota_type
        self.limit = limit
        self.used = used


class RateLimitError(JobCopilotError):
    """Rate limit exceeded.

    Raised when user exceeds request rate limits.
    """

    def __init__(
        self,
        message: str,
        retry_after: int | None = None,
        details: dict | None = None,
    ):
        """Initialize RateLimitError.

        Args:
            message: Human-readable error message
            retry_after: Seconds to wait before retrying
            details: Optional dictionary with additional context
        """
        super().__init__(message, details)
        self.retry_after = retry_after


class ConfigurationError(JobCopilotError):
    """Configuration error.

    Raised when required configuration is missing or invalid.
    """

    def __init__(self, message: str, config_key: str | None = None, details: dict | None = None):
        """Initialize ConfigurationError.

        Args:
            message: Human-readable error message
            config_key: Name of the configuration key that's missing/invalid
            details: Optional dictionary with additional context
        """
        super().__init__(message, details)
        self.config_key = config_key


class DatabaseError(JobCopilotError):
    """Database operation failed.

    Raised when database operations fail (queries, inserts, updates, deletes).
    """

    pass


class StorageError(JobCopilotError):
    """Storage operation failed.

    Raised when storage operations fail (upload, download, delete from Supabase).
    """

    def __init__(
        self,
        message: str,
        operation: str | None = None,
        path: str | None = None,
        details: dict | None = None,
    ):
        """Initialize StorageError.

        Args:
            message: Human-readable error message
            operation: Storage operation (e.g., 'upload', 'delete')
            path: Storage path that failed
            details: Optional dictionary with additional context
        """
        super().__init__(message, details)
        self.operation = operation
        self.path = path


class AuthenticationError(JobCopilotError):
    """Authentication failed.

    Raised when user authentication fails (invalid token, expired session, etc.).
    """

    pass


class AuthorizationError(JobCopilotError):
    """Authorization failed.

    Raised when user is authenticated but not authorized to access a resource.
    """

    pass


class LLMProviderError(JobCopilotError):
    """LLM provider operation failed.

    Raised when LLM provider encounters errors during generation.
    """

    def __init__(
        self,
        message: str,
        provider: str | None = None,
        model: str | None = None,
        details: dict | None = None,
    ):
        """Initialize LLMProviderError.

        Args:
            message: Human-readable error message
            provider: LLM provider name (e.g., 'openai')
            model: Model name that failed
            details: Optional dictionary with additional context
        """
        super().__init__(message, details)
        self.provider = provider
        self.model = model
