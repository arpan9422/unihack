"""Evidence storage service — S3-compatible abstraction.

This module provides a storage abstraction for raw evidence files.
It supports S3-compatible object storage through configuration, but keeps
the provider behind the abstraction.

Architecture::

    Evidence Acquisition
        ↓
    StorageService.put()
        ↓
    S3-compatible backend (or in-memory for testing)
        ↓
    EvidenceReference (checkpoint-safe, JSON-serializable)

This module does NOT:
- Extract attributes
- Perform enrichment or validation
- Make LLM calls
- Perform web searches
- Parse documents or OCR
- Duplicate web acquisition or Evidence Acquisition logic

Object keys are deterministic and collision-safe, derived from:
- Content hash (SHA-256)
- Original URL domain
- Content type extension
"""
from __future__ import annotations

import hashlib
import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from app.services.storage.models import (
    GetResult,
    ObjectAvailability,
    PutResult,
    StorageBackend,
)
from app.services.storage.s3_storage import S3Storage, create_s3_storage_from_env

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Object key generation
# ---------------------------------------------------------------------------

def _compute_content_hash(data: bytes) -> str:
    """Compute SHA-256 hex digest of content.

    Args:
        data: The content bytes.

    Returns:
        64-character lowercase hex string.
    """
    return hashlib.sha256(data).hexdigest()


def _extension_for_content_type(content_type: str) -> str:
    """Map MIME content type to file extension.

    Args:
        content_type: MIME type string.

    Returns:
        File extension with leading dot, or '.bin' for unknown types.
    """
    mapping = {
        "application/pdf": ".pdf",
        "text/html": ".html",
        "text/markdown": ".md",
        "text/plain": ".txt",
        "application/json": ".json",
        "application/xml": ".xml",
        "text/xml": ".xml",
        "image/jpeg": ".jpg",
        "image/png": ".png",
        "image/gif": ".gif",
        "image/webp": ".webp",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ".docx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ".xlsx",
        "application/vnd.ms-excel": ".xls",
        "application/msword": ".doc",
    }
    return mapping.get(content_type.lower().split(";")[0].strip(), ".bin")


def generate_storage_key(
    original_url: str,
    content: bytes,
    content_type: str,
) -> str:
    """Generate a deterministic, collision-safe storage key.

    Key format: evidence/{domain}/{content_hash_prefix}/{content_hash}.{ext}

    The key is deterministic because:
    - Same URL + same content + same content_type = same key
    - Content hash provides collision safety
    - Domain prefix aids organization and access patterns

    Args:
        original_url: The source URL of the evidence.
        content: The raw content bytes.
        content_type: MIME content type.

    Returns:
        Deterministic storage key string.
    """
    content_hash = _compute_content_hash(content)
    ext = _extension_for_content_type(content_type)

    # Extract domain from URL
    try:
        parsed = urlparse(original_url)
        domain = parsed.netloc or "unknown"
    except Exception:
        domain = "unknown"

    # Sanitize domain for use as path component
    domain = domain.replace(".", "-").replace(":", "_")

    # Use first 8 chars of hash as subdirectory for distribution
    hash_prefix = content_hash[:8]

    return f"evidence/{domain}/{hash_prefix}/{content_hash}{ext}"


# ---------------------------------------------------------------------------
# In-Memory Storage Backend (for testing)
# ---------------------------------------------------------------------------

