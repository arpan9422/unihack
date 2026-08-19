"""Graph for LangGraph checkpoint proof-of-concept with Langfuse tracing.

Graph topology (with evidence acquisition):

    START
      ↓
  initialize
      ↓
 evidence_acquisition  ← interruptible
      ↓
    process
      ↓
     END

This graph supports optional Evidence Acquisition node integration.
The node is added only when ``include_evidence_acquisition=True``.

Runtime trace context is stored in a ``contextvars.ContextVar`` and
is NEVER checkpointed into Redis.
"""
import logging
from typing import Optional

from langgraph.graph import END, START, StateGraph

from app.graph.state import GraphState
from app.graph.tracing import (
    GraphTraceContext,
    build_trace_metadata,
    create_graph_trace,
    flush_graph_trace,
    get_trace_context,
    record_node_error,
    set_trace_context,
    trace_node_observation,
)

logger = logging.getLogger(__name__)


def _initialize(state: GraphState) -> dict:
    """First node: set the stage and increment the counter.

    Emits a Langfuse span observation if tracing is enabled.
    Trace context is retrieved from runtime contextvars, not from state.
    """
    trace_ctx = get_trace_context()
    with trace_node_observation("initialize", trace_ctx, input_data=state) as span:
        result = {
            "stage": "initialized",
            "message": "Graph initialized",
            "counter": state["counter"] + 1,
            "history": ["initialize"],
        }
        if span:
            span.update(output=result)
        return result


def _coerce_selected_source(s):
    """Coerce a serialized source into a SelectedSource.

    Supports both SelectedSource-shaped dicts (``normalized_url``) and
    CandidateSource-shaped dicts (``url``) so the same node works in the
    standalone evidence acquisition graph and the decomposed stage graph.
    """
    from app.modules.evidence_acquisition.models import SelectedSource
    from app.modules.source_discovery.models import CandidateSource

    if isinstance(s, SelectedSource):
        return s
    if isinstance(s, CandidateSource):
        from app.modules.product_intelligence.pipeline import _candidate_to_selected
        return _candidate_to_selected(s)
    if isinstance(s, dict):
        from app.modules.product_intelligence.pipeline import _candidate_to_selected
        if "normalized_url" in s:
            return SelectedSource(**s)
        return _candidate_to_selected(CandidateSource(**s))
    raise TypeError(f"Unsupported source type: {type(s).__name__}")


async def _evidence_acquisition(state: GraphState) -> dict:
    """Evidence Acquisition node: fetch evidence from selected sources.

    Calls the existing Step 7C batch acquisition component.
    Emits a Langfuse span observation with acquisition metadata.
    Trace context is retrieved from runtime contextvars, not from state.
    """
    from app.modules.evidence_acquisition.batch import fetch_evidence_batch

    trace_ctx = get_trace_context()
    with trace_node_observation(
        "evidence_acquisition", trace_ctx, input_data=state
    ) as span:
        try:
            # Extract selected sources from state
            selected_sources_raw = state.get("selected_sources") or []

            # Convert serialized dicts to SelectedSource objects
            sources = [_coerce_selected_source(s) for s in selected_sources_raw]

            # Avoid re-acquiring evidence already collected in a prior feedback
            # round: drop sources whose normalized URL already has evidence, and
            # dedupe within the round so no URL is fetched or stored twice.
            seen_urls = {
                (e.get("source_url") or "").strip().lower()
                for e in (state.get("evidence_items") or [])
                if isinstance(e, dict)
            }
            deduped_sources = []
            for src in sources:
                key = (src.normalized_url or "").strip().lower()
                if key in seen_urls:
                    logger.debug(
                        "Skipping already-acquired evidence source: %s",
                        src.normalized_url,
                    )
                    continue
                seen_urls.add(key)
                deduped_sources.append(src)
            sources = deduped_sources

            # Share the same configured storage backend used by RAG indexing
            storage_service = None
            try:
                from app.services.storage.service import create_storage_service_from_env
                storage_service = create_storage_service_from_env()
            except Exception as exc:
                logger.warning(
                    "Storage service unavailable for evidence acquisition (optional): %s",
                    exc,
                )

            # Call existing Step 7C batch acquisition
            result = await fetch_evidence_batch(
                sources,
                storage_service=storage_service,
            )

            # Build state update with serialized evidence items
            evidence_items = [item.model_dump() for item in result.evidence_items]

            output = {
                "stage": "evidence_acquired",
                "message": f"Evidence acquisition complete: {result.successful_sources}/{result.total_sources} sources",
                "evidence_items": evidence_items,
                "evidence_status": result.status.value,
                "evidence_error": result.error,
                "total_sources": result.total_sources,
                "successful_sources": result.successful_sources,
                "failed_sources": result.failed_sources,
            }

            if span:
                span.update(
                    output={
                        "node": "evidence_acquisition",
                        "total_sources": result.total_sources,
                        "successful_sources": result.successful_sources,
                        "failed_sources": result.failed_sources,
                        "status": result.status.value,
                    }
                )

            return output

        except Exception as exc:
            record_node_error(span, "evidence_acquisition", exc)
            return {
                "stage": "evidence_acquisition_failed",
                "message": f"Evidence acquisition failed: {exc}",
                "evidence_items": [],
                "evidence_status": "failed",
                "evidence_error": str(exc),
                "total_sources": 0,
                "successful_sources": 0,
                "failed_sources": 0,
            }


