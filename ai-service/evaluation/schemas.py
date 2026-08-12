"""
PRISM — Evaluation Pydantic Schemas
====================================
Owner: P3
Schema version: 0.1.0

These models are the Python representation of contracts/product_intelligence.schema.json.
They are the single source of truth for the Product Intelligence data shape in Python code.

P2 must populate these models before returning a response.
P1 receives the JSON-serialized form of ProductIntelligenceResponse.

Phase 3 additions:
  - DeliveryAttribute: confirmed structure from 05_GOLDEN_SAMPLE_20.json.
    value and uom are Optional[str] = None because in the real dataset
    attributes without a value appear as {"label": "Model"} with NO value
    key at all — not null, genuinely absent.

Fields marked with  # TODO: CONFIRM WITH TEAM
require team decision before finalizing.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, field_validator, model_validator

SCHEMA_VERSION = "0.1.0"


# ---------------------------------------------------------------------------
# Delivery attribute record (from the ground-truth dataset structure)
# ---------------------------------------------------------------------------

class DeliveryAttribute(BaseModel):
    """
    A single attribute record from the delivery_attributes list.

    Confirmed structure from 05_GOLDEN_SAMPLE_20.json.

    All three forms are valid in the real dataset:

        {"label": "Material", "value": "Steel", "uom": "in"}  # fully populated
        {"label": "Material", "value": "Steel"}                # no UOM
        {"label": "Model"}                                      # no value or UOM

    Design decision:
        value and uom are Optional[str] = None so that an absent key
        and an explicit null are both represented as None in Python.
        The parser must NOT manufacture values for absent keys.
    """
    label: str
    value: Optional[str] = None
    uom: Optional[str] = None

    @property
    def has_value(self) -> bool:
        """Return True if this attribute has a non-None value."""
        return self.value is not None

    @property
    def has_uom(self) -> bool:
        """Return True if this attribute has a non-None UOM."""
        return self.uom is not None



# ---------------------------------------------------------------------------
# Enumerations
# ---------------------------------------------------------------------------

class AttributeStatus(str, Enum):
    """Lifecycle status of a single product attribute."""
    VERIFIED = "verified"
    CANDIDATE = "candidate"
    MISSING = "missing"
    CONFLICTING = "conflicting"
    UNSUPPORTED = "unsupported"
    NEEDS_HUMAN_REVIEW = "needs_human_review"


class SourceType(str, Enum):
    """Type of evidence source.
    TODO: CONFIRM WITH TEAM — finalize allowed source types.
    """
    MANUFACTURER_DOCUMENT = "manufacturer_document"
    WEB_SEARCH = "web_search"
    RAG_RETRIEVAL = "rag_retrieval"
    INPUT_DATA = "input_data"
    RULE_INFERENCE = "rule_inference"


class PipelineStage(str, Enum):
    """Which pipeline stage produced this evidence."""
    EXTRACTION = "extraction"
    ENRICHMENT = "enrichment"
    RESEARCH = "research"
    VALIDATION = "validation"


class ConflictType(str, Enum):
    """Type of value conflict between sources.
    TODO: CONFIRM WITH TEAM — finalize taxonomy.
    """
    VALUE_MISMATCH = "value_mismatch"
    UNIT_MISMATCH = "unit_mismatch"
    MISSING_VS_PRESENT = "missing_vs_present"
    LOV_DISAGREEMENT = "lov_disagreement"


class ValidationStatus(str, Enum):
    """Overall validation outcome."""
    VALID = "valid"
    INVALID = "invalid"
    NEEDS_REVIEW = "needs_review"


class ValidationErrorCode(str, Enum):
    """Machine-readable error codes for validation failures."""
    LOV_VIOLATION = "LOV_VIOLATION"
    CHAR_LIMIT_EXCEEDED = "CHAR_LIMIT_EXCEEDED"
    PLACEHOLDER_VALUE = "PLACEHOLDER_VALUE"
    UNIT_INVALID = "UNIT_INVALID"
    MISSING_REQUIRED = "MISSING_REQUIRED"
    UNSUPPORTED_VALUE = "UNSUPPORTED_VALUE"
    PROVENANCE_MISSING = "PROVENANCE_MISSING"


# ---------------------------------------------------------------------------
# Provenance / Evidence
# ---------------------------------------------------------------------------

class ProvenanceEntry(BaseModel):
    """A traceable source of evidence for one or more attribute values."""
    source_type: SourceType
    url: Optional[str] = None
    evidence: Optional[str] = None
    stage: Optional[PipelineStage] = None
    timestamp: Optional[str] = None  # ISO 8601


# ---------------------------------------------------------------------------
# Conflict
# ---------------------------------------------------------------------------

class CompetingValue(BaseModel):
    """One of two or more competing values in a conflict."""
    value: str
    sources: List[ProvenanceEntry] = Field(default_factory=list)


class Conflict(BaseModel):
    """A detected disagreement between two or more sources for the same field."""
    field: str
    competing_values: List[CompetingValue] = Field(min_length=2)
    conflict_type: Optional[ConflictType] = None
    selected_value: Optional[str] = None
    selection_reason: Optional[str] = None
    requires_human_review: bool = True


# ---------------------------------------------------------------------------
# Attribute
# ---------------------------------------------------------------------------

class AttributeField(BaseModel):
    """A single product attribute enriched with confidence, status, and evidence."""
    value: Optional[str] = None
    normalized_value: Optional[str] = None
    confidence: float = Field(ge=0.0, le=1.0)
    status: AttributeStatus
    sources: List[ProvenanceEntry] = Field(default_factory=list)
    conflicts: List[Conflict] = Field(default_factory=list)
    reason: Optional[str] = None


# ---------------------------------------------------------------------------
# Product
# ---------------------------------------------------------------------------

class CategoryFields(BaseModel):
    """Category hierarchy.
    TODO: CONFIRM WITH TEAM — exact hierarchy depth and field names.
    """
    department: Optional[AttributeField] = None
    class_: Optional[AttributeField] = Field(None, alias="class")
    sub_class: Optional[AttributeField] = None

    model_config = {"populate_by_name": True}


class ProductFields(BaseModel):
    """Core product attribute fields."""
    mpn: Optional[AttributeField] = None
    brand: Optional[AttributeField] = None
    manufacturer: Optional[AttributeField] = None
    title: Optional[AttributeField] = None
    short_description: Optional[AttributeField] = None
    long_description: Optional[AttributeField] = None
    category: Optional[CategoryFields] = None
    attributes: Dict[str, AttributeField] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Quality Metrics
# ---------------------------------------------------------------------------

class QualityMetrics(BaseModel):
    """Product DNA / Health metrics computed by P3 quality scorer."""
    completeness: Optional[float] = Field(None, ge=0.0, le=1.0)
    verification: Optional[float] = Field(None, ge=0.0, le=1.0)
    conflict: Optional[float] = Field(None, ge=0.0, le=1.0)
    documentation_coverage: Optional[float] = Field(None, ge=0.0, le=1.0)
    commerce_readiness: Optional[float] = Field(None, ge=0.0, le=1.0)  # TODO: CONFIRM WITH TEAM
    overall_product_health: float = Field(ge=0.0, le=1.0)
    needs_human_review: bool


# ---------------------------------------------------------------------------
# Validation Result
# ---------------------------------------------------------------------------

class ValidationError(BaseModel):
    """A hard validation failure."""
    field: str
    code: ValidationErrorCode
    expected: Optional[str] = None
    actual: Optional[str] = None
    message: str


class ValidationWarning(BaseModel):
    """A soft validation issue."""
    field: str
    code: str
    message: str


class ValidationResult(BaseModel):
    """Output of the deterministic validation step."""
    status: ValidationStatus
    errors: List[ValidationError] = Field(default_factory=list)
    warnings: List[ValidationWarning] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Top-level ProductIntelligenceResponse
# ---------------------------------------------------------------------------

class ProductIntelligenceResponse(BaseModel):
    """
    The master output contract for PRISM.

    Defined by P3. Populated by P2. Consumed by P1 (Spring Boot) and frontend.
    """
    request_id: str
    schema_version: str = SCHEMA_VERSION
    product: ProductFields
    quality: QualityMetrics
    provenance: List[ProvenanceEntry] = Field(default_factory=list)
    conflicts: List[Conflict] = Field(default_factory=list)
    validation: ValidationResult


# ---------------------------------------------------------------------------
# Evaluation-internal models (P3 only, not exposed to P1/P2)
# ---------------------------------------------------------------------------

class EvaluationMetrics(BaseModel):
    """Field-level and aggregate metrics from the evaluator."""
    field_accuracy: Optional[float] = Field(None, ge=0.0, le=1.0)
    completeness: Optional[float] = Field(None, ge=0.0, le=1.0)
    lov_compliance: Optional[float] = Field(None, ge=0.0, le=1.0)
    unit_compliance: Optional[float] = Field(None, ge=0.0, le=1.0)
    character_compliance: Optional[float] = Field(None, ge=0.0, le=1.0)
    provenance_coverage: Optional[float] = Field(None, ge=0.0, le=1.0)


class EvaluationResult(BaseModel):
    """Output of evaluate(expected, actual). Used for regression testing."""
    case_id: str
    metrics: EvaluationMetrics
    failures: List[Dict[str, Any]] = Field(default_factory=list)
    needs_human_review: bool
    overall_pass: bool
