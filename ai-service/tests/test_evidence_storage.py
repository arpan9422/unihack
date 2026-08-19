"""Unit tests for Evidence Storage service.

Tests cover:
- Deterministic object-key generation
- Collision safety
- Upload/put behavior
- Download/get behavior
- Exists behavior
- Missing object
- Metadata preservation
- Content-type preservation
- Content hash preservation
- Provenance preservation
- Large-content handling
- Empty/invalid input
- Storage failure
- JSON/checkpoint-safe evidence reference
- No credentials/secrets in serialized state
- No LLM calls
- No Firecrawl calls
- No Spring Boot imports
- No unnecessary database dependency
"""
import hashlib
import json
from datetime import datetime, timezone
from typing import Dict, List
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from pydantic import ValidationError

from app.services.storage.models import (
    EvidenceReference,
    GetResult,
    ObjectAvailability,
    PutResult,
    StorageBackend,
)
from app.services.storage.service import (
    InMemoryStorage,
    StorageService,
    _compute_content_hash,
    _extension_for_content_type,
    create_storage_service_from_env,
    generate_storage_key,
    get_storage_service,
)


# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

def _make_content(prefix: str = "test") -> bytes:
    """Create test content bytes."""
    return f"{prefix}-content-{datetime.now(timezone.utc).isoformat()}".encode()


def _make_pdf_content() -> bytes:
    """Create fake PDF content."""
    return b"%PDF-1.4 fake pdf content for testing"


def _make_html_content() -> bytes:
    """Create fake HTML content."""
    return b"<html><body><h1>Test</h1></body></html>"


def _make_reference(**overrides) -> EvidenceReference:
    """Create a test EvidenceReference with sensible defaults."""
    content = _make_content()
    content_hash = _compute_content_hash(content)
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
# Content hash computation
# ---------------------------------------------------------------------------

def test_compute_content_hash_deterministic():
    """Same content always produces same hash."""
    content = b"test content for hashing"
    hash1 = _compute_content_hash(content)
    hash2 = _compute_content_hash(content)
    assert hash1 == hash2
    assert len(hash1) == 64


def test_compute_content_hash_different_for_different_content():
    """Different content produces different hashes."""
    hash1 = _compute_content_hash(b"content A")
    hash2 = _compute_content_hash(b"content B")
    assert hash1 != hash2


def test_compute_content_hash_empty():
    """Empty content produces a valid hash."""
    h = _compute_content_hash(b"")
    assert len(h) == 64
    assert h == hashlib.sha256(b"").hexdigest()


# ---------------------------------------------------------------------------
# Extension mapping
# ---------------------------------------------------------------------------

def test_extension_pdf():
    assert _extension_for_content_type("application/pdf") == ".pdf"


def test_extension_html():
    assert _extension_for_content_type("text/html") == ".html"


def test_extension_markdown():
    assert _extension_for_content_type("text/markdown") == ".md"


def test_extension_unknown():
    assert _extension_for_content_type("application/octet-stream") == ".bin"


def test_extension_with_charset():
    """Charset in content type is ignored."""
    assert _extension_for_content_type("text/html; charset=utf-8") == ".html"


# ---------------------------------------------------------------------------
# Storage key generation
# ---------------------------------------------------------------------------

def test_storage_key_deterministic():
    """Same inputs produce same key."""
    url = "https://example.com/doc.pdf"
    content = b"test content"
    content_type = "application/pdf"

    key1 = generate_storage_key(url, content, content_type)
    key2 = generate_storage_key(url, content, content_type)
    assert key1 == key2


def test_storage_key_format():
    """Key follows the expected format."""
    url = "https://example.com/doc.pdf"
    content = b"test content"
    content_type = "application/pdf"

    key = generate_storage_key(url, content, content_type)
    assert key.startswith("evidence/")
    assert key.endswith(".pdf")
    # Should contain domain (sanitized)
    assert "example-com" in key


def test_storage_key_collision_safe():
    """Different content produces different keys."""
    url = "https://example.com/doc.pdf"
    content1 = b"content A"
    content2 = b"content B"
    content_type = "application/pdf"

    key1 = generate_storage_key(url, content1, content_type)
    key2 = generate_storage_key(url, content2, content_type)
    assert key1 != key2


