"""Targeted Reanalysis module.

Orchestrates a second-pass intelligence cycle using additional sources
discovered specifically for detected gaps. This module does NOT implement
any new intelligence — it only wires existing Evidence Acquisition and
Attribute Intelligence pipelines.

Pipeline order:
    SelectedSource[]
        ↓
    acquire_and_analyze_evidence()
        ↓
    additional EvidenceAttributePipelineResult
        ↓
    AttributeIntelligenceResult (additional)
        ↓
    TargetedReanalysisResult
"""
from app.modules.targeted_reanalysis.pipeline import (  # noqa: F401
    TargetedReanalysisError,
    TargetedReanalysisResult,
    TargetedReanalysisStatus,
    run_targeted_reanalysis,
)
