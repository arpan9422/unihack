"""Evidence Acquisition data models and contracts.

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

class EvidenceAcquisitionStatus(str, Enum):
    """Status of the Evidence Acquisition pipeline stage."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    PARTIAL = "partial"


class EvidenceItemStatus(str, Enum):
    """Status of a single evidence acquisition attempt."""

    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"


# ---------------------------------------------------------------------------
# Input model — selected source from Source Discovery
# ---------------------------------------------------------------------------

class SelectedSource(BaseModel):
    """A selected source passed from Source Discovery to Evidence Acquisition.

    Carries the information needed to acquire evidence from this source,
    including the original discovery context for provenance tracking.

    This is the input contract between Source Discovery and Evidence
    Acquisition. It preserves enough information for the acquisition
    stage to fetch content while maintaining full provenance.
    """

    normalized_url: str = Field(
        ...,
        description="Normalized HTTP/HTTPS URL",
    )
    original_url: Optional[str] = Field(
        None,
        description="Original URL before normalization",
    )
    source_type: str = Field(
        ...,
        description="Source classification (SourceType value)",
    )

    @field_validator("normalized_url")
    @classmethod
    def _validate_url(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("normalized_url must not be empty")
        v = v.strip()
        if not v.startswith(("http://", "https://")):
            raise ValueError(
                "normalized_url must be an HTTP or HTTPS URL"
            )
        return v
    title: Optional[str] = Field(
        None,
        description="Page or resource title",
    )
    domain: Optional[str] = Field(
        None,
        description="Domain name",
    )
    selection_rank: int = Field(
        ...,
        description="Selection rank (1-based)",
    )
    selection_reason: str = Field(
        ...,
        description="Human-readable selection reason",
    )
    search_provenance: Dict[str, Any] = Field(
        default_factory=dict,
        description="Search provenance metadata (query, priority, etc.)",
    )
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Additional source metadata",
    )


# ---------------------------------------------------------------------------
# Output model — acquired evidence
# ---------------------------------------------------------------------------

class EvidenceArtifact(BaseModel):
    """An external artifact (e.g., PDF) discovered during evidence acquisition."""
    url: str = Field(..., description="Original URL of the artifact")
    title: Optional[str] = Field(None, description="Title or anchor text")
    content_type: str = Field(..., description="MIME type of the artifact")
    storage_key: Optional[str] = Field(None, description="S3 object key if stored")
    parsed_text: Optional[str] = Field(None, description="Extracted text from the artifact")

class EvidenceItem(BaseModel):
    """Acquired evidence from a single source.

    Represents the result of fetching content from a selected source.
    Preserves full provenance for downstream extraction and validation.

    All fields are serializable and checkpoint-safe. No SDK objects
    or runtime state are stored in this model.
    """

    source_url: str = Field(
        ...,
        description="URL of the source",
    )
    source_type: str = Field(
        ...,
        description="Source classification",
    )
    title: Optional[str] = Field(
        None,
        description="Page or resource title",
    )
    domain: Optional[str] = Field(
        None,
        description="Domain name",
    )
    markdown: Optional[str] = Field(
        None,
        description="Extracted markdown content",
    )
    html: Optional[str] = Field(
        None,
        description="Raw HTML content (if requested)",
    )
    artifacts: List[EvidenceArtifact] = Field(
        default_factory=list,
        description="Associated document artifacts (PDFs, manuals, etc)",
    )
    content_hash: Optional[str] = Field(
        None,
        description="SHA-256 hash of the primary content for deduplication",
    )
    status: EvidenceItemStatus = Field(
        EvidenceItemStatus.SUCCESS,
        description="Acquisition status",
    )
    http_status: Optional[int] = Field(
        None,
        description="HTTP response status code",
    )
    content_length: Optional[int] = Field(
        None,
        description="Content length in characters",
    )
    acquired_at: Optional[str] = Field(
        None,
        description="ISO-8601 timestamp of acquisition",
    )
    error: Optional[str] = Field(
        None,
        description="Error message if acquisition failed",
    )
    selection_rank: Optional[int] = Field(
        None,
        description="Selection rank from Source Discovery",
    )
    selection_reason: Optional[str] = Field(
        None,
        description="Selection reason from Source Discovery",
    )
    search_provenance: Dict[str, Any] = Field(
        default_factory=dict,
        description="Search provenance metadata preserved from source",
    )
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Additional evidence metadata",
    )


# ---------------------------------------------------------------------------
# Result contract
# ---------------------------------------------------------------------------

class EvidenceAcquisitionResult(BaseModel):
    """Result contract for the Evidence Acquisition pipeline stage.

    The future Evidence Acquisition agent will populate this model
    with acquired evidence and status information.
    """

    status: EvidenceAcquisitionStatus = Field(
        EvidenceAcquisitionStatus.PENDING,
        description="Acquisition status",
    )
    evidence_items: List[EvidenceItem] = Field(
        default_factory=list,
        description="Acquired evidence items",
    )
    error: Optional[str] = Field(
        None,
        description="Error message if stage failed",
    )
    total_sources: int = Field(
        0,
        ge=0,
        description="Total sources attempted",
    )
    successful_sources: int = Field(
        0,
        ge=0,
        description="Sources successfully acquired",
    )
    failed_sources: int = Field(
        0,
        ge=0,
        description="Sources that failed acquisition",
    )
