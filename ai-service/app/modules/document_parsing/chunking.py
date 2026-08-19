"""Deterministic text chunking for downstream RAG/extraction.

This module provides chunking strategies that split parsed text into
manageable chunks while preserving provenance information.

This module does NOT:
- Call LLMs
- Call Ollama
- Perform embeddings
- Perform vector search
"""
from __future__ import annotations

import hashlib
import logging
import re
from typing import List, Optional

from app.modules.document_parsing.models import (
    ExtractionMethod,
    ParsedChunk,
    ParsedPage,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

DEFAULT_CHUNK_SIZE = 1000  # characters
DEFAULT_CHUNK_OVERLAP = 200  # characters
MIN_CHUNK_SIZE = 100  # minimum chunk size


# ---------------------------------------------------------------------------
# Chunk ID generation
# ---------------------------------------------------------------------------

def _generate_chunk_id(
    source_url: str,
    document_id: Optional[str],
    chunk_index: int,
    text: str,
) -> str:
    """Generate a deterministic chunk ID.

    The ID is based on source URL, document ID, chunk index, and text hash.
    This ensures the same chunk always gets the same ID.

    Args:
        source_url: Original source URL.
        document_id: Optional document identifier.
        chunk_index: Chunk position in document.
        text: Chunk text content.

    Returns:
        Deterministic chunk ID string.
    """
    text_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]
    doc_part = document_id or "no-doc"
    return f"{doc_part}:{chunk_index}:{text_hash}"


# ---------------------------------------------------------------------------
# Text splitting utilities
# ---------------------------------------------------------------------------

def _split_into_sentences(text: str) -> List[str]:
    """Split text into sentences.

    Args:
        text: Input text.

    Returns:
        List of sentences.
    """
    # Simple sentence splitting
    sentences = re.split(r'(?<=[.!?])\s+', text)
    return [s.strip() for s in sentences if s.strip()]


def _split_into_paragraphs(text: str) -> List[str]:
    """Split text into paragraphs.

    Args:
        text: Input text.

    Returns:
        List of paragraphs.
    """
    paragraphs = re.split(r'\n\s*\n', text)
    return [p.strip() for p in paragraphs if p.strip()]


# ---------------------------------------------------------------------------
# Chunking strategies
# ---------------------------------------------------------------------------

def chunk_by_size(
    text: str,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> List[str]:
    """Split text into chunks of approximate size.

    Tries to split at sentence/paragraph boundaries when possible.

    Args:
        text: Input text.
        chunk_size: Target chunk size in characters.
        chunk_overlap: Overlap between chunks in characters.

    Returns:
        List of text chunks.
    """
    if not text or not text.strip():
        return []

    text = text.strip()

    # If text is smaller than chunk size, return as-is
    if len(text) <= chunk_size:
        return [text]

    chunks: List[str] = []
    start = 0

    while start < len(text):
        end = start + chunk_size

        # If we're not at the end, try to find a good split point
        if end < len(text):
            # Try to split at paragraph boundary
            para_break = text.rfind("\n\n", start, end)
            if para_break > start + chunk_size // 2:
                end = para_break + 2
            else:
                # Try to split at sentence boundary
                sentence_end = text.rfind(". ", start, end)
                if sentence_end > start + chunk_size // 2:
                    end = sentence_end + 2
                else:
                    # Try to split at word boundary
                    word_end = text.rfind(" ", start, end)
                    if word_end > start + chunk_size // 2:
                        end = word_end + 1

        chunk = text[start:end].strip()
        if chunk:
            chunks.append(chunk)

        # Move start forward, accounting for overlap
        start = end - chunk_overlap
        if start <= end - chunk_size:
            break  # Prevent infinite loop

    return chunks


def chunk_by_page(
    pages: List[ParsedPage],
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> List[str]:
    """Split pages into chunks.

    Each page is chunked independently, preserving page boundaries.

    Args:
        pages: List of parsed pages.
        chunk_size: Target chunk size in characters.
        chunk_overlap: Overlap between chunks in characters.

    Returns:
        List of text chunks.
    """
    all_chunks: List[str] = []

    for page in pages:
        if page.text:
            page_chunks = chunk_by_size(page.text, chunk_size, chunk_overlap)
            all_chunks.extend(page_chunks)

    return all_chunks


# ---------------------------------------------------------------------------
# Main chunking function
# ---------------------------------------------------------------------------

def create_chunks(
    pages: List[ParsedPage],
    source_url: str,
    document_id: Optional[str] = None,
    storage_key: Optional[str] = None,
    extraction_method: ExtractionMethod = ExtractionMethod.PLAIN_TEXT,
    chunk_size: int = DEFAULT_CHUNK_SIZE,
    chunk_overlap: int = DEFAULT_CHUNK_OVERLAP,
) -> List[ParsedChunk]:
    """Create chunks from parsed pages with full provenance.

    Args:
        pages: List of parsed pages.
        source_url: Original source URL.
        document_id: Optional document identifier.
        storage_key: Optional storage key reference.
        extraction_method: Method used to extract the text.
        chunk_size: Target chunk size in characters.
        chunk_overlap: Overlap between chunks in characters.

    Returns:
        List of ParsedChunk objects with provenance.
    """
    if not pages:
        return []

    # Collect all chunks with their page provenance
    all_chunks_data: List[tuple] = []  # (text, page_number, section)

    for page in pages:
        if not page.text:
            continue

        # Chunk the page text
        text_chunks = chunk_by_size(page.text, chunk_size, chunk_overlap)

        for chunk_text in text_chunks:
            # Determine section from headings
            section = None
            if page.sections:
                # Use the last section that appears before this chunk
                for heading in page.sections:
                    if heading in chunk_text:
                        section = heading
                        break
                if section is None and page.sections:
                    section = page.sections[0]  # Use first section as fallback

            all_chunks_data.append((chunk_text, page.page_number, section))

    # Create ParsedChunk objects
    chunks: List[ParsedChunk] = []
    total = len(all_chunks_data)

    for idx, (text, page_number, section) in enumerate(all_chunks_data):
        chunk_id = _generate_chunk_id(source_url, document_id, idx, text)

        chunks.append(ParsedChunk(
            chunk_id=chunk_id,
            text=text,
            page_number=page_number,
            section=section,
            source_url=source_url,
            document_id=document_id,
            storage_key=storage_key,
            chunk_index=idx,
            total_chunks=total,
            extraction_method=extraction_method,
            metadata={
                "chunk_size": len(text),
                "page_number": page_number,
            },
        ))

    return chunks