def _process(state: GraphState) -> dict:
    """Final node: process and finalize.

    Emits a Langfuse span observation if tracing is enabled.
    Trace context is retrieved from runtime contextvars, not from state.
    """
    trace_ctx = get_trace_context()
    with trace_node_observation("process", trace_ctx, input_data=state) as span:
        result = {
            "stage": "processed",
            "message": "Graph processing complete",
            "counter": state["counter"] + 1,
            "history": ["process"],
        }
        if span:
            span.update(output=result)
        return result


async def _product_intelligence(state: GraphState) -> dict:
    """Product Intelligence node: run the full product intelligence pipeline.

    Reads product context from GraphState, calls the existing
    run_product_intelligence() pipeline, and stores the serialized
    result in GraphState.

    Creates evidence intelligence services (Storage, Embedding, VectorStore, Neo4j)
    and passes them to the pipeline for RAG indexing and Graph ingestion.

    Emits a Langfuse span observation with pipeline metadata.
    Trace context is retrieved from runtime contextvars, not from state.
    """
    from app.modules.product_intelligence.pipeline import (
        ProductIntelligenceResult,
        ProductIntelligenceStatus,
        run_product_intelligence,
    )
    from app.modules.source_discovery.models import ProductContext

    trace_ctx = get_trace_context()
    with trace_node_observation(
        "product_intelligence", trace_ctx, input_data=state
    ) as span:
        try:
            # Build ProductContext from state fields
            product_context_raw = state.get("product_context") or {}
            product_context = ProductContext(**product_context_raw)

            # Read pipeline configuration from state
            model = state.get("product_intelligence_model")
            max_selected = state.get("product_intelligence_max_selected") or 20

            # Create evidence intelligence services (factory-selected for provider safety)
            storage_service = None
            embedding_service = None
            vector_store = None
            neo4j = None
            try:
                from app.services.storage.service import create_storage_service_from_env
                from app.services.embedding.config import get_embedding_service
                from app.services.vector.config import get_vector_store
                from app.services.neo4j import get_neo4j_service

                storage_service = create_storage_service_from_env()
                embedding_service = get_embedding_service()
                vector_store = get_vector_store()
                neo4j = get_neo4j_service()
                await neo4j.connect()
            except Exception as exc:
                logger.warning(
                    "Evidence intelligence services unavailable (optional): %s",
                    exc,
                )

            # Run the existing Product Intelligence pipeline (non-blocking fast path)
            result: ProductIntelligenceResult = await run_product_intelligence(
                product_context,
                model=model,
                max_selected=max_selected,
                storage_service=storage_service,
                embedding_service=embedding_service,
                vector_store=vector_store,
                neo4j=neo4j,
                sync_evidence_intelligence=False,
            )

            # Serialize result to JSON-safe dict
            result_dict = result.model_dump()
            timings = result_dict.get("stage_timings_ms", {})

            output = {
                "stage": "product_intelligence_complete",
                "message": f"Product Intelligence complete: {result.status.value}",
                "product_intelligence_result": result_dict,
                "product_intelligence_status": result.status.value,
                "product_intelligence_error": result.error,
                "evidence_intelligence_result": result.evidence_intelligence_result,
                "evidence_intelligence_status": (
                    result.evidence_intelligence_result.get("status")
                    if result.evidence_intelligence_result
                    else None
                ),
                "stage_timings_ms": timings,
            }

            if span:
                span.update(
                    output={
                        "node": "product_intelligence",
                        "status": result.status.value,
                        "selected_sources_count": len(result.selected_sources),
                        "stage_timings_ms": timings,
                        "error": result.error,
                    }
                )

            return output

        except Exception as exc:
            record_node_error(span, "product_intelligence", exc)
            return {
                "stage": "product_intelligence_failed",
                "message": f"Product Intelligence failed: {exc}",
                "product_intelligence_result": None,
                "product_intelligence_status": "failed",
                "product_intelligence_error": str(exc),
            }


