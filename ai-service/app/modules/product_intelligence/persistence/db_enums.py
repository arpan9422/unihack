"""Database enum mappings from pipeline enums to Spring Boot schema enums.

The database enums are defined by the Spring Boot Flyway migrations.
This module maps our internal pipeline enums to the exact database enum
values. No database enum value is invented or simplified.
"""
from __future__ import annotations

from enum import Enum
from typing import Optional

from app.modules.attribute_extraction.conflict_detector import (
    ConflictType as InternalConflictType,
)
from app.modules.attribute_extraction.models import ExtractionStatus
from app.modules.attribute_extraction.resolution import ResolutionMethod
from app.modules.attribute_extraction.validator import ValidationStatus
from app.modules.evidence_acquisition.models import EvidenceItemStatus
from app.modules.source_discovery.models import SourceType, DiscoveryMethod


# ---------------------------------------------------------------------------
# Database enums (exact values from the Spring Boot schema)
# Verified from live PostgreSQL: SELECT enumlabel FROM pg_enum ...
# ---------------------------------------------------------------------------

class DBJobType(str, Enum):
    FULL_ENRICHMENT = "FULL_ENRICHMENT"
    ATTRIBUTE_EXTRACTION = "ATTRIBUTE_EXTRACTION"
    GAP_ANALYSIS = "GAP_ANALYSIS"
    RE_EVALUATION = "RE_EVALUATION"


