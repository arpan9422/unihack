"""Evidence Intelligence integration module.

Connects existing AI components into one coherent evidence intelligence flow.
Does NOT duplicate any module logic — only coordinates existing services.
"""
from app.modules.evidence_intelligence.models import (
    EvidenceIntelligenceStatus,
    EvidenceIntelligenceResult,
    UnifiedRetrievalResult,
    RAGIndexingResult,
    GraphIngestionResult,
)
from app.modules.evidence_intelligence.rag_indexing import index_evidence_to_rag
from app.modules.evidence_intelligence.graph_ingestion import ingest_to_graph
from app.modules.evidence_intelligence.retrieval import UnifiedRetrievalService

__all__ = [
    "EvidenceIntelligenceStatus",
    "EvidenceIntelligenceResult",
    "UnifiedRetrievalResult",
    "RAGIndexingResult",
    "GraphIngestionResult",
    "index_evidence_to_rag",
    "ingest_to_graph",
    "UnifiedRetrievalService",
]