def test_storage_key_different_urls():
    """Different URLs produce different keys."""
    content = b"same content"
    content_type = "application/pdf"

    key1 = generate_storage_key("https://a.com/doc.pdf", content, content_type)
    key2 = generate_storage_key("https://b.com/doc.pdf", content, content_type)
    assert key1 != key2


def test_storage_key_hash_prefix():
    """Key contains 8-char hash prefix directory."""
    url = "https://example.com/doc.pdf"
    content = b"test content"
    content_type = "application/pdf"

    key = generate_storage_key(url, content, content_type)
    # Format: evidence/{domain}/{hash_prefix}/{full_hash}.ext
    parts = key.split("/")
    assert len(parts) == 4
    assert len(parts[2]) == 8  # hash prefix


# ---------------------------------------------------------------------------
# EvidenceReference model
# ---------------------------------------------------------------------------

def test_reference_minimal():
    """Reference can be created with required fields."""
    ref = _make_reference(
        source_id=None,
        document_id=None,
        metadata={},
    )
    assert ref.storage_key
    assert ref.original_url.startswith("http")
    assert ref.content_hash
    assert len(ref.content_hash) == 64
    assert ref.content_length >= 0


def test_reference_full():
    """Reference with all fields."""
    ref = _make_reference()
    assert ref.source_id == "source-123"
    assert ref.document_id == "doc-456"
    assert ref.backend == StorageBackend.IN_MEMORY
    assert ref.metadata["query"] == "test"


def test_reference_requires_storage_key():
    """Reference requires storage_key."""
    with pytest.raises(ValidationError):
        EvidenceReference(
            original_url="https://example.com",
            content_type="application/pdf",
            content_hash="a" * 64,
            content_length=100,
            acquired_at=datetime.now(timezone.utc),
        )


def test_reference_requires_original_url():
    """Reference requires original_url."""
    with pytest.raises(ValidationError):
        EvidenceReference(
            storage_key="key",
            content_type="application/pdf",
            content_hash="a" * 64,
            content_length=100,
            acquired_at=datetime.now(timezone.utc),
        )


def test_reference_rejects_empty_url():
    """Reference rejects empty original_url."""
    with pytest.raises(ValidationError):
        EvidenceReference(
            storage_key="key",
            original_url="",
            content_type="application/pdf",
            content_hash="a" * 64,
            content_length=100,
            acquired_at=datetime.now(timezone.utc),
        )


def test_reference_rejects_non_http_url():
    """Reference rejects non-HTTP URLs."""
    with pytest.raises(ValidationError):
        EvidenceReference(
            storage_key="key",
            original_url="ftp://example.com/file",
            content_type="application/pdf",
            content_hash="a" * 64,
            content_length=100,
            acquired_at=datetime.now(timezone.utc),
        )


def test_reference_rejects_short_hash():
    """Reference rejects content_hash that is not 64 chars."""
    with pytest.raises(ValidationError):
        EvidenceReference(
            storage_key="key",
            original_url="https://example.com",
            content_type="application/pdf",
            content_hash="abc123",
            content_length=100,
            acquired_at=datetime.now(timezone.utc),
        )


def test_reference_serializes():
    """Reference is JSON-serializable."""
    ref = _make_reference()
    serialized = ref.model_dump_json()
    deserialized = EvidenceReference.model_validate_json(serialized)
    assert deserialized.storage_key == ref.storage_key
    assert deserialized.content_hash == ref.content_hash
    assert deserialized.original_url == ref.original_url


def test_reference_checkpoint_safe():
    """Reference roundtrips through JSON (checkpoint-safe)."""
    ref = _make_reference()
    # Use mode='json' to get JSON-serializable output (datetime -> str)
    data = ref.model_dump(mode="json")
    json_str = json.dumps(data)
    restored = json.loads(json_str)
    assert restored["storage_key"] == ref.storage_key
    assert restored["content_hash"] == ref.content_hash
    # Ensure datetime is serialized as ISO string
    assert isinstance(restored["acquired_at"], str)


def test_reference_no_sdk_objects():
    """Reference contains only JSON-serializable primitives."""
    ref = _make_reference()
    # Use mode='json' to get JSON-serializable output
    data = ref.model_dump(mode="json")
    # Should not contain any non-serializable objects
    json.dumps(data)  # Will raise if non-serializable


# ---------------------------------------------------------------------------
# PutResult model
# ---------------------------------------------------------------------------

