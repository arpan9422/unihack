"""Document Parsing data models and contracts.

All models are Pydantic v2 models for:
- JSON serialization
- Validation
- Checkpoint safety

Do NOT put SDK objects, clients, or runtime state into these models.
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class ParsingStatus(str, Enum):
    """Status of the Document Parsing pipeline stage."""
    PENDING = "pending"
    COMPLETED = "completed"
    FAILED = "failed"
    PARTIAL = "partial"


class ExtractionMethod(str, Enum):
    """Method used to extract text from the document."""
    TEXT_LAYER = "text_layer"        # PDF with embedded text
    HTML_PARSE = "html_parse"        # HTML/markdown parsing
    MARKDOWN_PARSE = "markdown_parse"  # Markdown parsing
    PLAIN_TEXT = "plain_text"        # Plain text passthrough
    OCR = "ocr"                      # OCR fallback (scanned PDFs)
    UNSUPPORTED = "unsupported"      # Unsupported content type


class DocumentType(str, Enum):
    """Type of document being parsed."""
    PDF = "pdf"
    HTML = "html"
    MARKDOWN = "markdown"
    PLAIN_TEXT = "plain_text"
    UNKNOWN = "unknown"


# ---------------------------------------------------------------------------
# Parsed Page Model
# ---------------------------------------------------------------------------

class ParsedPage(BaseModel):
    """A single page/section from a parsed document.

    Preserves page-level provenance for downstream extraction.
    """

    page_number: int = Field(
        ...,
        ge=1,
        description="Page number (1-based)",
    )
    text: str = Field(
        ...,
        description="Extracted text content",
    )
    sections: List[str] = Field(
        default_factory=list,
        description="Section headings on this page (if available)",
    )
    tables: List[str] = Field(
        default_factory=list,
        description="Extracted table content (if available)",
    )
    images: List[str] = Field(
        default_factory=list,
        description="Base64 encoded images from the page (if available)",
    )
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Additional page metadata",
    )


# ---------------------------------------------------------------------------
# Parsed Chunk Model
# ---------------------------------------------------------------------------

class ParsedChunk(BaseModel):
    """A chunk of parsed text with provenance.

    Chunks are used for downstream RAG/extraction and preserve
    enough information to trace back to the source document.
    """

    chunk_id: str = Field(
        ...,
        description="Deterministic chunk identifier",
    )
    text: str = Field(
        ...,
        description="Chunk text content",
    )
    page_number: Optional[int] = Field(
        None,
        ge=1,
        description="Source page number (1-based)",
    )
    section: Optional[str] = Field(
        None,
        description="Source section heading (if available)",
    )
    source_url: str = Field(
        ...,
        description="Original source URL",
    )
    document_id: Optional[str] = Field(
        None,
        description="Document identifier from storage",
    )
    storage_key: Optional[str] = Field(
        None,
        description="Storage key reference",
    )
    chunk_index: int = Field(
        ...,
        ge=0,
        description="Chunk position in document (0-based)",
    )
    total_chunks: int = Field(
        ...,
        ge=1,
        description="Total number of chunks in document",
    )
    extraction_method: ExtractionMethod = Field(
        ...,
        description="Method used to extract this text",
    )
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Additional chunk metadata",
    )


# ---------------------------------------------------------------------------
# Parsed Document Model
# ---------------------------------------------------------------------------

class ParsedDocument(BaseModel):
    """Result of parsing a document.

    Contains the full parsed content with page-level provenance
    and chunked text for downstream extraction/RAG.
    """

    source_url: str = Field(
        ...,
        description="Original source URL",
    )
    content_type: str = Field(
        ...,
        description="MIME content type",
    )
    title: Optional[str] = Field(
        None,
        description="Document title (if available)",
    )
    document_type: DocumentType = Field(
        DocumentType.UNKNOWN,
        description="Classified document type",
    )
    extraction_method: ExtractionMethod = Field(
        ...,
        description="Primary extraction method used",
    )
    pages: List[ParsedPage] = Field(
        default_factory=list,
        description="Parsed pages (1 per page for PDFs)",
    )
    chunks: List[ParsedChunk] = Field(
        default_factory=list,
        description="Text chunks for downstream RAG/extraction",
    )
    full_text: str = Field(
        ...,
        description="Complete extracted text (all pages concatenated)",
    )
    total_pages: int = Field(
        0,
        ge=0,
        description="Total number of pages",
    )
    total_chunks: int = Field(
        0,
        ge=0,
        description="Total number of chunks",
    )
    content_length: int = Field(
        0,
        ge=0,
        description="Total text length in characters",
    )
    content_hash: Optional[str] = Field(
        None,
        description="SHA-256 hash of the extracted text",
    )
    storage_key: Optional[str] = Field(
        None,
        description="Storage key reference",
    )
    document_id: Optional[str] = Field(
        None,
        description="Document identifier if assigned",
    )
    error: Optional[str] = Field(
        None,
        description="Error message if parsing failed",
    )
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Additional document metadata",
    )

    @field_validator("source_url")
    @classmethod
    def _validate_url(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("source_url must not be empty")
        v = v.strip()
        if not v.startswith(("http://", "https://")):
            raise ValueError("source_url must be an HTTP or HTTPS URL")
        return v


# ---------------------------------------------------------------------------
# Parsing Result Contract
# ---------------------------------------------------------------------------

class DocumentParsingResult(BaseModel):
    """Result contract for the Document Parsing pipeline stage.

    Aggregates results from parsing multiple documents.
    """

    status: ParsingStatus = Field(
        ParsingStatus.PENDING,
        description="Overall parsing status",
    )
    documents: List[ParsedDocument] = Field(
        default_factory=list,
        description="Parsed documents",
    )
    error: Optional[str] = Field(
        None,
        description="Error message if stage failed",
    )
    total_documents: int = Field(
        0,
        ge=0,
        description="Total documents attempted",
    )
    successful_documents: int = Field(
        0,
        ge=0,
        description="Documents successfully parsed",
    )
    failed_documents: int = Field(
        0,
        ge=0,
        description="Documents that failed parsing",
    )
