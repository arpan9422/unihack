"""Document Parsing service — parses raw evidence into structured content.

This module provides the main parsing service that coordinates parsing
of different document types and produces checkpoint-safe results.

Architecture::

    Raw evidence (bytes from StorageService)
        ↓
    Document Parsing Service
        ↓
    ParsedDocument (with pages, chunks, provenance)
        ↓
    Attribute Extraction / RAG (downstream)

This module does NOT:
- Call LLMs
- Call Ollama
- Perform web searches
- Call the web acquisition service directly
- Perform attribute extraction
- Perform enrichment
- Perform validation
- Perform conflict resolution
- Perform embeddings
- Perform vector search
"""
from __future__ import annotations

import hashlib
import logging
from typing import Any, Dict, List, Optional

from app.modules.document_parsing.chunking import create_chunks
from app.modules.document_parsing.models import (
    DocumentParsingResult,
    DocumentType,
    ExtractionMethod,
    ParsingStatus,
    ParsedDocument,
    ParsedPage,
)
from app.modules.document_parsing.parsers import (
    detect_content_type_from_bytes,
    detect_document_type,
    parse_content,
)
from app.services.storage.models import EvidenceReference

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Main parsing service
# ---------------------------------------------------------------------------

async def parse_document(
    content: bytes,
    content_type: str,
    source_url: str,
    evidence_ref: Optional[EvidenceReference] = None,
    chunk_size: int = 1000,
    chunk_overlap: int = 200,
) -> ParsedDocument:
    """Parse a single document and return structured content.

    Args:
        content: Raw document bytes.
        content_type: MIME content type.
        source_url: Original source URL.
        evidence_ref: Optional EvidenceReference for storage linkage.
        chunk_size: Target chunk size for RAG/extraction.
        chunk_overlap: Overlap between chunks.

    Returns:
        ParsedDocument with pages, chunks, and full provenance.
    """
    if not content:
        return ParsedDocument(
            source_url=source_url,
            content_type=content_type,
            extraction_method=ExtractionMethod.UNSUPPORTED,
            full_text="",
            error="Content must not be empty",
            document_type=DocumentType.UNKNOWN,
        )

    # Parse content based on type
    extraction_method, doc_type, pages = parse_content(
        content, content_type, source_url
    )

    # Build full text from pages
    # We now pass pages to the LLM structurer BEFORE chunking
    from app.services.llm import get_llm_service
    from app.modules.document_parsing.llm_structurer import structure_parsed_document
    
    # We reconstruct a temporary ParsedDocument to pass to the structurer
    temp_doc = ParsedDocument(
        source_url=source_url,
        content_type=content_type,
        extraction_method=extraction_method,
        document_type=doc_type,
        pages=pages,
        full_text="",
        chunks=[],
        total_pages=len(pages),
        total_chunks=0,
        content_length=0
    )
    
    try:
        llm_svc = get_llm_service()
        # The structurer updates temp_doc.pages and temp_doc.full_text in-place
        await structure_parsed_document(temp_doc, llm_svc)
        pages = temp_doc.pages
        full_text = temp_doc.full_text
    except Exception as e:
        logger.warning(f"Failed to apply LLM structuring to document: {e}")
        full_text = "\n\n".join(page.text for page in pages if page.text)

    # Extract storage references
    storage_key = evidence_ref.storage_key if evidence_ref else None
    document_id = evidence_ref.document_id if evidence_ref else None

    # Create chunks
    chunks = create_chunks(
        pages=pages,
        source_url=source_url,
        document_id=document_id,
        storage_key=storage_key,
        extraction_method=extraction_method,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )

    # Compute content hash
    content_hash = hashlib.sha256(full_text.encode("utf-8")).hexdigest() if full_text else None

    # Extract title from first page sections if available
    title = None
    if pages and pages[0].sections:
        title = pages[0].sections[0]

    return ParsedDocument(
        source_url=source_url,
        content_type=content_type,
        title=title,
        document_type=doc_type,
        extraction_method=extraction_method,
        pages=pages,
        chunks=chunks,
        full_text=full_text,
        total_pages=len(pages),
        total_chunks=len(chunks),
        content_length=len(full_text),
        content_hash=content_hash,
        storage_key=storage_key,
        document_id=document_id,
        metadata={
            "evidence_ref": evidence_ref.model_dump(mode="json") if evidence_ref else None,
            "chunk_size": chunk_size,
            "chunk_overlap": chunk_overlap,
        },
    )


async def parse_documents_batch(
    documents: List[Dict[str, Any]],
    chunk_size: int = 1000,
    chunk_overlap: int = 200,
) -> DocumentParsingResult:
    """Parse multiple documents and return aggregated results.

    Args:
        documents: List of document dicts with keys:
            - content: bytes
            - content_type: str
            - source_url: str
            - evidence_ref: Optional[EvidenceReference]
        chunk_size: Target chunk size for RAG/extraction.
        chunk_overlap: Overlap between chunks.

    Returns:
        DocumentParsingResult with all parsed documents.
    """
    if not documents:
        return DocumentParsingResult(
            status=ParsingStatus.COMPLETED,
            total_documents=0,
            successful_documents=0,
            failed_documents=0,
        )

    parsed_docs: List[ParsedDocument] = []
    successful = 0
    failed = 0

    for doc in documents:
        try:
            parsed = await parse_document(
                content=doc["content"],
                content_type=doc["content_type"],
                source_url=doc["source_url"],
                evidence_ref=doc.get("evidence_ref"),
                chunk_size=chunk_size,
                chunk_overlap=chunk_overlap,
            )
            parsed_docs.append(parsed)
            if parsed.error:
                failed += 1
            else:
                successful += 1
        except Exception as exc:
            logger.warning("Document parsing failed for %s: %s", doc.get("source_url", "unknown"), exc)
            parsed_docs.append(ParsedDocument(
                source_url=doc.get("source_url", "unknown"),
                content_type=doc.get("content_type", "application/octet-stream"),
                extraction_method=ExtractionMethod.UNSUPPORTED,
                full_text="",
                error=str(exc),
            ))
            failed += 1

    # Determine overall status
    if successful == len(documents):
        status = ParsingStatus.COMPLETED
    elif failed == len(documents):
        status = ParsingStatus.FAILED
    else:
        status = ParsingStatus.PARTIAL

    return DocumentParsingResult(
        status=status,
        documents=parsed_docs,
        total_documents=len(documents),
        successful_documents=successful,
        failed_documents=failed,
    )
