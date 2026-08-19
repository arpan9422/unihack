"""Evidence Intelligence integration models.

Defines contracts for the unified evidence intelligence flow.
All models are JSON-serializable and checkpoint-safe.
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class EvidenceIntelligenceStatus(str, Enum):
    """Overall status of the evidence intelligence pipeline."""

    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"


class RAGIndexingResult(BaseModel):
    """Result of indexing evidence chunks into the vector store."""

    status: str = Field(
        default="completed",
        description="Indexing status: completed, partial, failed",
    )
    chunks_indexed: int = Field(
        default=0,
        ge=0,
        description="Number of chunks successfully indexed",
    )
    chunks_failed: int = Field(
        default=0,
        ge=0,
        description="Number of chunks that failed indexing",
    )
    documents_parsed: int = Field(
        default=0,
        ge=0,
        description="Number of documents successfully parsed",
    )
    documents_failed: int = Field(
        default=0,
        ge=0,
        description="Number of documents that failed parsing",
    )
    errors: List[str] = Field(
        default_factory=list,
        description="Error messages for failed operations",
    )
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Additional indexing metadata",
    )


class GraphIngestionResult(BaseModel):
    """Result of ingesting evidence into the knowledge graph."""

    status: str = Field(
        default="completed",
        description="Ingestion status: completed, partial, failed",
    )
    nodes_created: int = Field(
        default=0,
        ge=0,
        description="Number of graph nodes created/updated",
    )
    relationships_created: int = Field(
        default=0,
        ge=0,
        description="Number of relationships created/updated",
    )
    errors: List[str] = Field(
        default_factory=list,
        description="Error messages for failed operations",
    )
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Additional ingestion metadata",
    )


class UnifiedRetrievalResult(BaseModel):
    """Unified retrieval result combining RAG and graph results.

    Keeps RAG and graph results separately identifiable.
    """

    query: str = Field(
        default="",
        description="Original query",
    )
    rag_results: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="RAG retrieval results (SearchResult dicts)",
    )
    graph_attributes: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Graph attribute nodes",
    )
    graph_values: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Graph attribute value nodes",
    )
    graph_evidence: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Graph evidence nodes",
    )
    graph_provenance: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Graph provenance chains",
    )
    source_urls: List[str] = Field(
        default_factory=list,
        description="All source URLs referenced",
    )
    document_ids: List[str] = Field(
        default_factory=list,
        description="All document IDs referenced",
    )
    chunk_ids: List[str] = Field(
        default_factory=list,
        description="All chunk IDs referenced",
    )
    total_results: int = Field(
        default=0,
        ge=0,
        description="Total number of results across all sources",
    )
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Additional retrieval metadata",
    )


class EvidenceIntelligenceResult(BaseModel):
    """Result of the unified evidence intelligence pipeline.

    Contains outputs from RAG indexing, graph ingestion, and metadata.
    """

    status: EvidenceIntelligenceStatus = Field(
        ...,
        description="Pipeline completion status",
    )
    rag_indexing: Optional[RAGIndexingResult] = Field(
        None,
        description="RAG indexing result",
    )
    graph_ingestion: Optional[GraphIngestionResult] = Field(
        None,
        description="Graph ingestion result",
    )
    evidence_count: int = Field(
        default=0,
        ge=0,
        description="Total evidence items processed",
    )
    error: Optional[str] = Field(
        None,
        description="Error message if pipeline failed",
    )
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Additional pipeline metadata",
    )
