"""Evidence Acquisition single-source fetcher.

Thin application-level function that fetches one selected source
and converts the result to an EvidenceItem.

Architecture::

    SelectedSource
        ↓
    fetch_evidence()
        ↓
    source_discovery.fetch_source()
        ↓
    FetchedSource
        ↓
    EvidenceItem (application-level, checkpoint-safe)

This module does NOT:
- Implement retry logic (WebAcquisitionService owns retries)
- Add Langfuse observations (WebAcquisitionService already emits them)
- Normalize URLs (source_discovery.fetcher already does this)
- Import SearXNG/Crawl4AI clients directly

Storage: when a ``StorageService`` is provided, successfully fetched
evidence is persisted via ``StorageService.put()`` using the canonical
key format, and the returned storage key is recorded in the
EvidenceItem metadata so RAG indexing reads the exact same object.
"""
from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timezone
from typing import Optional

from app.modules.evidence_acquisition.models import (
    EvidenceItem,
    EvidenceItemStatus,
    SelectedSource,
)
from app.modules.source_discovery.fetcher import (
    FetchedSource,
    fetch_source,
    FetchSourceError,
)
from app.services.storage.service import StorageService
from app.services.web_acquisition.errors import (
    WebAcquisitionAuthError,
    WebAcquisitionNetworkError,
    WebAcquisitionRateLimitError,
    WebAcquisitionTimeoutError,
)

logger = logging.getLogger(__name__)


def _content_hash(content: Optional[str]) -> Optional[str]:
    """Compute a deterministic SHA-256 hash of content.

    Returns None if content is None or empty.
    """
    if not content:
        return None
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _acquired_at() -> str:
    """Return the current UTC time as an ISO-8601 string."""
    return datetime.now(timezone.utc).isoformat()


def _fetched_to_evidence(
    fetched: FetchedSource,
    source: SelectedSource,
    *,
    prune_html: bool = False,
) -> EvidenceItem:
    """Convert a FetchedSource to an EvidenceItem, preserving provenance.

    This is a pure mapping function with no side effects.
    """
    # Determine primary content for hashing and length
    primary_content = fetched.markdown or fetched.html

    # Prune redundant raw HTML when requested and markdown is present to avoid multi-MB memory bloat
    retained_html = None if (prune_html and fetched.markdown) else fetched.html

    # Fast failure for anti-bot / HTTP 403 / Cloudflare blocks
    error_lower = (fetched.error or "").lower()
    is_blocked = (
        fetched.status_code in (401, 403, 429)
        or "cloudflare" in error_lower
        or "bot detection" in error_lower
        or "captcha" in error_lower
        or "access denied" in error_lower
        or "forbidden" in error_lower
    )

    # Determine status
    if fetched.success and not is_blocked:
        status = EvidenceItemStatus.SUCCESS
    else:
        status = EvidenceItemStatus.FAILED

    from app.modules.evidence_acquisition.models import EvidenceArtifact
    evidence = EvidenceItem(
        # Source identification
        source_url=fetched.url,
        source_type=source.source_type,
        title=fetched.title or source.title,
        domain=fetched.domain or source.domain,
        # Content
        markdown=fetched.markdown,
        html=retained_html,
        content_hash=_content_hash(primary_content),
        content_length=len(primary_content) if primary_content is not None else None,
        # Status
        status=status,
        http_status=fetched.status_code,
        error=fetched.error if not is_blocked else (fetched.error or "Source blocked by anti-bot/403"),
        # Acquisition metadata
        acquired_at=_acquired_at(),
        # Provenance from Source Discovery
        selection_rank=source.selection_rank,
        selection_reason=source.selection_reason,
        search_provenance=dict(source.search_provenance),
        # Merged metadata
        metadata={
            **source.metadata,
            **fetched.metadata,
            "original_url": source.original_url,
        },
    )

    # Map discovered PDF artifacts from the scraper
    for art in getattr(fetched, "artifacts", []):
        url = art.get("url")
        if not url:
            continue
        content_type = "application/pdf" if url.lower().split("?")[0].endswith(".pdf") else "application/octet-stream"
        evidence.artifacts.append(
            EvidenceArtifact(
                url=url,
                title=art.get("title"),
                content_type=content_type,
            )
        )
        
    # Extract PDF links directly from markdown
    if fetched.markdown:
        import re
        seen_urls = {a.url for a in evidence.artifacts if a.url}
        
        # Match standard markdown links containing .pdf
        md_links = re.findall(r'\[([^\]]+)\]\((https?://[^\s)"]+\.pdf[^\s)"]*)\)', fetched.markdown, re.IGNORECASE)
        for title, url in md_links:
            if url not in seen_urls:
                evidence.artifacts.append(
                    EvidenceArtifact(url=url, title=title.strip(), content_type="application/pdf")
                )
                seen_urls.add(url)
                
        # Match plain URLs containing .pdf
        plain_links = re.findall(r'(?<!\()(https?://[^\s)"]+\.pdf[^\s)"]*)', fetched.markdown, re.IGNORECASE)
        for url in plain_links:
            if url not in seen_urls:
                evidence.artifacts.append(
                    EvidenceArtifact(url=url, title="PDF Document", content_type="application/pdf")
                )
                seen_urls.add(url)

    return evidence

