"""Evidence Acquisition models, contracts, and fetchers.

This module defines the typed data models for the Evidence Acquisition
pipeline stage. These are application-level contracts only — they
contain no SDK objects, no clients, and no runtime state.

Architecture::

    Source Discovery output (selected CandidateSource[])
        ↓
    Evidence Acquisition (input: SelectedSource[])
        ↓
    fetch_evidence() → EvidenceItem (single source)
    fetch_evidence_batch() → EvidenceAcquisitionResult (bounded concurrent)
        ↓
    EvidenceAcquisitionResult (status + evidence + metadata)
        ↓
    later stages

All models are JSON-serializable and checkpoint-safe.
"""
from app.modules.evidence_acquisition.batch import (
    fetch_evidence_batch,
)
from app.modules.evidence_acquisition.fetcher import (
    fetch_evidence,
)
from app.modules.evidence_acquisition.models import (
    EvidenceAcquisitionResult,
    EvidenceItem,
    EvidenceItemStatus,
    EvidenceAcquisitionStatus,
    SelectedSource,
)
from app.modules.evidence_acquisition.pipeline import (
    EvidenceAttributePipelineResult,
    EvidenceAttributePipelineStatus,
    acquire_and_analyze_evidence,
)
from app.modules.evidence_acquisition.state import (
    EvidenceAcquisitionState,
    create_initial_state,
    state_to_result,
)

__all__ = [
    "EvidenceAcquisitionState",
    "EvidenceAcquisitionResult",
    "SelectedSource",
    "EvidenceItem",
    "EvidenceItemStatus",
    "EvidenceAcquisitionStatus",
    "fetch_evidence",
    "fetch_evidence_batch",
    "create_initial_state",
    "state_to_result",
    "EvidenceAttributePipelineResult",
    "EvidenceAttributePipelineStatus",
    "acquire_and_analyze_evidence",
]