async def _product_intelligence_feedback(state: GraphState) -> dict:
    """Product Intelligence Feedback node: run the bounded feedback loop.

    Thin adapter between GraphState and run_product_intelligence_feedback().
    The feedback algorithm lives in app.modules.product_intelligence.feedback.
    This node reads state, calls the feedback pipeline, and serializes
    the result back into GraphState.

    Creates evidence intelligence services (Storage, Embedding, VectorStore, Neo4j)
    and passes them to the feedback pipeline for RAG indexing and Graph ingestion.

    Emits a Langfuse span observation with feedback metadata.
    Trace context is retrieved from runtime contextvars, not from state.
    """
    from app.modules.product_intelligence.feedback import (
        ProductIntelligenceFeedbackStatus,
        run_product_intelligence_feedback,
    )
    from app.modules.source_discovery.models import ProductContext

    trace_ctx = get_trace_context()
    with trace_node_observation(
        "product_intelligence_feedback", trace_ctx, input_data=state
    ) as span:
        try:
            # Reconstruct ProductContext from state
            product_context_raw = state.get("product_context") or {}
            product_context = ProductContext(**product_context_raw)

            # Read feedback configuration from state
            model = state.get("product_intelligence_feedback_model")
            max_selected = state.get("product_intelligence_feedback_max_selected") or 20
            max_rounds = state.get("product_intelligence_feedback_max_rounds") or 1

            # Create evidence intelligence services (factory-selected for provider safety)
            storage_service = None
            embedding_service = None
            vector_store = None
            neo4j = None
            try:
                from app.services.storage.service import StorageService, create_storage_service_from_env
                from app.services.embedding.config import get_embedding_service
                from app.services.vector.config import get_vector_store
                from app.services.neo4j import get_neo4j_service

                storage_service = create_storage_service_from_env()
                embedding_service = get_embedding_service()
                vector_store = get_vector_store()
                neo4j = get_neo4j_service()
                await neo4j.connect()
            except Exception as exc:
                logger.warning(
                    "Evidence intelligence services unavailable (optional): %s",
                    exc,
                )

            # Run the bounded feedback pipeline
            result = await run_product_intelligence_feedback(
                product_context,
                model=model,
                max_selected=max_selected,
                max_rounds=max_rounds,
                storage_service=storage_service,
                embedding_service=embedding_service,
                vector_store=vector_store,
                neo4j=neo4j,
            )

            # Serialize result to JSON-safe dict
            result_dict = result.model_dump()
            timings = result_dict.get("stage_timings_ms", {})

            output = {
                "stage": "product_intelligence_feedback_complete",
                "message": f"Product Intelligence Feedback complete: {result.status.value}",
                "product_intelligence_feedback_result": result_dict,
                "product_intelligence_feedback_status": result.status.value,
                "product_intelligence_feedback_error": result.error,
                "evidence_intelligence_result": result.evidence_intelligence_result,
                "evidence_intelligence_status": (
                    result.evidence_intelligence_result.get("status")
                    if result.evidence_intelligence_result
                    else None
                ),
                "stage_timings_ms": timings,
            }

            if span:
                span.update(
                    output={
                        "node": "product_intelligence_feedback",
                        "status": result.status.value,
                        "total_rounds": result.total_rounds,
                        "gaps_initial": result.gaps_initial,
                        "gaps_final": result.gaps_final,
                        "gaps_addressed": result.gaps_addressed,
                        "gaps_remaining": result.gaps_remaining,
                        "stage_timings_ms": timings,
                        "error": result.error,
                    }
                )

            return output

        except Exception as exc:
            record_node_error(span, "product_intelligence_feedback", exc)
            return {
                "stage": "product_intelligence_feedback_failed",
                "message": f"Product Intelligence Feedback failed: {exc}",
                "product_intelligence_feedback_result": None,
                "product_intelligence_feedback_status": "failed",
                "product_intelligence_feedback_error": str(exc),
            }


