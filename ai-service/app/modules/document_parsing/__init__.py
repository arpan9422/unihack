"""Document Parsing module — parses raw evidence into structured content.

This module provides parsers for PDF, HTML, Markdown, and plain text documents.
All parsers are deterministic and preserve source location provenance.

Architecture::

    Raw evidence (bytes from StorageService)
        ↓
    Document Parsing Service
        ↓
    ParsedDocument (with pages, chunks, provenance)
        ↓
    Attribute Extraction / RAG (downstream)

Usage::

    from app.modules.document_parsing import parse_document, ParsedDocument

    parsed = await parse_document(
        content=pdf_bytes,
        content_type="application/pdf",
        source_url="https://example.com/doc.pdf",
    )
"""
from app.modules.document_parsing.chunking import create_chunks
from app.modules.document_parsing.models import (
    DocumentParsingResult,
    DocumentType,
    ExtractionMethod,
    ParsingStatus,
    ParsedChunk,
    ParsedDocument,
    ParsedPage,
)
from app.modules.document_parsing.ocr import (
    FakeOCREngine,
    OCREngine,
    OCRFailedError,
    OCRNotAvailableError,
    get_ocr_engine_or_none,
)
from app.modules.document_parsing.parsers import (
    detect_content_type_from_bytes,
    detect_document_type,
    parse_content,
    parse_html,
    parse_markdown,
    parse_pdf,
    parse_plain_text,
)
from app.modules.document_parsing.service import parse_document, parse_documents_batch

__all__ = [
    "DocumentParsingResult",
    "DocumentType",
    "ExtractionMethod",
    "FakeOCREngine",
    "OCRFailedError",
    "OCREngine",
    "OCRNotAvailableError",
    "ParsingStatus",
    "ParsedChunk",
    "ParsedDocument",
    "ParsedPage",
    "create_chunks",
    "detect_content_type_from_bytes",
    "detect_document_type",
    "get_ocr_engine_or_none",
    "parse_content",
    "parse_documents_batch",
    "parse_document",
    "parse_html",
    "parse_markdown",
    "parse_pdf",
    "parse_plain_text",
]