async def fetch_evidence(
    source: SelectedSource,
    *,
    formats: Optional[list[str]] = None,
    only_main_content: bool = True,
    timeout: Optional[int] = None,
    storage_service: Optional[StorageService] = None,
    job_id: Optional[str] = None,
) -> EvidenceItem:
    """Fetch evidence from a single selected source.

    Uses the existing source_discovery.fetch_source() to fetch content,
    then converts the result to an EvidenceItem with full provenance.

    When ``storage_service`` is provided and the fetch succeeded with
    markdown content, the raw markdown is persisted to storage and the
    resulting storage key is recorded in ``EvidenceItem.metadata``.

    Args:
        source: The selected source to fetch from.
        formats: Output formats to request (default: ["markdown"]).
        only_main_content: Extract only main content.
        timeout: Request timeout in seconds.
        storage_service: Optional StorageService for evidence persistence.

    Returns:
        EvidenceItem with the fetched content and provenance.

    Raises:
        WebAcquisitionAuthError: Authentication failed (propagated).
        WebAcquisitionRateLimitError: Rate limit exceeded (propagated).
        WebAcquisitionTimeoutError: Request timed out (propagated).
        WebAcquisitionNetworkError: Network error (propagated).
    """
    logger.info(
        "Fetching evidence from %s (type=%s, rank=%d)",
        source.normalized_url,
        source.source_type,
        source.selection_rank,
    )

    fetched = await fetch_source(
        source.normalized_url,
        formats=formats,
        only_main_content=only_main_content,
        timeout=timeout,
    )

    evidence = _fetched_to_evidence(fetched, source, prune_html=True)

    # Persist successfully fetched evidence to storage so downstream RAG
    # indexing can retrieve the exact object. Never store failed evidence.
    if (
        storage_service is not None
        and evidence.status == EvidenceItemStatus.SUCCESS
        and evidence.markdown
    ):
        try:
            md = evidence.markdown
            md_bytes = md if isinstance(md, bytes) else md.encode("utf-8")
            put_result = await storage_service.put(
                evidence.source_url,
                md_bytes,
                "text/markdown",
                source_id=evidence.source_url,
                metadata={
                    "source_type": evidence.source_type,
                    "title": evidence.title or "",
                },
            )
            if put_result.success:
                evidence.metadata["storage_key"] = put_result.storage_key
            else:
                logger.warning(
                    "Storage put failed for %s: %s",
                    evidence.source_url,
                    put_result.error,
                )
        except Exception as exc:
            logger.warning(
                "Storage put raised for %s (evidence retained): %s",
                evidence.source_url,
                exc,
            )
            
        # Stream artifacts to S3 using the StorageService API
        if evidence.artifacts:
            import httpx
            import json
            metadata_lines = []
            
            for art in evidence.artifacts:
                try:
                    logger.info(f"[ArtifactStream] Downloading {art.url}...")
                    async with httpx.AsyncClient(verify=False, follow_redirects=True) as client:
                        response = await client.get(art.url, timeout=30.0)
                        if response.status_code == 200:
                            pdf_bytes = response.content
                            
                            filename = art.url.split('?')[0].rstrip('/').split('/')[-1]
                            if not filename.endswith('.pdf'):
                                filename = f"{_content_hash(art.url)}.pdf"
                                
                            if job_id:
                                key = f"artifacts/{job_id}/{filename}"
                            else:
                                key = f"artifacts/{filename}"
                                
                            put_result = await storage_service.put_object(
                                key=key,
                                data=pdf_bytes,
                                content_type=art.content_type,
                                metadata={
                                    "source_url": art.url,
                                    "title": art.title or "",
                                },
                            )
                            if put_result.success:
                                art.storage_key = put_result.storage_key
                                logger.info(
                                    f"[ArtifactStream] ✅ Uploaded '{art.title}' → s3:{key} "
                                    f"({len(pdf_bytes):,} bytes)"
                                )
                                metadata_lines.append(f"{filename} -> {art.url}")
                            else:
                                logger.warning(f"[ArtifactStream] S3 put failed for {art.url}: {put_result.error}")
                        else:
                            logger.warning(f"[ArtifactStream] HTTP {response.status_code} for {art.url}")
                except Exception as e:
                    logger.warning(f"Failed to stream artifact {art.url}: {e}")
                    
            # Write metadata.txt to S3 for the job
            if metadata_lines and job_id:
                try:
                    metadata_content = "\n".join(metadata_lines)
                    metadata_key = f"artifacts/{job_id}/metadata.txt"
                    await storage_service.put_object(
                        key=metadata_key,
                        data=metadata_content.encode("utf-8"),
                        content_type="text/plain",
                        metadata={"type": "artifact_metadata"}
                    )
                    logger.info(f"[ArtifactStream] 📝 Uploaded artifact metadata to s3:{metadata_key}")
                except Exception as e:
                    logger.warning(f"Failed to save metadata.txt: {e}")

    return evidence
