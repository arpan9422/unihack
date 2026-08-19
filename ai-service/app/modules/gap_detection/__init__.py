"""Product attribute gap detection module.

Identifies gaps between expected product attributes and extracted,
validated, and resolved attribute results. This module is purely
deterministic — no LLM, no web calls, no side effects.
"""
from app.modules.gap_detection.detector import detect_attribute_gaps  # noqa: F401
from app.modules.gap_detection.models import (  # noqa: F401
    ExpectedAttribute,
    Gap,
    GapDetectionResult,
    GapDetectionStatus,
    GapSeverity,
    GapType,
)
