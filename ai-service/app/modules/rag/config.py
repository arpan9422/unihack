"""RAG configuration.

Configuration for RAG retrieval services.
"""
from __future__ import annotations

from pydantic import BaseModel, Field


class RAGConfig(BaseModel):
    """Configuration for RAG retrieval.

    Attributes:
        default_top_k: Default number of results to retrieve.
        max_top_k: Maximum allowed top_k value.
        min_score: Minimum similarity score threshold.
        include_text: Whether to include full text in results.
        text_truncation_length: Maximum text length in results (0 = no truncation).
    """
    default_top_k: int = Field(default=5, ge=1, description="Default top_k")
    max_top_k: int = Field(default=20, ge=1, description="Maximum top_k")
    min_score: float = Field(default=0.0, ge=0.0, le=1.0, description="Minimum score")
    include_text: bool = Field(default=True, description="Include text in results")
    text_truncation_length: int = Field(default=0, ge=0, description="Text truncation (0=no limit)")

    class Config:
        frozen = True


def get_rag_config() -> RAGConfig:
    """Get RAG configuration from environment.

    Returns:
        RAGConfig instance.
    """
    import os

    return RAGConfig(
        default_top_k=int(os.getenv("RAG_DEFAULT_TOP_K", "5")),
        max_top_k=int(os.getenv("RAG_MAX_TOP_K", "20")),
        min_score=float(os.getenv("RAG_MIN_SCORE", "0.0")),
        include_text=os.getenv("RAG_INCLUDE_TEXT", "true").lower() == "true",
        text_truncation_length=int(os.getenv("RAG_TEXT_TRUNCATION_LENGTH", "0")),
    )
