"""Product Intelligence pipeline.

Connects Source Discovery, Evidence Acquisition, Evidence Intelligence
(RAG + Graph), and Attribute Intelligence into a single deterministic pipeline.
This module does NOT implement any new intelligence — it only wires
existing modules.

Pipeline order:
    1. SourceDiscoveryOrchestrator.discover()
    2. acquire_and_analyze_evidence()
    3. Evidence Intelligence (RAG indexing + Graph ingestion) [optional]
"""
from __future__ import annotations

import logging
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from app.modules.attribute_extraction.models import ExtractedAttribute
from app.modules.evidence_acquisition.models import SelectedSource
from app.modules.evidence_acquisition.pipeline import (
    EvidenceAttributePipelineResult,
    EvidenceAttributePipelineStatus,
    acquire_and_analyze_evidence,
)
from app.modules.source_discovery.models import CandidateSource, ProductContext
from app.modules.source_discovery.orchestrator import (
    SourceDiscoveryOrchestrator,
    SourceDiscoveryError,
    get_source_discovery_orchestrator,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Pipeline status
# ---------------------------------------------------------------------------

class ProductIntelligenceStatus(str, Enum):
    """Status of the product intelligence pipeline."""

    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"


# ---------------------------------------------------------------------------
# Pipeline result
# ---------------------------------------------------------------------------

class ProductIntelligenceResult(BaseModel):
    """Result of the product intelligence pipeline.

    Contains outputs from all stages, preserving full provenance.
    """

    status: ProductIntelligenceStatus = Field(
        ...,
        description="Pipeline completion status",
    )
    product_context: ProductContext = Field(
        ...,
        description="Original product context (unchanged)",
    )
    selected_sources: List[CandidateSource] = Field(
        default_factory=list,
        description="Selected sources from Source Discovery",
    )
    evidence_result: Optional[EvidenceAttributePipelineResult] = Field(
        None,
        description="Evidence acquisition + attribute intelligence result",
    )
    evidence_intelligence_result: Optional[dict] = Field(
        None,
        description="Serialized EvidenceIntelligenceResult (RAG + Graph)",
    )
    stage_timings_ms: Dict[str, float] = Field(
        default_factory=dict,
        description="Timing breakdown by execution stage in milliseconds",
    )
    error: Optional[str] = Field(
        None,
        description="Error message if pipeline failed",
    )


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _candidate_to_selected(candidate: CandidateSource) -> SelectedSource:
    """Convert a CandidateSource to a SelectedSource.

    Preserves all provenance fields. The CandidateSelector adds
    selection_rank and selection_reason to the metadata dict.
    """
    metadata = dict(candidate.metadata)
    selection_rank = metadata.pop("selection_rank", 0)
    selection_reason = metadata.pop("selection_reason", "selected")

    # Extract search_provenance from metadata if present
    search_provenance = metadata.pop("search_provenance", {})

    return SelectedSource(
        normalized_url=candidate.url,
        original_url=metadata.get("original_url"),
        source_type=candidate.source_type.value,
        title=candidate.title,
        domain=candidate.domain,
        selection_rank=selection_rank,
        selection_reason=selection_reason,
        search_provenance=search_provenance,
        metadata=metadata,
    )


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------

async def run_product_intelligence(
    product_context: ProductContext,
    *,
    model: Optional[str] = None,
    max_selected: int = 20,
    orchestrator: Optional[SourceDiscoveryOrchestrator] = None,
    storage_service=None,
    embedding_service=None,
    vector_store=None,
    neo4j=None,
    sync_evidence_intelligence: bool = True,
) -> ProductIntelligenceResult:
    """Run the product intelligence pipeline.

    Orchestrates Source Discovery, Evidence Acquisition, Evidence Intelligence
    (RAG + Graph), and Attribute Intelligence in a fixed order.

    Args:
        product_context: Product information for discovery.
        model: Optional LLM model override for extraction/enrichment.
        max_selected: Maximum number of sources to select.
        orchestrator: Optional SourceDiscoveryOrchestrator instance (for testing).
        storage_service: Optional StorageService for evidence storage + RAG.
        embedding_service: Optional EmbeddingService for RAG.
        vector_store: Optional VectorStore for RAG.
        neo4j: Optional Neo4jService for knowledge graph.
        sync_evidence_intelligence: If True, blocks on RAG/Neo4j (default False for fast path).

    Returns:
        ProductIntelligenceResult with all stage outputs.
    """
    import time
    start_total = time.perf_counter()
    stage_timings: Dict[str, float] = {}

    logger.info("=========================================================================")
    logger.info(f"🚀 STARTING PRODUCT INTELLIGENCE PIPELINE")
    logger.info(f"📦 Context received: Brand='{product_context.brand}', Name='{product_context.product_name}', MPN='{product_context.model_number}'")
    logger.info("=========================================================================")

    # Step 1: Source Discovery
    start_disc = time.perf_counter()
    logger.info("🔍 [Step 1] Initiating Source Discovery...")
    try:
        disc = orchestrator or get_source_discovery_orchestrator()
        candidates = await disc.discover(
            product_context,
            max_selected=max_selected,
        )
        logger.info(f"✅ [Step 1] Discovery complete! Found {len(candidates)} candidate sources.")
        stage_timings["discovery_ms"] = round((time.perf_counter() - start_disc) * 1000, 2)
    except Exception as e:
        logger.error(f"❌ [Step 1] Discovery failed: {e}")
        stage_timings["discovery_ms"] = round((time.perf_counter() - start_disc) * 1000, 2)
        stage_timings["total_ms"] = round((time.perf_counter() - start_total) * 1000, 2)
        return ProductIntelligenceResult(
            status=ProductIntelligenceStatus.FAILED,
            product_context=product_context,
            stage_timings_ms=stage_timings,
            error=str(e),
        )

    # Empty sources: return valid empty result
    if not candidates:
        stage_timings["total_ms"] = round((time.perf_counter() - start_total) * 1000, 2)
        return ProductIntelligenceResult(
            status=ProductIntelligenceStatus.COMPLETED,
            product_context=product_context,
            selected_sources=[],
            evidence_result=EvidenceAttributePipelineResult(
                status=EvidenceAttributePipelineStatus.COMPLETED,
            ),
            stage_timings_ms=stage_timings,
        )

    # Convert CandidateSource to SelectedSource
    selected_sources = [_candidate_to_selected(c) for c in candidates]
    logger.info(f"📥 Promoting {len(selected_sources)} candidates to selected sources for evidence acquisition.")

    # Step 2: Evidence Acquisition + Attribute Intelligence (Target/Schema-driven + RAG)
    logger.info("🕵️‍♂️ [Step 2] Initiating Evidence Acquisition and LLM Extraction...")
    start_acq_extract = time.perf_counter()
    try:
        evidence_result = await acquire_and_analyze_evidence(
            selected_sources,
            product_context=product_context,
            model=model,
            storage_service=storage_service,
            embedding_service=embedding_service,
            vector_store=vector_store,
        )
        logger.info("✅ [Step 2] Acquisition and LLM Extraction complete!")
        stage_timings["acquisition_and_extraction_ms"] = round((time.perf_counter() - start_acq_extract) * 1000, 2)
    except Exception as e:
        logger.error(f"❌ [Step 2] Evidence acquisition/extraction failed: {e}")
        stage_timings["acquisition_and_extraction_ms"] = round((time.perf_counter() - start_acq_extract) * 1000, 2)
        stage_timings["total_ms"] = round((time.perf_counter() - start_total) * 1000, 2)
        return ProductIntelligenceResult(
            status=ProductIntelligenceStatus.FAILED,
            product_context=product_context,
            selected_sources=candidates,
            stage_timings_ms=stage_timings,
            error=str(e),
        )

    # Step 2.5: Supplemental Image Validation
    logger.info("🖼️ [Step 2.5] Initiating Image Vision Validation...")
    if evidence_result and evidence_result.intelligence_result:
        attrs = evidence_result.intelligence_result.get("attributes", [])
        image_attrs = [a for a in attrs if "image" in a.get("attribute_name", "").lower()]
        if image_attrs:
            try:
                import httpx
                import base64
                from app.services.llm import get_llm_service
                from app.core.config import get_settings
                
                settings = get_settings()
                llm = get_llm_service()
                
                # Identify product name for context
                prod_name = product_context.product_name or product_context.brand or "the product"
                valid_attrs = []
                
                for attr in image_attrs:
                    url = attr.get("value")
                    is_valid = True
                    if url and isinstance(url, str) and url.startswith("http"):
                        logger.info(f"🖼️ Validating image: {url}")
                        try:
                            async with httpx.AsyncClient(timeout=10.0) as client:
                                resp = await client.get(url)
                                if resp.status_code == 200:
                                    img_b64 = base64.b64encode(resp.content).decode("utf-8")
                                    msgs = [{
                                        "role": "user",
                                        "content": f"Does this image clearly show '{prod_name}' or its technical specifications, installation, or relevant product information? Reply ONLY with YES or NO.",
                                        "images": [img_b64]
                                    }]
                                    # Use vision model from settings, fallback to llava
                                    vision_model = getattr(settings, "ollama_vision_model", "llava")
                                    res = await llm.chat(msgs, model=vision_model, timeout=30)
                                    if "no" in res.lower()[:10]:
                                        is_valid = False
                                        logger.info(f"🖼️ Image rejected by vision model: {url}")
                        except Exception as e:
                            logger.warning(f"🖼️ Image validation error for {url}: {e}")
                    
                    if is_valid:
                        valid_attrs.append(attr)
                
                # Replace image attributes with only the valid ones
                non_image_attrs = [a for a in attrs if "image" not in a.get("attribute_name", "").lower()]
                evidence_result.intelligence_result["attributes"] = non_image_attrs + valid_attrs
                
            except Exception as e:
                logger.warning(f"🖼️ Failed to perform image validation: {e}")

    # Step 2.6: YouTube Video Validation via Firecrawl
    logger.info("📺 [Step 2.6] Initiating YouTube Video Search & Validation...")
    try:
        from app.services.web_acquisition.search_providers import get_search_provider
        from app.services.web_acquisition.firecrawl_client import get_firecrawl_client
        
        search_provider = get_search_provider()
        firecrawl_client = get_firecrawl_client()
        
        query_parts = []
        if product_context.brand: query_parts.append(product_context.brand)
        if product_context.product_name: query_parts.append(product_context.product_name)
        elif product_context.category: query_parts.append(product_context.category)
        if product_context.model_number: query_parts.append(product_context.model_number)
            
        if not query_parts and evidence_result and evidence_result.intelligence_result:
            ents = evidence_result.intelligence_result.get("entities", {})
            if ents:
                if ents.get("brand"): query_parts.append(ents["brand"])
                if ents.get("product_name"): query_parts.append(ents["product_name"])
                if ents.get("mpn"): query_parts.append(ents["mpn"])
                
        yt_query = " ".join(query_parts) + " youtube"
        if yt_query.strip() != "youtube":
            logger.info("📺 Generated YouTube search query: '%s'", yt_query)
            yt_results = await search_provider.search(yt_query, max_results=3)
            yt_urls = [res.url for res in yt_results if "youtube.com" in res.url or "youtu.be" in res.url]
            
            if yt_urls and evidence_result and evidence_result.intelligence_result:
                attrs = evidence_result.intelligence_result.setdefault("attributes", [])
                prod_name = product_context.product_name or product_context.brand or "the product"
                
                from app.services.llm import get_llm_service
                llm = get_llm_service()
                
                valid_videos = []
                for url in set(yt_urls):
                    logger.info("📺 Scraping YouTube URL via Firecrawl: %s", url)
                    try:
                        fc_result = await firecrawl_client.scrape(url, formats=["markdown"])
                        markdown = fc_result.get("markdown", "")
                        if not markdown:
                            continue
                            
                        # Take first 3000 chars of markdown to evaluate
                        eval_text = markdown[:3000]
                        msgs = [{
                            "role": "user",
                            "content": f"Does this YouTube page content indicate that the video demonstrates, reviews, or provides installation instructions for '{prod_name}'? Reply ONLY with YES or NO.\n\nContent:\n{eval_text}"
                        }]
                        res = await llm.chat(msgs, timeout=30)
                        if "yes" in res.lower()[:10]:
                            valid_videos.append(url)
                            logger.info("📺 Video validated successfully: %s", url)
                        else:
                            logger.info("📺 Video rejected by LLM validation: %s", url)
                    except Exception as e:
                        logger.warning("📺 Failed to scrape/validate YouTube URL %s: %e", url, e)
                
                for idx, url in enumerate(valid_videos):
                    attr_name = "video_link" if idx == 0 else f"video_link_{idx}"
                    attrs.append({
                        "attribute_name": attr_name,
                        "value": url,
                        "normalized_value": url,
                        "unit": None,
                        "product_match_confidence": 1.0,
                        "attribute_confidence": 1.0,
                        "confidence": 1.0,
                        "is_discovered": True,
                        "evidence_source_url": url,
                        "supporting_text": f"Validated via YouTube scrape: {yt_query}",
                    })
                logger.info("📺 Successfully injected %d validated YouTube URLs.", len(valid_videos))
        else:
            logger.warning("📺 Skipping YouTube search, query string empty.")
    except Exception as e:
        logger.warning("📺 Failed to perform YouTube search and validation: %e", e)

    # Step 3: Evidence Intelligence (RAG + Graph) - Non-blocking Background Execution
    evidence_intelligence_dict = None
    if all([storage_service, embedding_service, vector_store, neo4j]):
        try:
            from app.modules.evidence_intelligence.pipeline import (
                run_evidence_intelligence,
            )

            successful_evidence = []
            if (
                evidence_result
                and evidence_result.evidence_result
                and evidence_result.evidence_result.evidence_items
            ):
                successful_evidence = [
                    e
                    for e in evidence_result.evidence_result.evidence_items
                    if hasattr(e, "status") and e.status.value == "success"
                ]

            extracted_attributes: List[ExtractedAttribute] = []
            if (
                evidence_result
                and evidence_result.intelligence_result
                and evidence_result.intelligence_result.get("attributes")
            ):
                extracted_attributes = [
                    ExtractedAttribute(**attr)
                    for attr in evidence_result.intelligence_result["attributes"]
                ]

            if successful_evidence:
                if sync_evidence_intelligence:
                    start_ei = time.perf_counter()
                    ei_result = await run_evidence_intelligence(
                        successful_evidence,
                        product_context,
                        attributes=extracted_attributes,
                        storage_service=storage_service,
                        embedding_service=embedding_service,
                        vector_store=vector_store,
                        neo4j=neo4j,
                    )
                    stage_timings["evidence_intelligence_ms"] = round((time.perf_counter() - start_ei) * 1000, 2)
                    evidence_intelligence_dict = ei_result.model_dump()
                else:
                    async def _bg_evidence_intelligence():
                        try:
                            await run_evidence_intelligence(
                                successful_evidence,
                                product_context,
                                attributes=extracted_attributes,
                                storage_service=storage_service,
                                embedding_service=embedding_service,
                                vector_store=vector_store,
                                neo4j=neo4j,
                            )
                        except (asyncio.CancelledError, GeneratorExit):
                            pass
                        except Exception as exc:
                            logger.warning("Background evidence intelligence failed (non-fatal): %s", exc)

                    import asyncio
                    asyncio.create_task(_bg_evidence_intelligence())
                    evidence_intelligence_dict = {"status": "scheduled_background"}
        except Exception as exc:
            logger.warning("Evidence intelligence scheduling failed (non-fatal): %s", exc)

    # Determine aggregate status
    ev_status = evidence_result.status if evidence_result else EvidenceAttributePipelineStatus.COMPLETED
    if ev_status == EvidenceAttributePipelineStatus.FAILED:
        status = ProductIntelligenceStatus.FAILED
    elif ev_status == EvidenceAttributePipelineStatus.PARTIAL:
        status = ProductIntelligenceStatus.PARTIAL
    else:
        status = ProductIntelligenceStatus.COMPLETED

    stage_timings["total_ms"] = round((time.perf_counter() - start_total) * 1000, 2)

    return ProductIntelligenceResult(
        status=status,
        product_context=product_context,
        selected_sources=candidates,
        evidence_result=evidence_result,
        evidence_intelligence_result=evidence_intelligence_dict,
        stage_timings_ms=stage_timings,
    )
