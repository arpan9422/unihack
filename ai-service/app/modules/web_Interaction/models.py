"""Web Interaction data models and contracts.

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

class WebInteractionStatus(str, Enum):
    """Status of the Web Interaction pipeline stage."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    PARTIAL = "partial"


class DocumentType(str, Enum):
    """Classification of discovered technical documents."""

    PDF = "pdf"
    MANUAL = "manual"
    DATASHEET = "datasheet"
    SPECIFICATION = "specification"
    TECHNICAL_DOC = "technical_doc"
    DOWNLOAD = "download"
    UNKNOWN = "unknown"


# ---------------------------------------------------------------------------
# Discovered link model
# ---------------------------------------------------------------------------

class DiscoveredLink(BaseModel):
    """A link discovered during web interaction.

    Represents a URL found on the interacted page, with classification
    and provenance information.
    """

    url: str = Field(
        ...,
        description="Discovered URL",
    )
    title: Optional[str] = Field(
        None,
        description="Link text or title",
    )
    document_type: DocumentType = Field(
        DocumentType.UNKNOWN,
        description="Classified document type",
    )
    is_relevant: bool = Field(
        False,
        description="Whether this link is relevant to product intelligence",
    )
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Additional link metadata",
    )


# ---------------------------------------------------------------------------
# Web interaction result model
# ---------------------------------------------------------------------------

class WebInteractionResult(BaseModel):
    """Result of interacting with a selected source.

    Preserves full provenance for downstream stages. Contains the
    interacted page content and all discovered links/documents.

    All fields are serializable and checkpoint-safe. No SDK objects
    or runtime state are stored in this model.
    """

    original_url: str = Field(
        ...,
        description="Original URL from SelectedSource",
    )
    final_url: Optional[str] = Field(
        None,
        description="Final URL after redirects/interaction",
    )
    source_type: str = Field(
        ...,
        description="Source classification",
    )
    title: Optional[str] = Field(
        None,
        description="Page title",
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
        description="Raw HTML content",
    )
    status: WebInteractionStatus = Field(
        WebInteractionStatus.PENDING,
        description="Interaction status",
    )
    http_status: Optional[int] = Field(
        None,
        description="HTTP response status code",
    )
    discovered_links: List[DiscoveredLink] = Field(
        default_factory=list,
        description="Links discovered on the page",
    )
    document_urls: List[str] = Field(
        default_factory=list,
        description="Relevant document/PDF URLs discovered",
    )
    error: Optional[str] = Field(
        None,
        description="Error message if interaction failed",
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
        description="Additional interaction metadata",
    )

    @field_validator("original_url")
    @classmethod
    def _validate_url(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("original_url must not be empty")
        v = v.strip()
        if not v.startswith(("http://", "https://")):
            raise ValueError(
                "original_url must be an HTTP or HTTPS URL"
            )
        return v


# ---------------------------------------------------------------------------
# Result contract
# ---------------------------------------------------------------------------

class WebInteractionBatchResult(BaseModel):
    """Batch result for multiple web interactions.

    Aggregates results from interacting with multiple selected sources
    with bounded concurrency.
    """

    status: WebInteractionStatus = Field(
        WebInteractionStatus.PENDING,
        description="Overall interaction status",
    )
    results: List[WebInteractionResult] = Field(
        default_factory=list,
        description="Interaction results (input-order preserved)",
    )
    error: Optional[str] = Field(
        None,
        description="Error message if batch failed",
    )
    total_sources: int = Field(
        0,
        ge=0,
        description="Total sources attempted",
    )
    successful_sources: int = Field(
        0,
        ge=0,
        description="Sources successfully interacted",
    )
    failed_sources: int = Field(
        0,
        ge=0,
        description="Sources that failed interaction",
    )