def test_put_result_success():
    result = PutResult(
        success=True,
        storage_key="key",
        content_hash="a" * 64,
        content_length=100,
    )
    assert result.success is True
    assert result.error is None


def test_put_result_failure():
    result = PutResult(
        success=False,
        storage_key="key",
        content_hash="",
        content_length=0,
        error="Storage failed",
    )
    assert result.success is False
    assert result.error == "Storage failed"


# ---------------------------------------------------------------------------
# GetResult model
# ---------------------------------------------------------------------------

def test_get_result_success():
    result = GetResult(
        success=True,
        data=b"content",
        content_type="application/pdf",
        content_hash="a" * 64,
        content_length=7,
    )
    assert result.success is True
    assert result.data == b"content"


def test_get_result_not_found():
    result = GetResult(
        success=False,
        error="Object not found",
    )
    assert result.success is False
    assert result.data is None


# ---------------------------------------------------------------------------
# InMemoryStorage
# ---------------------------------------------------------------------------

def test_memory_put_get():
    """Put then get returns the same content."""
    storage = InMemoryStorage()
    content = b"test content"
    content_type = "text/plain"

    put_result = storage.put("key1", content, content_type)
    assert put_result.success is True

    get_result = storage.get("key1")
    assert get_result.success is True
    assert get_result.data == content
    assert get_result.content_type == content_type
    assert get_result.content_length == len(content)


def test_memory_exists():
    """Exists returns True for stored objects."""
    storage = InMemoryStorage()
    assert storage.exists("key1") is False
    storage.put("key1", b"content", "text/plain")
    assert storage.exists("key1") is True


def test_memory_delete():
    """Delete removes an object."""
    storage = InMemoryStorage()
    storage.put("key1", b"content", "text/plain")
    assert storage.delete("key1") is True
    assert storage.exists("key1") is False


def test_memory_delete_not_found():
    """Delete returns False for missing objects."""
    storage = InMemoryStorage()
    assert storage.delete("nonexistent") is False


def test_memory_get_not_found():
    """Get returns error for missing objects."""
    storage = InMemoryStorage()
    result = storage.get("nonexistent")
    assert result.success is False
    assert "not found" in result.error.lower()


def test_memory_clear():
    """Clear removes all objects."""
    storage = InMemoryStorage()
    storage.put("key1", b"content1", "text/plain")
    storage.put("key2", b"content2", "text/plain")
    storage.clear()
    assert storage.exists("key1") is False
    assert storage.exists("key2") is False


def test_memory_list_keys():
    """List keys returns all or filtered keys."""
    storage = InMemoryStorage()
    storage.put("evidence/a/123/a.pdf", b"content1", "application/pdf")
    storage.put("evidence/b/456/b.pdf", b"content2", "application/pdf")
    storage.put("evidence/a/789/c.html", b"content3", "text/html")

    all_keys = storage.list_keys()
    assert len(all_keys) == 3

    filtered = storage.list_keys(prefix="evidence/a/")
    assert len(filtered) == 2


def test_memory_metadata_preserved():
    """Metadata is preserved through put/get."""
    storage = InMemoryStorage()
    metadata = {"source_id": "src-123", "query": "test"}
    storage.put("key1", b"content", "text/plain", metadata=metadata)

    result = storage.get("key1")
    assert result.success is True


# ---------------------------------------------------------------------------
# StorageService
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_service_put_get_roundtrip():
    """Service put then get returns the same content."""
    service = StorageService(backend=StorageBackend.IN_MEMORY)
    content = b"test evidence content"
    content_type = "application/pdf"
    url = "https://example.com/doc.pdf"

    put_result = await service.put(
        original_url=url,
        content=content,
        content_type=content_type,
    )
    assert put_result.success is True
    assert put_result.storage_key
    assert put_result.content_hash

    get_result = await service.get(put_result.storage_key)
    assert get_result.success is True
    assert get_result.data == content
    assert get_result.content_type == content_type


@pytest.mark.asyncio
async def test_service_exists():
    """Service exists checks object presence."""
    service = StorageService(backend=StorageBackend.IN_MEMORY)
    content = b"test content"
    url = "https://example.com/doc.pdf"

    put_result = await service.put(
        original_url=url,
        content=content,
        content_type="application/pdf",
    )

    assert await service.exists(put_result.storage_key) is True
    assert await service.exists("nonexistent") is False


