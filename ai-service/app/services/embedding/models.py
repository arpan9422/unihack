"""Embedding data models.

Defines the contract for embedding records and results.
All models are Pydantic-based and JSON-serializable.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, field_validator


class EmbeddingRecord(BaseModel):
    """A single embedding record with full provenance.

    Attributes:
        chunk_id: Deterministic chunk identifier.
        document_id: Document identifier from storage.
        source_url: Original source URL.
        text: The text that was embedded (for reference).
        embedding: The embedding vector.
        page_number: Source page (1-based).
        section: Source section heading.
        chunk_index: Chunk position in document (0-based).
        total_chunks: Total number of chunks in document.
        metadata: Additional provenance metadata.
    """
    chunk_id: str = Field(..., description="Deterministic chunk identifier")
    document_id: str = Field(..., description="Document identifier")
    source_url: str = Field(..., description="Original source URL")
    text: str = Field(..., description="Text that was embedded")
    embedding: List[float] = Field(..., description="Embedding vector")
    page_number: int = Field(default=1, ge=1, description="Source page number")
    section: str = Field(default="", description="Source section heading")
    chunk_index: int = Field(default=0, ge=0, description="Chunk position")
    total_chunks: int = Field(default=1, ge=1, description="Total chunks")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional metadata")

    @field_validator("embedding")
    @classmethod
    def embedding_non_empty(cls, v: List[float]) -> List[float]:
        if not v:
            raise ValueError("Embedding vector must not be empty")
        return v

    class Config:
        frozen = True


class EmbeddingResult(BaseModel):
    """Result of an embedding operation.

    Attributes:
        records: List of embedding records with provenance.
        model: The embedding model used.
        dimension: The embedding dimension.
        total_chunks: Total chunks embedded.
        failed_chunks: Chunks that failed to embed.
        errors: List of error messages for failed chunks.
    """
    records: List[EmbeddingRecord] = Field(default_factory=list)
    model: str = Field(default="", description="Embedding model used")
    dimension: int = Field(default=0, ge=0, description="Embedding dimension")
    total_chunks: int = Field(default=0, ge=0, description="Total chunks processed")
    failed_chunks: int = Field(default=0, ge=0, description="Failed chunks")
    errors: List[str] = Field(default_factory=list, description="Error messages")

    @property
    def success_rate(self) -> float:
        """Return success rate as a fraction."""
        if self.total_chunks == 0:
            return 0.0
        return (self.total_chunks - self.failed_chunks) / self.total_chunks

    class Config:
        frozen = True
