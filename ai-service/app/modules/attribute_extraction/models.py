"""Attribute Extraction data models and contracts.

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

class ExtractionStatus(str, Enum):
    """Status of a single extracted attribute."""

    EXTRACTED = "extracted"
    UNCERTAIN = "uncertain"
    FAILED = "failed"


class AttributeExtractionStatus(str, Enum):
    """Status of the Attribute Extraction pipeline stage."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    PARTIAL = "partial"


# ---------------------------------------------------------------------------
# Extracted Entity Relationships
# ---------------------------------------------------------------------------

class EntityRelationships(BaseModel):
    """Explicit entity relationships extracted from the source to anchor the product."""
    
    product_name: Optional[str] = Field(None, description="Extracted product name")
    brand: Optional[str] = Field(None, description="Extracted brand")
    manufacturer: Optional[str] = Field(None, description="Extracted manufacturer")
    mpn: Optional[str] = Field(None, description="Extracted Manufacturer Part Number")
    model: Optional[str] = Field(None, description="Extracted Model")

# ---------------------------------------------------------------------------
# Extracted attribute
# ---------------------------------------------------------------------------

class ExtractedAttribute(BaseModel):
    """A single extracted product attribute.

    Represents one attribute extracted from evidence, with confidence
    and full provenance back to the source evidence.

    All fields are serializable and checkpoint-safe.
    """

    attribute_name: str = Field(
        ...,
        description="Name of the extracted attribute (e.g. 'weight', 'material')",
    )
    value: Optional[str] = Field(
        None,
        description="Extracted value as a string",
    )
    normalized_value: Optional[str] = Field(
        None,
        description="Normalized representation of the value",
    )
    unit: Optional[str] = Field(
        None,
        description="Unit of measurement (e.g. 'kg', 'mm', 'V')",
    )
    product_match_confidence: float = Field(
        1.0,
        ge=0.0,
        le=1.0,
        description="Confidence (0.0 to 1.0) that the local surrounding text where this value was found is actively describing the requested product, rather than an accessory, a related item, or a generic site footer.",
    )
    attribute_confidence: float = Field(
        1.0,
        ge=0.0,
        le=1.0,
        description="Confidence (0.0 to 1.0) that this value represents the attribute and semantically belongs to this product category.",
    )
    confidence: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Overall confidence score (usually min(product_match_confidence, attribute_confidence))",
    )
    is_discovered: bool = Field(
        False,
        description="True if this attribute was dynamically discovered from the text rather than being in the expected profile.",
    )
    status: ExtractionStatus = Field(
        ExtractionStatus.EXTRACTED,
        description="Extraction status for this attribute",
    )
    evidence_source_url: str = Field(
        ...,
        description="URL of the evidence source that produced this attribute",
    )
    supporting_text: Optional[str] = Field(
        None,
        description="Text snippet from evidence that justified the value",
    )
    search_provenance: Dict[str, Any] = Field(
        default_factory=dict,
        description="Search provenance metadata preserved from upstream",
    )
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Additional attribute metadata",
    )

    @field_validator("attribute_name")
    @classmethod
    def _validate_attribute_name(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("attribute_name must not be empty")
        return v.strip()


# ---------------------------------------------------------------------------
# Result contract
# ---------------------------------------------------------------------------

class AttributeExtractionResult(BaseModel):
    """Result contract for the Attribute Extraction pipeline stage.

    Contains extracted attributes, entity relationships, and aggregate counts.
    """

    status: AttributeExtractionStatus = Field(
        AttributeExtractionStatus.PENDING,
        description="Extraction stage status",
    )
    entities: Optional[EntityRelationships] = Field(
        None,
        description="Extracted entity relationships to anchor the product",
    )
    attributes: List[ExtractedAttribute] = Field(
        default_factory=list,
        description="Extracted attributes",
    )
    error: Optional[str] = Field(
        None,
        description="Error message if stage failed",
    )
    total_attributes: int = Field(
        0,
        ge=0,
        description="Total attributes attempted",
    )
    extracted_count: int = Field(
        0,
        ge=0,
        description="Attributes successfully extracted",
    )
    uncertain_count: int = Field(
        0,
        ge=0,
        description="Attributes with uncertain extraction",
    )
    failed_count: int = Field(
        0,
        ge=0,
        description="Attributes that failed extraction",
    )


# ---------------------------------------------------------------------------
# Enrichment contract
# ---------------------------------------------------------------------------

class EnrichmentStatus(str, Enum):
    """Status of the enrichment stage for a single attribute."""

    PENDING = "pending"
    ENRICHED = "enriched"
    NOT_ENRICHED = "not_enriched"
    FAILED = "failed"


class EnrichedAttribute(BaseModel):
    """An extracted attribute with optional enrichment metadata.

    Preserves the original ExtractedAttribute exactly. Enrichment
    metadata is additive — a future enrichment stage may populate
    it, but this contract is valid even when enrichment has not run.

    All fields are serializable and checkpoint-safe.
    """

    original: ExtractedAttribute = Field(
        ...,
        description="The original extracted attribute, preserved exactly",
    )
    enrichment_status: EnrichmentStatus = Field(
        EnrichmentStatus.PENDING,
        description="Current enrichment status for this attribute",
    )
    enrichment_source: Optional[str] = Field(
        None,
        description="Source of enrichment data (e.g. 'cross_reference', 'spec_database')",
    )
    enrichment_notes: Optional[str] = Field(
        None,
        description="Human-readable notes about what enrichment was done",
    )