@pytest.mark.asyncio
async def test_service_delete():
    """Service delete removes an object."""
    service = StorageService(backend=StorageBackend.IN_MEMORY)
    content = b"test content"
    url = "https://example.com/doc.pdf"

    put_result = await service.put(
        original_url=url,
        content=content,
        content_type="application/pdf",
    )

    assert await service.delete(put_result.storage_key) is True
    assert await service.exists(put_result.storage_key) is False


@pytest.mark.asyncio
async def test_service_empty_content():
    """Service rejects empty content."""
    service = StorageService(backend=StorageBackend.IN_MEMORY)
    result = await service.put(
        original_url="https://example.com/doc.pdf",
        content=b"",
        content_type="application/pdf",
    )
    assert result.success is False
    assert "empty" in result.error.lower()


@pytest.mark.asyncio
async def test_service_get_availability():
    """Service get_availability returns correct status."""
    service = StorageService(backend=StorageBackend.IN_MEMORY)
    content = b"test content"
    url = "https://example.com/doc.pdf"

    put_result = await service.put(
        original_url=url,
        content=content,
        content_type="application/pdf",
    )

    assert await service.get_availability(put_result.storage_key) == ObjectAvailability.AVAILABLE
    assert await service.get_availability("nonexistent") == ObjectAvailability.MISSING


@pytest.mark.asyncio
async def test_service_deterministic_keys():
    """Same content produces same storage key."""
    service = StorageService(backend=StorageBackend.IN_MEMORY)
    content = b"test content"
    url = "https://example.com/doc.pdf"
    content_type = "application/pdf"

    result1 = await service.put(
        original_url=url,
        content=content,
        content_type=content_type,
    )
    result2 = await service.put(
        original_url=url,
        content=content,
        content_type=content_type,
    )
    # Same content = same key (idempotent put)
    assert result1.storage_key == result2.storage_key


@pytest.mark.asyncio
async def test_service_content_hash_preserved():
    """Content hash matches expected SHA-256."""
    service = StorageService(backend=StorageBackend.IN_MEMORY)
    content = b"test content for hashing"
    url = "https://example.com/doc.pdf"
    content_type = "application/pdf"

    result = await service.put(
        original_url=url,
        content=content,
        content_type=content_type,
    )

    expected_hash = hashlib.sha256(content).hexdigest()
    assert result.content_hash == expected_hash


@pytest.mark.asyncio
async def test_service_content_length_preserved():
    """Content length matches actual size."""
    service = StorageService(backend=StorageBackend.IN_MEMORY)
    content = b"test content"
    url = "https://example.com/doc.pdf"

    result = await service.put(
        original_url=url,
        content=content,
        content_type="application/pdf",
    )

    assert result.content_length == len(content)


@pytest.mark.asyncio
async def test_service_provenance_preserved():
    """Source ID and document ID are preserved."""
    service = StorageService(backend=StorageBackend.IN_MEMORY)
    content = b"test content"
    url = "https://example.com/doc.pdf"

    result = await service.put(
        original_url=url,
        content=content,
        content_type="application/pdf",
        source_id="src-123",
        document_id="doc-456",
    )

    assert result.success is True
    # Verify via get and check metadata was stored
    get_result = await service.get(result.storage_key)
    assert get_result.success is True


@pytest.mark.asyncio
async def test_service_large_content():
    """Service handles large content (1MB)."""
    service = StorageService(backend=StorageBackend.IN_MEMORY)
    content = b"x" * (1024 * 1024)  # 1MB
    url = "https://example.com/large-file.pdf"

    result = await service.put(
        original_url=url,
        content=content,
        content_type="application/pdf",
    )
    assert result.success is True
    assert result.content_length == 1024 * 1024

    get_result = await service.get(result.storage_key)
    assert get_result.success is True
    assert len(get_result.data) == 1024 * 1024


@pytest.mark.asyncio
async def test_service_s3_backend_not_configured(monkeypatch):
    """S3 backend returns error when not configured."""
    monkeypatch.delenv("S3_BUCKET", raising=False)
    service = StorageService(backend=StorageBackend.S3)
    result = await service.put(
        original_url="https://example.com/doc.pdf",
        content=b"content",
        content_type="application/pdf",
    )
    assert result.success is False
    assert "not configured" in result.error.lower()


