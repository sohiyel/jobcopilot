"""File parsers for different document types.

This module provides parsers for PDF, DOCX, and TXT files
adapted to the JobCopilot schema for motivation letter ingestion.
"""

import logging
import tempfile
from pathlib import Path

from docx import Document
from pypdf import PdfReader

logger = logging.getLogger(__name__)


class ParseError(Exception):
    """Exception raised when file parsing fails."""

    pass


def parse_pdf(content: bytes) -> str:
    """Parse PDF file and extract text.

    Args:
        content: PDF file content as bytes

    Returns:
        Extracted text content

    Raises:
        ParseError: If PDF parsing fails
    """
    try:
        # Write to temp file for PyPDF
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
            tmp.write(content)
            tmp_path = tmp.name

        try:
            # Extract text
            reader = PdfReader(tmp_path)
            text_parts = []

            for page_num, page in enumerate(reader.pages, 1):
                text = page.extract_text()
                if text:
                    text_parts.append(text)
                else:
                    logger.warning("No text extracted from page %d", page_num)

            # Clean up temp file
            Path(tmp_path).unlink()

            if not text_parts:
                raise ParseError("No text content extracted from PDF")

            extracted_text = "\n\n".join(text_parts)
            logger.debug(
                "Extracted %d characters from PDF (%d pages)",
                len(extracted_text),
                len(reader.pages),
            )

            return extracted_text

        except Exception:
            # Clean up temp file on error
            Path(tmp_path).unlink(missing_ok=True)
            raise

    except Exception as e:
        logger.error("Failed to parse PDF: %s", str(e))
        raise ParseError(f"PDF parsing failed: {str(e)}") from e


def parse_docx(content: bytes) -> str:
    """Parse DOCX file and extract text.

    Args:
        content: DOCX file content as bytes

    Returns:
        Extracted text content

    Raises:
        ParseError: If DOCX parsing fails
    """
    try:
        # Write to temp file for python-docx
        with tempfile.NamedTemporaryFile(suffix=".docx", delete=False) as tmp:
            tmp.write(content)
            tmp_path = tmp.name

        try:
            # Extract text
            doc = Document(tmp_path)
            paragraphs = []

            for para in doc.paragraphs:
                text = para.text.strip()
                if text:
                    paragraphs.append(text)

            # Clean up temp file
            Path(tmp_path).unlink()

            if not paragraphs:
                raise ParseError("No text content extracted from DOCX")

            extracted_text = "\n\n".join(paragraphs)
            logger.debug(
                "Extracted %d characters from DOCX (%d paragraphs)",
                len(extracted_text),
                len(paragraphs),
            )

            return extracted_text

        except Exception:
            # Clean up temp file on error
            Path(tmp_path).unlink(missing_ok=True)
            raise

    except Exception as e:
        logger.error("Failed to parse DOCX: %s", str(e))
        raise ParseError(f"DOCX parsing failed: {str(e)}") from e


def parse_txt(content: bytes) -> str:
    """Parse plain text file.

    Args:
        content: TXT file content as bytes

    Returns:
        Decoded text content

    Raises:
        ParseError: If text decoding fails
    """
    try:
        # Try UTF-8 first, then fall back to latin-1
        try:
            text = content.decode("utf-8")
        except UnicodeDecodeError:
            logger.warning("UTF-8 decoding failed, trying latin-1")
            text = content.decode("latin-1", errors="ignore")

        if not text or not text.strip():
            raise ParseError("No text content in file")

        logger.debug("Decoded %d characters from TXT file", len(text))
        return text

    except Exception as e:
        logger.error("Failed to parse TXT: %s", str(e))
        raise ParseError(f"TXT parsing failed: {str(e)}") from e


def parse_file(content: bytes, mime_type: str) -> str:
    """Parse file based on MIME type.

    Args:
        content: File content as bytes
        mime_type: MIME type of the file

    Returns:
        Extracted text content

    Raises:
        ParseError: If parsing fails or MIME type is unsupported
    """
    if mime_type == "application/pdf":
        return parse_pdf(content)
    elif mime_type == "application/vnd.openxmlformats-officedocument.wordprocessingml.document":
        return parse_docx(content)
    elif mime_type == "text/plain":
        return parse_txt(content)
    else:
        raise ParseError(f"Unsupported MIME type: {mime_type}")