async def _category_resolution(state: GraphState) -> dict:
    """Stage Node 1: Resolve category profile and expected taxonomy attributes."""
    from app.modules.attribute_extraction.taxonomy import resolve_category_profile, get_expected_attributes_for_product
    from app.modules.source_discovery.models import ProductContext

    trace_ctx = get_trace_context()
    with trace_node_observation("category_resolution", trace_ctx, input_data=state) as span:
        ctx_raw = state.get("product_context") or {}
        ctx = ProductContext(**ctx_raw) if isinstance(ctx_raw, dict) else ctx_raw
        category_name, profile = resolve_category_profile(ctx)
        expected = get_expected_attributes_for_product(ctx)
        out = {
            "stage": "category_resolved",
            "category_profile": category_name,
            "expected_attributes": [a.model_dump() if hasattr(a, "model_dump") else a for a in expected],
            "history": ["category_resolution"],
        }
        if span:
            span.update(output={"profile": category_name, "expected_attributes_count": len(expected)})
        return out


async def _source_discovery_stage(state: GraphState) -> dict:
    """Stage Node 2: Category-aware source discovery."""
    from app.modules.source_discovery.orchestrator import get_source_discovery_orchestrator
    from app.modules.source_discovery.models import ProductContext

    trace_ctx = get_trace_context()
    with trace_node_observation("source_discovery", trace_ctx, input_data=state) as span:
        ctx_raw = state.get("product_context") or {}
        ctx = ProductContext(**ctx_raw) if isinstance(ctx_raw, dict) else ctx_raw
        orchestrator = get_source_discovery_orchestrator()
        candidates = await orchestrator.discover(
            ctx,
            max_selected=state.get("product_intelligence_max_selected") or 20,
        )
        selected_sources = [c.model_dump() for c in candidates]
        out = {
            "stage": "sources_discovered",
            "selected_sources": selected_sources,
            "history": ["source_discovery"],
        }
        if span:
            span.update(output={"sources_count": len(selected_sources)})
        return out


