"""Web Interaction models, contracts, and services.

This module defines the typed data models and services for the Web
Interaction pipeline stage. These are application-level contracts only — they
contain no SDK objects, no clients, and no runtime state.

Architecture::

    Source Discovery output (selected CandidateSource[])
        ↓
    Web Interaction (input: SelectedSource[])
        ↓
    interact_with_source() → WebInteractionResult (single source)
    interact_with_sources_batch() → WebInteractionBatchResult (bounded concurrent)
        ↓
    WebInteractionBatchResult (status + results + metadata)
        ↓
    Evidence Acquisition (downstream)

All models are JSON-serializable and checkpoint-safe.
"""
from app.modules.web_interaction.models import (
    DiscoveredLink,
    DocumentType,
    WebInteractionBatchResult,
    WebInteractionResult,
    WebInteractionStatus,
)
from app.modules.web_interaction.service import (
    DEFAULT_MAX_CONCURRENCY,
    ABSOLUTE_MAX_CONCURRENCY,
    interact_with_source,
    interact_with_sources_batch,
)

__all__ = [
    "DiscoveredLink",
    "DocumentType",
    "WebInteractionBatchResult",
    "WebInteractionResult",
    "WebInteractionStatus",
    "DEFAULT_MAX_CONCURRENCY",
    "ABSOLUTE_MAX_CONCURRENCY",
    "interact_with_source",
    "interact_with_sources_batch",
]