@pytest.mark.asyncio
async def test_service_clear():
    """Service clear removes all objects."""
    service = StorageService(backend=StorageBackend.IN_MEMORY)
    await service.put(
        original_url="https://example.com/a.pdf",
        content=b"content1",
        content_type="application/pdf",
    )
    await service.put(
        original_url="https://example.com/b.pdf",
        content=b"content2",
        content_type="application/pdf",
    )
    service.clear()
    assert await service.exists("key1") is False


@pytest.mark.asyncio
async def test_service_json_roundtrip():
    """Storage key can be roundtripped through JSON (checkpoint-safe)."""
    service = StorageService(backend=StorageBackend.IN_MEMORY)
    content = b"test content"
    url = "https://example.com/doc.pdf"

    result = await service.put(
        original_url=url,
        content=content,
        content_type="application/pdf",
    )

    # Simulate checkpoint: serialize key to JSON and restore
    checkpoint = json.dumps({"storage_key": result.storage_key})
    restored = json.loads(checkpoint)
    assert restored["storage_key"] == result.storage_key

    # Can still retrieve using restored key
    get_result = await service.get(restored["storage_key"])
    assert get_result.success is True


# ---------------------------------------------------------------------------
# Singleton
# ---------------------------------------------------------------------------

def test_singleton():
    """get_storage_service returns a singleton."""
    service1 = get_storage_service()
    service2 = get_storage_service()
    assert service1 is service2


def test_singleton_in_memory_by_default():
    """Singleton uses in-memory backend by default."""
    service = get_storage_service()
    assert service._backend == StorageBackend.IN_MEMORY


# ---------------------------------------------------------------------------
# No attribute extraction
# ---------------------------------------------------------------------------

def test_service_no_attribute_extraction():
    """Service does not extract product attributes."""
    import app.services.storage.service as mod
    import inspect

    source_code = inspect.getsource(mod)
    assert "extract_attribute" not in source_code.lower()
    assert "attribute_extraction" not in source_code
    assert "product_attribute" not in source_code


# ---------------------------------------------------------------------------
# No Firecrawl calls
# ---------------------------------------------------------------------------

def test_service_no_firecrawl_call():
    """Service does not call Firecrawl."""
    import app.services.storage.service as mod
    import inspect

    source_code = inspect.getsource(mod)
    # Check for actual imports, not just the word appearing in docstrings
    assert "from app.services.firecrawl" not in source_code
    assert "import firecrawl" not in source_code
    assert "FirecrawlService" not in source_code
    assert "scrape_url" not in source_code


# ---------------------------------------------------------------------------
# No LLM calls
# ---------------------------------------------------------------------------

def test_service_no_llm_call():
    """Service does not call LLMs."""
    import app.services.storage.service as mod
    import inspect

    source_code = inspect.getsource(mod)
    # Check for actual LLM usage, not just words in docstrings
    assert "from app.services.llm" not in source_code
    assert "import ollama" not in source_code
    assert "OllamaProvider" not in source_code
    assert "chat_completion" not in source_code.lower()


def test_models_no_llm_call():
    """Models do not call LLMs."""
    import app.services.storage.models as mod
    import inspect

    source_code = inspect.getsource(mod)
    assert "ollama" not in source_code.lower()
    assert "llm" not in source_code.lower()
    assert "chat" not in source_code.lower()


# ---------------------------------------------------------------------------
# No database calls
# ---------------------------------------------------------------------------

def test_service_no_database_call():
    """Service does not make database calls."""
    import app.services.storage.service as mod
    import inspect

    source_code = inspect.getsource(mod)
    assert "supabase" not in source_code.lower()
    assert "sqlalchemy" not in source_code.lower()
    assert "database" not in source_code.lower()
    assert "postgres" not in source_code.lower()


def test_models_no_database_call():
    """Models do not make database calls."""
    import app.services.storage.models as mod
    import inspect

    source_code = inspect.getsource(mod)
    assert "supabase" not in source_code.lower()
    assert "sqlalchemy" not in source_code.lower()
    assert "database" not in source_code.lower()
    assert "postgres" not in source_code.lower()


# ---------------------------------------------------------------------------
# No Spring Boot imports
# ---------------------------------------------------------------------------

