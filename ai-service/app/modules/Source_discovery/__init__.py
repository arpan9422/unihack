"""Source Discovery models and contracts.

This module defines the typed data models for the Source Discovery
pipeline stage. These are application-level contracts only — they
contain no SDK objects, no clients, and no runtime state.

Architecture::

    Pipeline
        ↓
    Source Discovery (input: ProductContext)
        ↓
    CandidateSource (list of discovered sources)
        ↓
    SourceDiscoveryResult (status + sources + metadata)
        ↓
    later stages

All models are JSON-serializable and checkpoint-safe.
"""
from app.modules.source_discovery.models import (
    CandidateSource,
    DiscoveryMethod,
    ProductContext,
    SourceDiscoveryResult,
    SourceDiscoveryStatus,
    SourceType,
)
from app.modules.source_discovery.fetcher import (
    FetchSourceError,
    FetchedSource,
    fetch_source,
)
from app.modules.source_discovery.normalizer import (
    normalize_product_context,
    normalize_product_context_from_dict,
)
from app.modules.source_discovery.orchestrator import (
    SourceDiscoveryOrchestrator,
    SourceDiscoveryError,
    get_source_discovery_orchestrator,
)
from app.modules.source_discovery.planner import (
    DiscoveryPlanner,
    DiscoveryPlannerError,
    PlannerInvalidOutputError,
    PlannerLLMTimeoutError,
    PlannerLLMUnavailableError,
    PlannerValidationError,
    get_discovery_planner,
)
from app.modules.source_discovery.search_executor import (
    SearchExecutor,
    SearchExecutionError,
    get_search_executor,
)
from app.modules.source_discovery.selector import (
    CandidateSelector,
    select_candidates,
    get_candidate_selector,
)
from app.modules.source_discovery.strategy import (
    DiscoveryPlan,
    DiscoveryPlanValidationError,
    DiscoveryQuery,
    QueryPriority,
    validate_discovery_plan,
)
from app.modules.source_discovery.url_normalizer import (
    InvalidSourceUrlError,
    normalize_source_url,
)
from app.modules.source_discovery.state import SourceDiscoveryState

__all__ = [
    "SourceDiscoveryState",
    "ProductContext",
    "CandidateSource",
    "SourceDiscoveryResult",
    "SourceDiscoveryStatus",
    "DiscoveryMethod",
    "SourceType",
    "normalize_product_context",
    "normalize_product_context_from_dict",
    "normalize_source_url",
    "InvalidSourceUrlError",
    "FetchedSource",
    "FetchSourceError",
    "fetch_source",
    "DiscoveryQuery",
    "DiscoveryPlan",
    "QueryPriority",
    "DiscoveryPlanValidationError",
    "validate_discovery_plan",
    "SearchExecutor",
    "SearchExecutionError",
    "get_search_executor",
    "CandidateSelector",
    "select_candidates",
    "get_candidate_selector",
    "DiscoveryPlanner",
    "DiscoveryPlannerError",
    "PlannerLLMUnavailableError",
    "PlannerLLMTimeoutError",
    "PlannerInvalidOutputError",
    "PlannerValidationError",
    "get_discovery_planner",
    "SourceDiscoveryOrchestrator",
    "SourceDiscoveryError",
    "get_source_discovery_orchestrator",
]
