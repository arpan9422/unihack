"""Typed graph state for LangGraph checkpoint proof-of-concept.

This state carries foundation fields for checkpoint round-trips
plus Evidence Acquisition fields added in Step 7D,
Product Intelligence fields added in Step 9D,
Product Intelligence Feedback fields added in Step 9K,
and Evidence Intelligence fields added in Step 10I.
"""
from typing import Annotated, Literal, Optional
from typing_extensions import TypedDict


def _merge_lists(left: list, right: list) -> list:
    """Reducer that appends new items to the history list.

    Handles None values gracefully — treats None as an empty list.
    """
    return (left or []) + (right or [])


class GraphState(TypedDict):
    """State carried through the LangGraph execution graph.

    Fields:
        thread_id: Identifier for the execution thread (matches the
            LangGraph checkpoint ``thread_id``).
        stage: Current execution stage name.
        message: Human-readable status message.
        counter: Simple numeric counter incremented by each node.
        history: Ordered list of stage names visited so far.
        job_id: Application job identifier for trace correlation.
        project_id: Project identifier for trace correlation.
        product_id: Product identifier for trace correlation.
        environment: Deployment environment for trace metadata.
        tags: Searchable tags for Langfuse trace filtering.
        selected_sources: Serialized SelectedSource list for Evidence
            Acquisition (list of dicts, each matching SelectedSource schema).
        evidence_items: Serialized EvidenceItem list (list of dicts,
            each matching EvidenceItem schema). Uses merge reducer.
        evidence_status: EvidenceAcquisitionStatus value string.
        evidence_error: Error message if Evidence Acquisition failed.
        total_sources: Total sources attempted in Evidence Acquisition.
        successful_sources: Sources successfully acquired.
        failed_sources: Sources that failed acquisition.
    """

    thread_id: str
    stage: str
    message: str
    counter: int
    history: Annotated[list[str], _merge_lists]
    job_id: Optional[str]
    project_id: Optional[str]
    product_id: Optional[str]
    environment: Optional[str]
    tags: Optional[list[str]]
    # Evidence Acquisition fields (Step 7D)
    selected_sources: Optional[list]
    evidence_items: Annotated[Optional[list], _merge_lists]
    evidence_status: Optional[str]
    evidence_error: Optional[str]
    total_sources: Optional[int]
    successful_sources: Optional[int]
    failed_sources: Optional[int]
    # Product Intelligence fields (Step 9D)
    product_context: Optional[dict]
    product_intelligence_result: Optional[dict]
    product_intelligence_status: Optional[str]
    product_intelligence_error: Optional[str]
    product_intelligence_model: Optional[str]
    product_intelligence_max_selected: Optional[int]
    # Product Intelligence Feedback fields (Step 9K)
    product_intelligence_feedback_result: Optional[dict]
    product_intelligence_feedback_status: Optional[str]
    product_intelligence_feedback_error: Optional[str]
    product_intelligence_feedback_model: Optional[str]
    product_intelligence_feedback_max_selected: Optional[int]
    product_intelligence_feedback_max_rounds: Optional[int]
    # Evidence Intelligence fields (Step 10I)
    evidence_intelligence_result: Optional[dict]
    evidence_intelligence_status: Optional[str]
    evidence_intelligence_error: Optional[str]
    # Stage timing instrumentation (ms)
    stage_timings_ms: Optional[dict]
    # Decomposed stage state fields
    category_profile: Optional[str]
    expected_attributes: Optional[list]
    extracted_attributes: Optional[list]
    validation_results: Optional[list]
    conflicts: Optional[list]
    gaps: Optional[list]
    current_round: Optional[int]
    processed_evidence_count: Optional[int]
