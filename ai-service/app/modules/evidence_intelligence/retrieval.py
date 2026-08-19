"""Unified retrieval service combining RAG and Graph results.

Provides a single interface for querying across both vector (RAG) and
graph (Neo4j) stores. Returns typed results without performing LLM
reasoning or conflict resolution.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from app.modules.evidence_intelligence.models import UnifiedRetrievalResult
from app.modules.knowledge_graph.retrieval import GraphRetrievalService
from app.modules.rag.retrieval import RAGRetrievalService

logger = logging.getLogger(__name__)


class UnifiedRetrievalService:
    """Unified retrieval combining RAG and Graph results.

    Keeps RAG and graph results separately identifiable.
    Does NOT merge or invent retrieval results.
    """

    def __init__(
        self,
        rag_service: Optional[RAGRetrievalService] = None,
        graph_service: Optional[GraphRetrievalService] = None,
    ) -> None:
        """Initialize unified retrieval service.

        Args:
            rag_service: RAG retrieval service (optional).
            graph_service: Graph retrieval service (optional).
        """
        self._rag = rag_service
        self._graph = graph_service

    async def retrieve(
        self,
        query: str,
        *,
        product_node_id: Optional[str] = None,
        top_k: int = 5,
        filters: Optional[Dict[str, Any]] = None,
    ) -> UnifiedRetrievalResult:
        """Retrieve from both RAG and Graph sources.

        Args:
            query: Query text.
            product_node_id: Optional product node ID for graph queries.
            top_k: Number of RAG results.
            filters: Optional filters for RAG search.

        Returns:
            UnifiedRetrievalResult with separately identifiable results.
        """
        rag_results: List[Dict[str, Any]] = []
        graph_attributes: List[Dict[str, Any]] = []
        graph_values: List[Dict[str, Any]] = []
        graph_evidence: List[Dict[str, Any]] = []
        graph_provenance: List[Dict[str, Any]] = []
        source_urls: List[str] = []
        document_ids: List[str] = []
        chunk_ids: List[str] = []
        errors: List[str] = []

        # RAG retrieval
        if self._rag and self._rag.is_available():
            try:
                rag_result = self._rag.retrieve(query, top_k=top_k, filters=filters)
                for sr in rag_result.results:
                    rag_results.append(sr.model_dump())
                    chunk_ids.append(sr.chunk_id)
                    if sr.document_id:
                        document_ids.append(sr.document_id)
                    if sr.source_url:
                        source_urls.append(sr.source_url)
            except Exception as exc:
                errors.append(f"RAG retrieval error: {exc}")

        # Graph retrieval
        if self._graph and product_node_id:
            try:
                # Get attributes for the product
                attrs = await self._graph.get_product_attributes(product_node_id)
                for attr in attrs:
                    graph_attributes.append(attr.model_dump())

                    # Get values for each attribute
                    values = await self._graph.get_attribute_values(attr.node_id)
                    for val in values:
                        graph_values.append(val.model_dump())

                        # Get evidence for each value
                        evidence_list = await self._graph.get_value_evidence(val.node_id)
                        for ev in evidence_list:
                            graph_evidence.append(ev.model_dump())
                            if ev.source_url:
                                source_urls.append(ev.source_url)

                        # Get provenance chain
                        try:
                            chain = await self._graph.get_provenance_chain(val.node_id)
                            graph_provenance.append(chain.model_dump())
                        except Exception:
                            pass
            except Exception as exc:
                errors.append(f"Graph retrieval error: {exc}")

        # Deduplicate source_urls and document_ids
        source_urls = list(dict.fromkeys(source_urls))
        document_ids = list(dict.fromkeys(document_ids))
        chunk_ids = list(dict.fromkeys(chunk_ids))

        total = len(rag_results) + len(graph_attributes) + len(graph_values)

        return UnifiedRetrievalResult(
            query=query,
            rag_results=rag_results,
            graph_attributes=graph_attributes,
            graph_values=graph_values,
            graph_evidence=graph_evidence,
            graph_provenance=graph_provenance,
            source_urls=source_urls,
            document_ids=document_ids,
            chunk_ids=chunk_ids,
            total_results=total,
            metadata={"errors": errors} if errors else {},
        )