class InMemoryStorage:
    """In-memory storage backend for testing.

    Stores content in a dictionary keyed by storage_key.
    Thread-safe for single-process testing only.
    """

    def __init__(self) -> None:
        self._store: Dict[str, bytes] = {}
        self._metadata: Dict[str, Dict[str, Any]] = {}

    def put(
        self,
        key: str,
        data: bytes,
        content_type: str,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> PutResult:
        """Store content in memory.

        Args:
            key: The storage key.
            data: The content bytes.
            content_type: MIME content type.
            metadata: Optional metadata to store.

        Returns:
            PutResult with operation status.
        """
        try:
            content_hash = _compute_content_hash(data)
            self._store[key] = data
            self._metadata[key] = {
                "content_type": content_type,
                "content_hash": content_hash,
                "content_length": len(data),
                "stored_at": datetime.now(timezone.utc).isoformat(),
                **(metadata or {}),
            }
            return PutResult(
                success=True,
                storage_key=key,
                content_hash=content_hash,
                content_length=len(data),
            )
        except Exception as exc:
            return PutResult(
                success=False,
                storage_key=key,
                content_hash="",
                content_length=0,
                error=str(exc),
            )

    def get(self, key: str) -> GetResult:
        """Retrieve content from memory.

        Args:
            key: The storage key.

        Returns:
            GetResult with content or error.
        """
        if key not in self._store:
            return GetResult(
                success=False,
                error=f"Object not found: {key}",
            )
        data = self._store[key]
        meta = self._metadata.get(key, {})
        return GetResult(
            success=True,
            data=data,
            content_type=meta.get("content_type"),
            content_hash=meta.get("content_hash"),
            content_length=meta.get("content_length"),
        )

    def exists(self, key: str) -> bool:
        """Check if an object exists.

        Args:
            key: The storage key.

        Returns:
            True if the object exists.
        """
        return key in self._store

    def delete(self, key: str) -> bool:
        """Delete an object.

        Args:
            key: The storage key.

        Returns:
            True if deleted, False if not found.
        """
        if key in self._store:
            del self._store[key]
            self._metadata.pop(key, None)
            return True
        return False

    def clear(self) -> None:
        """Clear all stored objects (for testing)."""
        self._store.clear()
        self._metadata.clear()

    def list_keys(self, prefix: Optional[str] = None) -> List[str]:
        """List all keys, optionally filtered by prefix.

        Args:
            prefix: Optional key prefix filter.

        Returns:
            List of matching storage keys.
        """
        if prefix is None:
            return list(self._store.keys())
        return [k for k in self._store.keys() if k.startswith(prefix)]


# ---------------------------------------------------------------------------
# Storage Service Wrapper
# ---------------------------------------------------------------------------

class StorageService:
    """Unified storage service supporting multiple backends.

    Selects backend based on ``StorageBackend`` enum or environment
    configuration. Defaults to in-memory for testing.
    """

    def __init__(self, backend: Optional[StorageBackend] = None) -> None:
        """Initialize the storage service.

        Args:
            backend: Storage backend type. Defaults to IN_MEMORY.
        """
        self._backend = backend or StorageBackend.IN_MEMORY
        self._memory: Optional[InMemoryStorage] = (
            InMemoryStorage() if self._backend == StorageBackend.IN_MEMORY else None
        )
        self._s3: Optional[S3Storage] = None
        if self._backend in (StorageBackend.S3, StorageBackend.MINIO):
            self._s3 = create_s3_storage_from_env()

    async def put_object(
        self,
        key: str,
        data: bytes,
        content_type: str = "application/json",
        metadata: Optional[Dict[str, Any]] = None,
    ) -> PutResult:
        """Store content directly with an explicit storage key.

        Args:
            key: The exact storage key / path.
            data: Content bytes.
            content_type: MIME content type.
            metadata: Additional metadata.

        Returns:
            PutResult with storage key and content hash.
        """
        if not data:
            return PutResult(
                success=False,
                storage_key=key,
                content_hash="",
                content_length=0,
                error="Data must not be empty",
            )

        if self._backend == StorageBackend.IN_MEMORY and self._memory is not None:
            return self._memory.put(
                key=key,
                data=data,
                content_type=content_type,
                metadata=metadata,
            )
        elif self._backend in (StorageBackend.S3, StorageBackend.MINIO):
            if self._s3 is None:
                return PutResult(
                    success=False,
                    storage_key=key,
                    content_hash="",
                    content_length=0,
                    error="S3 backend not configured. Set S3_ENDPOINT, S3_BUCKET, S3_ACCESS_KEY, S3_SECRET_KEY.",
                )
            return self._s3.put(
                key=key,
                data=data,
                content_type=content_type,
                metadata=metadata,
            )
        else:
            return PutResult(
                success=False,
                storage_key=key,
                content_hash="",
                content_length=0,
                error="Storage backend not configured.",
            )

    async def put(
        self,
        original_url: Optional[str] = None,
        content: Optional[bytes] = None,
        content_type: str = "application/octet-stream",
        source_id: Optional[str] = None,
        document_id: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None,
        *,
        key: Optional[str] = None,
        data: Optional[bytes] = None,
    ) -> PutResult:
        """Store evidence or artifact content.

        Supports both deterministic evidence URL keys and explicit storage keys.
        """
        target_key = key
        target_data = data if data is not None else content

        if target_key:
            return await self.put_object(
                key=target_key,
                data=target_data or b"",
                content_type=content_type,
                metadata=metadata,
            )

        if not target_data:
            return PutResult(
                success=False,
                storage_key="",
                content_hash="",
                content_length=0,
                error="Content must not be empty",
            )

        # Generate deterministic key
        storage_key = generate_storage_key(original_url or "unknown", target_data, content_type)

        # Prepare metadata
        full_metadata = {
            "original_url": original_url,
            "source_id": source_id,
            "document_id": document_id,
            **(metadata or {}),
        }

        return await self.put_object(
            key=storage_key,
            data=target_data,
            content_type=content_type,
            metadata=full_metadata,
        )

    async def get(self, storage_key: str) -> GetResult:
        """Retrieve raw evidence content.

        Args:
            storage_key: The storage key.

        Returns:
            GetResult with content or error.
        """
        if self._backend == StorageBackend.IN_MEMORY and self._memory is not None:
            return self._memory.get(storage_key)
        elif self._backend in (StorageBackend.S3, StorageBackend.MINIO):
            if self._s3 is None:
                return GetResult(
                    success=False,
                    error="S3 backend not configured. Set S3_ENDPOINT, S3_BUCKET, S3_ACCESS_KEY, S3_SECRET_KEY.",
                )
            return self._s3.get(storage_key)
        return GetResult(
            success=False,
            error="Storage backend not configured.",
        )

    async def exists(self, storage_key: str) -> bool:
        """Check if an object exists.

        Args:
            storage_key: The storage key.

        Returns:
            True if the object exists.
        """
        if self._backend == StorageBackend.IN_MEMORY and self._memory is not None:
            return self._memory.exists(storage_key)
        elif self._s3 is not None:
            return self._s3.exists(storage_key)
        return False

    async def delete(self, storage_key: str) -> bool:
        """Delete an object.

        Args:
            storage_key: The storage key.

        Returns:
            True if deleted.
        """
        if self._backend == StorageBackend.IN_MEMORY and self._memory is not None:
            return self._memory.delete(storage_key)
        elif self._s3 is not None:
            return self._s3.delete(storage_key)
        return False

    async def get_availability(self, storage_key: str) -> ObjectAvailability:
        """Check object availability.

        Args:
            storage_key: The storage key.

        Returns:
            ObjectAvailability status.
        """
        if self._backend == StorageBackend.IN_MEMORY and self._memory is not None:
            if self._memory.exists(storage_key):
                return ObjectAvailability.AVAILABLE
            return ObjectAvailability.MISSING
        elif self._s3 is not None:
            if self._s3.exists(storage_key):
                return ObjectAvailability.AVAILABLE
            return ObjectAvailability.MISSING
        return ObjectAvailability.MISSING

    def clear(self) -> None:
        """Clear all stored objects (for testing)."""
        if self._memory:
            self._memory.clear()
        # S3 doesn't support bulk clear — skip for safety


# ---------------------------------------------------------------------------
# Singleton
# ---------------------------------------------------------------------------

_service: Optional[StorageService] = None


def get_storage_service(backend: Optional[StorageBackend] = None) -> StorageService:
    """Return the singleton StorageService instance for in-memory or a backend instance.

    Args:
        backend: Optional backend type override.

    Returns:
        StorageService instance.
    """
    global _service
    if backend is not None and backend != StorageBackend.IN_MEMORY:
        return StorageService(backend=backend)
    if _service is None or _service._backend != StorageBackend.IN_MEMORY:
        _service = StorageService(backend=StorageBackend.IN_MEMORY)
    return _service


def create_storage_service_from_env() -> StorageService:
    """Create or retrieve the StorageService configured from STORAGE_BACKEND env var or settings.

    Reads ``STORAGE_BACKEND`` (default ``in_memory``). Returns the shared
    singleton for in-memory testing, or a freshly configured instance for S3/MinIO.

    Returns:
        StorageService with the env-selected backend.
    """
    backend_name = os.environ.get("STORAGE_BACKEND")
    if not backend_name:
        try:
            from app.core.config import get_settings
            s = get_settings()
            backend_name = s.storage_backend or ("s3" if s.s3_bucket else "in_memory")
        except Exception:
            backend_name = "in_memory"
    backend_name = (backend_name or "in_memory").strip().lower()

    try:
        backend = StorageBackend(backend_name)
    except ValueError:
        logger.warning(
            "Unknown STORAGE_BACKEND=%r, defaulting to in_memory",
            backend_name,
        )
        backend = StorageBackend.IN_MEMORY

    if backend == StorageBackend.IN_MEMORY:
        return get_storage_service(backend=StorageBackend.IN_MEMORY)
    return StorageService(backend=backend)
