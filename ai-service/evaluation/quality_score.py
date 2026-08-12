"""
PRISM — Product Health / Quality Scoring
=========================================
Owner: P3
Phase: 0 skeleton — function signature only. Logic implemented in Phase 5.

The quality score is:
1. Configurable — weights live in config/weights.yml, not here.
2. Documented — the formula is explicit, not hidden.
3. Deterministic — same input → same score.
4. Auditable — each component contributes a named sub-score.

See 07_IMPLEMENTATION_PLAN_PERSON_3.md Phase 6 for the configuration concept.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from .schemas import ProductIntelligenceResponse, QualityMetrics

#: Default path to the weights configuration file.
DEFAULT_WEIGHTS_PATH = Path(__file__).parent / "config" / "weights.yml"


def load_weights(path: Path = DEFAULT_WEIGHTS_PATH) -> dict:
    """
    Load scoring weights from a YAML configuration file.

    Expected YAML shape (from 07_IMPLEMENTATION_PLAN_PERSON_3.md):
        weights:
          completeness: 0.20
          verification: 0.25
          conflict: 0.20
          documentation_coverage: 0.15
          commerce_readiness: 0.20

    All weights must sum to 1.0.
    TODO: CONFIRM WITH TEAM — final weight values.

    Returns:
        Dict mapping metric name → weight float.
    """
    raise NotImplementedError("load_weights: to be implemented in Phase 5")


def calculate_quality(
    product: ProductIntelligenceResponse,
    weights: Optional[dict] = None,
) -> QualityMetrics:
    """
    Compute the Product DNA / Health metrics for a product response.

    Args:
        product: The full ProductIntelligenceResponse to score.
        weights: Optional weight override dict. If None, loads from weights.yml.

    Returns:
        QualityMetrics with all sub-scores and overall_product_health populated.

    Formula (from 05_OUTPUT_CONTRACT_AND_PRODUCT_INTELLIGENCE.md):
        overall_product_health = weighted sum of:
            completeness × w_completeness
            verification × w_verification
            conflict × w_conflict
            documentation_coverage × w_documentation_coverage
            commerce_readiness × w_commerce_readiness
    """
    raise NotImplementedError("calculate_quality: to be implemented in Phase 5")


def validate_product(product: ProductIntelligenceResponse) -> None:
    """
    Run all deterministic quality gates against a product response.

    This is the primary integration point for P2 to call before returning a response.

    Raises:
        ValidationError: If a hard quality gate is violated (e.g. LOV_VIOLATION).

    Side effect:
        Populates product.validation.errors and product.validation.warnings in place.

    TODO: decide whether to mutate in place or return a new object.
          CONFIRM WITH TEAM.
    """
    raise NotImplementedError("validate_product: to be implemented in Phase 5")
