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

Usage::

    from app.services.storage import get_storage_service, EvidenceReference

    service = get_storage_service()
    result = await service.put(
        original_url="https://example.com/doc.pdf",
        content=pdf_bytes,
        content_type="application/pdf",
    )
"""
from app.services.storage.models import (
    EvidenceReference,
    GetResult,
    ObjectAvailability,
    PutResult,
    StorageBackend,
)
from app.services.storage.service import (
    StorageService,
    _compute_content_hash,
    generate_storage_key,
    get_storage_service,
)
from app.services.storage.s3_storage import S3Storage, create_s3_storage_from_env

__all__ = [
    "EvidenceReference",
    "GetResult",
    "ObjectAvailability",
    "PutResult",
    "StorageBackend",
    "StorageService",
    "S3Storage",
    "_compute_content_hash",
    "generate_storage_key",
    "get_storage_service",
    "create_s3_storage_from_env",
]
