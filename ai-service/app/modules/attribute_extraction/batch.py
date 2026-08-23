"""Attribute Extraction bounded batch service.

Wraps the single-evidence extractor to process multiple EvidenceItems
concurrently using bounded concurrency (maximum 4 concurrent LLM calls).
"""
from __future__ import annotations

import asyncio
import logging
from typing import List, Optional, Union

from app.modules.attribute_extraction.extractor import extract_attributes
from app.modules.attribute_extraction.models import (
    AttributeExtractionResult,
    AttributeExtractionStatus,
    ExtractedAttribute,
    ExtractionStatus,
)
from app.modules.attribute_extraction.taxonomy import (
    TargetAttributeDefinition,
    get_target_attributes,
)
from app.modules.evidence_acquisition.models import EvidenceItem
from app.modules.source_discovery.models import ProductContext

logger = logging.getLogger(__name__)

DEFAULT_EXTRACTION_CONCURRENCY = 4
MAX_EXTRACTION_CONCURRENCY = 4


async def extract_attributes_batch(
    evidence_items: List[EvidenceItem],
    *,
    product_context: Optional[ProductContext] = None,
    target_attributes: Optional[List[Union[TargetAttributeDefinition, str]]] = None,
    model: Optional[str] = None,
    vector_store: Optional[Any] = None,
    embedding_service: Optional[Any] = None,
    rag_threshold: int = 10000,
    rag_top_k: int = 5,
    max_concurrency: int = DEFAULT_EXTRACTION_CONCURRENCY,
) -> AttributeExtractionResult:
    """Extract attributes from multiple EvidenceItems with bounded concurrency.

    Runs up to `max_concurrency` (default/max: 4) simultaneous LLM extraction calls.
    Aggregates results into a single AttributeExtractionResult preserving evidence provenance.

    Args:
        evidence_items: List of evidence items to extract from.
        product_context: Optional product context to dynamically resolve target taxonomy.
        target_attributes: Optional specific list of target attributes to extract.
        model: Optional LLM model override.
        vector_store: Optional VectorStore for RAG similarity retrieval on large documents.
        embedding_service: Optional EmbeddingService for RAG embedding.
        rag_threshold: Document length threshold for RAG retrieval.
        rag_top_k: Number of chunks to retrieve per document.
        max_concurrency: Maximum concurrent LLM requests (clamped to [1, 4]).

    Returns:
        AttributeExtractionResult with aggregated attributes and counts.
    """
    if not evidence_items:
        return AttributeExtractionResult(
            status=AttributeExtractionStatus.COMPLETED,
            attributes=[],
            total_attributes=0,
            extracted_count=0,
            uncertain_count=0,
            failed_count=0,
        )

    # Resolve target attributes once for the batch if not provided
    if target_attributes is None and product_context is not None:
        target_attributes = get_target_attributes(product_context)

    concurrency_limit = max(1, min(max_concurrency, MAX_EXTRACTION_CONCURRENCY))
    semaphore = asyncio.Semaphore(concurrency_limit)

    async def _extract_with_semaphore(evidence: EvidenceItem) -> tuple:
        async with semaphore:
            return await extract_attributes(
                evidence,
                product_context=product_context,
                target_attributes=target_attributes,
                model=model,
                vector_store=vector_store,
                embedding_service=embedding_service,
                rag_threshold=rag_threshold,
                rag_top_k=rag_top_k,
            )

    tasks = [_extract_with_semaphore(ev) for ev in evidence_items]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    all_attributes: List[ExtractedAttribute] = []
    # Pick the first valid entity relationship to anchor the batch
    best_entities = None
    failed_extractions: int = 0
    successful_extractions: int = 0

    for idx, res in enumerate(results):
        if isinstance(res, Exception):
            logger.error("Extraction failed for %s: %s", evidence_items[idx].source_url, res)
            failed_extractions += 1
            continue
            
        entities, attrs = res
        if entities and best_entities is None:
            best_entities = entities
        
        all_attributes.extend(attrs)
        successful_extractions += 1

    # Determine status
    if failed_extractions == 0:
        status = AttributeExtractionStatus.COMPLETED
    elif successful_extractions == 0:
        status = AttributeExtractionStatus.FAILED
    else:
        status = AttributeExtractionStatus.PARTIAL

    # Count attributes by status
    extracted_count = sum(
        1 for a in all_attributes if a.status == ExtractionStatus.EXTRACTED
    )
    uncertain_count = sum(
        1 for a in all_attributes if a.status == ExtractionStatus.UNCERTAIN
    )
    failed_count = sum(
        1 for a in all_attributes if a.status == ExtractionStatus.FAILED
    )

    return AttributeExtractionResult(
        status=status,
        entities=best_entities,
        attributes=all_attributes,
        total_attributes=len(all_attributes),
        extracted_count=extracted_count,
        uncertain_count=uncertain_count,
        failed_count=failed_count,
    )
