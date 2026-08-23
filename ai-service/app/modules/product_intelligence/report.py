"""Product Intelligence Final Report & Canonical Contract Adapter.

Constructs a clean, stable, auditable final result contract from the
intelligence produced by either the standard Product Intelligence pipeline
or the bounded feedback workflow.

This module is a pure result-construction layer. It does NOT:
- Call any LLM
- Call the web acquisition service
- Access databases directly
- Modify any input results
- Implement new intelligence logic
- Implement new resolution strategies
- Implement new gap detection

Public API:
    build_product_intelligence_report(result, ...) -> ProductIntelligenceReport
    ProductIntelligenceReport.to_canonical_response() -> ProductIntelligenceResponse
    ProductIntelligenceReport.to_canonical_dict() -> Dict[str, Any]
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Union
from uuid import uuid4
import logging

logger = logging.getLogger(__name__)

from pydantic import BaseModel, Field

from app.modules.attribute_extraction.conflict_detector import (
    AttributeConflict,
    ConflictValue,
)
from app.modules.attribute_extraction.models import (
    EnrichedAttribute,
    ExtractedAttribute,
    ExtractionStatus,
    EntityRelationships,
)
from app.modules.attribute_extraction.pipeline import (
    AttributeIntelligenceResult,
    PipelineStatus,
)
from app.modules.attribute_extraction.resolution import (
    ResolutionResult,
    ResolutionStatus,
)
from app.modules.attribute_extraction.validator import (
    AttributeValidationResult,
)
from app.modules.evidence_acquisition.models import (
    EvidenceItem,
)
from app.modules.gap_detection.models import GapDetectionResult
from app.modules.product_intelligence.canonical_report import (
    CanonicalAttributeField,
    CanonicalCategoryHierarchy,
    CanonicalConflict,
    CanonicalConflictCompetingValue,
    CanonicalProductFields,
    CanonicalProvenanceEntry,
    CanonicalQualityMetrics,
    CanonicalValidationError,
    CanonicalValidationResult,
    CanonicalValidationWarning,
    ProductIntelligenceResponse,
)
from app.modules.product_intelligence.feedback import (
    ProductIntelligenceFeedbackResult,
    ProductIntelligenceFeedbackRound,
    ProductIntelligenceFeedbackStatus,
)
from app.modules.product_intelligence.pipeline import (
    ProductIntelligenceResult,
    ProductIntelligenceStatus,
)
from app.modules.source_discovery.models import CandidateSource, ProductContext


# ---------------------------------------------------------------------------
# Report model
# ---------------------------------------------------------------------------

class ProductIntelligenceReport(BaseModel):
    """Final, auditable product intelligence report.

    Constructed from the Product Intelligence or Feedback workflow result.
    Preserves complete intelligence lineage including evidence, sources, gaps,
    conflicts, resolutions, and feedback history.

    All fields are JSON-serializable. No SDK objects or runtime state.
    """

    # --- Identity ---
    product_context: ProductContext = Field(
        ...,
        description="Original product context",
    )
    product_id: Optional[str] = Field(
        None,
        description="Product identifier (if provided by caller)",
    )
    job_id: Optional[str] = Field(
        None,
        description="Job identifier (if provided by caller)",
    )
    project_id: Optional[str] = Field(
        None,
        description="Project identifier (if provided by caller)",
    )

    # --- Execution ---
    status: ProductIntelligenceFeedbackStatus = Field(
        ...,
        description="Overall feedback loop status",
    )
    total_feedback_rounds: int = Field(
        0,
        description="Total number of feedback rounds executed",
    )

    # --- Initial intelligence ---
    initial_intelligence: AttributeIntelligenceResult = Field(
        ...,
        description="Intelligence from the initial PI run (before feedback)",
    )
    entities: Optional[EntityRelationships] = Field(
        None,
        description="Core entity relationships extracted to anchor the product",
    )

    # --- Final intelligence ---
    final_intelligence: AttributeIntelligenceResult = Field(
        ...,
        description="Best available intelligence after all feedback rounds",
    )
    final_attributes: List[ExtractedAttribute] = Field(
        default_factory=list,
        description="Final normalized attributes from the best intelligence",
    )
    final_enriched_attributes: List[EnrichedAttribute] = Field(
        default_factory=list,
        description="Final enriched attributes",
    )
    final_validation_results: List[AttributeValidationResult] = Field(
        default_factory=list,
        description="Final validation results",
    )
    final_conflicts: List[AttributeConflict] = Field(
        default_factory=list,
        description="Final detected conflicts",
    )
    final_resolutions: List[ResolutionResult] = Field(
        default_factory=list,
        description="Final resolution results",
    )

    # --- Evidence ---
    evidence_items: List[EvidenceItem] = Field(
        default_factory=list,
        description="All evidence items from acquisition",
    )
    selected_sources: List[CandidateSource] = Field(
        default_factory=list,
        description="Selected sources from source discovery",
    )

    # --- Gap analysis ---
    initial_gaps: GapDetectionResult = Field(
        default_factory=lambda: GapDetectionResult(),
        description="Initial gap detection result",
    )
    final_gaps: GapDetectionResult = Field(
        default_factory=lambda: GapDetectionResult(),
        description="Final gap detection result",
    )
    gaps_addressed: List[str] = Field(
        default_factory=list,
        description="All gap attribute names addressed across all rounds",
    )
    gaps_remaining: List[str] = Field(
        default_factory=list,
        description="Gap attribute names still remaining",
    )

    # --- Counts (derived from contained results) ---
    total_attributes: int = Field(
        0,
        description="Total attributes in final intelligence",
    )
    valid_attributes: int = Field(
        0,
        description="Number of valid attributes in final intelligence",
    )
    invalid_attributes: int = Field(
        0,
        description="Number of invalid attributes in final intelligence",
    )
    uncertain_attributes: int = Field(
        0,
        description="Number of uncertain attributes in final intelligence",
    )
    conflict_count: int = Field(
        0,
        description="Number of detected conflicts in final intelligence",
    )
    resolved_conflict_count: int = Field(
        0,
        description="Number of resolved conflicts in final intelligence",
    )
    unresolved_conflict_count: int = Field(
        0,
        description="Number of unresolved conflicts in final intelligence",
    )
    evidence_source_count: int = Field(
        0,
        description="Total unique evidence sources acquired",
    )

    # --- Feedback history ---
    rounds: List[ProductIntelligenceFeedbackRound] = Field(
        default_factory=list,
        description="All feedback round results",
    )

    # --- Evidence Intelligence (RAG + Graph) ---
    evidence_intelligence_result: Optional[dict] = Field(
        None,
        description="Serialized EvidenceIntelligenceResult (RAG indexing + Graph ingestion)",
    )

    # --- Error ---
    error: Optional[str] = Field(
        None,
        description="Error message if pipeline failed",
    )

    def to_canonical_response(self) -> ProductIntelligenceResponse:
        """Transform this ProductIntelligenceReport into the canonical master response contract.

        Conforms strictly to contracts/product_intelligence.schema.json (0.1.0).
        """
        req_id = self.job_id or self.product_id or f"req-{uuid4()}"

        # 1. Map Provenance Entries
        provenance_entries: List[CanonicalProvenanceEntry] = []
        for ev in self.evidence_items:
            src_type = "manufacturer_document" if ev.source_type == "official" else "web_search"
            provenance_entries.append(
                CanonicalProvenanceEntry(
                    source_type=src_type,
                    url=ev.source_url,
                    evidence=ev.title or f"Evidence from {ev.domain or ev.source_url}",
                    stage="extraction",
                    timestamp=None,
                )
            )

        # 2. Map Conflicts
        canonical_conflicts: List[CanonicalConflict] = []
        for c in self.final_conflicts:
            comp_values = [
                CanonicalConflictCompetingValue(
                    value=cv.normalized_value or cv.value,
                    sources=[
                        CanonicalProvenanceEntry(
                            source_type="web_search",
                            url=cv.evidence_source_url,
                            evidence=cv.supporting_text or f"Candidate from {cv.evidence_source_url}",
                            stage="extraction",
                        )
                    ] if cv.evidence_source_url else [],
                )
                for cv in c.values
            ]

            res = next((r for r in self.final_resolutions if r.attribute_name == c.attribute_name), None)
            res_val = None
            res_reason = None
            is_resolved = False
            if res is not None:
                res_status = getattr(res, "status", None)
                if hasattr(res_status, "value"):
                    res_status = res_status.value
                if res_status in ("resolved", ResolutionStatus.RESOLVED):
                    is_resolved = True
                    res_attr = getattr(res, "resolved_attribute", None)
                    if res_attr:
                        res_val = getattr(res_attr, "normalized_value", None) or getattr(res_attr, "value", None)
                        res_reason = getattr(res_attr, "resolution_reason", None)

            c_type = getattr(c, "conflict_type", None)
            c_type_str = c_type.value if hasattr(c_type, "value") else str(c_type or "value_mismatch")
            if c_type_str == "conflict":
                c_type_str = "value_mismatch"

            canonical_conflicts.append(
                CanonicalConflict(
                    field=c.attribute_name,
                    competing_values=comp_values,
                    conflict_type=c_type_str,
                    selected_value=res_val,
                    selection_reason=res_reason,
                    requires_human_review=not is_resolved,
                )
            )

        conflict_by_field = {c.field: c for c in canonical_conflicts}

        # 3. Map Validation Results
        val_errors: List[CanonicalValidationError] = []
        val_warnings: List[CanonicalValidationWarning] = []
        val_map: Dict[str, AttributeValidationResult] = {}

        for vr in self.final_validation_results:
            attr_name = (
                vr.attribute.attribute_name
                if hasattr(vr, "attribute") and vr.attribute
                else None
            )
            if attr_name:
                val_map[attr_name] = vr

            if not vr.is_valid:
                val_errors.append(
                    CanonicalValidationError(
                        field=attr_name or "unknown",
                        code="VALIDATION_FAILED",
                        expected=None,
                        actual=getattr(vr.attribute, "value", None) if hasattr(vr, "attribute") else None,
                        message=f"Validation check failed for {attr_name}",
                    )
                )

        # 4. Map Attributes & Product Core Fields
        def _make_field(
            val: Optional[str],
            norm_val: Optional[str],
            conf: float,
            attr_name: str,
            evidence_url: Optional[str] = None,
            supporting_text: Optional[str] = None,
            unit: Optional[str] = None,
        ) -> CanonicalAttributeField:
            val_res = val_map.get(attr_name)
            has_conflict = attr_name in conflict_by_field

            # Determine lifecycle status
            if has_conflict:
                status = "conflicting"
            elif val_res is not None:
                status = "verified" if val_res.is_valid else "missing"
            elif val is not None:
                status = "candidate"
            else:
                status = "missing"

            sources = []
            if evidence_url:
                sources.append(
                    CanonicalProvenanceEntry(
                        source_type="web_search",
                        url=evidence_url,
                        evidence=supporting_text,
                        stage="extraction",
                    )
                )

            matching_conflicts = [conflict_by_field[attr_name]] if has_conflict else []

            return CanonicalAttributeField(
                value=val,
                normalized_value=norm_val or val,
                unit=unit,
                confidence=conf,
                status=status,
                sources=sources,
                conflicts=matching_conflicts,
                reason=supporting_text,
            )

        logger.info("📋 [Reporting] Constructing Canonical Product Report...")
        logger.info("📋 [Reporting] Mapping %d final extracted attributes to Canonical payload.", len(self.final_attributes))
        attr_dict: Dict[str, CanonicalAttributeField] = {}
        for a in self.final_attributes:
            attr_dict[a.attribute_name] = _make_field(
                val=a.value,
                norm_val=a.normalized_value,
                conf=a.confidence,
                attr_name=a.attribute_name,
                evidence_url=a.evidence_source_url,
                supporting_text=a.supporting_text,
                unit=getattr(a, "unit", None),
            )

        # Product core identity fields
        ctx = self.product_context
        
        # Grab entities if available
        ent = self.entities
        ent_mpn = getattr(ent, "mpn", None) or getattr(ent, "model", None) if ent else None
        ent_brand = getattr(ent, "brand", None) if ent else None
        ent_manuf = getattr(ent, "manufacturer", None) if ent else None
        ent_title = getattr(ent, "product_name", None) if ent else None
        
        mpn_val = ctx.model_number or ent_mpn or getattr(attr_dict.get("model_number") or attr_dict.get("mpn") or attr_dict.get("part_number"), "value", None)
        brand_val = ctx.brand or ent_brand or getattr(attr_dict.get("brand") or attr_dict.get("brand_name"), "value", None)
        manuf_val = ctx.manufacturer or ent_manuf or getattr(attr_dict.get("manufacturer") or attr_dict.get("manufacturer_name"), "value", None)
        title_val = ctx.product_name or ent_title or getattr(attr_dict.get("title") or attr_dict.get("product_name"), "value", None)
        short_desc_val = getattr(attr_dict.get("short_desc") or attr_dict.get("short_description") or attr_dict.get("description"), "value", None)
        long_desc_val = getattr(attr_dict.get("long_desc") or attr_dict.get("long_description"), "value", None)
        desc_val = ctx.description or short_desc_val

        # Category Hierarchy resolution
        cat_attr = attr_dict.get("category")
        cat_val = getattr(cat_attr, "value", None) if cat_attr else None
        
        dept_val = ctx.category or cat_val
        class_val = cat_val if ctx.category and cat_val and str(ctx.category).lower() != str(cat_val).lower() else None

        product_fields = CanonicalProductFields(
            mpn=_make_field(mpn_val, mpn_val, 0.95 if mpn_val else 0.0, "mpn"),
            brand=_make_field(brand_val, brand_val, 0.95 if brand_val else 0.0, "brand"),
            manufacturer=_make_field(manuf_val, manuf_val, 0.90 if manuf_val else 0.0, "manufacturer"),
            title=_make_field(title_val, title_val, 0.95 if title_val else 0.0, "title"),
            short_description=_make_field(short_desc_val, short_desc_val, 0.85 if short_desc_val else 0.0, "short_description"),
            long_description=_make_field(long_desc_val, long_desc_val, 0.85 if long_desc_val else 0.0, "long_description"),
            category=CanonicalCategoryHierarchy(
                department=_make_field(dept_val, dept_val, 0.90 if dept_val else 0.0, "department") if dept_val else None,
                class_=_make_field(class_val, class_val, 0.85 if class_val else 0.0, "class") if class_val else None,
                sub_class=None,
            ),
            attributes=attr_dict,
        )

        logger.info("📋 [Reporting] Mapped core fields: Brand='%s', Name='%s', MPN='%s'", brand_val, title_val, mpn_val)

        # 5. Quality Metrics Calculation
        logger.info("📊 [Reporting] Calculating Quality Metrics (Completeness, Verification, Conflict Rate, Doc Coverage)...")
        total_core = 5
        populated_core = sum(1 for v in [mpn_val, brand_val, manuf_val, title_val, desc_val] if v)
        total_attrs_denom = max(self.total_attributes, 1)

        completeness = round((populated_core + self.valid_attributes) / (total_core + total_attrs_denom), 2)
        completeness = min(1.0, max(0.0, completeness))

        verification = round(self.valid_attributes / total_attrs_denom, 2) if self.total_attributes > 0 else 1.0
        verification = min(1.0, max(0.0, verification))
        
        conflict_rate = round((total_attrs_denom - self.conflict_count) / total_attrs_denom, 2) if self.total_attributes > 0 else 1.0
        conflict_rate = min(1.0, max(0.0, conflict_rate))
        
        doc_coverage = round(min(1.0, self.evidence_source_count / total_attrs_denom), 2) if self.total_attributes > 0 else (1.0 if self.evidence_source_count > 0 else 0.0)

        overall_health = round(completeness * 0.35 + verification * 0.35 + conflict_rate * 0.15 + doc_coverage * 0.15, 2)
        overall_health = min(1.0, max(0.0, overall_health))

        needs_review = (
            self.conflict_count > self.resolved_conflict_count
            or self.invalid_attributes > 0
            or overall_health < 0.70
        )
        logger.info("📊 [Reporting] Health metrics: Completeness=%.2f, ConflictRate=%.2f, OverallHealth=%.2f (Needs Review: %s)", completeness, conflict_rate, overall_health, needs_review)

        quality_metrics = CanonicalQualityMetrics(
            completeness=completeness,
            verification=verification,
            conflict=conflict_rate,
            documentation_coverage=doc_coverage,
            commerce_readiness=None,
            overall_product_health=overall_health,
            needs_human_review=needs_review,
        )

        # 6. Overall Validation Result
        overall_val_status = "valid" if (len(val_errors) == 0 and not needs_review) else ("invalid" if len(val_errors) > 0 else "needs_review")
        validation_result = CanonicalValidationResult(
            status=overall_val_status,
            errors=val_errors,
            warnings=val_warnings,
        )

        return ProductIntelligenceResponse(
            request_id=req_id,
            schema_version="0.1.0",
            product=product_fields,
            quality=quality_metrics,
            provenance=provenance_entries,
            conflicts=canonical_conflicts,
            validation=validation_result,
        )

    def to_canonical_dict(self) -> Dict[str, Any]:
        """Return the canonical master response as a JSON-safe dictionary."""
        return self.to_canonical_response().model_dump(by_alias=True)


# ---------------------------------------------------------------------------
# Evidence / source collection helpers
# ---------------------------------------------------------------------------

def _collect_evidence_items(
    result_obj: Any,
) -> List[EvidenceItem]:
    """Collect all evidence items from result object."""
    items: List[EvidenceItem] = []

    def _safe_add_evidence(raw_items_list):
        for item in raw_items_list:
            if isinstance(item, EvidenceItem):
                items.append(item)
            elif isinstance(item, dict):
                try:
                    items.append(EvidenceItem(**item))
                except Exception:
                    try:
                        fixed = dict(item)
                        if fixed.get("status") not in ("success", "failed", "skipped"):
                            fixed["status"] = "success"
                        items.append(EvidenceItem(**fixed))
                    except Exception:
                        pass

    # Feedback rounds
    rounds = getattr(result_obj, "rounds", []) if hasattr(result_obj, "rounds") else (
        result_obj.get("rounds", []) if isinstance(result_obj, dict) else []
    )
    for rnd in rounds:
        reanalysis = getattr(rnd, "targeted_reanalysis", None) if hasattr(rnd, "targeted_reanalysis") else (
            rnd.get("targeted_reanalysis") if isinstance(rnd, dict) else None
        )
        if reanalysis is not None:
            ev_pipe = getattr(reanalysis, "additional_evidence_result", None) if hasattr(reanalysis, "additional_evidence_result") else (
                reanalysis.get("additional_evidence_result") if isinstance(reanalysis, dict) else None
            )
            if ev_pipe is not None:
                ev_res = getattr(ev_pipe, "evidence_result", None) if hasattr(ev_pipe, "evidence_result") else (
                    ev_pipe.get("evidence_result") if isinstance(ev_pipe, dict) else None
                )
                if ev_res is not None:
                    raw_items = getattr(ev_res, "evidence_items", []) if hasattr(ev_res, "evidence_items") else (
                        ev_res.get("evidence_items", []) if isinstance(ev_res, dict) else []
                    )
                    _safe_add_evidence(raw_items)

    # Standard PI result evidence items
    ev_pipe = getattr(result_obj, "evidence_result", None) if hasattr(result_obj, "evidence_result") else (
        result_obj.get("evidence_result") if isinstance(result_obj, dict) else None
    )
    if ev_pipe is not None:
        ev_res = getattr(ev_pipe, "evidence_result", None) if hasattr(ev_pipe, "evidence_result") else (
            ev_pipe.get("evidence_result") if isinstance(ev_pipe, dict) else None
        )
        if ev_res is not None:
            raw_items = getattr(ev_res, "evidence_items", []) if hasattr(ev_res, "evidence_items") else (
                ev_res.get("evidence_items", []) if isinstance(ev_res, dict) else []
            )
            _safe_add_evidence(raw_items)

    return items


def _collect_selected_sources(
    result_obj: Any,
) -> List[CandidateSource]:
    """Collect selected sources from candidate sources or discovery rounds."""
    sources: List[CandidateSource] = []

    # Feedback rounds discovery
    rounds = getattr(result_obj, "rounds", []) if hasattr(result_obj, "rounds") else (
        result_obj.get("rounds", []) if isinstance(result_obj, dict) else []
    )
    for rnd in rounds:
        disc = getattr(rnd, "targeted_discovery", None) if hasattr(rnd, "targeted_discovery") else (
            rnd.get("targeted_discovery") if isinstance(rnd, dict) else None
        )
        if disc is not None:
            cands = getattr(disc, "selected_candidates", []) if hasattr(disc, "selected_candidates") else (
                disc.get("selected_candidates", []) if isinstance(disc, dict) else []
            )
            for c in cands:
                sources.append(CandidateSource(**c) if isinstance(c, dict) else c)

    # Standard PI selected sources
    raw_sources = getattr(result_obj, "selected_sources", []) if hasattr(result_obj, "selected_sources") else (
        result_obj.get("selected_sources", []) if isinstance(result_obj, dict) else []
    )
    for s in raw_sources:
        sources.append(CandidateSource(**s) if isinstance(s, dict) else s)

    return sources


def _count_uncertain_attributes(
    intelligence: Any,
) -> int:
    """Count attributes with uncertain extraction status."""
    norm_attrs = getattr(intelligence, "normalized_attributes", None) if hasattr(intelligence, "normalized_attributes") else (
        intelligence.get("normalized_attributes", []) if isinstance(intelligence, dict) else []
    )
    return sum(
        1 for attr in norm_attrs
        if (getattr(attr, "status", None) if hasattr(attr, "status") else (attr.get("status") if isinstance(attr, dict) else None)) in (ExtractionStatus.UNCERTAIN, "uncertain")
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def build_product_intelligence_report(
    feedback_result: Union[ProductIntelligenceFeedbackResult, ProductIntelligenceResult, Dict[str, Any]],
    *,
    product_context: Optional[ProductContext] = None,
    product_id: Optional[str] = None,
    job_id: Optional[str] = None,
    project_id: Optional[str] = None,
) -> ProductIntelligenceReport:
    """Build a final product intelligence report from feedback result or PI result.

    This is a pure, synchronous, deterministic function. It does NOT
    call external services or modify any input objects.

    Args:
        feedback_result: Complete result from bounded feedback loop, PI pipeline, or state dict.
        product_context: Optional product context fallback.
        product_id: Optional product identifier.
        job_id: Optional job identifier.
        project_id: Optional project identifier.

    Returns:
        A complete ProductIntelligenceReport preserving all intelligence lineage.
    """
    # Determine ProductContext before unwrapping state dict
    ctx = product_context
    if ctx is None:
        if isinstance(feedback_result, dict):
            raw_ctx = feedback_result.get("product_context")
            if raw_ctx is not None:
                ctx = ProductContext(**raw_ctx) if isinstance(raw_ctx, dict) else raw_ctx

    # Unpack if state dictionary
    if isinstance(feedback_result, dict):
        if "product_intelligence_feedback_result" in feedback_result and feedback_result["product_intelligence_feedback_result"]:
            feedback_result = feedback_result["product_intelligence_feedback_result"]
        elif "product_intelligence_result" in feedback_result and feedback_result["product_intelligence_result"]:
            feedback_result = feedback_result["product_intelligence_result"]

    if ctx is None:
        raw_ctx = getattr(feedback_result, "product_context", None) if hasattr(feedback_result, "product_context") else (
            feedback_result.get("product_context") if isinstance(feedback_result, dict) else None
        )
        if raw_ctx is not None:
            ctx = ProductContext(**raw_ctx) if isinstance(raw_ctx, dict) else raw_ctx
        else:
            ctx = ProductContext(product_name="Unknown Product")

    # Determine Final & Initial Intelligence
    final_intel_raw = None
    initial_intel_raw = None

    if hasattr(feedback_result, "final_intelligence") and feedback_result.final_intelligence is not None:
        final_intel_raw = feedback_result.final_intelligence
        initial_intel_raw = getattr(feedback_result, "initial_intelligence", final_intel_raw)
    elif isinstance(feedback_result, dict) and "final_intelligence" in feedback_result and feedback_result["final_intelligence"]:
        final_intel_raw = feedback_result["final_intelligence"]
        initial_intel_raw = feedback_result.get("initial_intelligence", final_intel_raw)
    else:
        # Standard PI result
        ev_pipe = getattr(feedback_result, "evidence_result", None) if hasattr(feedback_result, "evidence_result") else (
            feedback_result.get("evidence_result") if isinstance(feedback_result, dict) else None
        )
        if ev_pipe is not None:
            intel = getattr(ev_pipe, "intelligence_result", None) if hasattr(ev_pipe, "intelligence_result") else (
                ev_pipe.get("intelligence_result") if isinstance(ev_pipe, dict) else None
            )
            if intel is not None:
                final_intel_raw = intel
                initial_intel_raw = intel

    if final_intel_raw is None:
        final_intel_raw = {}
    if initial_intel_raw is None:
        initial_intel_raw = final_intel_raw

    # Extract intelligence components safely
    raw_norm_attrs = (
        final_intel_raw.get("normalized_attributes", [])
        if isinstance(final_intel_raw, dict)
        else getattr(final_intel_raw, "normalized_attributes", [])
    )
    final_attributes: List[ExtractedAttribute] = []
    for a in raw_norm_attrs:
        if isinstance(a, ExtractedAttribute):
            final_attributes.append(a)
        elif isinstance(a, dict):
            try:
                final_attributes.append(ExtractedAttribute(**a))
            except Exception:
                final_attributes.append(
                    ExtractedAttribute(
                        attribute_name=a.get("attribute_name", "unknown"),
                        value=a.get("value"),
                        normalized_value=a.get("normalized_value"),
                        unit=a.get("unit"),
                        confidence=float(a.get("confidence", 0.0) or 0.0),
                        status=a.get("status", ExtractionStatus.EXTRACTED),
                        evidence_source_url=a.get("evidence_source_url", "https://unknown"),
                        supporting_text=a.get("supporting_text"),
                    )
                )

    raw_enriched = (
        final_intel_raw.get("enriched_attributes", [])
        if isinstance(final_intel_raw, dict)
        else getattr(final_intel_raw, "enriched_attributes", [])
    )
    final_enriched: List[EnrichedAttribute] = []
    for e in raw_enriched:
        if isinstance(e, EnrichedAttribute):
            final_enriched.append(e)
        elif isinstance(e, dict):
            try:
                final_enriched.append(EnrichedAttribute(**e))
            except Exception:
                pass

    raw_validations = (
        final_intel_raw.get("validation_results", [])
        if isinstance(final_intel_raw, dict)
        else getattr(final_intel_raw, "validation_results", [])
    )
    final_validations: List[AttributeValidationResult] = []
    for v in raw_validations:
        if isinstance(v, AttributeValidationResult):
            final_validations.append(v)
        elif isinstance(v, dict):
            try:
                final_validations.append(AttributeValidationResult(**v))
            except Exception:
                pass

    raw_conflicts = (
        final_intel_raw.get("conflicts", [])
        if isinstance(final_intel_raw, dict)
        else getattr(final_intel_raw, "conflicts", [])
    )
    final_conflicts: List[AttributeConflict] = []
    for c in raw_conflicts:
        if isinstance(c, AttributeConflict):
            final_conflicts.append(c)
        elif isinstance(c, dict):
            try:
                final_conflicts.append(AttributeConflict(**c))
            except Exception:
                pass

    raw_resolutions = (
        final_intel_raw.get("resolutions", [])
        if isinstance(final_intel_raw, dict)
        else getattr(final_intel_raw, "resolutions", [])
    )
    final_resolutions: List[ResolutionResult] = []
    for r in raw_resolutions:
        if isinstance(r, ResolutionResult):
            final_resolutions.append(r)
        elif isinstance(r, dict):
            try:
                final_resolutions.append(ResolutionResult(**r))
            except Exception:
                pass

    # Build final & initial AttributeIntelligenceResult objects
    final_intel = (
        final_intel_raw
        if isinstance(final_intel_raw, AttributeIntelligenceResult)
        else AttributeIntelligenceResult(
            status=PipelineStatus.COMPLETED,
            normalized_attributes=final_attributes,
            enriched_attributes=final_enriched,
            validation_results=final_validations,
            conflicts=final_conflicts,
            resolutions=final_resolutions,
        )
    )
    initial_intel = (
        initial_intel_raw
        if isinstance(initial_intel_raw, AttributeIntelligenceResult)
        else final_intel
    )

    # Collect evidence and sources
    evidence_items = _collect_evidence_items(feedback_result)
    selected_sources = _collect_selected_sources(feedback_result)

    # Gap analysis
    rounds_raw = getattr(feedback_result, "rounds", []) if hasattr(feedback_result, "rounds") else (
        feedback_result.get("rounds", []) if isinstance(feedback_result, dict) else []
    )
    rounds: List[ProductIntelligenceFeedbackRound] = []
    for r in rounds_raw:
        rounds.append(ProductIntelligenceFeedbackRound(**r) if isinstance(r, dict) else r)

    initial_gaps = GapDetectionResult()
    if rounds:
        initial_gaps = rounds[0].gap_result

    final_gaps_raw = getattr(feedback_result, "final_gaps", None) if hasattr(feedback_result, "final_gaps") else (
        feedback_result.get("final_gaps") if isinstance(feedback_result, dict) else None
    )
    final_gaps = GapDetectionResult(**final_gaps_raw) if isinstance(final_gaps_raw, dict) else (final_gaps_raw or GapDetectionResult())

    gaps_addressed = getattr(feedback_result, "gaps_addressed", []) if hasattr(feedback_result, "gaps_addressed") else (
        feedback_result.get("gaps_addressed", []) if isinstance(feedback_result, dict) else []
    )
    gaps_remaining = getattr(feedback_result, "gaps_remaining", []) if hasattr(feedback_result, "gaps_remaining") else (
        feedback_result.get("gaps_remaining", []) if isinstance(feedback_result, dict) else []
    )

    # Derive counts from final intelligence
    total_attributes = len(final_attributes)
    valid_count = sum(1 for r in final_validations if r.is_valid)
    invalid_count = sum(1 for r in final_validations if not r.is_valid)
    uncertain_count = _count_uncertain_attributes(final_intel)
    resolved_count = sum(
        1 for r in final_resolutions
        if (getattr(r.status, "value", None) == "resolved" or r.status == "resolved")
    )
    unresolved_count = sum(
        1 for r in final_resolutions
        if (getattr(r.status, "value", None) == "unresolved" or r.status == "unresolved")
    )

    # Unique evidence URLs
    evidence_urls = {item.source_url for item in evidence_items if item.source_url}

    # Status
    raw_status = getattr(feedback_result, "status", "completed") if hasattr(feedback_result, "status") else (
        feedback_result.get("status", "completed") if isinstance(feedback_result, dict) else "completed"
    )
    if isinstance(raw_status, (ProductIntelligenceFeedbackStatus, ProductIntelligenceStatus)):
        raw_status = raw_status.value
    if raw_status in ("completed", ProductIntelligenceFeedbackStatus.COMPLETED):
        status = ProductIntelligenceFeedbackStatus.COMPLETED
    elif raw_status in ("partial", ProductIntelligenceFeedbackStatus.PARTIAL):
        status = ProductIntelligenceFeedbackStatus.PARTIAL
    else:
        status = ProductIntelligenceFeedbackStatus.FAILED

    total_rounds = getattr(feedback_result, "total_rounds", len(rounds)) if hasattr(feedback_result, "total_rounds") else (
        feedback_result.get("total_rounds", len(rounds)) if isinstance(feedback_result, dict) else len(rounds)
    )

    ev_intel_res = getattr(feedback_result, "evidence_intelligence_result", None) if hasattr(feedback_result, "evidence_intelligence_result") else (
        feedback_result.get("evidence_intelligence_result") if isinstance(feedback_result, dict) else None
    )
    err = getattr(feedback_result, "error", None) if hasattr(feedback_result, "error") else (
        feedback_result.get("error") if isinstance(feedback_result, dict) else None
    )

    return ProductIntelligenceReport(
        product_context=ctx,
        product_id=product_id,
        job_id=job_id,
        project_id=project_id,
        status=status,
        total_feedback_rounds=total_rounds,
        initial_intelligence=initial_intel,
        entities=getattr(final_intel, "entities", None),
        final_intelligence=final_intel,
        final_attributes=final_attributes,
        final_enriched_attributes=final_enriched,
        final_validation_results=final_validations,
        final_conflicts=final_conflicts,
        final_resolutions=final_resolutions,
        evidence_items=evidence_items,
        selected_sources=selected_sources,
        initial_gaps=initial_gaps,
        final_gaps=final_gaps,
        gaps_addressed=gaps_addressed,
        gaps_remaining=gaps_remaining,
        total_attributes=total_attributes,
        valid_attributes=valid_count,
        invalid_attributes=invalid_count,
        uncertain_attributes=uncertain_count,
        conflict_count=len(final_conflicts),
        resolved_conflict_count=resolved_count,
        unresolved_conflict_count=unresolved_count,
        evidence_source_count=len(evidence_urls),
        rounds=rounds,
        evidence_intelligence_result=ev_intel_res,
        error=err,
    )
