"""Document parsers for different content types.

This module provides parsers for PDF, HTML, Markdown, and plain text.
All parsers are deterministic and preserve source location provenance.

This module does NOT:
- Call LLMs
- Call Ollama
- Perform web searches
- Call the web acquisition service directly
- Perform attribute extraction
- Perform embeddings
"""
from __future__ import annotations

import hashlib
import logging
import re
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

from app.modules.document_parsing.models import (
    DocumentType,
    ExtractionMethod,
    ParsedPage,
)
from app.modules.document_parsing.ocr import (
    FakeOCREngine,
    OCRNotAvailableError,
    OCREngine,
    get_ocr_engine_or_none,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Content type detection
# ---------------------------------------------------------------------------

def detect_document_type(content_type: str) -> DocumentType:
    """Detect document type from MIME content type.

    Args:
        content_type: MIME content type string.

    Returns:
        DocumentType classification.
    """
    ct = content_type.lower().split(";")[0].strip()
    mapping = {
        "application/pdf": DocumentType.PDF,
        "text/html": DocumentType.HTML,
        "application/xhtml+xml": DocumentType.HTML,
        "text/markdown": DocumentType.MARKDOWN,
        "text/x-markdown": DocumentType.MARKDOWN,
        "text/plain": DocumentType.PLAIN_TEXT,
        "text/text": DocumentType.PLAIN_TEXT,
    }
    return mapping.get(ct, DocumentType.UNKNOWN)


def detect_content_type_from_bytes(data: bytes) -> str:
    """Detect MIME content type from file header bytes.

    Args:
        data: File content bytes.

    Returns:
        Detected MIME content type.
    """
    if not data:
        return "application/octet-stream"

    # PDF header
    if data[:5] == b"%PDF-":
        return "application/pdf"

    # HTML header (check for common patterns)
    header_lower = data[:1024].decode("utf-8", errors="ignore").lower()
    if "<!doctype html" in header_lower or "<html" in header_lower:
        return "text/html"

    # Markdown detection (heuristic: common markdown patterns)
    header_text = data[:2048].decode("utf-8", errors="ignore")
    md_patterns = [
        r"^#\s+",  # Headers
        r"\[.*\]\(.*\)",  # Links
        r"^\s*[-*+]\s+",  # Lists
        r"^\d+\.\s+",  # Numbered lists
    ]
    for pattern in md_patterns:
        if re.search(pattern, header_text, re.MULTILINE):
            return "text/markdown"

    # Default to plain text
    return "text/plain"


# ---------------------------------------------------------------------------
# HTML Parser
# ---------------------------------------------------------------------------

def _strip_html_tags(html: str) -> str:
    """Strip HTML tags and extract text content.

    Args:
        html: HTML content.

    Returns:
        Extracted text content.
    """
    if not html:
        return ""

    # Remove script and style elements
    html = re.sub(r"<script[^>]*>.*?</script>", "", html, flags=re.DOTALL | re.IGNORECASE)
    html = re.sub(r"<style[^>]*>.*?</style>", "", html, flags=re.DOTALL | re.IGNORECASE)

    # Remove comments
    html = re.sub(r"<!--.*?-->", "", html, flags=re.DOTALL)

    # Extract text from common elements
    text_parts: List[str] = []

    # Extract headings
    for match in re.finditer(r"<h([1-6])[^>]*>(.*?)</h\1>", html, re.DOTALL | re.IGNORECASE):
        level = int(match.group(1))
        heading_text = re.sub(r"<[^>]+>", "", match.group(2)).strip()
        if heading_text:
            text_parts.append(f"{'#' * level} {heading_text}")

    # Extract paragraphs
    for match in re.finditer(r"<p[^>]*>(.*?)</p>", html, re.DOTALL | re.IGNORECASE):
        para_text = re.sub(r"<[^>]+>", "", match.group(1)).strip()
        if para_text:
            text_parts.append(para_text)

    # Extract list items
    for match in re.finditer(r"<li[^>]*>(.*?)</li>", html, re.DOTALL | re.IGNORECASE):
        item_text = re.sub(r"<[^>]+>", "", match.group(1)).strip()
        if item_text:
            text_parts.append(f"- {item_text}")

    # If no structured content found, extract all text
    if not text_parts:
        text = re.sub(r"<[^>]+>", " ", html)
        text = re.sub(r"\s+", " ", text).strip()
        return text

    return "\n\n".join(text_parts)


def _extract_sections_from_html(html: str) -> List[str]:
    """Extract section headings from HTML.

    Args:
        html: HTML content.

    Returns:
        List of section headings.
    """
    sections: List[str] = []
    for match in re.finditer(r"<h([1-6])[^>]*>(.*?)</h\1>", html, re.DOTALL | re.IGNORECASE):
        heading_text = re.sub(r"<[^>]+>", "", match.group(2)).strip()
        if heading_text:
            sections.append(heading_text)
    return sections


def parse_html(
    content: str,
    source_url: str,
) -> ParsedPage:
    """Parse HTML content into a ParsedPage.

    Args:
        content: HTML content string.
        source_url: Source URL of the document.

    Returns:
        ParsedPage with extracted text and sections.
    """
    if not content:
        return ParsedPage(
            page_number=1,
            text="",
            sections=[],
            metadata={"parse_method": "html_empty"},
        )

    text = _strip_html_tags(content)
    sections = _extract_sections_from_html(content)

    return ParsedPage(
        page_number=1,
        text=text,
        sections=sections,
        metadata={
            "parse_method": "html_parse",
            "source_url": source_url,
        },
    )


# ---------------------------------------------------------------------------
# Markdown Parser
# ---------------------------------------------------------------------------

def _extract_sections_from_markdown(markdown: str) -> List[str]:
    """Extract section headings from Markdown.

    Args:
        markdown: Markdown content.

    Returns:
        List of section headings.
    """
    sections: List[str] = []
    for match in re.finditer(r"^(#{1,6})\s+(.+)$", markdown, re.MULTILINE):
        heading_text = match.group(2).strip()
        if heading_text:
            sections.append(heading_text)
    return sections


def parse_markdown(
    content: str,
    source_url: str,
) -> ParsedPage:
    """Parse Markdown content into a ParsedPage.

    Args:
        content: Markdown content string.
        source_url: Source URL of the document.

    Returns:
        ParsedPage with extracted text and sections.
    """
    if not content:
        return ParsedPage(
            page_number=1,
            text="",
            sections=[],
            metadata={"parse_method": "markdown_empty"},
        )

    sections = _extract_sections_from_markdown(content)

    return ParsedPage(
        page_number=1,
        text=content,
        sections=sections,
        metadata={
            "parse_method": "markdown_parse",
            "source_url": source_url,
        },
    )


# ---------------------------------------------------------------------------
# Plain Text Parser
# ---------------------------------------------------------------------------

def parse_plain_text(
    content: str,
    source_url: str,
) -> ParsedPage:
    """Parse plain text content into a ParsedPage.

    Args:
        content: Plain text content string.
        source_url: Source URL of the document.

    Returns:
        ParsedPage with extracted text.
    """
    if not content:
        return ParsedPage(
            page_number=1,
            text="",
            sections=[],
            metadata={"parse_method": "plain_text_empty"},
        )

    return ParsedPage(
        page_number=1,
        text=content,
        sections=[],
        metadata={
            "parse_method": "plain_text",
            "source_url": source_url,
        },
    )


# ---------------------------------------------------------------------------
# PDF Parser (text layer extraction)
# ---------------------------------------------------------------------------

def _extract_text_from_pdf_bytes(data: bytes) -> List[Tuple[int, str, List[str]]]:
    """Extract text from PDF bytes using text layer.

    This is a simplified PDF parser that extracts embedded text.
    For complex PDFs with images/scans, OCR fallback would be needed.

    Args:
        data: PDF file bytes.

    Returns:
        List of (page_number, text, sections) tuples.
    """
    pages: List[Tuple[int, str, List[str]]] = []

    try:
        # Try to extract text using basic PDF parsing
        # This works for PDFs with embedded text layers
        text = data.decode("utf-8", errors="ignore")

        # Extract text between stream markers (basic PDF structure)
        page_texts: List[str] = []
        current_text = []

        # Simple extraction: look for text blocks
        in_text = False
        for line in text.split("\n"):
            if "BT" in line and "ET" in line:
                # Text block on single line
                match = re.search(r"BT\s*(.*?)\s*ET", line)
                if match:
                    text_content = re.sub(r"\((.*?)\)", r"\1", match.group(1))
                    text_content = re.sub(r"T[fd]\s*[\d\.\-]+\s*", "", text_content)
                    if text_content.strip():
                        current_text.append(text_content.strip())
            elif line.strip() == "BT":
                in_text = True
            elif line.strip() == "ET":
                in_text = False
                if current_text:
                    page_texts.append(" ".join(current_text))
                    current_text = []
            elif in_text:
                # Extract text from parentheses
                matches = re.findall(r"\((.*?)\)", line)
                for m in matches:
                    if m.strip():
                        current_text.append(m.strip())

        # If we couldn't extract structured text, try a simpler approach
        if not page_texts:
            # Extract any readable text
            readable = re.findall(r"[^\x00-\x1f\x7f-\xff]{3,}", text)
            if readable:
                page_texts = [" ".join(readable[:100])]  # Limit to avoid huge blocks

        # Convert to pages
        for i, page_text in enumerate(page_texts):
            if page_text.strip():
                sections = _extract_sections_from_text(page_text)
                pages.append((i + 1, page_text.strip(), sections))

    except Exception as exc:
        logger.warning("PDF text extraction failed: %s", exc)

    return pages


def _extract_sections_from_text(text: str) -> List[str]:
    """Extract section headings from text using heuristics.

    Args:
        text: Text content.

    Returns:
        List of section headings.
    """
    sections: List[str] = []
    lines = text.split("\n")

    for line in lines:
        line = line.strip()
        if not line:
            continue

        # Heuristic: short lines that look like headings
        if len(line) < 100 and (
            line.isupper() or
            line.endswith(":") or
            re.match(r"^[A-Z][a-z]", line)
        ):
            # Check if it's likely a heading (not a sentence)
            if not line.endswith(".") and " " in line:
                sections.append(line)

    return sections


def _ocr_pdf_pages(
    data: bytes,
    source_url: str,
    ocr_engine: Optional[OCREngine] = None,
) -> Tuple[ExtractionMethod, List[ParsedPage]]:
    """Perform OCR on PDF pages when text layer extraction fails.

    This function attempts to use an OCR engine to extract text from
    scanned PDFs or PDFs with insufficient text content.

    Args:
        data: PDF file bytes.
        source_url: Source URL of the document.
        ocr_engine: Optional OCR engine instance.

    Returns:
        Tuple of (extraction_method, list_of_pages).
    """
    if ocr_engine is None:
        ocr_engine = get_ocr_engine_or_none()

    if ocr_engine is None or not ocr_engine.is_available():
        logger.warning("OCR not available for PDF: %s", source_url)
        return ExtractionMethod.UNSUPPORTED, []

    # For now, we cannot convert PDF to images without additional dependencies
    # (like PyMuPDF or pdf2image). The OCR engine expects image bytes.
    # When PyMuPDF is added later, this function will:
    # 1. Convert each PDF page to an image
    # 2. Pass each image to the OCR engine
    # 3. Return the OCR results as ParsedPages

    # TODO: Implement when PyMuPDF is available
    # for page_num in range(num_pages):
    #     image = pdf_page_to_image(data, page_num)
    #     text, confidence = ocr_engine.ocr_page(image, page_num + 1)
    #     pages.append(...)

    logger.info(
        "OCR fallback requires PyMuPDF for PDF-to-image conversion: %s",
        source_url,
    )
    return ExtractionMethod.UNSUPPORTED, []


def parse_pdf(
    data: bytes,
    source_url: str,
    ocr_engine: Optional[OCREngine] = None,
) -> Tuple[ExtractionMethod, List[ParsedPage]]:
    """Parse PDF content into ParsedPages using pdfplumber and PyMuPDF."""
    if not data:
        return ExtractionMethod.UNSUPPORTED, []

    pages: List[ParsedPage] = []
    
    try:
        import pdfplumber
        import fitz
        import io
        import base64
    except ImportError as e:
        logger.error(f"pdfplumber or fitz (PyMuPDF) is not installed. Advanced PDF parsing unavailable. Error: {e}")
        return ExtractionMethod.UNSUPPORTED, []

    try:
        pdf_file = io.BytesIO(data)
        doc_plumber = pdfplumber.open(pdf_file)
        doc_fitz = fitz.open("pdf", data)
        
        num_pages = len(doc_plumber.pages)
        for i in range(num_pages):
            page_plumber = doc_plumber.pages[i]
            page_fitz = doc_fitz[i]
            
            # Extract text
            text = page_plumber.extract_text() or ""
            
            # Extract tables
            tables = []
            extracted_tables = page_plumber.extract_tables()
            for t in extracted_tables:
                if t:
                    table_str = "\n".join([" | ".join([str(c) if c is not None else "" for c in row]) for row in t])
                    tables.append(table_str)
            
            # Extract images
            images = []
            for img_info in page_fitz.get_images(full=True):
                xref = img_info[0]
                base_image = doc_fitz.extract_image(xref)
                if base_image:
                    image_bytes = base_image["image"]
                    ext = base_image["ext"]
                    b64 = base64.b64encode(image_bytes).decode('ascii')
                    images.append(f"data:image/{ext};base64,{b64}")

            pages.append(
                ParsedPage(
                    page_number=i + 1,
                    text=text,
                    sections=[],
                    tables=tables,
                    images=images,
                    metadata={
                        "parse_method": "pdfplumber_pymupdf",
                        "source_url": source_url,
                    }
                )
            )
            
        doc_plumber.close()
        doc_fitz.close()
        
    except Exception as e:
        logger.error(f"Failed to parse PDF with pdfplumber/fitz: {e}")

    if pages:
        return ExtractionMethod.TEXT_LAYER, pages

    # Fallback to OCR if we got zero text from the PDF but OCR is available
    if ocr_engine:
        return _ocr_pdf_pages(data, source_url, ocr_engine)

    return ExtractionMethod.UNSUPPORTED, []


# ---------------------------------------------------------------------------
# Main parse function
# ---------------------------------------------------------------------------

def parse_content(
    data: bytes,
    content_type: str,
    source_url: str,
) -> Tuple[ExtractionMethod, DocumentType, List[ParsedPage]]:
    """Parse content based on its type.

    Args:
        data: Raw content bytes.
        content_type: MIME content type.
        source_url: Source URL of the document.

    Returns:
        Tuple of (extraction_method, document_type, list_of_pages).
    """
    doc_type = detect_document_type(content_type)

    if doc_type == DocumentType.PDF:
        method, pages = parse_pdf(data, source_url)
        return method, doc_type, pages

    # For text-based formats, decode to string
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        try:
            text = data.decode("latin-1")
        except Exception:
            return ExtractionMethod.UNSUPPORTED, doc_type, []

    if doc_type == DocumentType.HTML:
        page = parse_html(text, source_url)
        return ExtractionMethod.HTML_PARSE, doc_type, [page]

    if doc_type == DocumentType.MARKDOWN:
        page = parse_markdown(text, source_url)
        return ExtractionMethod.MARKDOWN_PARSE, doc_type, [page]

    if doc_type == DocumentType.PLAIN_TEXT:
        page = parse_plain_text(text, source_url)
        return ExtractionMethod.PLAIN_TEXT, doc_type, [page]

    return ExtractionMethod.UNSUPPORTED, doc_type, []
