"""Evidence Acquisition → Attribute Intelligence pipeline.

Connects the Evidence Acquisition batch output to the Attribute
Intelligence pipeline. This module does NOT implement any new
intelligence — it only wires existing modules.

Pipeline order:
    1. fetch_evidence_batch(selected_sources)
    2. run_attribute_intelligence(evidence_items)
"""
from __future__ import annotations

from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field

from app.modules.evidence_acquisition.batch import fetch_evidence_batch
from app.modules.evidence_acquisition.models import (
    EvidenceAcquisitionResult,
    EvidenceAcquisitionStatus,
    SelectedSource,
)


# ---------------------------------------------------------------------------
# Pipeline status
# ---------------------------------------------------------------------------

class EvidenceAttributePipelineStatus(str, Enum):
    """Status of the evidence → attribute pipeline."""

    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"


# ---------------------------------------------------------------------------
# Pipeline result
# ---------------------------------------------------------------------------

class EvidenceAttributePipelineResult(BaseModel):
    """Result of the evidence → attribute pipeline.

    Preserves both evidence acquisition and attribute intelligence outputs.
    """

    status: EvidenceAttributePipelineStatus = Field(
        ...,
        description="Pipeline completion status",
    )
    evidence_result: Optional[EvidenceAcquisitionResult] = Field(
        None,
        description="Evidence acquisition result",
    )
    intelligence_result: Optional[dict] = Field(
        None,
        description="Attribute intelligence result as dict",
    )
    error: Optional[str] = Field(
        None,
        description="Error message if pipeline failed",
    )


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------