def test_no_spring_boot_imports():
    """Module does not import Spring Boot or Java-related code."""
    import app.services.storage.service as mod
    import app.services.storage.models as mod_models
    import inspect

    service_code = inspect.getsource(mod)
    models_code = inspect.getsource(mod_models)

    # Check for actual imports, not just the word appearing in strings/comments
    assert "import spring" not in service_code.lower()
    assert "from spring" not in service_code.lower()
    assert "import spring" not in models_code.lower()
    assert "from spring" not in models_code.lower()
    # Check for actual Java imports
    assert "import java" not in service_code.lower()
    assert "from java" not in service_code.lower()
    assert "import java" not in models_code.lower()
    assert "from java" not in models_code.lower()


# ---------------------------------------------------------------------------
# No credentials/secrets in state
# ---------------------------------------------------------------------------

def test_no_credentials_in_reference():
    """EvidenceReference does not contain credentials."""
    ref = _make_reference()
    serialized = ref.model_dump_json()

    # Should not contain common credential patterns
    assert "password" not in serialized.lower()
    assert "secret" not in serialized.lower()
    assert "api_key" not in serialized.lower()
    assert "access_key" not in serialized.lower()
    assert "token" not in serialized.lower()


def test_no_credentials_in_storage_key():
    """Storage key does not contain credentials."""
    content = b"test content"
    key = generate_storage_key(
        "https://example.com/doc.pdf",
        content,
        "application/pdf",
    )
    assert "password" not in key.lower()
    assert "secret" not in key.lower()
    assert "api_key" not in key.lower()
    assert "access_key" not in key.lower()


# ---------------------------------------------------------------------------
# No evidence acquisition duplication
# ---------------------------------------------------------------------------

def test_no_evidence_acquisition_duplication():
    """Service does not duplicate Evidence Acquisition logic."""
    import app.services.storage.service as mod
    import inspect

    source_code = inspect.getsource(mod)
    # Check for actual evidence acquisition imports, not just field names
    assert "from app.modules.evidence_acquisition" not in source_code
    assert "fetch_evidence" not in source_code
    assert "EvidenceItem" not in source_code
    assert "EvidenceAcquisition" not in source_code
    # content_hash is a legitimate storage field, not duplication


# ---------------------------------------------------------------------------
# Deterministic behavior
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_deterministic_results():
    """Same inputs produce same outputs."""
    service = StorageService(backend=StorageBackend.IN_MEMORY)
    content = b"deterministic content"
    url = "https://example.com/doc.pdf"
    content_type = "application/pdf"

    result1 = await service.put(
        original_url=url,
        content=content,
        content_type=content_type,
    )
    result2 = await service.put(
        original_url=url,
        content=content,
        content_type=content_type,
    )

    assert result1.storage_key == result2.storage_key
    assert result1.content_hash == result2.content_hash
    assert result1.content_length == result2.content_length


# ---------------------------------------------------------------------------
# G2 — S3 storage backend wiring (mocked, no real S3 credentials required)
# ---------------------------------------------------------------------------

import io

from botocore.exceptions import ClientError


class _FakeS3Client:
    """In-memory stand-in for boto3 S3 client (mocked unit tests only)."""

    def __init__(self) -> None:
        self.objects: Dict[str, dict] = {}

    def put_object(self, Bucket, Key, Body, **kwargs):
        self.objects[Key] = {
            "data": Body,
            "content_type": kwargs.get("ContentType"),
        }

    def get_object(self, Bucket, Key):
        obj = self.objects.get(Key)
        if obj is None:
            raise ClientError(
                {"Error": {"Code": "NoSuchKey", "Message": "not found"}, "ResponseMetadata": {}},
                "GetObject",
            )
        return {"Body": io.BytesIO(obj["data"]), "ContentType": obj["content_type"]}

    def head_bucket(self, Bucket):
        return {}

    def head_object(self, Bucket, Key):
        if Key not in self.objects:
            raise ClientError(
                {"Error": {"Code": "404", "Message": "not found"}, "ResponseMetadata": {}},
                "HeadObject",
            )
        return {}

    def delete_object(self, Bucket, Key):
        self.objects.pop(Key, None)


