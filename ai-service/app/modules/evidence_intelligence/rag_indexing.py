"""RAG indexing flow: Evidence → Storage → Parsing → Embedding → VectorStore.

Connects existing modules without duplicating logic:
- StorageService for raw content retrieval
- Document parsing for chunk generation
- EmbeddingService for chunk embedding
- VectorStore for vector storage
- RAGRetrievalService for semantic retrieval

Does NOT:
- Implement new parsing logic
- Implement new embedding logic
- Implement new vector store logic
- Perform LLM reasoning
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from app.modules.evidence_acquisition.models import EvidenceItem, EvidenceItemStatus
from app.modules.evidence_intelligence.models import RAGIndexingResult
from app.services.embedding.base import EmbeddingService
from app.services.storage.service import StorageService
from app.services.vector.base import VectorStore

logger = logging.getLogger(__name__)


async def index_evidence_to_rag(
    evidence_items: List[EvidenceItem],
    *,
    storage_service: StorageService,
    embedding_service: EmbeddingService,
    vector_store: VectorStore,
    chunk_size: int = 1000,
    chunk_overlap: int = 200,
) -> RAGIndexingResult:
    """Index evidence items into the RAG vector store.

    Flow: EvidenceItem → Storage → Parsing → Embedding → VectorStore

    Args:
        evidence_items: Acquired evidence items to index.
        storage_service: Storage service for content retrieval.
        embedding_service: Embedding service for chunk embedding.
        vector_store: Vector store for vector storage.
        chunk_size: Size of text chunks for parsing.
        chunk_overlap: Overlap between chunks.

    Returns:
        RAGIndexingResult with indexing status and counts.
    """
    from app.modules.document_parsing.service import parse_document

    successful = [e for e in evidence_items if e.status == EvidenceItemStatus.SUCCESS]
    if not successful:
        return RAGIndexingResult(
            status="completed",
            chunks_indexed=0,
            chunks_failed=0,
            documents_parsed=0,
            documents_failed=0,
        )

    total_chunks_indexed = 0
    total_chunks_failed = 0
    documents_parsed = 0
    documents_failed = 0
    errors: List[str] = []

    for evidence in successful:
        # 1. Retrieve raw content from storage
        storage_key = _generate_evidence_storage_key(evidence)
        try:
            get_result = await storage_service.get(storage_key)
            if not get_result.success or get_result.data is None:
                documents_failed += 1
                errors.append(f"Storage retrieval failed for {evidence.source_url}: {get_result.error}")
                continue
            raw_content = get_result.data
            content_type = get_result.content_type or "text/markdown"
        except Exception as exc:
            documents_failed += 1
            errors.append(f"Storage error for {evidence.source_url}: {exc}")
            continue

        # 2. Parse document
        try:
            parsed_doc = await parse_document(
                content=raw_content,
                content_type=content_type,
                source_url=evidence.source_url,
                chunk_size=chunk_size,
                chunk_overlap=chunk_overlap,
            )
            if parsed_doc.error:
                documents_failed += 1
                errors.append(f"Parsing failed for {evidence.source_url}: {parsed_doc.error}")
                continue
            documents_parsed += 1
        except Exception as exc:
            documents_failed += 1
            errors.append(f"Parsing error for {evidence.source_url}: {exc}")
            continue

        # 3. Index chunks into vector store
        if not parsed_doc.chunks:
            continue

        chunks_for_indexing = [
            {
                "chunk_id": chunk.chunk_id,
                "document_id": chunk.document_id or "",
                "source_url": chunk.source_url,
                "text": chunk.text,
                "page_number": chunk.page_number or 1,
                "section": chunk.section or "",
                "chunk_index": chunk.chunk_index,
                "total_chunks": chunk.total_chunks,
                "metadata": {
                    "content_type": content_type,
                    "extraction_method": parsed_doc.extraction_method.value
                    if hasattr(parsed_doc.extraction_method, "value")
                    else str(parsed_doc.extraction_method),
                    **(chunk.metadata or {}),
                },
            }
            for chunk in parsed_doc.chunks
        ]

        try:
            from app.modules.rag.retrieval import RAGRetrievalService

            rag_service = RAGRetrievalService(
                embedding_service=embedding_service,
                vector_store=vector_store,
            )
            indexed = rag_service.index_chunks(chunks_for_indexing)
            total_chunks_indexed += indexed
        except Exception as exc:
            total_chunks_failed += len(chunks_for_indexing)
            errors.append(f"RAG indexing error for {evidence.source_url}: {exc}")

    # Determine overall status
    if documents_failed == 0:
        status = "completed"
    elif documents_parsed == 0:
        status = "failed"
    else:
        status = "partial"

    return RAGIndexingResult(
        status=status,
        chunks_indexed=total_chunks_indexed,
        chunks_failed=total_chunks_failed,
        documents_parsed=documents_parsed,
        documents_failed=documents_failed,
        errors=errors,
    )


def _generate_evidence_storage_key(evidence: EvidenceItem) -> str:
    """Generate a deterministic storage key for evidence content.

    Uses the same format as StorageService.generate_storage_key():
    evidence/{domain}/{content_hash_prefix}/{content_hash}.{ext}

    Prefers the storage key recorded during acquisition
    (``EvidenceItem.metadata["storage_key"]``) when present so RAG
    indexing reads the exact object that was persisted. Falls back to
    the derived format for backwards compatibility.

    Domain is sanitized: dots replaced with hyphens, colons with underscores.

    Falls back to URL-based key if content_hash is not available.
    """
    stored_key = None
    try:
        stored_key = evidence.metadata.get("storage_key")
    except Exception:
        stored_key = None
    if stored_key:
        return stored_key

    import hashlib
    from urllib.parse import urlparse

    domain = evidence.domain or "unknown"
    try:
        parsed = urlparse(evidence.source_url)
        domain = parsed.netloc or domain
    except Exception:
        pass

    # Sanitize domain to match StorageService format
    domain = domain.replace(".", "-").replace(":", "_")

    if evidence.content_hash:
        content_hash = evidence.content_hash
        return f"evidence/{domain}/{content_hash[:8]}/{content_hash}.md"

    url_hash = hashlib.sha256(evidence.source_url.encode("utf-8")).hexdigest()[:16]
    return f"evidence/{domain}/{url_hash[:8]}/{url_hash}.md"
