"""Evidence Intelligence integration pipeline.

Connects Evidence Acquisition → Document Parsing → RAG Indexing → Graph Ingestion
into a single flow. This module does NOT implement any new intelligence —
it only wires existing modules.

Pipeline order:
    1. Filter successful evidence items
    2. Index evidence to RAG (parsing → embedding → vector store)
    3. Ingest evidence to Knowledge Graph (mapping → Neo4j)
    4. Return unified result
"""
from __future__ import annotations

import logging
from typing import List, Optional

from app.modules.attribute_extraction.models import ExtractedAttribute
from app.modules.evidence_acquisition.models import EvidenceItem, EvidenceItemStatus
from app.modules.evidence_intelligence.models import (
    EvidenceIntelligenceResult,
    EvidenceIntelligenceStatus,
    GraphIngestionResult,
    RAGIndexingResult,
)
from app.modules.source_discovery.models import ProductContext
from app.services.embedding.base import EmbeddingService
from app.services.neo4j.base import Neo4jService
from app.services.storage.service import StorageService
from app.services.vector.base import VectorStore

logger = logging.getLogger(__name__)


async def run_evidence_intelligence(
    evidence_items: List[EvidenceItem],
    product_context: ProductContext,
    *,
    storage_service: StorageService,
    embedding_service: EmbeddingService,
    vector_store: VectorStore,
    neo4j: Neo4jService,
    attributes: Optional[List[ExtractedAttribute]] = None,
    chunk_size: int = 1000,
    chunk_overlap: int = 200,
) -> EvidenceIntelligenceResult:
    """Run the evidence intelligence pipeline.

    Coordinates RAG indexing and Graph ingestion from evidence items.

    Args:
        evidence_items: Acquired evidence items.
        product_context: Product information for graph ingestion.
        storage_service: Storage service for content retrieval.
        embedding_service: Embedding service for RAG.
        vector_store: Vector store for RAG.
        neo4j: Neo4j service for graph.
        attributes: Extracted attributes to ingest into the knowledge graph.
        chunk_size: Text chunk size for parsing.
        chunk_overlap: Text chunk overlap.

    Returns:
        EvidenceIntelligenceResult with RAG and Graph results.
    """
    successful = [e for e in evidence_items if e.status == EvidenceItemStatus.SUCCESS]
    if not successful:
        return EvidenceIntelligenceResult(
            status=EvidenceIntelligenceStatus.COMPLETED,
            evidence_count=0,
        )

    # 1. RAG Indexing
    rag_result: Optional[RAGIndexingResult] = None
    try:
        from app.modules.evidence_intelligence.rag_indexing import index_evidence_to_rag

        rag_result = await index_evidence_to_rag(
            successful,
            storage_service=storage_service,
            embedding_service=embedding_service,
            vector_store=vector_store,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
    except Exception as exc:
        rag_result = RAGIndexingResult(
            status="failed",
            errors=[f"RAG indexing pipeline error: {exc}"],
        )

    # 2. Graph Ingestion
    graph_result: Optional[GraphIngestionResult] = None
    try:
        from app.modules.evidence_intelligence.graph_ingestion import ingest_to_graph

        graph_result = await ingest_to_graph(
            product_context,
            evidence_items=successful,
            attributes=attributes,
            neo4j=neo4j,
        )
    except Exception as exc:
        graph_result = GraphIngestionResult(
            status="failed",
            errors=[f"Graph ingestion pipeline error: {exc}"],
        )

    # 3. Determine overall status
    rag_status = rag_result.status if rag_result else "completed"
    graph_status = graph_result.status if graph_result else "completed"

    if rag_status == "failed" and graph_status == "failed":
        status = EvidenceIntelligenceStatus.FAILED
    elif rag_status == "failed" or graph_status == "failed":
        status = EvidenceIntelligenceStatus.PARTIAL
    elif rag_status == "partial" or graph_status == "partial":
        status = EvidenceIntelligenceStatus.PARTIAL
    else:
        status = EvidenceIntelligenceStatus.COMPLETED

    return EvidenceIntelligenceResult(
        status=status,
        rag_indexing=rag_result,
        graph_ingestion=graph_result,
        evidence_count=len(successful),
    )
