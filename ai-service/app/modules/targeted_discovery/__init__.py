"""Targeted Discovery module for gap-driven source discovery.

Discovers additional high-quality sources for specific intelligence
gaps detected by the Gap Detection module. This module is purely
deterministic — no LLM, no web calls, no side effects beyond
delegating to existing SearchExecutor and CandidateSelector.
"""
from app.modules.targeted_discovery.executor import (  # noqa: F401
    TargetedDiscoveryError,
    build_discovery_plan,
    build_targeted_requests,
    execute_targeted_discovery,
)
from app.modules.targeted_discovery.models import (  # noqa: F401
    TargetedDiscoveryRequest,
    TargetedDiscoveryResult,
    TargetedDiscoveryStatus,
    build_targeted_query,
)
