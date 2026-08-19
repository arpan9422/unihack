"""RAG (Retrieval-Augmented Generation) module.

This module provides RAG retrieval services that combine embedding
and vector store operations for semantic search.

Architecture::

    Query + Context
        ↓
    EmbeddingService.embed_text()
        ↓
    VectorStore.search()
        ↓
    RetrievalResult (with full provenance)
"""
from app.modules.rag.config import RAGConfig, get_rag_config
from app.modules.rag.retrieval import RAGRetrievalService

__all__ = [
    "RAGConfig",
    "RAGRetrievalService",
    "get_rag_config",
]
