"""Vector store data models.

Defines the contract for vector records, search results, and retrieval results.
All models are Pydantic-based and JSON-serializable.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, field_validator


class VectorRecord(BaseModel):
    """A single vector record stored in the vector store.

    Attributes:
        chunk_id: Deterministic chunk identifier.
        document_id: Document identifier from storage.
        source_url: Original source URL.
        embedding: The embedding vector.
        text: Text content (for reference, not full document).
        page_number: Source page (1-based).
        section: Source section heading.
        chunk_index: Chunk position in document (0-based).
        total_chunks: Total number of chunks.
        metadata: Additional provenance metadata.
    """
    chunk_id: str = Field(..., description="Deterministic chunk identifier")
    document_id: str = Field(..., description="Document identifier")
    source_url: str = Field(..., description="Original source URL")
    embedding: List[float] = Field(..., description="Embedding vector")
    text: str = Field(default="", description="Text content (truncated)")
    page_number: int = Field(default=1, ge=1, description="Source page")
    section: str = Field(default="", description="Source section")
    chunk_index: int = Field(default=0, ge=0, description="Chunk position")
    total_chunks: int = Field(default=1, ge=1, description="Total chunks")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Metadata")

    @field_validator("embedding")
    @classmethod
    def embedding_non_empty(cls, v: List[float]) -> List[float]:
        if not v:
            raise ValueError("Embedding vector must not be empty")
        return v

    class Config:
        frozen = True


class SearchResult(BaseModel):
    """A single search result from vector similarity search.

    Attributes:
        chunk_id: Chunk identifier.
        document_id: Document identifier.
        source_url: Source URL.
        text: Text content of the chunk.
        score: Similarity score (higher = more similar).
        page_number: Source page.
        section: Source section.
        chunk_index: Chunk position.
        total_chunks: Total chunks in document.
        metadata: Additional metadata.
    """
    chunk_id: str = Field(..., description="Chunk identifier")
    document_id: str = Field(..., description="Document identifier")
    source_url: str = Field(..., description="Source URL")
    text: str = Field(default="", description="Text content")
    score: float = Field(default=0.0, description="Similarity score")
    page_number: int = Field(default=1, ge=1, description="Source page")
    section: str = Field(default="", description="Source section")
    chunk_index: int = Field(default=0, ge=0, description="Chunk position")
    total_chunks: int = Field(default=1, ge=1, description="Total chunks")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Metadata")

    class Config:
        frozen = True


class RetrievalResult(BaseModel):
    """Result of a RAG retrieval operation.

    Contains search results with full provenance. Empty results are valid
    (not an exception).

    Attributes:
        query: The original query text.
        results: List of search results, ordered by score descending.
        top_k: Number of results requested.
        total_results: Total number of results found.
        model: Embedding model used for the query.
        dimension: Embedding dimension.
        filters: Filters applied to the search.
        metadata: Additional retrieval metadata.
    """
    query: str = Field(default="", description="Original query")
    results: List[SearchResult] = Field(default_factory=list, description="Search results")
    top_k: int = Field(default=5, ge=1, description="Results requested")
    total_results: int = Field(default=0, ge=0, description="Total results found")
    model: str = Field(default="", description="Embedding model used")
    dimension: int = Field(default=0, ge=0, description="Embedding dimension")
    filters: Dict[str, Any] = Field(default_factory=dict, description="Applied filters")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Metadata")

    @property
    def has_results(self) -> bool:
        """Check if any results were found."""
        return len(self.results) > 0

    @property
    def top_score(self) -> Optional[float]:
        """Return the highest score, or None if no results."""
        if not self.results:
            return None
        return self.results[0].score

    class Config:
        frozen = True