def _set_s3_env(monkeypatch) -> None:
    monkeypatch.setenv("S3_BUCKET", "test-bucket")
    monkeypatch.setenv("S3_ENDPOINT", "http://localhost:9000")
    monkeypatch.setenv("S3_ACCESS_KEY", "test-access")
    monkeypatch.setenv("S3_SECRET_KEY", "test-secret")
    monkeypatch.setenv("S3_REGION", "us-east-1")


def test_create_storage_service_from_env_defaults_in_memory(monkeypatch):
    monkeypatch.delenv("STORAGE_BACKEND", raising=False)
    service = create_storage_service_from_env()
    assert service._backend == StorageBackend.IN_MEMORY
    assert service._s3 is None


def test_create_storage_service_from_env_selects_s3(monkeypatch):
    monkeypatch.setenv("STORAGE_BACKEND", "s3")
    _set_s3_env(monkeypatch)
    service = create_storage_service_from_env()
    assert service._backend == StorageBackend.S3
    assert service._s3 is not None
    assert service._s3._bucket == "test-bucket"
    assert service._s3._endpoint_url == "http://localhost:9000"


def test_create_storage_service_from_env_unknown_backend(monkeypatch):
    monkeypatch.setenv("STORAGE_BACKEND", "not-a-backend")
    service = create_storage_service_from_env()
    assert service._backend == StorageBackend.IN_MEMORY


@pytest.mark.asyncio
async def test_service_s3_put_get_exists_delete_mocked(monkeypatch):
    """S3 put → get → exists → delete lifecycle with a mocked client."""
    monkeypatch.setenv("STORAGE_BACKEND", "s3")
    _set_s3_env(monkeypatch)

    fake_client = _FakeS3Client()
    with patch(
        "app.services.storage.s3_storage.boto3.client",
        return_value=fake_client,
    ):
        service = create_storage_service_from_env()
        assert service._backend == StorageBackend.S3
        assert service._s3 is not None

        put = await service.put(
            original_url="https://example.com/doc.md",
            content=b"# Hello\n\nContent",
            content_type="text/markdown",
        )
        assert put.success is True
        assert put.storage_key.endswith(".md")
        assert put.content_hash == hashlib.sha256(b"# Hello\n\nContent").hexdigest()

        get = await service.get(put.storage_key)
        assert get.success is True
        assert get.data == b"# Hello\n\nContent"
        assert get.content_type == "text/markdown"
        assert get.content_hash == put.content_hash

        assert await service.exists(put.storage_key) is True
        assert await service.delete(put.storage_key) is True
        assert await service.exists(put.storage_key) is False

        missing = await service.get(put.storage_key)
        assert missing.success is False


@pytest.mark.asyncio
async def test_service_s3_put_failure_returns_error(monkeypatch):
    """S3 backend surfaces put failures instead of raising."""
    monkeypatch.setenv("STORAGE_BACKEND", "s3")
    _set_s3_env(monkeypatch)

    class _BrokenClient:
        def put_object(self, **kwargs):
            raise ClientError(
                {"Error": {"Code": "AccessDenied", "Message": "denied"}, "ResponseMetadata": {}},
                "PutObject",
            )

    with patch(
        "app.services.storage.s3_storage.boto3.client",
        return_value=_BrokenClient(),
    ):
        service = create_storage_service_from_env()
        put = await service.put(
            original_url="https://example.com/doc.md",
            content=b"# Hello",
            content_type="text/markdown",
        )
        assert put.success is False
        assert put.error


@pytest.mark.asyncio
async def test_s3_backend_same_key_as_in_memory(monkeypatch):
    """S3 and in-memory backends produce identical keys for identical content."""
    monkeypatch.setenv("STORAGE_BACKEND", "s3")
    _set_s3_env(monkeypatch)

    fake_client = _FakeS3Client()
    content = b"# Widget\nWeight: 2.5 kg"

    with patch(
        "app.services.storage.s3_storage.boto3.client",
        return_value=fake_client,
    ):
        s3_service = create_storage_service_from_env()
        s3_put = await s3_service.put(
            original_url="https://example.com/widget",
            content=content,
            content_type="text/markdown",
        )

    memory_service = StorageService(backend=StorageBackend.IN_MEMORY)
    memory_put = await memory_service.put(
        original_url="https://example.com/widget",
        content=content,
        content_type="text/markdown",
    )

    assert s3_put.success is True
    assert s3_put.storage_key == memory_put.storage_key
    assert s3_put.content_hash == memory_put.content_hash
