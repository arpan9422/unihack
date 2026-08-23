"""Canonical Product Intelligence Response models.

Directly models the canonical master output contract defined in
contracts/product_intelligence.schema.json (Schema version 0.1.0).

This module provides Pydantic models for:
  - ProductIntelligenceResponse
  - CanonicalProductFields
  - CanonicalAttributeField
  - CanonicalProvenanceEntry
  - CanonicalConflict
  - CanonicalQualityMetrics
  - CanonicalValidationResult
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class CanonicalProvenanceEntry(BaseModel):
    """A traceable source of evidence for one or more attribute values."""

    source_type: str = Field(
        ...,
        description="Source type: manufacturer_document, web_search, rag_retrieval, input_data, rule_inference",
    )
    url: Optional[str] = Field(
        None,
        description="URL of the source document, if available",
    )
    evidence: Optional[str] = Field(
        None,
        description="Verbatim snippet or summarized evidence text",
    )
    stage: Optional[str] = Field(
        None,
        description="Which pipeline stage produced this evidence: extraction, enrichment, research, validation",
    )
    timestamp: Optional[str] = Field(
        None,
        description="ISO 8601 timestamp when this evidence was retrieved",
    )


class CanonicalConflictCompetingValue(BaseModel):
    """Competing value entry within a conflict."""

    value: str = Field(..., description="Competing attribute value")
    sources: List[CanonicalProvenanceEntry] = Field(
        default_factory=list,
        description="Sources supporting this competing value",
    )


class CanonicalConflict(BaseModel):
    """A detected disagreement between two or more sources for the same field."""

    field: str = Field(..., description="The attribute name where the conflict exists")
    competing_values: List[CanonicalConflictCompetingValue] = Field(
        default_factory=list,
        description="Two or more values from different sources that disagree",
    )
    conflict_type: Optional[str] = Field(
        "value_mismatch",
        description="Conflict type: value_mismatch, unit_mismatch, missing_vs_present, lov_disagreement",
    )
    selected_value: Optional[str] = Field(
        None,
        description="The value chosen by the system, if a resolution was attempted",
    )
    selection_reason: Optional[str] = Field(
        None,
        description="Why this value was selected over the alternatives",
    )
    requires_human_review: Optional[bool] = Field(
        False,
        description="Whether this conflict could not be resolved automatically",
    )


class CanonicalAttributeField(BaseModel):
    """A single product attribute enriched with confidence, status and evidence."""

    value: Optional[str] = Field(
        None,
        description="The final selected value for this attribute. Null if missing",
    )
    normalized_value: Optional[str] = Field(
        None,
        description="Normalized form of the value",
    )
    unit: Optional[str] = Field(
        None,
        description="Unit of measurement",
    )
    confidence: float = Field(
        0.0,
        ge=0.0,
        le=1.0,
        description="Evidence-based confidence score",
    )
    status: str = Field(
        "candidate",
        description="Lifecycle status: verified, candidate, missing, conflicting, unsupported, needs_human_review",
    )
    sources: List[CanonicalProvenanceEntry] = Field(
        default_factory=list,
        description="Evidence sources supporting this specific attribute value",
    )
    conflicts: List[CanonicalConflict] = Field(
        default_factory=list,
        description="Conflict records relevant to this specific field",
    )
    reason: Optional[str] = Field(
        None,
        description="Human-readable explanation of how this value was determined",
    )


class CanonicalCategoryHierarchy(BaseModel):
    """Product category hierarchy structure."""

    department: Optional[CanonicalAttributeField] = Field(
        None, description="Department category level"
    )
    class_: Optional[CanonicalAttributeField] = Field(
        None, alias="class", description="Class category level"
    )
    sub_class: Optional[CanonicalAttributeField] = Field(
        None, description="Sub-class category level"
    )

    model_config = {"populate_by_name": True}


class CanonicalProductFields(BaseModel):
    """Core product fields defined by canonical contract."""

    mpn: Optional[CanonicalAttributeField] = Field(
        None, description="Manufacturer part number / model number"
    )
    brand: Optional[CanonicalAttributeField] = Field(
        None, description="Brand name"
    )
    manufacturer: Optional[CanonicalAttributeField] = Field(
        None, description="Manufacturer name"
    )
    title: Optional[CanonicalAttributeField] = Field(
        None, description="Product title / name"
    )
    short_description: Optional[CanonicalAttributeField] = Field(
        None, description="Short description"
    )
    long_description: Optional[CanonicalAttributeField] = Field(
        None, description="Long description"
    )
    category: Optional[CanonicalCategoryHierarchy] = Field(
        None, description="Category hierarchy"
    )
    attributes: Dict[str, CanonicalAttributeField] = Field(
        default_factory=dict,
        description="Additional product attributes as key-value map of AttributeField objects",
    )


class CanonicalQualityMetrics(BaseModel):
    """Product DNA / Health metrics computed for canonical contract."""

    completeness: Optional[float] = Field(
        None,
        ge=0.0,
        le=1.0,
        description="Required fields populated / total required fields",
    )
    verification: Optional[float] = Field(
        None,
        ge=0.0,
        le=1.0,
        description="Verified fields / total non-missing fields",
    )
    conflict: Optional[float] = Field(
        None,
        ge=0.0,
        le=1.0,
        description="Conflict-free fields / total fields",
    )
    documentation_coverage: Optional[float] = Field(
        None,
        ge=0.0,
        le=1.0,
        description="Fields with acceptable evidence / fields requiring evidence",
    )
    commerce_readiness: Optional[float] = Field(
        None,
        description="Commerce readiness metric (null if unconfirmed)",
    )
    overall_product_health: float = Field(
        0.0,
        ge=0.0,
        le=1.0,
        description="Weighted composite quality health score",
    )
    needs_human_review: bool = Field(
        False,
        description="True if the product failed a quality gate and requires manual review",
    )


class CanonicalValidationError(BaseModel):
    """Hard validation error on a product field."""

    field: str = Field(..., description="Which field failed")
    code: str = Field(
        ...,
        description="Machine-readable error code (e.g. VALIDATION_FAILED, LOV_VIOLATION, MISSING_REQUIRED)",
    )
    expected: Optional[str] = Field(None, description="Expected value or constraint")
    actual: Optional[str] = Field(None, description="Actual extracted value")
    message: str = Field(..., description="Human-readable error explanation")


class CanonicalValidationWarning(BaseModel):
    """Soft validation warning on a product field."""

    field: str = Field(..., description="Which field has a warning")
    code: str = Field(..., description="Machine-readable warning code")
    message: str = Field(..., description="Human-readable warning explanation")


class CanonicalValidationResult(BaseModel):
    """Output of the validation step."""

    status: str = Field(
        "valid",
        description="Overall validation outcome: valid, invalid, needs_review",
    )
    errors: List[CanonicalValidationError] = Field(
        default_factory=list,
        description="Hard failures that must be corrected",
    )
    warnings: List[CanonicalValidationWarning] = Field(
        default_factory=list,
        description="Soft issues that should be reviewed",
    )


class ProductIntelligenceResponse(BaseModel):
    """Master output contract matching contracts/product_intelligence.schema.json (0.1.0)."""

    request_id: str = Field(
        ...,
        description="Unique trace ID linking this response to the originating request",
    )
    schema_version: str = Field(
        "0.1.0",
        description="SemVer string of this contract version (0.1.0)",
    )
    product: CanonicalProductFields = Field(
        ...,
        description="Core and extracted product fields enriched with confidence and provenance",
    )
    quality: CanonicalQualityMetrics = Field(
        ...,
        description="Product DNA and quality health metrics",
    )
    provenance: List[CanonicalProvenanceEntry] = Field(
        default_factory=list,
        description="Ordered list of evidence sources used during extraction and enrichment",
    )
    conflicts: List[CanonicalConflict] = Field(
        default_factory=list,
        description="List of detected conflicts between sources for the same field",
    )
    validation: CanonicalValidationResult = Field(
        ...,
        description="Validation outcome, errors, and warnings",
    )
