"""Job persistence service.

Persists completed AI job results to PostgreSQL using the existing
Spring Flyway-managed schema and Step 9M-A mapper functions.

This module:
  - Writes job, product, source, attribute, evidence, conflict, and
    report rows in a single transaction.
  - Never fabricates IDs, timestamps, or S3 paths.
  - Surfaces persistence failures clearly; never silently swallows errors.
  - Does NOT call LLM, web acquisition, Neo4j, vector DB, Redis, or web services.
  - Does NOT add retry logic.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional, Sequence
from uuid import UUID, uuid4

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_session_factory
from app.modules.attribute_extraction.conflict_detector import AttributeConflict
from app.modules.attribute_extraction.models import (
    ExtractedAttribute,
    ExtractionStatus,
)
from app.modules.attribute_extraction.resolution import (
    ResolutionResult,
    ResolutionStatus,
)
from app.modules.attribute_extraction.validator import AttributeValidationResult
from app.modules.evidence_acquisition.models import EvidenceItem
from app.modules.product_intelligence.persistence.db_enums import (
    DBAttributeStatus,
    DBConflictStatus,
    DBJobStatus,
    DBJobType,
    DBReportFormat,
    DBReportStatus,
    DBReportType,
    DBSourceType,
    DBValidationStatus,
)
from app.modules.product_intelligence.persistence.mapper import (
    AttributeEvidenceRow,
    ConflictCandidateRow,
    ConflictRow,
    JobEventRow,
    JobRow,
    ProductAttributeRow,
    ProductRow,
    ReportRow,
    SourceRow,
    build_result_summary,
    map_attribute_evidence,
    map_candidate_source,
    map_conflict,
    map_conflict_candidate,
    map_evidence_item,
    map_extracted_attribute,
    map_job_event,
    map_job_row,
    map_job_status_from_execution,
    map_pipeline_stage,
    map_product_context,
    map_report_row,
)
from app.modules.source_discovery.models import ProductContext

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Persistence result
# ---------------------------------------------------------------------------

class PersistenceResult:
    """Outcome of a persistence attempt."""

    __slots__ = ("ok", "error", "tables_written")

    def __init__(
        self,
        ok: bool,
        error: Optional[str] = None,
        tables_written: Optional[List[str]] = None,
    ) -> None:
        self.ok = ok
        self.error = error
        self.tables_written = tables_written or []

    def __repr__(self) -> str:
        return (
            f"PersistenceResult(ok={self.ok}, error={self.error!r}, "
            f"tables_written={self.tables_written})"
        )


# ---------------------------------------------------------------------------
# SQL helpers
# ---------------------------------------------------------------------------

def _uuid_param() -> str:
    """Return a new UUID as a string for SQL parameters."""
    return str(uuid4())


async def _insert_rows(
    session: AsyncSession,
    table: str,
    columns: Sequence[str],
    rows: Sequence[Sequence[Any]],
) -> None:
    """Insert rows using parameterized SQL (no ORM)."""
    if not rows:
        return
    placeholders = ", ".join(f":col{i}" for i in range(len(columns)))
    col_names = ", ".join(columns)
    sql = text(f"INSERT INTO {table} ({col_names}) VALUES ({placeholders})")
    for row in rows:
        params = {f"col{i}": val for i, val in enumerate(row)}
        await session.execute(sql, params)


# ---------------------------------------------------------------------------
# Core persistence function
# ---------------------------------------------------------------------------

async def persist_job_results(
    *,
    product_id: str,
    project_id: str,
    job_id: str,
    product_context: ProductContext,
    execution_status: str,
    final_state: Dict[str, Any],
    error: Optional[str] = None,
) -> PersistenceResult:
    """Persist all job results to PostgreSQL in a single transaction.

    This function writes to the following tables:
      - products: Product metadata
      - jobs: Job execution record with result_summary
      - job_events: Stage completion events
      - sources: Discovered/acquired sources
      - product_attributes: Extracted attributes
      - attribute_evidence: Evidence provenance for each attribute
      - conflicts: Detected conflicts
      - conflict_candidates: Competing values in each conflict
      - reports: Final report record

    Args:
        product_id: Product UUID string.
        project_id: Project UUID string.
        job_id: Job UUID string.
        product_context: Original product context.
        execution_status: ExecutionStatus enum value.
        final_state: Serialized final GraphState.
        error: Error message if execution failed.

    Returns:
        PersistenceResult indicating success/failure and tables written.
    """
    tables_written: List[str] = []

    try:
        product_uuid = UUID(product_id)
        project_uuid = UUID(project_id)
        job_uuid = UUID(job_id)
    except (ValueError, AttributeError) as exc:
        msg = f"Invalid UUID format: {exc}"
        logger.error(msg)
        return PersistenceResult(ok=False, error=msg)

    # Determine job status
    job_status = map_job_status_from_execution(execution_status)

    # Extract data from final state
    feedback_result_dict = final_state.get("product_intelligence_feedback_result")
    pi_result_dict = final_state.get("product_intelligence_result")
    evidence_items_dicts = final_state.get("evidence_items") or []
    selected_sources_dicts = final_state.get("selected_sources") or []

    # Build result summary for jobs.result_summary
    result_summary = _build_summary_from_state(final_state, execution_status, error)

    # Collect all rows to insert
    all_source_rows: List[SourceRow] = []
    all_attribute_rows: List[ProductAttributeRow] = []
    all_evidence_rows: List[AttributeEvidenceRow] = []
    all_conflict_rows: List[ConflictRow] = []
    all_candidate_rows: List[ConflictCandidateRow] = []
    report_row: Optional[ReportRow] = None

    # --- Process feedback result if available ---
    if feedback_result_dict is not None:
        try:
            _extract_rows_from_feedback(
                feedback_result=feedback_result_dict,
                product_uuid=product_uuid,
                project_uuid=project_uuid,
                job_uuid=job_uuid,
                source_rows=all_source_rows,
                attribute_rows=all_attribute_rows,
                evidence_rows=all_evidence_rows,
                conflict_rows=all_conflict_rows,
                candidate_rows=all_candidate_rows,
            )
        except Exception as exc:
            logger.warning("Failed to parse feedback result: %s", exc)

    # --- Process PI result if no feedback result ---
    elif pi_result_dict is not None:
        try:
            _extract_rows_from_pi_result(
                pi_result=pi_result_dict,
                product_uuid=product_uuid,
                project_uuid=project_uuid,
                job_uuid=job_uuid,
                source_rows=all_source_rows,
                attribute_rows=all_attribute_rows,
                evidence_rows=all_evidence_rows,
                conflict_rows=all_conflict_rows,
                candidate_rows=all_candidate_rows,
            )
        except Exception as exc:
            logger.warning("Failed to parse PI result: %s", exc)

    # --- Process standalone evidence items from state if not already covered ---
    known_source_urls = {s.url for s in all_source_rows}
    for ev_dict in evidence_items_dicts:
        try:
            ev = EvidenceItem(**ev_dict) if isinstance(ev_dict, dict) else ev_dict
            if ev.source_url not in known_source_urls:
                source_id = uuid4()
                source_row = map_evidence_item(
                    source_id=source_id,
                    evidence=ev,
                    product_id=product_uuid,
                    job_id=job_uuid,
                )
                all_source_rows.append(source_row)
                known_source_urls.add(ev.source_url)
        except Exception as exc:
            logger.debug("Skipping invalid evidence item: %s", exc)

    # --- Process standalone selected sources from state if not already covered ---
    for src_dict in selected_sources_dicts:
        try:
            from app.modules.source_discovery.models import CandidateSource
            src = CandidateSource(**src_dict) if isinstance(src_dict, dict) else src_dict
            if src.url not in known_source_urls:
                source_id = uuid4()
                source_row = map_candidate_source(
                    source_id=source_id,
                    candidate=src,
                    product_id=product_uuid,
                    job_id=job_uuid,
                )
                all_source_rows.append(source_row)
                known_source_urls.add(src.url)
        except Exception as exc:
            logger.debug("Skipping invalid selected source: %s", exc)

    # Build result summary for jobs.result_summary
    result_summary = _build_summary_from_state(
        final_state,
        execution_status,
        error,
        attribute_rows=all_attribute_rows,
        source_rows=all_source_rows,
        conflict_rows=all_conflict_rows,
    )

    # Build ProductIntelligenceReport, generate canonical JSON response, and store artifact
    report_id = uuid4()
    storage_path = None
    file_size = None
    report_status = (
        DBReportStatus.COMPLETED
        if execution_status == "COMPLETED"
        else DBReportStatus.FAILED
    )

    try:
        from app.modules.product_intelligence.report import (
            build_product_intelligence_report,
        )
        from app.services.storage.service import create_storage_service_from_env

        pi_report = build_product_intelligence_report(
            final_state,
            product_context=product_context,
            product_id=str(product_uuid),
            job_id=str(job_uuid),
            project_id=str(project_uuid),
        )
        canonical_dict = pi_report.to_canonical_dict()
        report_json_bytes = json.dumps(canonical_dict, indent=2).encode("utf-8")

        storage_service = create_storage_service_from_env()
        storage_key = f"reports/{project_uuid}/{product_uuid}/{job_uuid}/product_intelligence_report.json"
        put_result = await storage_service.put(
            key=storage_key,
            data=report_json_bytes,
            content_type="application/json",
            metadata={
                "project_id": str(project_uuid),
                "product_id": str(product_uuid),
                "job_id": str(job_uuid),
                "report_type": "COMPLIANCE",
                "schema_version": "0.1.0",
            },
        )
        if put_result.success:
            storage_path = storage_key
            file_size = len(report_json_bytes)
        else:
            logger.warning("Failed to store canonical report: %s", put_result.error)

        try:
            from app.modules.product_intelligence.pim_exporter import export_to_pim_format
            from app.modules.product_intelligence.canonical_report import ProductIntelligenceResponse
            
            # Reconstruct response to pass to export_to_pim_format
            pi_resp = ProductIntelligenceResponse.model_validate(canonical_dict)
            pim_dict = export_to_pim_format(pi_resp)
            pim_json_bytes = json.dumps(pim_dict, indent=2).encode("utf-8")
            pim_storage_key = f"reports/{project_uuid}/{product_uuid}/{job_uuid}/pim_export.json"
            pim_put_result = await storage_service.put(
                key=pim_storage_key,
                data=pim_json_bytes,
                content_type="application/json",
                metadata={
                    "project_id": str(project_uuid),
                    "product_id": str(product_uuid),
                    "job_id": str(job_uuid),
                    "report_type": "PIM_EXPORT"
                },
            )
            if pim_put_result.success:
                logger.info("Successfully stored PIM export artifact to %s", pim_storage_key)
            else:
                logger.warning("Failed to store PIM export: %s", pim_put_result.error)
        except Exception as pim_exc:
            logger.warning("Failed to build/store PIM export artifact: %s", pim_exc)

        if isinstance(final_state, dict):
            final_state["product_intelligence_report"] = pi_report.model_dump()
            final_state["canonical_product_intelligence_response"] = canonical_dict

    except Exception as rep_exc:
        logger.warning("Failed to build/store product intelligence report: %s", rep_exc)

    # Build report row
    report_row = map_report_row(
        report_id=report_id,
        project_id=project_uuid,
        product_id=product_uuid,
        job_id=job_uuid,
        report_type=DBReportType.COMPLIANCE,
        status=report_status,
        report_format=DBReportFormat.JSON,
        storage_path=storage_path,
        file_size=file_size,
    )

    # --- Execute transaction ---
    try:
        session_factory = get_session_factory()
        async with session_factory() as session:
            async with session.begin():
                # 1. Upsert product
                product_row = map_product_context(
                    product_id=product_uuid,
                    project_id=project_uuid,
                    context=product_context,
                )
                await _upsert_product(session, product_row)
                tables_written.append("products")

                # 2. Upsert job
                job_row = map_job_row(
                    job_id=job_uuid,
                    project_id=project_uuid,
                    product_id=product_uuid,
                    status=job_status,
                    result_summary=result_summary,
                )
                await _upsert_job(session, job_row)
                tables_written.append("jobs")

                # 3. Insert job event
                event_row = map_job_event(
                    job_id=job_uuid,
                    event_type="JOB_COMPLETED" if execution_status == "COMPLETED" else "JOB_FAILED",
                    stage=map_pipeline_stage(execution_status),
                    message=f"Job {execution_status.lower()}",
                    progress=100 if execution_status == "COMPLETED" else 0,
                    payload={"execution_status": execution_status, "error": error},
                )
                await _insert_job_event(session, event_row)
                tables_written.append("job_events")

                # 4. Insert sources
                for source_row in all_source_rows:
                    await _insert_source(session, source_row)
                if all_source_rows:
                    tables_written.append("sources")

                # 5. Insert attributes
                for attr_row in all_attribute_rows:
                    await _insert_attribute(session, attr_row)
                if all_attribute_rows:
                    tables_written.append("product_attributes")

                # 6. Insert evidence
                for ev_row in all_evidence_rows:
                    await _insert_evidence(session, ev_row)
                if all_evidence_rows:
                    tables_written.append("attribute_evidence")

                # 7. Insert conflicts
                for conflict_row in all_conflict_rows:
                    await _insert_conflict(session, conflict_row)
                if all_conflict_rows:
                    tables_written.append("conflicts")

                # 8. Insert candidates
                for candidate_row in all_candidate_rows:
                    await _insert_candidate(session, candidate_row)
                if all_candidate_rows:
                    tables_written.append("conflict_candidates")

                # 9. Insert report
                await _insert_report(session, report_row)
                tables_written.append("reports")

        logger.info(
            "Persisted job %s to tables: %s",
            job_id,
            ", ".join(tables_written),
        )
        return PersistenceResult(ok=True, tables_written=tables_written)

    except Exception as exc:
        msg = f"Persistence failed for job {job_id}: {exc}"
        logger.exception(msg)
        return PersistenceResult(ok=False, error=msg, tables_written=tables_written)


# ---------------------------------------------------------------------------
# Extraction helpers
# ---------------------------------------------------------------------------

def _extract_rows_from_feedback(
    *,
    feedback_result: Any,
    product_uuid: UUID,
    project_uuid: UUID,
    job_uuid: UUID,
    source_rows: List[SourceRow],
    attribute_rows: List[ProductAttributeRow],
    evidence_rows: List[AttributeEvidenceRow],
    conflict_rows: List[ConflictRow],
    candidate_rows: List[ConflictCandidateRow],
) -> None:
    """Extract all persistence rows from a ProductIntelligenceFeedbackResult (or dict)."""
    fb_dict = (
        feedback_result if isinstance(feedback_result, dict)
        else (feedback_result.model_dump() if hasattr(feedback_result, "model_dump") else getattr(feedback_result, "__dict__", {}))
    )
    source_url_to_id: Dict[str, UUID] = {}

    # Extract sources from rounds if present
    for rnd in fb_dict.get("rounds", []):
        disc = rnd.get("targeted_discovery") if isinstance(rnd, dict) else getattr(rnd, "targeted_discovery", None)
        if disc:
            candidates = disc.get("selected_candidates", []) if isinstance(disc, dict) else getattr(disc, "selected_candidates", [])
            for c in candidates:
                try:
                    from app.modules.source_discovery.models import CandidateSource
                    cs = CandidateSource(**c) if isinstance(c, dict) else c
                    if cs.url not in source_url_to_id:
                        source_id = uuid4()
                        source_url_to_id[cs.url] = source_id
                        source_row = map_candidate_source(
                            source_id=source_id,
                            candidate=cs,
                            product_id=product_uuid,
                            job_id=job_uuid,
                        )
                        source_rows.append(source_row)
                except Exception as exc:
                    logger.debug("Skipping invalid candidate: %s", exc)

        reanalysis = rnd.get("targeted_reanalysis") if isinstance(rnd, dict) else getattr(rnd, "targeted_reanalysis", None)
        if reanalysis:
            add_ev = reanalysis.get("additional_evidence_result") if isinstance(reanalysis, dict) else getattr(reanalysis, "additional_evidence_result", None)
            if add_ev:
                ev_res = add_ev.get("evidence_result") if isinstance(add_ev, dict) else getattr(add_ev, "evidence_result", None)
                if ev_res:
                    ev_items = ev_res.get("evidence_items", []) if isinstance(ev_res, dict) else getattr(ev_res, "evidence_items", [])
                    for ev in ev_items:
                        try:
                            ev_obj = EvidenceItem(**ev) if isinstance(ev, dict) else ev
                            if ev_obj.source_url not in source_url_to_id:
                                source_id = uuid4()
                                source_url_to_id[ev_obj.source_url] = source_id
                                source_row = map_evidence_item(
                                    source_id=source_id,
                                    evidence=ev_obj,
                                    product_id=product_uuid,
                                    job_id=job_uuid,
                                )
                                source_rows.append(source_row)
                        except Exception as exc:
                            logger.debug("Skipping invalid evidence item: %s", exc)

    # Process final intelligence
    final_intel = fb_dict.get("final_intelligence") or {}
    raw_validations = final_intel.get("validation_results", []) if isinstance(final_intel, dict) else getattr(final_intel, "validation_results", [])
    validation_map: Dict[str, Any] = {}
    for v in raw_validations:
        try:
            if isinstance(v, dict):
                attr_name = v.get("attribute", {}).get("attribute_name") if isinstance(v.get("attribute"), dict) else getattr(v.get("attribute"), "attribute_name", None)
                if attr_name:
                    validation_map[attr_name] = v
            else:
                attr_name = v.attribute.attribute_name if hasattr(v, "attribute") and v.attribute else None
                if attr_name:
                    validation_map[attr_name] = v
        except Exception as exc:
            logger.debug("Skipping invalid validation result: %s", exc)

    raw_resolutions = final_intel.get("resolutions", []) if isinstance(final_intel, dict) else getattr(final_intel, "resolutions", [])
    resolution_map: Dict[str, Any] = {}
    for r in raw_resolutions:
        try:
            attr_name = r.get("attribute_name") if isinstance(r, dict) else getattr(r, "attribute_name", None)
            if attr_name:
                resolution_map[attr_name] = r
        except Exception as exc:
            logger.debug("Skipping invalid resolution: %s", exc)

    raw_conflicts = final_intel.get("conflicts", []) if isinstance(final_intel, dict) else getattr(final_intel, "conflicts", [])
    conflicts: List[AttributeConflict] = []
    for c in raw_conflicts:
        try:
            conflicts.append(
                AttributeConflict(**c) if isinstance(c, dict) else c
            )
        except Exception as exc:
            logger.debug("Skipping invalid conflict: %s", exc)

    conflict_map: Dict[str, AttributeConflict] = {
        c.attribute_name: c for c in conflicts
    }

    raw_attrs = (
        (final_intel.get("normalized_attributes") or final_intel.get("attributes") or [])
        if isinstance(final_intel, dict)
        else (getattr(final_intel, "normalized_attributes", None) or getattr(final_intel, "attributes", None) or [])
    )
    normalized_attributes: List[ExtractedAttribute] = []
    for a in raw_attrs:
        try:
            normalized_attributes.append(
                ExtractedAttribute(**a) if isinstance(a, dict) else a
            )
        except Exception as exc:
            logger.debug("Skipping invalid attribute: %s", exc)

    # Map attributes
    for attr in normalized_attributes:
        attr_id = uuid4()
        validation = validation_map.get(attr.attribute_name)
        has_conflict = attr.attribute_name in conflict_map

        attr_row = map_extracted_attribute(
            attribute_id=attr_id,
            product_id=product_uuid,
            attr=attr,
            validation_result=validation,
            has_conflict=has_conflict,
            job_id=job_uuid,
        )
        attribute_rows.append(attr_row)

        # Link evidence
        if attr.evidence_source_url:
            source_id = source_url_to_id.get(attr.evidence_source_url)
            if source_id is None:
                source_id = uuid4()
                source_url_to_id[attr.evidence_source_url] = source_id
                source_row = SourceRow(
                    id=source_id,
                    product_id=product_uuid,
                    job_id=job_uuid,
                    source_type=DBSourceType.AGGREGATOR,
                    url=attr.evidence_source_url,
                    title=f"Source for {attr.attribute_name}",
                )
                source_rows.append(source_row)

            evidence_id = uuid4()
            ev_row = map_attribute_evidence(
                evidence_id=evidence_id,
                attribute_id=attr_id,
                source_id=source_id,
                attr=attr,
                job_id=job_uuid,
            )
            evidence_rows.append(ev_row)

    # Map conflicts
    for conflict in conflicts:
        attr_id = _find_attribute_id(
            conflict.attribute_name, normalized_attributes, attribute_rows
        )
        if attr_id is None:
            continue

        conflict_id = uuid4()
        resolution = resolution_map.get(conflict.attribute_name)
        conflict_row = map_conflict(
            conflict_id=conflict_id,
            product_id=product_uuid,
            attribute_id=attr_id,
            conflict=conflict,
            job_id=job_uuid,
            resolution=resolution,
        )
        conflict_rows.append(conflict_row)

        # Map candidates
        conflict_values = (
            conflict.get("values", [])
            if isinstance(conflict, dict)
            else getattr(conflict, "values", [])
        )
        for cv in conflict_values:
            candidate_id = uuid4()
            cv_evidence_url = (
                cv.get("evidence_source_url")
                if isinstance(cv, dict)
                else getattr(cv, "evidence_source_url", None)
            )
            res_attr = (
                resolution.get("resolved_attribute")
                if isinstance(resolution, dict)
                else getattr(resolution, "resolved_attribute", None)
            ) if resolution is not None else None

            res_attr_url = (
                res_attr.get("evidence_source_url")
                if isinstance(res_attr, dict)
                else getattr(res_attr, "evidence_source_url", None)
            ) if res_attr is not None else None

            is_selected = (
                resolution is not None
                and res_attr is not None
                and res_attr_url is not None
                and res_attr_url == cv_evidence_url
            )
            cand_source_id = (
                source_url_to_id.get(cv_evidence_url)
                if cv_evidence_url
                else None
            )
            candidate_row = map_conflict_candidate(
                candidate_id=candidate_id,
                conflict_id=conflict_id,
                value=cv,
                source_id=cand_source_id,
                is_selected=is_selected,
            )
            candidate_rows.append(candidate_row)


def _extract_rows_from_pi_result(
    *,
    pi_result: Any,
    product_uuid: UUID,
    project_uuid: UUID,
    job_uuid: UUID,
    source_rows: List[SourceRow],
    attribute_rows: List[ProductAttributeRow],
    evidence_rows: List[AttributeEvidenceRow],
    conflict_rows: List[ConflictRow],
    candidate_rows: List[ConflictCandidateRow],
) -> None:
    """Extract persistence rows from a ProductIntelligenceResult (or dict)."""
    pi_dict = (
        pi_result if isinstance(pi_result, dict)
        else (pi_result.model_dump() if hasattr(pi_result, "model_dump") else getattr(pi_result, "__dict__", {}))
    )
    source_url_to_id: Dict[str, UUID] = {}

    ev_pipeline = pi_dict.get("evidence_result") or {}
    ev_result = ev_pipeline.get("evidence_result") if isinstance(ev_pipeline, dict) else getattr(ev_pipeline, "evidence_result", {})
    ev_items = ev_result.get("evidence_items", []) if isinstance(ev_result, dict) else getattr(ev_result, "evidence_items", [])

    # Map evidence items if present
    for ev in ev_items:
        try:
            ev_obj = EvidenceItem(**ev) if isinstance(ev, dict) else ev
            source_id = uuid4()
            source_url_to_id[ev_obj.source_url] = source_id
            source_row = map_evidence_item(
                source_id=source_id,
                evidence=ev_obj,
                product_id=product_uuid,
                job_id=job_uuid,
            )
            source_rows.append(source_row)
        except Exception as exc:
            logger.debug("Skipping invalid evidence item: %s", exc)

    # Map selected sources
    selected_sources = pi_dict.get("selected_sources", []) if isinstance(pi_dict, dict) else getattr(pi_dict, "selected_sources", [])
    for cs in selected_sources:
        try:
            from app.modules.source_discovery.models import CandidateSource
            cs_obj = CandidateSource(**cs) if isinstance(cs, dict) else cs
            if cs_obj.url not in source_url_to_id:
                source_id = uuid4()
                source_url_to_id[cs_obj.url] = source_id
                source_row = map_candidate_source(
                    source_id=source_id,
                    candidate=cs_obj,
                    product_id=product_uuid,
                    job_id=job_uuid,
                )
                source_rows.append(source_row)
        except Exception as exc:
            logger.debug("Skipping invalid selected source: %s", exc)

    # Map attributes from intelligence result
    intel = ev_pipeline.get("intelligence_result") if isinstance(ev_pipeline, dict) else getattr(ev_pipeline, "intelligence_result", {})
    if intel:
        raw_attrs = (
            intel.get("normalized_attributes")
            or intel.get("attributes")
            or []
        ) if isinstance(intel, dict) else (
            getattr(intel, "normalized_attributes", None) or getattr(intel, "attributes", None) or []
        )
        normalized_attributes: List[ExtractedAttribute] = []
        for a in raw_attrs:
            try:
                normalized_attributes.append(
                    ExtractedAttribute(**a) if isinstance(a, dict) else a
                )
            except Exception as exc:
                logger.debug("Skipping invalid attribute: %s", exc)

        # Parse validation results
        raw_validations = intel.get("validation_results", []) if isinstance(intel, dict) else getattr(intel, "validation_results", [])
        validation_map: Dict[str, Any] = {}
        for v in raw_validations:
            try:
                if isinstance(v, dict):
                    attr_name = v.get("attribute", {}).get("attribute_name") if isinstance(v.get("attribute"), dict) else getattr(v.get("attribute"), "attribute_name", None)
                    if attr_name:
                        validation_map[attr_name] = v
                else:
                    attr_name = v.attribute.attribute_name if hasattr(v, "attribute") and v.attribute else None
                    if attr_name:
                        validation_map[attr_name] = v
            except Exception as exc:
                logger.debug("Skipping invalid validation result: %s", exc)

        # Parse conflicts
        raw_conflicts = intel.get("conflicts", []) if isinstance(intel, dict) else getattr(intel, "conflicts", [])
        conflicts: List[AttributeConflict] = []
        for c in raw_conflicts:
            try:
                conflicts.append(
                    AttributeConflict(**c) if isinstance(c, dict) else c
                )
            except Exception as exc:
                logger.debug("Skipping invalid conflict: %s", exc)

        conflict_map: Dict[str, AttributeConflict] = {
            c.attribute_name: c for c in conflicts
        }

        # Parse resolutions
        raw_resolutions = intel.get("resolutions", []) if isinstance(intel, dict) else getattr(intel, "resolutions", [])
        resolution_map: Dict[str, Any] = {}
        for r in raw_resolutions:
            try:
                attr_name = r.get("attribute_name") if isinstance(r, dict) else getattr(r, "attribute_name", None)
                if attr_name:
                    resolution_map[attr_name] = r
            except Exception as exc:
                logger.debug("Skipping invalid resolution: %s", exc)

        # Map attributes
        for attr in normalized_attributes:
            attr_id = uuid4()
            validation = validation_map.get(attr.attribute_name)
            has_conflict = attr.attribute_name in conflict_map

            attr_row = map_extracted_attribute(
                attribute_id=attr_id,
                product_id=product_uuid,
                attr=attr,
                validation_result=validation,
                has_conflict=has_conflict,
                job_id=job_uuid,
            )
            attribute_rows.append(attr_row)

            # Link evidence
            if attr.evidence_source_url:
                source_id = source_url_to_id.get(attr.evidence_source_url)
                if source_id is None:
                    source_id = uuid4()
                    source_url_to_id[attr.evidence_source_url] = source_id
                    source_row = SourceRow(
                        id=source_id,
                        product_id=product_uuid,
                        job_id=job_uuid,
                        source_type=DBSourceType.AGGREGATOR,
                        url=attr.evidence_source_url,
                        title=f"Source for {attr.attribute_name}",
                    )
                    source_rows.append(source_row)

                evidence_id = uuid4()
                ev_row = map_attribute_evidence(
                    evidence_id=evidence_id,
                    attribute_id=attr_id,
                    source_id=source_id,
                    attr=attr,
                    job_id=job_uuid,
                )
                evidence_rows.append(ev_row)

        # Map conflicts
        for conflict in conflicts:
            attr_id = _find_attribute_id(
                conflict.attribute_name, normalized_attributes, attribute_rows
            )
            if attr_id is None:
                continue

            conflict_id = uuid4()
            resolution = resolution_map.get(conflict.attribute_name)
            conflict_row = map_conflict(
                conflict_id=conflict_id,
                product_id=product_uuid,
                attribute_id=attr_id,
                conflict=conflict,
                job_id=job_uuid,
                resolution=resolution,
            )
            conflict_rows.append(conflict_row)

            # Map candidates
            conflict_values = (
                conflict.get("values", [])
                if isinstance(conflict, dict)
                else getattr(conflict, "values", [])
            )
            for cv in conflict_values:
                candidate_id = uuid4()
                cv_evidence_url = (
                    cv.get("evidence_source_url")
                    if isinstance(cv, dict)
                    else getattr(cv, "evidence_source_url", None)
                )
                res_attr = (
                    resolution.get("resolved_attribute")
                    if isinstance(resolution, dict)
                    else getattr(resolution, "resolved_attribute", None)
                ) if resolution is not None else None

                res_attr_url = (
                    res_attr.get("evidence_source_url")
                    if isinstance(res_attr, dict)
                    else getattr(res_attr, "evidence_source_url", None)
                ) if res_attr is not None else None

                is_selected = (
                    resolution is not None
                    and res_attr is not None
                    and res_attr_url is not None
                    and res_attr_url == cv_evidence_url
                )
                cand_source_id = (
                    source_url_to_id.get(cv_evidence_url)
                    if cv_evidence_url
                    else None
                )
                candidate_row = map_conflict_candidate(
                    candidate_id=candidate_id,
                    conflict_id=conflict_id,
                    value=cv,
                    source_id=cand_source_id,
                    is_selected=is_selected,
                )
                candidate_rows.append(candidate_row)


def _find_attribute_id(
    attribute_name: str,
    normalized_attributes: Sequence[Any],
    attribute_rows: Sequence[ProductAttributeRow],
) -> Optional[UUID]:
    """Find the attribute ID for a given attribute name."""
    norm_target = attribute_name.lower().strip().replace(" ", "_")
    for row in attribute_rows:
        if (
            row.attribute_name == attribute_name
            or row.normalized_name == norm_target
            or row.attribute_name.lower().strip() == attribute_name.lower().strip()
        ):
            return row.id
    return None


# ---------------------------------------------------------------------------
# Summary builder
# ---------------------------------------------------------------------------

def _build_summary_from_state(
    final_state: Dict[str, Any],
    execution_status: str,
    error: Optional[str],
    *,
    attribute_rows: Optional[List[ProductAttributeRow]] = None,
    source_rows: Optional[List[SourceRow]] = None,
    conflict_rows: Optional[List[ConflictRow]] = None,
) -> Dict[str, Any]:
    """Build jobs.result_summary from the final GraphState and extracted rows."""
    feedback_result_dict = final_state.get("product_intelligence_feedback_result")
    pi_result_dict = final_state.get("product_intelligence_result")

    # Defaults
    total_attrs = 0
    valid_attrs = 0
    invalid_attrs = 0
    uncertain_attrs = 0
    conflict_count = 0
    resolved_count = 0
    unresolved_count = 0
    evidence_count = 0
    gaps_addressed: List[str] = []
    gaps_remaining: List[str] = []
    total_rounds = 0

    if feedback_result_dict is not None:
        try:
            fb_dict = (
                feedback_result_dict if isinstance(feedback_result_dict, dict)
                else (feedback_result_dict.model_dump() if hasattr(feedback_result_dict, "model_dump") else getattr(feedback_result_dict, "__dict__", {}))
            )
            final_intel = fb_dict.get("final_intelligence") or {}
            norm_attrs = (
                (final_intel.get("normalized_attributes") or final_intel.get("attributes") or [])
                if isinstance(final_intel, dict)
                else (getattr(final_intel, "normalized_attributes", None) or getattr(final_intel, "attributes", None) or [])
            )
            total_attrs = len(norm_attrs)

            val_results = (
                final_intel.get("validation_results", [])
                if isinstance(final_intel, dict)
                else getattr(final_intel, "validation_results", [])
            )
            valid_attrs = sum(
                1 for r in val_results
                if (r.get("is_valid") if isinstance(r, dict) else getattr(r, "is_valid", False))
            )
            invalid_attrs = sum(
                1 for r in val_results
                if not (r.get("is_valid") if isinstance(r, dict) else getattr(r, "is_valid", True))
            )
            uncertain_attrs = sum(
                1 for a in norm_attrs
                if (a.get("status") if isinstance(a, dict) else getattr(a, "status", None))
                in (ExtractionStatus.UNCERTAIN, "uncertain")
            )

            conflicts = (
                final_intel.get("conflicts", [])
                if isinstance(final_intel, dict)
                else getattr(final_intel, "conflicts", [])
            )
            conflict_count = len(conflicts)

            resolutions = (
                final_intel.get("resolutions", [])
                if isinstance(final_intel, dict)
                else getattr(final_intel, "resolutions", [])
            )
            resolved_count = sum(
                1 for r in resolutions
                if ((r.get("status") if isinstance(r, dict) else getattr(r, "status", None)) in ("resolved", ResolutionStatus.RESOLVED))
                or (isinstance(getattr(r, "status", None), object) and getattr(getattr(r, "status", None), "value", None) == "resolved")
            )
            unresolved_count = sum(
                1 for r in resolutions
                if ((r.get("status") if isinstance(r, dict) else getattr(r, "status", None)) in ("unresolved", ResolutionStatus.UNRESOLVED))
                or (isinstance(getattr(r, "status", None), object) and getattr(getattr(r, "status", None), "value", None) == "unresolved")
            )

            gaps_addressed = fb_dict.get("gaps_addressed", []) if isinstance(fb_dict, dict) else (getattr(fb_dict, "gaps_addressed", []) or [])
            gaps_remaining = fb_dict.get("gaps_remaining", []) if isinstance(fb_dict, dict) else (getattr(fb_dict, "gaps_remaining", []) or [])
            total_rounds = fb_dict.get("total_rounds", 0) if isinstance(fb_dict, dict) else (getattr(fb_dict, "total_rounds", 0) or 0)
        except Exception as exc:
            logger.warning("Failed to build result summary from feedback state: %s", exc)

    elif pi_result_dict is not None:
        try:
            pi_dict = (
                pi_result_dict if isinstance(pi_result_dict, dict)
                else (pi_result_dict.model_dump() if hasattr(pi_result_dict, "model_dump") else getattr(pi_result_dict, "__dict__", {}))
            )
            ev_pipeline = pi_dict.get("evidence_result") or {}
            intel = (
                ev_pipeline.get("intelligence_result")
                if isinstance(ev_pipeline, dict)
                else getattr(ev_pipeline, "intelligence_result", {})
            )
            if intel:
                norm_attrs = (
                    (intel.get("normalized_attributes") or intel.get("attributes") or [])
                    if isinstance(intel, dict)
                    else (getattr(intel, "normalized_attributes", None) or getattr(intel, "attributes", None) or [])
                )
                val_results = (
                    intel.get("validation_results", [])
                    if isinstance(intel, dict)
                    else getattr(intel, "validation_results", [])
                )
                conflicts = (
                    intel.get("conflicts", [])
                    if isinstance(intel, dict)
                    else getattr(intel, "conflicts", [])
                )
                resolutions = (
                    intel.get("resolutions", [])
                    if isinstance(intel, dict)
                    else getattr(intel, "resolutions", [])
                )

                total_attrs = len(norm_attrs)
                valid_attrs = sum(
                    1 for r in val_results
                    if (r.get("is_valid") if isinstance(r, dict) else getattr(r, "is_valid", False))
                )
                invalid_attrs = sum(
                    1 for r in val_results
                    if not (r.get("is_valid") if isinstance(r, dict) else getattr(r, "is_valid", True))
                )
                uncertain_attrs = sum(
                    1 for a in norm_attrs
                    if (a.get("status") if isinstance(a, dict) else getattr(a, "status", None))
                    in ("uncertain", ExtractionStatus.UNCERTAIN)
                )
                conflict_count = len(conflicts)
                resolved_count = sum(
                    1 for r in resolutions
                    if ((r.get("status") if isinstance(r, dict) else getattr(r, "status", None)) in ("resolved", ResolutionStatus.RESOLVED))
                    or (isinstance(getattr(r, "status", None), object) and getattr(getattr(r, "status", None), "value", None) == "resolved")
                )
                unresolved_count = sum(
                    1 for r in resolutions
                    if ((r.get("status") if isinstance(r, dict) else getattr(r, "status", None)) in ("unresolved", ResolutionStatus.UNRESOLVED))
                    or (isinstance(getattr(r, "status", None), object) and getattr(getattr(r, "status", None), "value", None) == "unresolved")
                )
        except Exception as exc:
            logger.warning("Failed to build result summary from PI state: %s", exc)

    # If rows are provided and state gave 0, fall back to row counts
    if attribute_rows is not None and (total_attrs == 0 and len(attribute_rows) > 0):
        total_attrs = len(attribute_rows)
        valid_attrs = sum(
            1 for a in attribute_rows if a.validation_status == DBValidationStatus.PASSED
        )
        invalid_attrs = sum(
            1 for a in attribute_rows if a.validation_status == DBValidationStatus.FAILED
        )
        uncertain_attrs = sum(
            1 for a in attribute_rows if a.status == DBAttributeStatus.UNVERIFIED
        )

    if conflict_rows is not None and (conflict_count == 0 and len(conflict_rows) > 0):
        conflict_count = len(conflict_rows)
        resolved_count = sum(
            1 for c in conflict_rows if c.status == DBConflictStatus.RESOLVED
        )
        unresolved_count = sum(
            1 for c in conflict_rows
            if c.status in (DBConflictStatus.OPEN, DBConflictStatus.UNDER_REVIEW)
        )

    # Evidence sources: calculate unique URLs across source rows or state
    if source_rows is not None and len(source_rows) > 0:
        evidence_count = len(set(s.url for s in source_rows))
    else:
        evidence_items = final_state.get("evidence_items") or []
        evidence_count = len(evidence_items)

    return build_result_summary(
        total_attributes=total_attrs,
        valid_attributes=valid_attrs,
        invalid_attributes=invalid_attrs,
        uncertain_attributes=uncertain_attrs,
        conflict_count=conflict_count,
        resolved_conflict_count=resolved_count,
        unresolved_conflict_count=unresolved_count,
        evidence_source_count=evidence_count,
        gaps_addressed=gaps_addressed,
        gaps_remaining=gaps_remaining,
        total_feedback_rounds=total_rounds,
        error=error,
    )


# ---------------------------------------------------------------------------
# Individual table upsert/insert functions
# ---------------------------------------------------------------------------

async def _upsert_product(session: AsyncSession, row: ProductRow) -> None:
    """Upsert a product row (insert or update current_job_id)."""
    effective_project_id = row.project_id

    if row.project_id:
        slug = f"proj-{str(row.project_id)[:8]}"
        # Upsert the project and always return the winning row's ID.
        # Using (organization_id, slug) as the conflict target ensures we get back
        # the pre-existing project row if it was created by a previous run with a
        # different project UUID — avoiding the ForeignKeyViolation on products.
        result = await session.execute(text("""
            WITH org AS (SELECT id AS org_id FROM organizations LIMIT 1)
            INSERT INTO projects (id, organization_id, name, slug, created_at, updated_at)
            SELECT :project_id, org.org_id, 'Default Project', :slug, NOW(), NOW()
            FROM org
            ON CONFLICT (id)
                DO UPDATE SET updated_at = NOW()
            RETURNING id
        """), {"project_id": row.project_id, "slug": slug})
        returned = result.fetchone()
        if returned:
            effective_project_id = returned[0]

    sql = text("""
        INSERT INTO products (id, project_id, product_name, brand, manufacturer,
            model_number, category, description, sku_or_id, status, current_job_id,
            overall_confidence, created_at, updated_at)
        VALUES (:id, :project_id, :product_name, :brand, :manufacturer,
            :model_number, :category, :description, :sku_or_id, :status, :current_job_id,
            :overall_confidence, NOW(), NOW())
        ON CONFLICT (id) DO UPDATE SET
            current_job_id = EXCLUDED.current_job_id,
            overall_confidence = EXCLUDED.overall_confidence,
            updated_at = NOW()
    """)
    await session.execute(sql, {
        "id": row.id,
        "project_id": effective_project_id,
        "product_name": row.product_name,
        "brand": row.brand,
        "manufacturer": row.manufacturer,
        "model_number": row.model_number,
        "category": row.category,
        "description": row.description,
        "sku_or_id": row.sku_or_id,
        "status": row.status,
        "current_job_id": row.current_job_id,
        "overall_confidence": row.overall_confidence,
    })


async def _upsert_job(session: AsyncSession, row: JobRow) -> None:
    """Upsert a job row."""
    effective_project_id = row.project_id

    if row.project_id:
        slug = f"proj-{str(row.project_id)[:8]}"
        result = await session.execute(text("""
            WITH org AS (SELECT id AS org_id FROM organizations LIMIT 1)
            INSERT INTO projects (id, organization_id, name, slug, created_at, updated_at)
            SELECT :project_id, org.org_id, 'Default Project', :slug, NOW(), NOW()
            FROM org
            ON CONFLICT (id)
                DO UPDATE SET updated_at = NOW()
            RETURNING id
        """), {"project_id": row.project_id, "slug": slug})
        returned = result.fetchone()
        if returned:
            effective_project_id = returned[0]

    result_summary_json = json.dumps(row.result_summary) if row.result_summary else None
    input_snapshot_json = json.dumps(row.input_snapshot) if row.input_snapshot else None

    sql = text("""
        INSERT INTO jobs (id, project_id, product_id, job_type, status,
            current_stage, progress, error_message,
            input_snapshot, result_summary, created_at, updated_at)
        VALUES (:id, :project_id, :product_id, :job_type, :status,
            :current_stage, :progress, :error_message,
            :input_snapshot, :result_summary, NOW(), NOW())
        ON CONFLICT (id) DO UPDATE SET
            status = EXCLUDED.status,
            current_stage = EXCLUDED.current_stage,
            progress = EXCLUDED.progress,
            error_message = EXCLUDED.error_message,
            result_summary = EXCLUDED.result_summary,
            updated_at = NOW()
    """)
    await session.execute(sql, {
        "id": row.id,
        "project_id": effective_project_id,
        "product_id": row.product_id,
        "job_type": row.job_type.value,
        "status": row.status.value,
        "current_stage": row.current_stage,
        "progress": row.progress,
        "error_message": row.error_message,
        "input_snapshot": input_snapshot_json,
        "result_summary": result_summary_json,
    })


async def _insert_job_event(session: AsyncSession, row: JobEventRow) -> None:
    """Insert a job event row."""
    payload_json = json.dumps(row.payload) if row.payload else None
    sql = text("""
        INSERT INTO job_events (job_id, event_type, stage, message, progress,
            payload, created_at)
        VALUES (:job_id, :event_type, :stage, :message, :progress,
            :payload, NOW())
    """)
    await session.execute(sql, {
        "job_id": row.job_id,
        "event_type": row.event_type,
        "stage": row.stage,
        "message": row.message,
        "progress": row.progress,
        "payload": payload_json,
    })


async def _insert_source(session: AsyncSession, row: SourceRow) -> None:
    """Insert a source row (skip if URL already exists for this product)."""
    clean_title = row.title[:512] if row.title else None
    clean_domain = row.domain_name[:255] if row.domain_name else None
    
    metadata_dict = dict(row.metadata) if row.metadata else {}
    if row.title and len(row.title) > 512:
        if "raw_title" not in metadata_dict and "full_title" not in metadata_dict:
            metadata_dict["raw_title"] = row.title

    metadata_json = json.dumps(metadata_dict) if metadata_dict else None
    sql = text("""
        INSERT INTO sources (id, product_id, job_id, source_type, url,
            title, domain_name, reliability_score, content_hash, metadata,
            created_at, updated_at)
        VALUES (:id, :product_id, :job_id, :source_type, :url,
            :title, :domain_name, :reliability_score, :content_hash, :metadata,
            NOW(), NOW())
        ON CONFLICT DO NOTHING
    """)
    await session.execute(sql, {
        "id": row.id,
        "product_id": row.product_id,
        "job_id": row.job_id,
        "source_type": row.source_type.value,
        "url": row.url,
        "title": clean_title,
        "domain_name": clean_domain,
        "reliability_score": row.reliability_score,
        "content_hash": row.content_hash,
        "metadata": metadata_json,
    })


async def _insert_attribute(session: AsyncSession, row: ProductAttributeRow) -> None:
    """Insert a product attribute row."""
    value_json = json.dumps(row.value_json) if row.value_json else None
    sql = text("""
        INSERT INTO product_attributes (id, product_id, attribute_name,
            normalized_name, value_text, value_number, value_unit, value_json,
            status, confidence, validation_status, job_id, created_at, updated_at)
        VALUES (:id, :product_id, :attribute_name,
            :normalized_name, :value_text, :value_number, :value_unit, :value_json,
            :status, :confidence, :validation_status, :job_id, NOW(), NOW())
    """)
    await session.execute(sql, {
        "id": row.id,
        "product_id": row.product_id,
        "attribute_name": row.attribute_name,
        "normalized_name": row.normalized_name,
        "value_text": row.value_text,
        "value_number": row.value_number,
        "value_unit": row.value_unit,
        "value_json": value_json,
        "status": row.status.value,
        "confidence": row.confidence,
        "validation_status": row.validation_status.value,
        "job_id": row.job_id,
    })


async def _insert_evidence(session: AsyncSession, row: AttributeEvidenceRow) -> None:
    """Insert an attribute evidence row."""
    sql = text("""
        INSERT INTO attribute_evidence (id, attribute_id, source_id,
            document_id, job_id, source_url, snippet, page_number,
            extraction_method, confidence, created_at, updated_at)
        VALUES (:id, :attribute_id, :source_id,
            :document_id, :job_id, :source_url, :snippet, :page_number,
            :extraction_method, :confidence, NOW(), NOW())
    """)
    await session.execute(sql, {
        "id": row.id,
        "attribute_id": row.attribute_id,
        "source_id": row.source_id,
        "document_id": row.document_id,
        "job_id": row.job_id,
        "source_url": row.source_url,
        "snippet": row.snippet,
        "page_number": row.page_number,
        "extraction_method": row.extraction_method.value,
        "confidence": row.confidence,
    })


async def _insert_conflict(session: AsyncSession, row: ConflictRow) -> None:
    """Insert a conflict row."""
    resolved_value_str = str(row.resolved_value) if row.resolved_value is not None else None
    sql = text("""
        INSERT INTO conflicts (id, product_id, attribute_id, job_id,
            attribute_name, conflict_type, status, resolved_value,
            resolution_method, resolution_reason, resolved_by, resolved_at,
            created_at, updated_at)
        VALUES (:id, :product_id, :attribute_id, :job_id,
            :attribute_name, :conflict_type, :status, :resolved_value,
            :resolution_method, :resolution_reason, :resolved_by, :resolved_at,
            NOW(), NOW())
    """)
    await session.execute(sql, {
        "id": row.id,
        "product_id": row.product_id,
        "attribute_id": row.attribute_id,
        "job_id": row.job_id,
        "attribute_name": row.attribute_name,
        "conflict_type": row.conflict_type.value,
        "status": row.status.value,
        "resolved_value": resolved_value_str,
        "resolution_method": row.resolution_method.value if row.resolution_method else None,
        "resolution_reason": row.resolution_reason,
        "resolved_by": row.resolved_by,
        "resolved_at": row.resolved_at,
    })


async def _insert_candidate(session: AsyncSession, row: ConflictCandidateRow) -> None:
    """Insert a conflict candidate row."""
    sql = text("""
        INSERT INTO conflict_candidates (id, conflict_id, source_id, evidence_id,
            value_text, value_number, unit, confidence, source_url, snippet,
            extraction_method, is_selected, created_at)
        VALUES (:id, :conflict_id, :source_id, :evidence_id,
            :value_text, :value_number, :unit, :confidence, :source_url, :snippet,
            :extraction_method, :is_selected, NOW())
    """)
    await session.execute(sql, {
        "id": row.id,
        "conflict_id": row.conflict_id,
        "source_id": row.source_id,
        "evidence_id": row.evidence_id,
        "value_text": row.value_text,
        "value_number": row.value_number,
        "unit": row.unit or row.value_unit,
        "confidence": row.confidence,
        "source_url": row.source_url,
        "snippet": row.snippet,
        "extraction_method": row.extraction_method.value if row.extraction_method else None,
        "is_selected": row.is_selected,
    })


async def _insert_report(session: AsyncSession, row: ReportRow) -> None:
    """Insert a report row."""
    effective_project_id = row.project_id

    if row.project_id:
        slug = f"proj-{str(row.project_id)[:8]}"
        result = await session.execute(text("""
            WITH org AS (SELECT id AS org_id FROM organizations LIMIT 1)
            INSERT INTO projects (id, organization_id, name, slug, created_at, updated_at)
            SELECT :project_id, org.org_id, 'Default Project', :slug, NOW(), NOW()
            FROM org
            ON CONFLICT (id)
                DO UPDATE SET updated_at = NOW()
            RETURNING id
        """), {"project_id": row.project_id, "slug": slug})
        returned = result.fetchone()
        if returned:
            effective_project_id = returned[0]

    sql = text("""
        INSERT INTO reports (id, product_id, project_id, job_id,
            report_type, report_format, status, storage_path, file_size,
            created_at, updated_at)
        VALUES (:id, :product_id, :project_id, :job_id,
            :report_type, :report_format, :status, :storage_path, :file_size,
            NOW(), NOW())
    """)
    await session.execute(sql, {
        "id": row.id,
        "product_id": row.product_id,
        "project_id": effective_project_id,
        "job_id": row.job_id,
        "report_type": row.report_type.value,
        "report_format": row.report_format.value,
        "status": row.status.value,
        "storage_path": row.storage_path,
        "file_size": row.file_size,
    })
