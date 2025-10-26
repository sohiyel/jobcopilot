"""Prompts for motivation letter generation with style awareness and guardrails.

This module provides prompts that:
1. Extract writing style/tone from user's prior letters
2. Generate new motivation letters that mirror the user's style
3. Enforce guardrails to prevent inventing experiences
"""

import logging
from typing import List

logger = logging.getLogger(__name__)


def build_style_analysis_prompt(retrieved_chunks: List[str]) -> str:
    """Build prompt to analyze writing style from retrieved chunks.

    Args:
        retrieved_chunks: List of text chunks from user's prior letters

    Returns:
        Prompt for style analysis
    """
    chunks_text = "\n\n---\n\n".join(retrieved_chunks)

    return f"""Analyze the writing style and tone from these motivation letter excerpts.

Focus on:
- Tone (formal, conversational, enthusiastic, modest, etc.)
- Sentence structure (short/long, simple/complex)
- Word choice and vocabulary level
- How the author presents their experiences
- Opening and closing patterns

Do NOT focus on specific experiences, skills, or facts mentioned.

Excerpts:
{chunks_text}

Provide a brief style analysis (2-3 sentences) that captures the author's distinctive voice and approach to writing."""


def build_generation_prompt(
    job_title: str | None,
    job_description: str,
    style_notes: str,
    retrieved_chunks: List[str],
) -> str:
    """Build prompt for generating motivation letter with style awareness and guardrails.

    Args:
        job_title: Optional job title
        job_description: Job description text
        style_notes: Style analysis from prior letters
        retrieved_chunks: Relevant chunks from user's prior letters

    Returns:
        Generation prompt with guardrails
    """
    # Format chunks with numbering
    formatted_chunks = "\n\n".join(
        [f"[{i+1}] {chunk}" for i, chunk in enumerate(retrieved_chunks)]
    )

    job_context = f"Job Title: {job_title}\n\n" if job_title else ""

    return f"""You are writing a motivation letter for a job application. You must strictly follow these rules:

CRITICAL RULES:
1. ONLY use experiences, skills, roles, and accomplishments mentioned in the reference material below
2. DO NOT invent, fabricate, or add ANY new experiences, projects, or qualifications
3. Mirror the writing style described in the style notes
4. Align the letter to the job description by selecting and emphasizing relevant existing experiences
5. Length: 400-600 words
6. Structure: Introduction → Relevant experiences → Alignment with role → Closing

STYLE TO MIRROR:
{style_notes}

JOB INFORMATION:
{job_context}Job Description:
{job_description}

REFERENCE MATERIAL (your prior motivation letters):
{formatted_chunks}

Now write a motivation letter that:
- Uses ONLY the experiences and qualifications from the reference material
- Matches the writing style described above
- Highlights aspects most relevant to this job
- Maintains authenticity and truthfulness
- Is 400-600 words

Begin the letter:"""


def build_fact_check_prompt(generated_letter: str, retrieved_chunks: List[str]) -> str:
    """Build prompt to verify no new experiences were invented (optional guardrail).

    Args:
        generated_letter: Generated motivation letter text
        retrieved_chunks: Original chunks for comparison

    Returns:
        Fact-checking prompt
    """
    chunks_text = "\n\n".join(retrieved_chunks)

    return f"""Review this motivation letter against the reference material to ensure no new experiences were invented.

Generated Letter:
{generated_letter}

Reference Material:
{chunks_text}

Check:
1. Are all experiences, roles, and projects mentioned in the letter present in the reference material?
2. Are any claims made that aren't supported by the reference material?

If any unsupported claims are found, list them. Otherwise, respond "VERIFIED: All claims supported."

Response:"""
