"""PDF generation for motivation letters.

This module provides functionality to generate clean, professional PDFs
from motivation letter text using fpdf2 library.
"""

import logging
import unicodedata
from datetime import datetime

from fpdf import FPDF

from backend.observability import trace_operation

logger = logging.getLogger(__name__)


def normalize_text_for_pdf(text: str) -> str:
    """Normalize Unicode characters to ASCII equivalents for PDF compatibility.

    Converts smart quotes, dashes, and other Unicode characters to their
    ASCII equivalents to ensure compatibility with standard PDF fonts.

    Args:
        text: Input text with potential Unicode characters

    Returns:
        Normalized text with ASCII-compatible characters
    """
    # Common Unicode to ASCII replacements
    replacements = {
        '\u2018': "'",  # Left single quote
        '\u2019': "'",  # Right single quote
        '\u201c': '"',  # Left double quote
        '\u201d': '"',  # Right double quote
        '\u2013': '-',  # En dash
        '\u2014': '--', # Em dash
        '\u2026': '...', # Ellipsis
        '\u00a0': ' ',  # Non-breaking space
    }

    for unicode_char, ascii_char in replacements.items():
        text = text.replace(unicode_char, ascii_char)

    # Normalize any remaining characters using NFKD decomposition
    # This converts accented characters to their base forms
    text = unicodedata.normalize('NFKD', text)
    text = text.encode('ascii', 'ignore').decode('ascii')

    return text


class MotivationLetterPDF(FPDF):
    """Custom PDF class for motivation letters with proper formatting."""

    def __init__(self):
        """Initialize PDF with A4 page size and default margins."""
        super().__init__(format="A4")
        self.set_auto_page_break(auto=True, margin=15)
        self.set_margins(left=20, top=20, right=20)

    def header(self):
        """Header section - intentionally empty for clean look."""
        pass

    def footer(self):
        """Footer with page number."""
        self.set_y(-15)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(128, 128, 128)
        self.cell(0, 10, f"Page {self.page_no()}", align="C")


@trace_operation(
    name="export.pdf",
    run_type="chain",
    tags=["jobcopilot", "export", "pdf"],
)
def generate_pdf(
    output_text: str,
    job_title: str | None = None,
    generation_date: datetime | None = None,
) -> bytes:
    """Generate a PDF file from motivation letter text.

    Creates a clean, professional PDF with:
    - Optional header with job title and date
    - Body text with proper line wrapping
    - Professional formatting (Arial font, appropriate spacing)

    Args:
        output_text: The motivation letter text to include
        job_title: Optional job title to display in header
        generation_date: Optional date to display in header (defaults to now)

    Returns:
        PDF file content as bytes

    Raises:
        ValueError: If output_text is empty
        RuntimeError: If PDF generation fails
    """
    if not output_text or not output_text.strip():
        raise ValueError("Cannot generate PDF: output_text is empty")

    try:
        # Normalize text to remove Unicode characters incompatible with standard fonts
        normalized_text = normalize_text_for_pdf(output_text)

        pdf = MotivationLetterPDF()
        pdf.add_page()

        # Use provided date or current date
        date = generation_date or datetime.now()
        date_str = date.strftime("%B %d, %Y")

        # Header section with job title and date
        if job_title:
            normalized_job_title = normalize_text_for_pdf(job_title)
            pdf.set_font("Helvetica", "B", 14)
            pdf.set_text_color(0, 0, 0)
            pdf.multi_cell(0, 8, normalized_job_title, align="L")
            pdf.ln(2)

        # Date
        pdf.set_font("Helvetica", "I", 10)
        pdf.set_text_color(80, 80, 80)
        pdf.cell(0, 6, date_str, align="L")
        pdf.ln(10)

        # Body text
        pdf.set_font("Helvetica", "", 11)
        pdf.set_text_color(0, 0, 0)

        # Split into paragraphs and add spacing
        paragraphs = normalized_text.strip().split("\n")
        for i, paragraph in enumerate(paragraphs):
            if paragraph.strip():
                pdf.multi_cell(0, 6, paragraph.strip())
                # Add spacing between paragraphs (but not after the last one)
                if i < len(paragraphs) - 1:
                    pdf.ln(4)

        # Generate PDF as bytes
        pdf_content = pdf.output()

        # fpdf2 2.8+ returns bytearray
        if isinstance(pdf_content, (bytes, bytearray)):
            pdf_bytes = bytes(pdf_content)
        else:
            # Fallback for older versions that might return string
            pdf_bytes = pdf_content.encode("latin-1")

        logger.debug("PDF generated: %d bytes", len(pdf_bytes))
        return pdf_bytes

    except Exception as e:
        logger.exception("Failed to generate PDF: %s", str(e))
        raise RuntimeError(f"PDF generation failed: {str(e)}") from e
