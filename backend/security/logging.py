"""Secure logging utilities with PII redaction.

This module provides logging filters and formatters that automatically
redact PII before writing to logs.

Usage:
    import logging
    from backend.security.logging import PIIRedactingFilter

    logger = logging.getLogger(__name__)
    logger.addFilter(PIIRedactingFilter())
    logger.info("User email: john@example.com")  # Logged as: "User email: [EMAIL]"
"""

import logging

from backend.security.redaction import get_default_redactor


class PIIRedactingFilter(logging.Filter):
    """Logging filter that redacts PII from log messages.

    This filter intercepts log records and redacts PII from the message
    and any string arguments before the log is written.

    Example:
        handler = logging.StreamHandler()
        handler.addFilter(PIIRedactingFilter())
        logger.addHandler(handler)
    """

    def filter(self, record: logging.LogRecord) -> bool:
        """Filter log record and redact PII.

        Args:
            record: LogRecord to filter

        Returns:
            True to allow the record (always returns True, we just modify it)
        """
        redactor = get_default_redactor()

        # Redact the main message
        if hasattr(record, "msg") and isinstance(record.msg, str):
            record.msg = redactor.redact_text(record.msg)

        # Redact arguments (used in format strings)
        if hasattr(record, "args") and record.args:
            if isinstance(record.args, dict):
                record.args = redactor.redact_dict(record.args)
            elif isinstance(record.args, (tuple, list)):
                record.args = tuple(
                    redactor.redact_text(arg) if isinstance(arg, str) else arg
                    for arg in record.args
                )

        # Redact exception information if present
        if record.exc_info:
            # Note: We can't easily redact the exception traceback without
            # reformatting it. Consider additional handling if needed.
            pass

        return True


class SecureFormatter(logging.Formatter):
    """Logging formatter that ensures PII is redacted.

    This formatter works in conjunction with PIIRedactingFilter to
    provide defense-in-depth for log security.

    Example:
        handler = logging.StreamHandler()
        handler.setFormatter(SecureFormatter(
            fmt='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        ))
    """

    def format(self, record: logging.LogRecord) -> str:
        """Format log record with PII redaction.

        Args:
            record: LogRecord to format

        Returns:
            Formatted and redacted log string
        """
        # Apply standard formatting
        formatted = super().format(record)

        # Apply redaction as final safety measure
        redactor = get_default_redactor()
        return redactor.redact_text(formatted) or formatted


def configure_secure_logging(
    logger: logging.Logger | None = None,
    enable_pii_filter: bool = True,
    enable_secure_formatter: bool = True,
) -> None:
    """Configure a logger with security features.

    This is a convenience function to quickly add PII redaction to a logger.

    Args:
        logger: Logger to configure (defaults to root logger)
        enable_pii_filter: Add PIIRedactingFilter to all handlers
        enable_secure_formatter: Replace formatters with SecureFormatter

    Example:
        import logging
        from backend.security.logging import configure_secure_logging

        logger = logging.getLogger("myapp")
        configure_secure_logging(logger)
    """
    if logger is None:
        logger = logging.getLogger()

    if enable_pii_filter:
        pii_filter = PIIRedactingFilter()
        logger.addFilter(pii_filter)

    if enable_secure_formatter:
        for handler in logger.handlers:
            current_formatter = handler.formatter
            if current_formatter:
                # Preserve the format string from existing formatter
                fmt = getattr(current_formatter, "_fmt", None)
                datefmt = getattr(current_formatter, "datefmt", None)
                handler.setFormatter(SecureFormatter(fmt=fmt, datefmt=datefmt))
            else:
                handler.setFormatter(SecureFormatter())


def get_secure_logger(name: str) -> logging.Logger:
    """Get a logger configured with security features.

    Args:
        name: Logger name

    Returns:
        Logger with PII redaction enabled

    Example:
        from backend.security.logging import get_secure_logger

        logger = get_secure_logger(__name__)
        logger.info("Processing request from user@example.com")
    """
    logger = logging.getLogger(name)
    configure_secure_logging(logger)
    return logger