async def _attribute_extraction_stage(state: GraphState) -> dict:
    """Stage Node 4: Structured concurrent extraction from acquired evidence.

    Only extracts from evidence items not yet processed (incremental across
    feedback rounds) and merges with existing intelligence using the same
    merge logic as the bounded feedback loop. Produces a canonical
    ProductIntelligenceResult-shaped dict for the report/persistence layers.
    """
    from app.modules.attribute_extraction.pipeline import (
        AttributeIntelligenceResult,
        PipelineStatus,
        run_attribute_intelligence,
    )
    from app.modules.evidence_acquisition.models import (
        EvidenceAcquisitionResult,
        EvidenceAcquisitionStatus,
        EvidenceItem,
    )
    from app.modules.evidence_acquisition.pipeline import (
        EvidenceAttributePipelineResult,
        EvidenceAttributePipelineStatus,
    )
    from app.modules.product_intelligence.feedback import _build_intelligence_from_reanalysis
    from app.modules.product_intelligence.pipeline import (
        ProductIntelligenceResult,
        ProductIntelligenceStatus,
    )
    from app.modules.source_discovery.models import CandidateSource, ProductContext
    from app.modules.targeted_reanalysis.pipeline import (
        TargetedReanalysisResult,
        TargetedReanalysisStatus,
    )

    trace_ctx = get_trace_context()
    with trace_node_observation("attribute_extraction", trace_ctx, input_data=state) as span:
        ev_items_raw = state.get("evidence_items") or []
        evidence_items = [EvidenceItem(**e) if isinstance(e, dict) else e for e in ev_items_raw]
        ctx_raw = state.get("product_context") or {}
        ctx = ProductContext(**ctx_raw) if isinstance(ctx_raw, dict) else ctx_raw
        model = state.get("product_intelligence_model")

        # Optional RAG services so large documents are handled via similarity
        # search in the decomposed path, matching the monolithic pipeline.
        embedding_service = None
        vector_store = None
        try:
            from app.services.embedding.config import get_embedding_service
            from app.services.vector.config import get_vector_store
            embedding_service = get_embedding_service()
            vector_store = get_vector_store()
        except Exception as exc:
            logger.warning("RAG services unavailable for attribute extraction (optional): %s", exc)

        # Incremental extraction: only process evidence not yet handled
        processed = state.get("processed_evidence_count") or 0
        new_items = evidence_items[processed:]

        # Existing intelligence from a prior round (if any)
        existing_intel = None
        prior_pi = state.get("product_intelligence_result") or {}
        if isinstance(prior_pi, dict):
            prior_ev_pipe = prior_pi.get("evidence_result") or {}
            if isinstance(prior_ev_pipe, dict):
                prior_intel = prior_ev_pipe.get("intelligence_result") or {}
                if prior_intel:
                    try:
                        existing_intel = AttributeIntelligenceResult(**prior_intel)
                    except Exception:
                        existing_intel = None

        if not new_items and existing_intel is not None:
            combined = existing_intel
        else:
            new_intel = await run_attribute_intelligence(
                new_items,
                product_context=ctx,
                model=model,
                vector_store=vector_store,
                embedding_service=embedding_service,
            )
            if existing_intel is None:
                combined = new_intel
            else:
                reanalysis = TargetedReanalysisResult(
                    status=TargetedReanalysisStatus.COMPLETED,
                    existing_intelligence=existing_intel,
                    additional_intelligence_result=new_intel,
                )
                combined = _build_intelligence_from_reanalysis(reanalysis)

        attr_dict = combined.model_dump()

        # Reconstruct acquisition result from state
        acq_status = state.get("evidence_status") or "completed"
        ev_acq = EvidenceAcquisitionResult(
            status=EvidenceAcquisitionStatus(acq_status),
            evidence_items=evidence_items,
            error=state.get("evidence_error"),
            total_sources=state.get("total_sources") or 0,
            successful_sources=state.get("successful_sources") or 0,
            failed_sources=state.get("failed_sources") or 0,
        )

        # Aggregate status
        if combined.status == PipelineStatus.FAILED:
            pipe_status = EvidenceAttributePipelineStatus.FAILED
            pi_status = ProductIntelligenceStatus.FAILED
        elif combined.status == PipelineStatus.PARTIAL:
            pipe_status = EvidenceAttributePipelineStatus.PARTIAL
            pi_status = ProductIntelligenceStatus.PARTIAL
        else:
            pipe_status = EvidenceAttributePipelineStatus.COMPLETED
            pi_status = ProductIntelligenceStatus.COMPLETED

        # Merge selected sources (prior + current, dedupe by url)
        selected_dicts = []
        seen_urls = set()
        for s in (state.get("selected_sources") or []):
            if isinstance(s, dict) and s.get("url") not in seen_urls:
                selected_dicts.append(s)
                seen_urls.add(s.get("url"))
        if isinstance(prior_pi, dict):
            for s in (prior_pi.get("selected_sources") or []):
                if isinstance(s, dict) and s.get("url") not in seen_urls:
                    selected_dicts.append(s)
                    seen_urls.add(s.get("url"))

        ev_pipe = EvidenceAttributePipelineResult(
            status=pipe_status,
            evidence_result=ev_acq,
            intelligence_result=attr_dict,
            error=combined.error,
        )
        pi_result = ProductIntelligenceResult(
            status=pi_status,
            product_context=ctx,
            selected_sources=[CandidateSource(**s) for s in selected_dicts],
            evidence_result=ev_pipe,
            error=combined.error,
        )

        out = {
            "stage": "attributes_extracted",
            "product_intelligence_result": pi_result.model_dump(),
            "product_intelligence_status": pi_status.value,
            "product_intelligence_error": combined.error,
            "processed_evidence_count": len(evidence_items),
            "extracted_attributes": attr_dict.get("attributes", []),
            "validation_results": attr_dict.get("validation_results", []),
            "conflicts": attr_dict.get("conflicts", []),
            "history": ["attribute_extraction"],
        }
        if span:
            span.update(output={"extracted_count": attr_dict.get("total_attributes", 0)})
        return out


