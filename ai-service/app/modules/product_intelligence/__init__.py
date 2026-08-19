"""Product Intelligence pipeline.

Connects Source Discovery, Evidence Acquisition, and Attribute Intelligence
into a single deterministic pipeline.
"""
from app.modules.product_intelligence.pipeline import (
    ProductIntelligenceResult,
    ProductIntelligenceStatus,
    run_product_intelligence,
)

__all__ = [
    "ProductIntelligenceResult",
    "ProductIntelligenceStatus",
    "run_product_intelligence",
]
