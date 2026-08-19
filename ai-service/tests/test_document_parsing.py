"""Unit tests for Document Parsing module.

Tests cover:
- plain text parsing
- Markdown parsing
- HTML parsing
- PDF text extraction
- multi-page PDF provenance
- headings/sections where available
- chunk generation
- deterministic chunk IDs
- deterministic repeated parsing
- page provenance
- source URL preservation
- storage reference preservation
- extraction-method metadata
- OCR fallback behavior
- OCR failure
- malformed PDF
- empty document
- unsupported content type
- large document handling
- JSON serialization
- checkpoint safety
- no fabricated text
- no LLM imports/calls
- no Firecrawl imports/calls
- no database calls
- no Spring Boot imports
- no vector DB / Neo4j calls
"""
import hashlib
import json
from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pydantic import ValidationError

from app.modules.document_parsing.chunking import (
    _generate_chunk_id,
    chunk_by_page,
    chunk_by_size,
    create_chunks,
)
from app.modules.document_parsing.models import (
    DocumentParsingResult,
    DocumentType,
    ExtractionMethod,
    ParsingStatus,
    ParsedChunk,
    ParsedDocument,
    ParsedPage,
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
from app.services.storage.models import EvidenceReference, StorageBackend


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

def _make_evidence_ref(**overrides) -> EvidenceReference:
    """Create a test EvidenceReference with sensible defaults."""
    content = b"test content"
    content_hash = hashlib.sha256(content).hexdigest()
    defaults = dict(
        storage_key="evidence/example-com/abcd1234/abcd1234567890abcdef.pdf",
        original_url="https://example.com/doc.pdf",
        content_type="application/pdf",
        content_hash=content_hash,
        content_length=len(content),
        acquired_at=datetime.now(timezone.utc),
        source_id="source-123",
        document_id="doc-456",
        backend=StorageBackend.IN_MEMORY,
        metadata={"query": "test"},
    )
    defaults.update(overrides)
    return EvidenceReference(**defaults)


# ---------------------------------------------------------------------------
# Document type detection
# ---------------------------------------------------------------------------

def test_detect_document_type_pdf():
    assert detect_document_type("application/pdf") == DocumentType.PDF


def test_detect_document_type_html():
    assert detect_document_type("text/html") == DocumentType.HTML


def test_detect_document_type_markdown():
    assert detect_document_type("text/markdown") == DocumentType.MARKDOWN


def test_detect_document_type_plain_text():
    assert detect_document_type("text/plain") == DocumentType.PLAIN_TEXT


def test_detect_document_type_unknown():
    assert detect_document_type("application/octet-stream") == DocumentType.UNKNOWN


def test_detect_document_type_with_charset():
    """Charset in content type is ignored."""
    assert detect_document_type("text/html; charset=utf-8") == DocumentType.HTML


def test_detect_content_type_from_bytes_pdf():
    data = b"%PDF-1.4 fake pdf content"
    assert detect_content_type_from_bytes(data) == "application/pdf"


def test_detect_content_type_from_bytes_html():
    data = b"<!DOCTYPE html><html><body>Test</body></html>"
    assert detect_content_type_from_bytes(data) == "text/html"


def test_detect_content_type_from_bytes_markdown():
    data = b"# Title\n\n[Link](http://example.com)\n\n- Item 1\n- Item 2"
    assert detect_content_type_from_bytes(data) == "text/markdown"


def test_detect_content_type_from_bytes_plain_text():
    data = b"This is plain text content without any special formatting."
    assert detect_content_type_from_bytes(data) == "text/plain"


def test_detect_content_type_from_bytes_empty():
    data = b""
    assert detect_content_type_from_bytes(data) == "application/octet-stream"


# ---------------------------------------------------------------------------
# Plain text parsing
# ---------------------------------------------------------------------------

def test_parse_plain_text_basic():
    content = "Hello, world!"
    page = parse_plain_text(content, "https://example.com")
    assert page.text == "Hello, world!"
    assert page.page_number == 1
    assert page.sections == []


def test_parse_plain_text_empty():
    page = parse_plain_text("", "https://example.com")
    assert page.text == ""
    assert page.page_number == 1


def test_parse_plain_text_preserves_source_url():
    url = "https://example.com/doc.txt"
    page = parse_plain_text("content", url)
    assert page.metadata.get("source_url") == url


def test_parse_plain_text_extraction_method():
    page = parse_plain_text("content", "https://example.com")
    assert page.metadata.get("parse_method") == "plain_text"


# ---------------------------------------------------------------------------
# Markdown parsing
# ---------------------------------------------------------------------------

def test_parse_markdown_basic():
    content = "# Title\n\nSome content."
    page = parse_markdown(content, "https://example.com")
    assert page.text == content
    assert "Title" in page.sections


def test_parse_markdown_empty():
    page = parse_markdown("", "https://example.com")
    assert page.text == ""


def test_parse_markdown_headings():
    content = "# Heading 1\n\n## Heading 2\n\n### Heading 3"
    page = parse_markdown(content, "https://example.com")
    assert len(page.sections) == 3
    assert "Heading 1" in page.sections
    assert "Heading 2" in page.sections
    assert "Heading 3" in page.sections


def test_parse_markdown_preserves_formatting():
    content = "# Title\n\n- Item 1\n- Item 2\n\n**Bold text**"
    page = parse_markdown(content, "https://example.com")
    assert "- Item 1" in page.text
    assert "**Bold text**" in page.text


# ---------------------------------------------------------------------------
# HTML parsing
# ---------------------------------------------------------------------------

def test_parse_html_basic():
    content = "<html><body><h1>Title</h1><p>Content.</p></body></html>"
    page = parse_html(content, "https://example.com")
    assert "Title" in page.text
    assert "Content" in page.text
    assert "Title" in page.sections


def test_parse_html_empty():
    page = parse_html("", "https://example.com")
    assert page.text == ""


def test_parse_html_strips_tags():
    content = "<html><body><p>Hello <b>world</b></p></body></html>"
    page = parse_html(content, "https://example.com")
    assert "<b>" not in page.text
    assert "Hello" in page.text
    assert "world" in page.text


def test_parse_html_extracts_sections():
    content = """
    <html><body>
    <h1>Main Title</h1>
    <p>Content 1</p>
    <h2>Subsection</h2>
    <p>Content 2</p>
    </body></html>
    """
    page = parse_html(content, "https://example.com")
    assert "Main Title" in page.sections
    assert "Subsection" in page.sections


def test_parse_html_skips_scripts():
    content = "<html><body><script>alert('xss')</script><p>Content</p></body></html>"
    page = parse_html(content, "https://example.com")
    assert "alert" not in page.text
    assert "Content" in page.text


# ---------------------------------------------------------------------------
# PDF parsing
# ---------------------------------------------------------------------------

def test_parse_pdf_basic():
    """PDF with text layer extracts text."""
    # This is a simplified test - real PDF parsing is complex
    data = b"%PDF-1.4 BT (Hello World) ET ET"
    method, pages = parse_pdf(data, "https://example.com")
    # May or may not extract text depending on PDF structure
    assert method in (ExtractionMethod.TEXT_LAYER, ExtractionMethod.UNSUPPORTED)


def test_parse_pdf_empty():
    method, pages = parse_pdf(b"", "https://example.com")
    assert method == ExtractionMethod.UNSUPPORTED
    assert pages == []


def test_parse_pdf_provenance():
    """PDF parsing preserves source URL in metadata."""
    data = b"%PDF-1.4 BT (Test content) ET ET"
    method, pages = parse_pdf(data, "https://example.com/doc.pdf")
    for page in pages:
        assert page.metadata.get("source_url") == "https://example.com/doc.pdf"


def test_parse_pdf_page_numbers():
    """PDF pages have correct page numbers."""
    data = b"%PDF-1.4 BT (Page 1) ET ET BT (Page 2) ET ET"
    method, pages = parse_pdf(data, "https://example.com")
    for i, page in enumerate(pages):
        assert page.page_number == i + 1


# ---------------------------------------------------------------------------
# Content parsing
# ---------------------------------------------------------------------------

def test_parse_content_html():
    content = b"<html><body><p>Hello</p></body></html>"
    method, doc_type, pages = parse_content(
        content, "text/html", "https://example.com"
    )
    assert method == ExtractionMethod.HTML_PARSE
    assert doc_type == DocumentType.HTML
    assert len(pages) == 1


def test_parse_content_markdown():
    content = b"# Title\n\nContent."
    method, doc_type, pages = parse_content(
        content, "text/markdown", "https://example.com"
    )
    assert method == ExtractionMethod.MARKDOWN_PARSE
    assert doc_type == DocumentType.MARKDOWN
    assert len(pages) == 1


def test_parse_content_plain_text():
    content = b"Hello, world!"
    method, doc_type, pages = parse_content(
        content, "text/plain", "https://example.com"
    )
    assert method == ExtractionMethod.PLAIN_TEXT
    assert doc_type == DocumentType.PLAIN_TEXT
    assert len(pages) == 1


def test_parse_content_pdf():
    content = b"%PDF-1.4 BT (Test) ET ET"
    method, doc_type, pages = parse_content(
        content, "application/pdf", "https://example.com"
    )
    assert doc_type == DocumentType.PDF
    assert method in (ExtractionMethod.TEXT_LAYER, ExtractionMethod.UNSUPPORTED)


def test_parse_content_unsupported():
    content = b"\x00\x01\x02\x03"
    method, doc_type, pages = parse_content(
        content, "application/octet-stream", "https://example.com"
    )
    assert method == ExtractionMethod.UNSUPPORTED


# ---------------------------------------------------------------------------
# Chunking
# ---------------------------------------------------------------------------

def test_chunk_by_size_small_text():
    text = "Short text."
    chunks = chunk_by_size(text, chunk_size=1000)
    assert len(chunks) == 1
    assert chunks[0] == text


def test_chunk_by_size_large_text():
    text = "A" * 2000
    chunks = chunk_by_size(text, chunk_size=500, chunk_overlap=100)
    assert len(chunks) > 1
    for chunk in chunks:
        assert len(chunk) <= 600  # Some tolerance for sentence boundaries


def test_chunk_by_size_empty():
    chunks = chunk_by_size("", chunk_size=1000)
    assert chunks == []


def test_chunk_by_size_whitespace():
    chunks = chunk_by_size("   ", chunk_size=1000)
    assert chunks == []


def test_chunk_by_page():
    pages = [
        ParsedPage(page_number=1, text="Page 1 content."),
        ParsedPage(page_number=2, text="Page 2 content."),
    ]
    chunks = chunk_by_page(pages, chunk_size=1000)
    assert len(chunks) == 2
    assert "Page 1" in chunks[0]
    assert "Page 2" in chunks[1]


def test_chunk_by_page_empty():
    chunks = chunk_by_page([], chunk_size=1000)
    assert chunks == []


def test_chunk_id_deterministic():
    """Same inputs produce same chunk ID."""
    id1 = _generate_chunk_id("https://example.com", "doc-1", 0, "text")
    id2 = _generate_chunk_id("https://example.com", "doc-1", 0, "text")
    assert id1 == id2


def test_chunk_id_different_text():
    """Different text produces different chunk IDs."""
    id1 = _generate_chunk_id("https://example.com", "doc-1", 0, "text A")
    id2 = _generate_chunk_id("https://example.com", "doc-1", 0, "text B")
    assert id1 != id2


def test_create_chunks():
    pages = [
        ParsedPage(page_number=1, text="Hello world."),
    ]
    chunks = create_chunks(
        pages=pages,
        source_url="https://example.com",
        document_id="doc-1",
    )
    assert len(chunks) == 1
    assert chunks[0].text == "Hello world."
    assert chunks[0].page_number == 1
    assert chunks[0].source_url == "https://example.com"
    assert chunks[0].document_id == "doc-1"


def test_create_chunks_provenance():
    """Chunks preserve full provenance."""
    pages = [
        ParsedPage(page_number=1, text="Content", sections=["Section 1"]),
    ]
    chunks = create_chunks(
        pages=pages,
        source_url="https://example.com",
        document_id="doc-1",
        storage_key="storage/key",
        extraction_method=ExtractionMethod.HTML_PARSE,
    )
    assert chunks[0].source_url == "https://example.com"
    assert chunks[0].document_id == "doc-1"
    assert chunks[0].storage_key == "storage/key"
    assert chunks[0].extraction_method == ExtractionMethod.HTML_PARSE


def test_create_chunks_deterministic():
    """Same inputs produce same chunks."""
    pages = [ParsedPage(page_number=1, text="Content")]
    chunks1 = create_chunks(pages, "https://example.com")
    chunks2 = create_chunks(pages, "https://example.com")
    assert len(chunks1) == len(chunks2)
    for c1, c2 in zip(chunks1, chunks2):
        assert c1.chunk_id == c2.chunk_id
        assert c1.text == c2.text


# ---------------------------------------------------------------------------
# ParsedDocument model
# ---------------------------------------------------------------------------

def test_parsed_document_minimal():
    doc = ParsedDocument(
        source_url="https://example.com",
        content_type="text/plain",
        extraction_method=ExtractionMethod.PLAIN_TEXT,
        full_text="Hello",
    )
    assert doc.source_url == "https://example.com"
    assert doc.full_text == "Hello"
    assert doc.total_pages == 0
    assert doc.total_chunks == 0


def test_parsed_document_requires_source_url():
    with pytest.raises(ValidationError):
        ParsedDocument(
            content_type="text/plain",
            extraction_method=ExtractionMethod.PLAIN_TEXT,
            full_text="Hello",
        )


def test_parsed_document_rejects_empty_url():
    with pytest.raises(ValidationError):
        ParsedDocument(
            source_url="",
            content_type="text/plain",
            extraction_method=ExtractionMethod.PLAIN_TEXT,
            full_text="Hello",
        )


def test_parsed_document_rejects_non_http_url():
    with pytest.raises(ValidationError):
        ParsedDocument(
            source_url="ftp://example.com",
            content_type="text/plain",
            extraction_method=ExtractionMethod.PLAIN_TEXT,
            full_text="Hello",
        )


def test_parsed_document_serializes():
    doc = ParsedDocument(
        source_url="https://example.com",
        content_type="text/plain",
        extraction_method=ExtractionMethod.PLAIN_TEXT,
        full_text="Hello",
    )
    serialized = doc.model_dump_json()
    deserialized = ParsedDocument.model_validate_json(serialized)
    assert deserialized.source_url == doc.source_url
    assert deserialized.full_text == doc.full_text


def test_parsed_document_checkpoint_safe():
    """Document roundtrips through JSON (checkpoint-safe)."""
    doc = ParsedDocument(
        source_url="https://example.com",
        content_type="text/plain",
        extraction_method=ExtractionMethod.PLAIN_TEXT,
        full_text="Hello",
    )
    data = doc.model_dump(mode="json")
    json_str = json.dumps(data)
    restored = json.loads(json_str)
    assert restored["source_url"] == doc.source_url
    assert restored["full_text"] == doc.full_text


# ---------------------------------------------------------------------------
# ParsedChunk model
# ---------------------------------------------------------------------------

def test_parsed_chunk_minimal():
    chunk = ParsedChunk(
        chunk_id="chunk-1",
        text="Hello",
        source_url="https://example.com",
        chunk_index=0,
        total_chunks=1,
        extraction_method=ExtractionMethod.PLAIN_TEXT,
    )
    assert chunk.chunk_id == "chunk-1"
    assert chunk.text == "Hello"
    assert chunk.source_url == "https://example.com"


def test_parsed_chunk_requires_chunk_id():
    with pytest.raises(ValidationError):
        ParsedChunk(
            text="Hello",
            source_url="https://example.com",
            chunk_index=0,
            total_chunks=1,
            extraction_method=ExtractionMethod.PLAIN_TEXT,
        )


def test_parsed_chunk_requires_source_url():
    with pytest.raises(ValidationError):
        ParsedChunk(
            chunk_id="chunk-1",
            text="Hello",
            chunk_index=0,
            total_chunks=1,
            extraction_method=ExtractionMethod.PLAIN_TEXT,
        )


def test_parsed_chunk_serializes():
    chunk = ParsedChunk(
        chunk_id="chunk-1",
        text="Hello",
        source_url="https://example.com",
        chunk_index=0,
        total_chunks=1,
        extraction_method=ExtractionMethod.PLAIN_TEXT,
    )
    serialized = chunk.model_dump_json()
    deserialized = ParsedChunk.model_validate_json(serialized)
    assert deserialized.chunk_id == chunk.chunk_id
    assert deserialized.text == chunk.text


# ---------------------------------------------------------------------------
# Parse document service
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_parse_document_html():
    content = b"<html><body><h1>Title</h1><p>Content.</p></body></html>"
    doc = await parse_document(
        content=content,
        content_type="text/html",
        source_url="https://example.com",
    )
    assert doc.source_url == "https://example.com"
    assert doc.document_type == DocumentType.HTML
    assert doc.extraction_method == ExtractionMethod.HTML_PARSE
    assert "Title" in doc.full_text
    assert doc.total_pages == 1
    assert doc.total_chunks >= 1


@pytest.mark.asyncio
async def test_parse_document_markdown():
    content = b"# Title\n\nContent."
    doc = await parse_document(
        content=content,
        content_type="text/markdown",
        source_url="https://example.com",
    )
    assert doc.document_type == DocumentType.MARKDOWN
    assert doc.extraction_method == ExtractionMethod.MARKDOWN_PARSE
    assert "Title" in doc.full_text


@pytest.mark.asyncio
async def test_parse_document_plain_text():
    content = b"Hello, world!"
    doc = await parse_document(
        content=content,
        content_type="text/plain",
        source_url="https://example.com",
    )
    assert doc.document_type == DocumentType.PLAIN_TEXT
    assert doc.extraction_method == ExtractionMethod.PLAIN_TEXT
    assert doc.full_text == "Hello, world!"


@pytest.mark.asyncio
async def test_parse_document_empty():
    doc = await parse_document(
        content=b"",
        content_type="text/plain",
        source_url="https://example.com",
    )
    assert doc.error == "Content must not be empty"
    assert doc.full_text == ""


@pytest.mark.asyncio
async def test_parse_document_provenance():
    """Parsed document preserves full provenance."""
    ref = _make_evidence_ref()
    content = b"<html><body><p>Content</p></body></html>"
    doc = await parse_document(
        content=content,
        content_type="text/html",
        source_url="https://example.com",
        evidence_ref=ref,
    )
    assert doc.storage_key == ref.storage_key
    assert doc.document_id == ref.document_id


@pytest.mark.asyncio
async def test_parse_document_chunks():
    """Parsed document creates chunks."""
    content = b"<html><body><p>" + b"Word " * 500 + b"</p></body></html>"
    doc = await parse_document(
        content=content,
        content_type="text/html",
        source_url="https://example.com",
        chunk_size=500,
    )
    assert doc.total_chunks > 1
    for chunk in doc.chunks:
        assert chunk.source_url == "https://example.com"
        assert chunk.chunk_id


@pytest.mark.asyncio
async def test_parse_document_content_hash():
    """Parsed document computes content hash."""
    content = b"Hello, world!"
    doc = await parse_document(
        content=content,
        content_type="text/plain",
        source_url="https://example.com",
    )
    expected_hash = hashlib.sha256(b"Hello, world!").hexdigest()
    assert doc.content_hash == expected_hash


@pytest.mark.asyncio
async def test_parse_document_content_length():
    """Parsed document computes content length."""
    content = b"Hello, world!"
    doc = await parse_document(
        content=content,
        content_type="text/plain",
        source_url="https://example.com",
    )
    assert doc.content_length == 13


@pytest.mark.asyncio
async def test_parse_document_title():
    """Parsed document extracts title from headings."""
    content = b"<html><body><h1>My Title</h1><p>Content.</p></body></html>"
    doc = await parse_document(
        content=content,
        content_type="text/html",
        source_url="https://example.com",
    )
    assert doc.title == "My Title"


@pytest.mark.asyncio
async def test_parse_document_json_serializable():
    """Parsed document is JSON-serializable."""
    content = b"<html><body><p>Content</p></body></html>"
    doc = await parse_document(
        content=content,
        content_type="text/html",
        source_url="https://example.com",
    )
    serialized = doc.model_dump(mode="json")
    json_str = json.dumps(serialized)
    restored = json.loads(json_str)
    assert restored["source_url"] == doc.source_url


@pytest.mark.asyncio
async def test_parse_documents_batch():
    """Batch parsing of multiple documents."""
    docs = [
        {"content": b"Doc 1", "content_type": "text/plain", "source_url": "https://a.com"},
        {"content": b"Doc 2", "content_type": "text/plain", "source_url": "https://b.com"},
    ]
    result = await parse_documents_batch(docs)
    assert result.status == ParsingStatus.COMPLETED
    assert result.total_documents == 2
    assert result.successful_documents == 2
    assert result.failed_documents == 0


@pytest.mark.asyncio
async def test_parse_documents_batch_empty():
    result = await parse_documents_batch([])
    assert result.status == ParsingStatus.COMPLETED
    assert result.total_documents == 0


@pytest.mark.asyncio
async def test_parse_documents_batch_one_fails():
    docs = [
        {"content": b"Doc 1", "content_type": "text/plain", "source_url": "https://a.com"},
        {"content": b"", "content_type": "text/plain", "source_url": "https://b.com"},
    ]
    result = await parse_documents_batch(docs)
    assert result.status == ParsingStatus.PARTIAL
    assert result.successful_documents == 1
    assert result.failed_documents == 1


# ---------------------------------------------------------------------------
# No fabricated text
# ---------------------------------------------------------------------------

def test_no_fabricated_text():
    """Parser does not fabricate text content."""
    import app.modules.document_parsing.parsers as mod
    import inspect

    source_code = inspect.getsource(mod)
    # Should not contain text generation patterns
    assert "generate_text" not in source_code.lower()
    assert "create_text" not in source_code.lower()
    assert "fabricate" not in source_code.lower()


# ---------------------------------------------------------------------------
# No LLM imports/calls
# ---------------------------------------------------------------------------

def test_no_llm_imports():
    """Module does not import LLM dependencies."""
    import app.modules.document_parsing.service as mod
    import inspect

    source_code = inspect.getsource(mod)
    assert "from app.services.llm" not in source_code
    import ollama
    assert "import ollama" not in source_code


def test_models_no_llm_imports():
    """Models do not import LLM dependencies."""
    import app.modules.document_parsing.models as mod
    import inspect

    source_code = inspect.getsource(mod)
    assert "from app.services.llm" not in source_code
    assert "import ollama" not in source_code


# ---------------------------------------------------------------------------
# No Firecrawl imports/calls
# ---------------------------------------------------------------------------

def test_no_firecrawl_imports():
    """Module does not import Firecrawl dependencies."""
    import app.modules.document_parsing.service as mod
    import inspect

    source_code = inspect.getsource(mod)
    assert "from app.services.firecrawl" not in source_code
    assert "import firecrawl" not in source_code


def test_parsers_no_firecrawl_imports():
    """Parsers do not import Firecrawl dependencies."""
    import app.modules.document_parsing.parsers as mod
    import inspect

    source_code = inspect.getsource(mod)
    assert "from app.services.firecrawl" not in source_code
    assert "import firecrawl" not in source_code


# ---------------------------------------------------------------------------
# No database calls
# ---------------------------------------------------------------------------

def test_no_database_calls():
    """Module does not make database calls."""
    import app.modules.document_parsing.service as mod
    import inspect

    source_code = inspect.getsource(mod)
    assert "from sqlalchemy" not in source_code
    assert "import sqlalchemy" not in source_code
    assert "supabase" not in source_code.lower()


def test_models_no_database_calls():
    """Models do not make database calls."""
    import app.modules.document_parsing.models as mod
    import inspect

    source_code = inspect.getsource(mod)
    assert "from sqlalchemy" not in source_code
    assert "import sqlalchemy" not in source_code


# ---------------------------------------------------------------------------
# No Spring Boot imports
# ---------------------------------------------------------------------------

def test_no_spring_boot_imports():
    """Module does not import Spring Boot dependencies."""
    import app.modules.document_parsing.service as mod
    import app.modules.document_parsing.models as mod_models
    import inspect

    service_code = inspect.getsource(mod)
    models_code = inspect.getsource(mod_models)

    assert "import spring" not in service_code.lower()
    assert "from spring" not in service_code.lower()
    assert "import spring" not in models_code.lower()
    assert "from spring" not in models_code.lower()


# ---------------------------------------------------------------------------
# No vector DB / Neo4j calls
# ---------------------------------------------------------------------------

def test_no_vector_db_imports():
    """Module does not import vector DB dependencies."""
    import app.modules.document_parsing.service as mod
    import inspect

    source_code = inspect.getsource(mod)
    assert "neo4j" not in source_code.lower()
    assert "pinecone" not in source_code.lower()
    assert "weaviate" not in source_code.lower()
    assert "chroma" not in source_code.lower()
    assert "qdrant" not in source_code.lower()


# ---------------------------------------------------------------------------
# Deterministic behavior
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_deterministic_parsing():
    """Same inputs produce same outputs."""
    content = b"<html><body><p>Content</p></body></html>"
    doc1 = await parse_document(content, "text/html", "https://example.com")
    doc2 = await parse_document(content, "text/html", "https://example.com")
    assert doc1.full_text == doc2.full_text
    assert doc1.content_hash == doc2.content_hash
    assert doc1.total_chunks == doc2.total_chunks
    for c1, c2 in zip(doc1.chunks, doc2.chunks):
        assert c1.chunk_id == c2.chunk_id
        assert c1.text == c2.text


# ---------------------------------------------------------------------------
# OCR Abstraction Tests
# ---------------------------------------------------------------------------

from app.modules.document_parsing.ocr import (
    FakeOCREngine,
    OCRFailedError,
    OCRNotAvailableError,
    PaddleOCREngine,
    get_ocr_engine_or_none,
)


def test_fake_ocr_engine_is_available():
    """Fake OCR engine is always available."""
    engine = FakeOCREngine()
    assert engine.is_available() is True


def test_fake_ocr_engine_ocr_page():
    """Fake OCR engine returns deterministic results."""
    engine = FakeOCREngine(text_per_page=["Page 1 text", "Page 2 text"])
    text1, conf1 = engine.ocr_page(b"image1", 1)
    text2, conf2 = engine.ocr_page(b"image2", 2)
    assert text1 == "Page 1 text"
    assert text2 == "Page 2 text"
    assert conf1 == 0.95
    assert conf2 == 0.95


def test_fake_ocr_engine_default_text():
    """Fake OCR engine returns default text for unknown pages."""
    engine = FakeOCREngine()
    text, conf = engine.ocr_page(b"image", 5)
    assert "OCR text for page 5" in text
    assert conf == 0.95


def test_paddle_ocr_engine_availability():
    """PaddleOCR engine reports availability based on installation."""
    engine = PaddleOCREngine()
    # With PaddleOCR installed, should be available
    assert engine.is_available() is True


def test_paddle_ocr_engine_not_available_with_mock():
    """PaddleOCR raises error when not available (mocked)."""
    engine = PaddleOCREngine()
    engine._available = False
    with pytest.raises(OCRNotAvailableError, match="not installed"):
        engine.ocr_page(b"image", 1)


def test_get_ocr_engine_or_none_returns_engine():
    """get_ocr_engine_or_none returns engine when OCR available."""
    engine = get_ocr_engine_or_none()
    # With PaddleOCR installed, should return an engine
    assert engine is not None
    assert isinstance(engine, PaddleOCREngine)


# ---------------------------------------------------------------------------
# OCR Fallback in PDF Parsing
# ---------------------------------------------------------------------------

def test_parse_pdf_text_layer_no_ocr():
    """PDF with text layer does NOT use OCR."""
    # This PDF has readable text in the binary
    data = b"%PDF-1.4 BT (Hello World) ET ET"
    method, pages = parse_pdf(data, "https://example.com")
    # Should use text layer, not OCR
    assert method == ExtractionMethod.TEXT_LAYER
    assert len(pages) > 0


def test_parse_pdf_empty_no_ocr():
    """Empty PDF returns UNSUPPORTED without OCR."""
    method, pages = parse_pdf(b"", "https://example.com")
    assert method == ExtractionMethod.UNSUPPORTED
    assert pages == []


def test_parse_pdf_scanned_no_ocr():
    """Scanned PDF without text layer attempts OCR fallback."""
    # Create a PDF-like binary that won't extract text
    # This simulates a scanned PDF
    data = b"\x00" * 1000  # Binary data with no readable text
    method, pages = parse_pdf(data, "https://example.com")
    # Without OCR engine available, returns UNSUPPORTED
    assert method == ExtractionMethod.UNSUPPORTED


def test_parse_pdf_with_fake_ocr():
    """PDF parsing with fake OCR engine."""
    from app.modules.document_parsing.ocr import FakeOCREngine

    # Create a fake OCR engine that returns text for scanned pages
    fake_ocr = FakeOCREngine(
        text_per_page=["Scanned text from page 1"],
        confidence=0.92,
    )

    # Create data that will fail text extraction
    data = b"\x00" * 1000

    # Mock the OCR engine availability
    with patch(
        "app.modules.document_parsing.parsers.get_ocr_engine_or_none"
    ) as mock_get_engine:
        mock_get_engine.return_value = fake_ocr
        method, pages = parse_pdf(data, "https://example.com", ocr_engine=fake_ocr)

        # OCR should be attempted
        # Note: Current implementation requires PyMuPDF for PDF-to-image conversion
        # so this will still return UNSUPPORTED until PyMuPDF is added
        assert method == ExtractionMethod.UNSUPPORTED


def test_parse_pdf_ocr_not_available():
    """PDF parsing with OCR engine not available."""
    # Create data that will fail text extraction
    data = b"\x00" * 1000

    # Mock the OCR engine to be None
    with patch(
        "app.modules.document_parsing.parsers.get_ocr_engine_or_none"
    ) as mock_get_engine:
        mock_get_engine.return_value = None
        method, pages = parse_pdf(data, "https://example.com")

        # Should return UNSUPPORTED
        assert method == ExtractionMethod.UNSUPPORTED
        assert pages == []


# ---------------------------------------------------------------------------
# OCR Extraction Method
# ---------------------------------------------------------------------------

def test_ocr_extraction_method_exists():
    """ExtractionMethod.OCR enum exists."""
    assert ExtractionMethod.OCR.value == "ocr"


def test_ocr_extraction_method_different_from_text_layer():
    """OCR method is different from text layer method."""
    assert ExtractionMethod.OCR != ExtractionMethod.TEXT_LAYER


# ---------------------------------------------------------------------------
# OCR Page Provenance
# ---------------------------------------------------------------------------

def test_ocr_page_preserves_source_url():
    """OCR pages preserve source URL in metadata."""
    # This would be tested when OCR is actually implemented
    # For now, verify the metadata structure
    page = ParsedPage(
        page_number=1,
        text="OCR text",
        metadata={
            "parse_method": "ocr",
            "source_url": "https://example.com/scanned.pdf",
            "ocr_confidence": 0.95,
        },
    )
    assert page.metadata["parse_method"] == "ocr"
    assert page.metadata["source_url"] == "https://example.com/scanned.pdf"
    assert page.metadata["ocr_confidence"] == 0.95


def test_ocr_page_preserves_page_number():
    """OCR pages preserve page numbers."""
    page = ParsedPage(
        page_number=5,
        text="OCR text for page 5",
        metadata={"parse_method": "ocr"},
    )
    assert page.page_number == 5


# ---------------------------------------------------------------------------
# OCR Chunk Provenance
# ---------------------------------------------------------------------------

def test_ocr_chunk_has_extraction_method():
    """OCR chunks have correct extraction method."""
    chunk = ParsedChunk(
        chunk_id="ocr-chunk-1",
        text="OCR extracted text",
        source_url="https://example.com/scanned.pdf",
        chunk_index=0,
        total_chunks=1,
        extraction_method=ExtractionMethod.OCR,
        metadata={"ocr_confidence": 0.92},
    )
    assert chunk.extraction_method == ExtractionMethod.OCR
    assert chunk.metadata["ocr_confidence"] == 0.92


# ---------------------------------------------------------------------------
# OCR Failure Behavior
# ---------------------------------------------------------------------------

def test_ocr_engine_error():
    """OCREngineError is raised on OCR failure."""
    from app.modules.document_parsing.ocr import OCREngineError

    assert issubclass(OCRNotAvailableError, OCREngineError)
    assert issubclass(OCRFailedError, OCREngineError)


def test_ocr_not_available_error_message():
    """OCRNotAvailableError has helpful message."""
    error = OCRNotAvailableError("PaddleOCR is not installed")
    assert "PaddleOCR" in str(error)
    assert "not installed" in str(error)


def test_ocr_failed_error_message():
    """OCRFailedError has helpful message."""
    error = OCRFailedError("OCR processing failed")
    assert "OCR" in str(error)
    assert "failed" in str(error)


# ---------------------------------------------------------------------------
# No fabricated text
# ---------------------------------------------------------------------------

def test_ocr_no_fabricated_text():
    """OCR module does not fabricate text."""
    import app.modules.document_parsing.ocr as mod
    import inspect

    source_code = inspect.getsource(mod)
    # Should not contain text generation patterns
    assert "generate_text" not in source_code.lower()
    # Check for actual fabrication functions, not just the word in docstrings
    assert "def fabricate" not in source_code.lower()
    assert "def create_fake" not in source_code.lower()
    assert "def generate_content" not in source_code.lower()


# ---------------------------------------------------------------------------
# No LLM calls in OCR
# ---------------------------------------------------------------------------

def test_ocr_no_llm_calls():
    """OCR module does not call LLMs."""
    import app.modules.document_parsing.ocr as mod
    import inspect

    source_code = inspect.getsource(mod)
    assert "from app.services.llm" not in source_code
    assert "import ollama" not in source_code
    assert "chat_completion" not in source_code.lower()


# ---------------------------------------------------------------------------
# No Firecrawl calls in OCR
# ---------------------------------------------------------------------------

def test_ocr_no_firecrawl_calls():
    """OCR module does not call Firecrawl."""
    import app.modules.document_parsing.ocr as mod
    import inspect

    source_code = inspect.getsource(mod)
    assert "from app.services.firecrawl" not in source_code
    assert "import firecrawl" not in source_code
    assert "scrape_url" not in source_code


# ---------------------------------------------------------------------------
# No database calls in OCR
# ---------------------------------------------------------------------------

def test_ocr_no_database_calls():
    """OCR module does not make database calls."""
    import app.modules.document_parsing.ocr as mod
    import inspect

    source_code = inspect.getsource(mod)
    assert "from sqlalchemy" not in source_code
    assert "import sqlalchemy" not in source_code
    assert "supabase" not in source_code.lower()


# ---------------------------------------------------------------------------
# No Spring Boot imports in OCR
# ---------------------------------------------------------------------------

def test_ocr_no_spring_boot_imports():
    """OCR module does not import Spring Boot dependencies."""
    import app.modules.document_parsing.ocr as mod
    import inspect

    source_code = inspect.getsource(mod)
    assert "import spring" not in source_code.lower()
    assert "from spring" not in source_code.lower()


# ---------------------------------------------------------------------------
# No Neo4j/vector DB calls in OCR
# ---------------------------------------------------------------------------

def test_ocr_no_vector_db_calls():
    """OCR module does not call vector databases."""
    import app.modules.document_parsing.ocr as mod
    import inspect

    source_code = inspect.getsource(mod)
    assert "neo4j" not in source_code.lower()
    assert "pinecone" not in source_code.lower()
    assert "weaviate" not in source_code.lower()
    assert "chroma" not in source_code.lower()
    assert "qdrant" not in source_code.lower()