async def _gap_detection_stage(state: GraphState) -> dict:
    """Stage Node 5: Gap detection across taxonomy expected attributes."""
    from app.modules.product_intelligence.feedback import _detect_gaps, _filter_actionable_gaps
    from app.modules.gap_detection.models import ExpectedAttribute
    from app.modules.attribute_extraction.pipeline import AttributeIntelligenceResult

    trace_ctx = get_trace_context()
    with trace_node_observation("gap_detection", trace_ctx, input_data=state) as span:
        exp_raw = state.get("expected_attributes") or []
        expected = [ExpectedAttribute(**e) if isinstance(e, dict) else e for e in exp_raw]
        pi_res = state.get("product_intelligence_result") or {}
        ev_pipe = pi_res.get("evidence_result") or {}
        attr_res = ev_pipe.get("intelligence_result") or {}
        intel = AttributeIntelligenceResult(**attr_res) if isinstance(attr_res, dict) and attr_res else AttributeIntelligenceResult(status="completed")

        gap_res = _detect_gaps(intel, expected)
        actionable = _filter_actionable_gaps(gap_res.gaps)
        out = {
            "stage": "gaps_detected",
            "gaps": [g.model_dump() for g in gap_res.gaps],
            "history": ["gap_detection"],
        }
        if span:
            span.update(output={"total_gaps": len(gap_res.gaps), "actionable_gaps": len(actionable)})
        return out


def _feedback_decision_router(state: GraphState) -> str:
    """Conditional Edge: Determine whether to run targeted feedback or finalize."""
    gaps_raw = state.get("gaps") or []
    current_round = state.get("current_round") or 0
    max_rounds = state.get("product_intelligence_feedback_max_rounds") or 1

    # Check for actionable P0/P1 gaps
    has_actionable = any(g.get("severity") in ("required", "important") for g in gaps_raw if isinstance(g, dict))
    if has_actionable and current_round < max_rounds:
        return "targeted_feedback_discovery"
    return "process"


async def _targeted_feedback_discovery(state: GraphState) -> dict:
    """Stage Node 6 (Feedback): Targeted query for remaining P0/P1 gaps."""
    from app.modules.source_discovery.models import ProductContext
    from app.modules.gap_detection.models import Gap
    from app.modules.targeted_discovery.executor import execute_targeted_discovery

    trace_ctx = get_trace_context()
    with trace_node_observation("targeted_feedback_discovery", trace_ctx, input_data=state) as span:
        ctx_raw = state.get("product_context") or {}
        ctx = ProductContext(**ctx_raw) if isinstance(ctx_raw, dict) else ctx_raw
        gaps_raw = state.get("gaps") or []
        gaps = [Gap(**g) if isinstance(g, dict) else g for g in gaps_raw if isinstance(g, dict)]
        curr_round = (state.get("current_round") or 0) + 1
        max_sources = state.get("product_intelligence_feedback_max_selected") or 20

        targeted_disc = await execute_targeted_discovery(
            ctx,
            gaps,
            max_sources=max_sources,
        )
        selected = [dict(c) for c in (targeted_disc.selected_candidates if targeted_disc else [])]
        out = {
            "stage": "targeted_feedback_discovered",
            "selected_sources": selected,
            "current_round": curr_round,
            "history": ["targeted_feedback_discovery"],
        }
        if span:
            span.update(output={"feedback_round": curr_round, "sources_count": len(selected)})
        return out