class DBJobStatus(str, Enum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    COMPLETED_WITH_CONFLICTS = "COMPLETED_WITH_CONFLICTS"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class DBSourceType(str, Enum):
    MANUFACTURER_WEBSITE = "MANUFACTURER_WEBSITE"
    DISTRIBUTOR_WEBSITE = "DISTRIBUTOR_WEBSITE"
    DATASHEET_PDF = "DATASHEET_PDF"
    USER_MANUAL = "USER_MANUAL"
    CERTIFICATION = "CERTIFICATION"
    CATALOGUE_CSV = "CATALOGUE_CSV"
    AGGREGATOR = "AGGREGATOR"


class DBAttributeStatus(str, Enum):
    VERIFIED = "VERIFIED"
    UNVERIFIED = "UNVERIFIED"
    CONFLICT = "CONFLICT"
    MISSING = "MISSING"
    DRAFT = "DRAFT"


class DBValidationStatus(str, Enum):
    PASSED = "PASSED"
    FAILED = "FAILED"
    WARNING = "WARNING"
    NOT_CHECKED = "NOT_CHECKED"


class DBConflictStatus(str, Enum):
    OPEN = "OPEN"
    UNDER_REVIEW = "UNDER_REVIEW"
    RESOLVED = "RESOLVED"
    DISMISSED = "DISMISSED"


class DBConflictType(str, Enum):
    VALUE_MISMATCH = "VALUE_MISMATCH"
    UNIT_MISMATCH = "UNIT_MISMATCH"
    VARIANT_MISMATCH = "VARIANT_MISMATCH"
    SOURCE_DISAGREEMENT = "SOURCE_DISAGREEMENT"
    OUTDATED_SOURCE = "OUTDATED_SOURCE"


class DBResolutionMethod(str, Enum):
    MANUAL_OVERRIDE = "MANUAL_OVERRIDE"
    HIGHEST_CONFIDENCE = "HIGHEST_CONFIDENCE"
    MANUFACTURER_PRIORITY = "MANUFACTURER_PRIORITY"
    AI_CONSENSUS = "AI_CONSENSUS"


class DBExtractionMethod(str, Enum):
    WEB_EXTRACTION = "WEB_EXTRACTION"
    PDF_OCR = "PDF_OCR"
    RAG = "RAG"
    LLM_INFERENCE = "LLM_INFERENCE"
    MANUAL_ENTRY = "MANUAL_ENTRY"
    SYSTEM_INFERRED = "SYSTEM_INFERRED"


class DBReportStatus(str, Enum):
    PENDING = "PENDING"
    GENERATING = "GENERATING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class DBReportType(str, Enum):
    COMPLIANCE = "COMPLIANCE"
    GAP_ANALYSIS = "GAP_ANALYSIS"
    EXPORT_SUMMARY = "EXPORT_SUMMARY"
    AUDIT_TRAIL = "AUDIT_TRAIL"
    QUALITY_SCORE = "QUALITY_SCORE"


class DBReportFormat(str, Enum):
    PDF = "PDF"
    JSON = "JSON"
    CSV = "CSV"
    HTML = "HTML"


# ---------------------------------------------------------------------------
# Mapping functions
# ---------------------------------------------------------------------------

_SOURCE_TYPE_MAP: dict[str, DBSourceType] = {
    "official": DBSourceType.MANUFACTURER_WEBSITE,
    "manufacturer": DBSourceType.MANUFACTURER_WEBSITE,
    "retailer": DBSourceType.DISTRIBUTOR_WEBSITE,
    "review": DBSourceType.AGGREGATOR,
    "news": DBSourceType.AGGREGATOR,
    "forum": DBSourceType.AGGREGATOR,
    "social": DBSourceType.AGGREGATOR,
    "documentation": DBSourceType.USER_MANUAL,
    "other": DBSourceType.AGGREGATOR,
}

_DB_SOURCE_TYPE_MAP: dict[DBSourceType, str] = {v: v.value for v in DBSourceType}


def map_source_type(source_type: str | SourceType | None) -> DBSourceType:
    """Map internal source type to DB source type."""
    if source_type is None:
        return DBSourceType.AGGREGATOR
    val = source_type.value if isinstance(source_type, Enum) else source_type
    val = val.lower().strip()
    return _SOURCE_TYPE_MAP.get(val, DBSourceType.AGGREGATOR)


def map_validation_status(vs: ValidationStatus | str | None) -> DBValidationStatus:
    """Map internal validation status to DB validation status."""
    if vs is None:
        return DBValidationStatus.NOT_CHECKED
    if isinstance(vs, str):
        val = vs.lower().strip()
        if val in ("valid", "passed"):
            return DBValidationStatus.PASSED
        elif val in ("invalid", "failed"):
            return DBValidationStatus.FAILED
        elif val in ("warning",):
            return DBValidationStatus.WARNING
        return DBValidationStatus.NOT_CHECKED
    mapping = {
        ValidationStatus.VALID: DBValidationStatus.PASSED,
        ValidationStatus.INVALID: DBValidationStatus.FAILED,
        ValidationStatus.WARNING: DBValidationStatus.WARNING,
    }
    return mapping.get(vs, DBValidationStatus.NOT_CHECKED)


def map_attribute_validation_to_db_status(
    vs: ValidationStatus | str | None,
    *,
    has_conflict: bool = False,
) -> DBAttributeStatus:
    """Map validation status + conflict state to DB attribute status."""
    if has_conflict:
        return DBAttributeStatus.CONFLICT
    if vs is None:
        return DBAttributeStatus.UNVERIFIED
    if isinstance(vs, str):
        val = vs.lower().strip()
        if val in ("valid", "passed"):
            return DBAttributeStatus.VERIFIED
        elif val in ("invalid", "failed"):
            return DBAttributeStatus.MISSING
        elif val in ("warning",):
            return DBAttributeStatus.UNVERIFIED
        return DBAttributeStatus.UNVERIFIED
    mapping = {
        ValidationStatus.VALID: DBAttributeStatus.VERIFIED,
        ValidationStatus.INVALID: DBAttributeStatus.MISSING,
        ValidationStatus.WARNING: DBAttributeStatus.UNVERIFIED,
    }
    return mapping.get(vs, DBAttributeStatus.UNVERIFIED)


def map_conflict_type(ct: InternalConflictType) -> DBConflictType:
    """Map internal conflict type to DB conflict type."""
    mapping = {
        InternalConflictType.CONFLICT: DBConflictType.VALUE_MISMATCH,
    }
    return mapping.get(ct, DBConflictType.SOURCE_DISAGREEMENT)


def map_resolution_method(rm: Optional[ResolutionMethod]) -> Optional[DBResolutionMethod]:
    """Map internal resolution method to DB resolution method."""
    if rm is None:
        return None
    mapping = {
        ResolutionMethod.SOURCE_PRIORITY: DBResolutionMethod.MANUFACTURER_PRIORITY,
        ResolutionMethod.CONFIDENCE: DBResolutionMethod.HIGHEST_CONFIDENCE,
        ResolutionMethod.MAJORITY: DBResolutionMethod.AI_CONSENSUS,
        ResolutionMethod.LLM: DBResolutionMethod.HIGHEST_CONFIDENCE,
        ResolutionMethod.MANUAL: DBResolutionMethod.MANUAL_OVERRIDE,
    }
    return mapping.get(rm, DBResolutionMethod.HIGHEST_CONFIDENCE)


def map_document_type_to_extraction_method(
    dt: EvidenceItemStatus,
) -> DBExtractionMethod:
    """Map evidence document type to extraction method."""
    mapping = {
        EvidenceItemStatus.DOWNLOADED: DBExtractionMethod.WEB_EXTRACTION,
        EvidenceItemStatus.PARSED: DBExtractionMethod.WEB_EXTRACTION,
        EvidenceItemStatus.READY: DBExtractionMethod.WEB_EXTRACTION,
    }
    return mapping.get(dt, DBExtractionMethod.WEB_EXTRACTION)
