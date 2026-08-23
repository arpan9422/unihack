"""Evidence Acquisition bounded batch fetcher.

Acquires evidence from multiple SelectedSource objects concurrently
with bounded concurrency and deterministic output ordering.

Architecture::

    List[SelectedSource]
        ↓
    fetch_evidence_batch()
        ↓  (bounded concurrency via Semaphore)
    for each source:
        fetch_evidence(source)
        ↓
    List[EvidenceItem]  (input-order preserved)

This module does NOT:
- Implement retry logic (WebAcquisitionService owns retries)
- Add Langfuse observations (WebAcquisitionService already emits them)
- Import SearXNG/Crawl4AI clients directly
- Perform inference or generate text
"""
from __future__ import annotations

import asyncio
import logging
from typing import List, Optional

from app.modules.evidence_acquisition.fetcher import fetch_evidence
from app.modules.evidence_acquisition.models import (
    EvidenceAcquisitionResult,
    EvidenceAcquisitionStatus,
    EvidenceItem,
    EvidenceItemStatus,
    SelectedSource,
)
from app.services.storage.service import StorageService

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

DEFAULT_MAX_CONCURRENCY = 5
ABSOLUTE_MAX_CONCURRENCY = 10


# ---------------------------------------------------------------------------
# Batch fetcher
# ---------------------------------------------------------------------------


async def fetch_evidence_batch(
    sources: List[SelectedSource],
    *,
    max_concurrency: int = DEFAULT_MAX_CONCURRENCY,
    formats: Optional[List[str]] = None,
    only_main_content: bool = True,
    timeout: Optional[int] = None,
    storage_service: Optional[StorageService] = None,
    job_id: Optional[str] = None,
) -> EvidenceAcquisitionResult:
    """Acquire evidence from multiple sources with bounded concurrency.

    Processes all sources concurrently up to ``max_concurrency`` limits.
    Output order always matches input order regardless of completion order.
    Each source failure is isolated — one failure does not cancel others.

    Args:
        sources: Ordered list of selected sources to fetch.
        max_concurrency: Maximum concurrent fetches (clamped to [1, 10]).
        formats: Output formats to request (default: ["markdown"]).
        only_main_content: Extract only main content.
        timeout: Request timeout in seconds.
        storage_service: Optional StorageService to persist fetched evidence.

    Returns:
        EvidenceAcquisitionResult with evidence items in input order,
        aggregate counts, and final status.
    """
    if not sources:
        return EvidenceAcquisitionResult(
            status=EvidenceAcquisitionStatus.COMPLETED,
            evidence_items=[],
            total_sources=0,
            successful_sources=0,
            failed_sources=0,
        )

    # Clamp concurrency to safe bounds
    bounded_concurrency = max(1, min(max_concurrency, ABSOLUTE_MAX_CONCURRENCY))

    semaphore = asyncio.Semaphore(bounded_concurrency)
    total = len(sources)

    logger.info(
        "========== BATCH EVIDENCE ACQUISITION ==========\n"
        "  Total sources: %d | Max concurrency: %d | Timeout per source: %ds",
        total,
        bounded_concurrency,
        timeout or 300,
    )
    for idx, src in enumerate(sources):
        logger.info("  [%d/%d] %s (type=%s, rank=%d)", idx + 1, total, src.normalized_url, src.source_type, src.selection_rank)

    # Track results by index to preserve input order
    results: List[Optional[EvidenceItem]] = [None] * total
    successful = 0
    failed = 0

    async def _fetch_one(index: int, source: SelectedSource) -> None:
        """Fetch evidence for a single source within the semaphore.

        The entire fetch (including any provider retries/fallbacks) is
        bounded by ``wait_for`` so a hung provider cannot stall the batch
        past the configured timeout.
        """
        nonlocal successful, failed
        import time as _time
        async with semaphore:
            _t0 = _time.monotonic()
            logger.info(
                "[EvidenceFetch] ▶ Starting [%d/%d]: %s",
                index + 1, total, source.normalized_url,
            )
            try:
                effective_timeout = timeout or 300
                item = await asyncio.wait_for(
                    fetch_evidence(
                        source,
                        formats=formats,
                        only_main_content=only_main_content,
                        timeout=effective_timeout,
                        storage_service=storage_service,
                        job_id=job_id,
                    ),
                    timeout=effective_timeout + 2,
                )
                results[index] = item
                successful += 1
                elapsed = _time.monotonic() - _t0
                logger.info(
                    "[EvidenceFetch] ✅ Success [%d/%d]: %s (%.1fs, md_len=%d)",
                    index + 1, total, source.normalized_url, elapsed,
                    len(item.markdown or "") if item.markdown else 0,
                )
            except asyncio.TimeoutError:
                elapsed = _time.monotonic() - _t0
                logger.warning(
                    "[EvidenceFetch] ⏱️ TIMEOUT [%d/%d]: %s after %.1fs",
                    index + 1, total, source.normalized_url, elapsed,
                )
                results[index] = EvidenceItem(
                    source_url=source.normalized_url,
                    source_type=source.source_type,
                    title=source.title,
                    domain=source.domain,
                    status=EvidenceItemStatus.FAILED,
                    error="Evidence acquisition timed out",
                    selection_rank=source.selection_rank,
                    selection_reason=source.selection_reason,
                    search_provenance=dict(source.search_provenance),
                    metadata={
                        **source.metadata,
                        "original_url": source.original_url,
                    },
                )
                failed += 1
            except Exception as exc:
                # Per-source failure isolation: produce a FAILED EvidenceItem
                # preserving the source's provenance.
                logger.warning(
                    "Evidence acquisition failed for %s: %s",
                    source.normalized_url,
                    exc,
                )
                results[index] = EvidenceItem(
                    source_url=source.normalized_url,
                    source_type=source.source_type,
                    title=source.title,
                    domain=source.domain,
                    status=EvidenceItemStatus.FAILED,
                    error=str(exc),
                    selection_rank=source.selection_rank,
                    selection_reason=source.selection_reason,
                    search_provenance=dict(source.search_provenance),
                    metadata={
                        **source.metadata,
                        "original_url": source.original_url,
                    },
                )
                failed += 1

    # Launch all tasks — semaphore bounds actual concurrency
    tasks = [
        asyncio.create_task(_fetch_one(i, src))
        for i, src in enumerate(sources)
    ]

    # Wait for all tasks to complete
    await asyncio.gather(*tasks)

    # Determine aggregate status
    if successful == total:
        status = EvidenceAcquisitionStatus.COMPLETED
    elif failed == total:
        status = EvidenceAcquisitionStatus.FAILED
    else:
        status = EvidenceAcquisitionStatus.PARTIAL

    logger.info(
        "Batch evidence acquisition complete: %d/%d successful, status=%s",
        successful,
        total,
        status.value,
    )

    return EvidenceAcquisitionResult(
        status=status,
        evidence_items=results,  # type: ignore[arg-type]
        total_sources=total,
        successful_sources=successful,
        failed_sources=failed,
    )
