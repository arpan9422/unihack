"""Evidence storage data models and contracts.

All models are Pydantic v2 models for:
- JSON serialization
- Validation
- Checkpoint safety

Do NOT put SDK objects, clients, or runtime state into these models.
"""
from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field, field_validator


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class StorageBackend(str, Enum):
    """Storage backend type."""
    IN_MEMORY = "in_memory"
    S3 = "s3"
    MINIO = "minio"


class ObjectAvailability(str, Enum):
    """Object availability status."""
    AVAILABLE = "available"
    MISSING = "missing"
    CORRUPTED = "corrupted"


# ---------------------------------------------------------------------------
# Evidence Reference Model (checkpoint-safe)
# ---------------------------------------------------------------------------

class EvidenceReference(BaseModel):
    """JSON-safe reference to stored evidence.

    This model is checkpoint-safe and goes into LangGraph state.
    It does NOT contain the raw evidence bytes — only metadata and references.
    """

    storage_key: str = Field(
        ...,
        description="Deterministic object key in storage",
    )
    original_url: str = Field(
        ...,
        description="Original source URL of the evidence",
    )
    content_type: str = Field(
        ...,
        description="MIME content type (e.g., application/pdf)",
    )
    content_hash: str = Field(
        ...,
        description="SHA-256 hex digest of the content",
    )
    content_length: int = Field(
        ...,
        ge=0,
        description="Content size in bytes",
    )
    acquired_at: datetime = Field(
        ...,
        description="Timestamp when evidence was acquired",
    )
    source_id: Optional[str] = Field(
        None,
        description="Source identifier from Source Discovery",
    )
    document_id: Optional[str] = Field(
        None,
        description="Document identifier if assigned",
    )
    backend: StorageBackend = Field(
        StorageBackend.IN_MEMORY,
        description="Storage backend used",
    )
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Additional provenance metadata",
    )

    @field_validator("storage_key")
    @classmethod
    def _validate_storage_key(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("storage_key must not be empty")
        return v.strip()

    @field_validator("original_url")
    @classmethod
    def _validate_url(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("original_url must not be empty")
        v = v.strip()
        if not v.startswith(("http://", "https://")):
            raise ValueError("original_url must be an HTTP or HTTPS URL")
        return v

    @field_validator("content_hash")
    @classmethod
    def _validate_hash(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("content_hash must not be empty")
        v = v.strip()
        if len(v) != 64:
            raise ValueError("content_hash must be a 64-character SHA-256 hex digest")
        return v.lower()


# ---------------------------------------------------------------------------
# Storage Put Result
# ---------------------------------------------------------------------------

class PutResult(BaseModel):
    """Result of a storage put operation."""

    success: bool = Field(
        ...,
        description="Whether the operation succeeded",
    )
    storage_key: str = Field(
        ...,
        description="The object key where data was stored",
    )
    content_hash: str = Field(
        ...,
        description="SHA-256 hex digest of stored content",
    )
    content_length: int = Field(
        ...,
        ge=0,
        description="Content size in bytes",
    )
    error: Optional[str] = Field(
        None,
        description="Error message if operation failed",
    )


# ---------------------------------------------------------------------------
# Storage Get Result
# ---------------------------------------------------------------------------

class GetResult(BaseModel):
    """Result of a storage get operation."""

    success: bool = Field(
        ...,
        description="Whether the operation succeeded",
    )
    data: Optional[bytes] = Field(
        None,
        description="The retrieved content (None if not found or failed)",
    )
    content_type: Optional[str] = Field(
        None,
        description="MIME content type of the retrieved content",
    )
    content_hash: Optional[str] = Field(
        None,
        description="SHA-256 hex digest of retrieved content",
    )
    content_length: Optional[int] = Field(
        None,
        ge=0,
        description="Content size in bytes",
    )
    error: Optional[str] = Field(
        None,
        description="Error message if operation failed",
    )