def build_graph(
    *,
    checkpointer=None,
    interrupt_before_process: bool = False,
    include_evidence_acquisition: bool = False,
    include_product_intelligence: bool = False,
    include_product_intelligence_feedback: bool = False,
    decomposed: bool = False,
):
    """Build and compile the StateGraph.

    Supports both decomposed stage orchestration with conditional feedback edges
    and coarse proof-of-concept execution.
    """
    graph = StateGraph(GraphState)
    graph.add_node("initialize", _initialize)
    graph.add_node("process", _process)

    if decomposed:
        graph.add_node("category_resolution", _category_resolution)
        graph.add_node("source_discovery", _source_discovery_stage)
        graph.add_node("evidence_acquisition", _evidence_acquisition)
        graph.add_node("attribute_extraction", _attribute_extraction_stage)
        graph.add_node("gap_detection", _gap_detection_stage)
        graph.add_node("targeted_feedback_discovery", _targeted_feedback_discovery)

        graph.add_edge(START, "initialize")
        graph.add_edge("initialize", "category_resolution")
        graph.add_edge("category_resolution", "source_discovery")
        graph.add_edge("source_discovery", "evidence_acquisition")
        graph.add_edge("evidence_acquisition", "attribute_extraction")
        graph.add_edge("attribute_extraction", "gap_detection")
        graph.add_conditional_edges(
            "gap_detection",
            _feedback_decision_router,
            {
                "targeted_feedback_discovery": "targeted_feedback_discovery",
                "process": "process",
            },
        )
        graph.add_edge("targeted_feedback_discovery", "evidence_acquisition")
    elif include_product_intelligence_feedback:
        graph.add_node("product_intelligence_feedback", _product_intelligence_feedback)
        graph.add_edge(START, "initialize")
        graph.add_edge("initialize", "product_intelligence_feedback")
        graph.add_edge("product_intelligence_feedback", "process")
    elif include_product_intelligence:
        graph.add_node("product_intelligence", _product_intelligence)
        graph.add_edge(START, "initialize")
        graph.add_edge("initialize", "product_intelligence")
        graph.add_edge("product_intelligence", "process")
    elif include_evidence_acquisition:
        graph.add_node("evidence_acquisition", _evidence_acquisition)
        graph.add_edge(START, "initialize")
        graph.add_edge("initialize", "evidence_acquisition")
        graph.add_edge("evidence_acquisition", "process")
    else:
        graph.add_edge(START, "initialize")
        graph.add_edge("initialize", "process")

    graph.add_edge("process", END)

    compile_kwargs = {}
    if checkpointer is not None:
        compile_kwargs["checkpointer"] = checkpointer
    if interrupt_before_process:
        compile_kwargs["interrupt_before"] = ["process"]

    return graph.compile(**compile_kwargs)


async def invoke_with_tracing(
    graph,
    initial_state: GraphState,
    thread_id: str,
    *,
    job_id: Optional[str] = None,
    project_id: Optional[str] = None,
    product_id: Optional[str] = None,
    environment: Optional[str] = None,
    tags: Optional[list[str]] = None,
    checkpointer=None,
) -> dict:
    """Invoke the graph with Langfuse tracing.

    Creates a Langfuse trace and stores the trace context in a
    runtime-only ``contextvars.ContextVar``. The context is NEVER
    injected into GraphState or checkpointed to Redis.

    Returns the final graph state.
    """
    metadata = build_trace_metadata({
        "thread_id": thread_id,
        "job_id": job_id,
        "project_id": project_id,
        "product_id": product_id,
        "environment": environment,
        "tags": tags or [],
    })

    trace_ctx = create_graph_trace(
        name="graph-execution",
        metadata=metadata,
        input_data=initial_state,
    )

    # Set runtime-only trace context (NOT in state)
    set_trace_context(trace_ctx)

    try:
        result = await graph.ainvoke(
            initial_state,
            config={"configurable": {"thread_id": thread_id}},
        )
        return result
    except Exception as exc:
        client = _get_langfuse_client()
        if client and trace_ctx.trace_id:
            try:
                client.start_observation(
                    name="graph-error",
                    as_type="span",
                    input={"error": str(exc), "error_type": type(exc).__name__},
                    level="ERROR",
                    status_message=f"{type(exc).__name__}: {exc}",
                )
            except Exception:
                pass
        raise
    finally:
        flush_graph_trace(trace_ctx)
        set_trace_context(None)


def _get_langfuse_client():
    """Lazy import to avoid circular dependencies."""
    from app.services.observability.langfuse_client import get_langfuse_client as _get
    return _get()