async def acquire_and_analyze_evidence(
    selected_sources: List[SelectedSource],
    *,
    product_context: Optional[Any] = None,
    target_attributes: Optional[List[Any]] = None,
    model: Optional[str] = None,
    storage_service=None,
    embedding_service=None,
    vector_store=None,
    job_id: Optional[str] = None,
) -> EvidenceAttributePipelineResult:
    """Acquire evidence and analyze attributes.

    Runs fetch_evidence_batch then run_attribute_intelligence in sequence.

    Args:
        selected_sources: Sources from Source Discovery.
        product_context: Optional product context for target schema extraction.
        target_attributes: Optional specific target attributes list.
        model: Optional LLM model override.
        storage_service: Optional StorageService for evidence persistence.
        embedding_service: Optional EmbeddingService for RAG embedding.
        vector_store: Optional VectorStore for RAG similarity search.
        job_id: Optional job identifier.

    Returns:
        EvidenceAttributePipelineResult with both stage outputs.
    """
    # Lazy import to avoid circular dependency
    from app.modules.attribute_extraction.pipeline import (
        AttributeIntelligenceResult,
        PipelineStatus,
        run_attribute_intelligence,
    )

    # Empty input: return valid empty result
    if not selected_sources:
        return EvidenceAttributePipelineResult(
            status=EvidenceAttributePipelineStatus.COMPLETED,
            evidence_result=EvidenceAcquisitionResult(
                status=EvidenceAcquisitionStatus.COMPLETED,
                evidence_items=[],
                total_sources=0,
                successful_sources=0,
                failed_sources=0,
            ),
            intelligence_result=AttributeIntelligenceResult(
                status=PipelineStatus.COMPLETED,
            ).model_dump(),
        )

    # Stage 1: fetch evidence
    try:
        fetch_kwargs = {}
        if storage_service is not None:
            fetch_kwargs["storage_service"] = storage_service
        if job_id is not None:
            fetch_kwargs["job_id"] = job_id

        import inspect
        try:
            sig = inspect.signature(fetch_evidence_batch)
            accepts_kwargs = any(
                p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
            )
            if not accepts_kwargs:
                if "storage_service" not in sig.parameters:
                    fetch_kwargs.pop("storage_service", None)
                if "job_id" not in sig.parameters:
                    fetch_kwargs.pop("job_id", None)
        except Exception:
            pass
            
        logger.info("🌐 [Evidence] Calling fetch_evidence_batch for %d sources...", len(selected_sources))
        evidence_result = await fetch_evidence_batch(
            selected_sources,
            **fetch_kwargs,
        )
        logger.info("🌐 [Evidence] Completed fetch. Found %d total sources, %d successful, %d failed.", evidence_result.total_sources, evidence_result.successful_sources, evidence_result.failed_sources)
        
        # Stage 1.5: Parse downloaded artifacts using OCR
        from app.modules.document_parsing.service import parse_document
        for item in evidence_result.evidence_items:
            for art in getattr(item, "artifacts", []):
                if getattr(art, "storage_key", None) and storage_service:
                    try:
                        logger.info(f"Parsing downloaded artifact: {art.url}")
                        get_result = await storage_service.get(art.storage_key) if hasattr(storage_service.get, '__await__') else storage_service.get(art.storage_key)
                        
                        if get_result and get_result.success:
                            logger.info(f"📄 [OCR] Successfully downloaded artifact. Sending to Docling/PaddleOCR...")
                            parsed = await parse_document(
                                content=get_result.data,
                                content_type=art.content_type,
                                source_url=art.url
                            )
                            art.parsed_text = parsed.full_text
                            
                            # Inject parsed text into item's markdown
                            if art.parsed_text:
                                item.markdown = (item.markdown or "") + f"""

--- ARTIFACT DOCUMENT: {art.title} ---

{art.parsed_text}"""
                                logger.info(f"Successfully OCR parsed and injected {len(art.parsed_text)} chars from {art.url}")
                    except Exception as e:
                        logger.warning(f"Failed to parse artifact {art.url}: {e}")
                        
    except Exception as e:
        return EvidenceAttributePipelineResult(
            status=EvidenceAttributePipelineStatus.FAILED,
            error=str(e),
        )

    # Stage 2: attribute intelligence (target/schema-driven + RAG)
    try:
        intel_kwargs = {}
        if model is not None:
            intel_kwargs["model"] = model
        if product_context is not None:
            intel_kwargs["product_context"] = product_context
        if target_attributes is not None:
            intel_kwargs["target_attributes"] = target_attributes
        if vector_store is not None:
            intel_kwargs["vector_store"] = vector_store
        if embedding_service is not None:
            intel_kwargs["embedding_service"] = embedding_service

        import inspect
        try:
            target_fn = getattr(run_attribute_intelligence, "side_effect", None) or run_attribute_intelligence
            sig = inspect.signature(target_fn)
            accepts_kwargs = any(
                p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values()
            )
            if not accepts_kwargs:
                if "product_context" not in sig.parameters:
                    intel_kwargs.pop("product_context", None)
                    intel_kwargs.pop("target_attributes", None)
                if "vector_store" not in sig.parameters:
                    intel_kwargs.pop("vector_store", None)
                    intel_kwargs.pop("embedding_service", None)
        except Exception:
            pass

        logger.info("🧠 [Extraction] Handing off evidence to LLM run_attribute_intelligence...")
        intelligence_result_obj = await run_attribute_intelligence(
            evidence_result.evidence_items,
            **intel_kwargs,
        )
        logger.info("✅ [Extraction] LLM extraction complete. Status: %s", intelligence_result_obj.status)
        intelligence_result = intelligence_result_obj.model_dump()
        intelligence_status = intelligence_result_obj.status
    except Exception as e:
        return EvidenceAttributePipelineResult(
            status=EvidenceAttributePipelineStatus.FAILED,
            evidence_result=evidence_result,
            error=str(e),
        )

    # Determine aggregate status
    evidence_status = evidence_result.status

    if evidence_status == EvidenceAcquisitionStatus.FAILED:
        status = EvidenceAttributePipelineStatus.FAILED
    elif evidence_status == EvidenceAcquisitionStatus.PARTIAL:
        status = EvidenceAttributePipelineStatus.PARTIAL
    elif intelligence_status == PipelineStatus.FAILED:
        status = EvidenceAttributePipelineStatus.FAILED
    elif intelligence_status == PipelineStatus.PARTIAL:
        status = EvidenceAttributePipelineStatus.PARTIAL
    else:
        status = EvidenceAttributePipelineStatus.COMPLETED

    return EvidenceAttributePipelineResult(
        status=status,
        evidence_result=evidence_result,
        intelligence_result=intelligence_result,
    )
