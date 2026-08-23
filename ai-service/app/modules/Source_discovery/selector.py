"""Source Discovery candidate selection.

Deterministically filters and prioritizes CandidateSource objects
for downstream product intelligence enrichment.

Architecture::

    CandidateSource[]
        ↓
    CandidateSelector.select()
        ↓
    Selected CandidateSource[] (with selection metadata)

Business intent:
- Prioritize manufacturer-owned / official sources and documentation
- Avoid marketplace/distributor sources for the intended enrichment flow
- Retain useful high-quality sources such as official product pages
- Selection must remain explainable and deterministic

Selection signals:
- SourceType (OFFICIAL, DOCUMENTATION preferred)
- Domain characteristics (brand/manufacturer matching)
- Relevance score
- Query priority from metadata
- Search position from metadata
"""
from __future__ import annotations

import logging
from typing import Dict, Iterable, List, Optional, Set
from urllib.parse import urlparse

from app.modules.source_discovery.models import (
    CandidateSource,
    ProductContext,
    SourceType,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Selection constants
# ---------------------------------------------------------------------------

# Marketplace/distributor domain patterns to exclude
# These are common e-commerce platforms, social media, and irrelevant
# sites that should never be selected for product intelligence enrichment.
MARKETPLACE_DOMAINS = frozenset({
    # E-commerce marketplaces
    "amazon.com", "amazon.co.uk", "amazon.de", "amazon.fr", "amazon.co.jp",
    "amazon.ca", "amazon.com.au", "amazon.in",
    "ebay.com", "ebay.co.uk",
    "walmart.com", "target.com",
    "bestbuy.com", "bestbuy.ca",
    "newegg.com",
    "aliexpress.com", "alibaba.com",
    "etsy.com",
    "shopify.com", "wix.com", "squarespace.com", "bigcommerce.com",
    # Social / messaging
    "facebook.com", "m.facebook.com",
    "instagram.com",
    "pinterest.com",
    "tiktok.com",
    "twitter.com", "x.com",
    "youtube.com", "youtu.be",
    "vimeo.com",
    "whatsapp.com", "web.whatsapp.com",
    "telegram.org", "t.me",
    "discord.com", "discord.gg",
    "reddit.com", "old.reddit.com",
    "linkedin.com",
    "snapchat.com",
    # Video/media download tools (never contain product data)
    "viddit.io", "redsv.com", "snapany.com", "rapidsave.com",
    "klipa.ai", "redditsave.com", "savevideo.me",
    # Foreign-language forums with no product data relevance
    "zhihu.com",
    "kaskus.co.id", "m.kaskus.co.id",
    "elektroda.pl",
    "pasja-informatyki.pl", "forum.pasja-informatyki.pl",
    # Generic content farms / answer sites
    "quora.com",
    "answers.com",
    "wikihow.com",
    "ehow.com",
    # Support / help sites for competing products
    "support.google.com",
    "support.microsoft.com",
    "support.apple.com",
})

# Domain suffixes that indicate marketplace/distributor
MARKETPLACE_SUFFIXES = frozenset({
    ".marketplace",
    ".store",
    ".shop",
})

# Source type preference order (lower = more preferred)
SOURCE_TYPE_PREFERENCE: Dict[SourceType, int] = {
    SourceType.OFFICIAL: 0,
    SourceType.DOCUMENTATION: 1,
    SourceType.REVIEW: 2,
    SourceType.NEWS: 3,
    SourceType.FORUM: 4,
    SourceType.SOCIAL: 5,
    SourceType.OTHER: 6,
    SourceType.RETAILER: 7,  # Least preferred
}


# ---------------------------------------------------------------------------
# Brand/manufacturer domain helpers
# ---------------------------------------------------------------------------

def build_brand_domains(
    product_context: Optional[ProductContext],
    base_domains: Optional[Iterable[str]] = None,
) -> Set[str]:
    """Build the set of brand/manufacturer domains from product context.

    Args:
        product_context: Optional ProductContext.
        base_domains: Optional additional brand domains to include.

    Returns:
        Set of lowercase domain names.
    """
    domains = {d.lower() for d in (base_domains or [])}

    if product_context is None:
        return domains

    # Extract brand/manufacturer from product context
    brand = (product_context.brand or "").lower().strip()
    manufacturer = (product_context.manufacturer or "").lower().strip()

    # Build domain patterns from brand/manufacturer names
    # This is conservative - we only match known patterns
    for name in [brand, manufacturer]:
        if not name:
            continue

        # Remove spaces and common suffixes
        clean_name = name.replace(" ", "").replace("-", "")

        # Add common domain patterns
        domains.add(f"{clean_name}.com")
        domains.add(f"{clean_name}.co")
        domains.add(f"{clean_name}.io")
        domains.add(f"www.{clean_name}.com")

    return domains


def is_brand_domain(domain: Optional[str], brand_domains: Set[str]) -> bool:
    """Return True when ``domain`` is a brand domain or a subdomain of one.

    Subdomain-aware so that official pages hosted on brand subdomains
    (e.g. product-selection.grundfos.com) match their root brand domain.

    Args:
        domain: The candidate domain (e.g. "product-selection.grundfos.com").
        brand_domains: Set of brand/manufacturer domains.

    Returns:
        True if the domain equals a brand domain or is a subdomain of one.
    """
    if not domain or not brand_domains:
        return False

    normalized = domain.lower()
    for brand_domain in brand_domains:
        brand_domain = brand_domain.lower()
        if normalized == brand_domain or normalized.endswith(f".{brand_domain}"):
            return True

    return False


class CandidateSelector:
    """Deterministically selects and prioritizes CandidateSource objects.

    Selection is based on explicit deterministic signals:
    - Source type preference
    - Domain characteristics (brand/manufacturer matching)
    - Relevance score
    - Query priority
    - Search position

    No LLM calls are made. Selection is fully deterministic.
    """

    def __init__(
        self,
        max_selected: int = 20,
        brand_domains: Optional[List[str]] = None,
    ) -> None:
        """Initialize the selector.

        Args:
            max_selected: Maximum number of sources to select.
            brand_domains: Optional list of brand/manufacturer domains
                          for matching (e.g., ["apple.com", "samsung.com"]).
        """
        self._max_selected = max_selected
        self._brand_domains = [d.lower() for d in (brand_domains or [])]

    def select(
        self,
        candidates: List[CandidateSource],
        product_context: Optional[ProductContext] = None,
        max_selected: Optional[int] = None,
    ) -> List[CandidateSource]:
        """Select and prioritize candidates for downstream enrichment.

        Args:
            candidates: List of CandidateSource objects to evaluate.
            product_context: Optional ProductContext for brand-aware selection.
            max_selected: Optional override for maximum sources to select.
                If None, uses the instance default (self._max_selected).

        Returns:
            List of selected CandidateSource objects with selection metadata.
            Maximum length is max_selected.
        """
        if not candidates:
            return []

        limit = max_selected if max_selected is not None else self._max_selected

        # Build brand domains from product context if available
        brand_domains = self._build_brand_domains(product_context)

        # Filter unsuitable sources
        filtered = [
            c for c in candidates
            if self._is_suitable(c, brand_domains)
        ]

        # Score and rank candidates
        scored = [
            (self._calculate_selection_score(c, brand_domains), c)
            for c in filtered
        ]

        # Sort by score (descending), then by URL for determinism
        scored.sort(key=lambda x: (-x[0], x[1].url))

        # Take top N
        selected = [c for _, c in scored[:limit]]

        # Add selection metadata
        for i, candidate in enumerate(selected):
            self._add_selection_metadata(candidate, i + 1)

        return selected

    def _build_brand_domains(self, product_context: Optional[ProductContext]) -> Set[str]:
        """Build set of brand/manufacturer domains from product context.

        Args:
            product_context: Optional ProductContext.

        Returns:
            Set of lowercase domain names.
        """
        return build_brand_domains(product_context, base_domains=self._brand_domains)

    def _is_suitable(self, candidate: CandidateSource, brand_domains: Set[str]) -> bool:
        """Determine if a candidate is suitable for selection.

        Args:
            candidate: The CandidateSource to evaluate.
            brand_domains: Set of brand/manufacturer domains.

        Returns:
            True if suitable, False otherwise.
        """
        # Exclude marketplace/distributor sources
        if self._is_marketplace(candidate):
            return False

        # Official sources must belong to the known brand/manufacturer domain.
        if candidate.source_type == SourceType.OFFICIAL and brand_domains:
            if not is_brand_domain(candidate.domain, brand_domains):
                return False

        # All other sources are suitable.
        return True

    def _is_marketplace(self, candidate: CandidateSource) -> bool:
        """Check if a candidate is from a marketplace/distributor.

        Args:
            candidate: The CandidateSource to check.

        Returns:
            True if marketplace, False otherwise.
        """
        domain = (candidate.domain or "").lower()

        # Check exact domain match
        if domain in MARKETPLACE_DOMAINS:
            return True

        # Check domain suffix
        for suffix in MARKETPLACE_SUFFIXES:
            if domain.endswith(suffix):
                return True

        return False

    def _calculate_selection_score(
        self,
        candidate: CandidateSource,
        brand_domains: Set[str],
    ) -> float:
        """Calculate a deterministic selection score for a candidate.

        Higher score = more preferred for selection.

        Scoring factors:
        1. Source type preference (0-7 points, lower is better)
        2. Brand/manufacturer domain match (+2 bonus)
        3. Relevance score (0-1 points)
        4. Query priority from metadata (0-3 points, lower is better)
        5. Search position from metadata (0-1 points, lower position is better)

        Args:
            candidate: The CandidateSource to score.
            brand_domains: Set of brand/manufacturer domains.

        Returns:
            Selection score (higher = more preferred).
        """
        score = 0.0

        # Factor 1: Source type preference (0-7 points)
        source_pref = SOURCE_TYPE_PREFERENCE.get(candidate.source_type, 6)
        score += (7 - source_pref)  # Invert so higher = better

        # Factor 2: Brand domain match (+2 bonus)
        if is_brand_domain(candidate.domain, brand_domains):
            score += 2.0

        # Factor 3: Relevance score (0-1 points)
        score += candidate.relevance_score

        # Factor 4: Query priority from metadata (0-3 points)
        query_priority = candidate.metadata.get("query_priority", 3)
        if isinstance(query_priority, (int, float)) and 1 <= query_priority <= 4:
            score += (4 - query_priority)  # Invert so higher = better

        # Factor 5: Search position from metadata (0-1 points)
        position = candidate.metadata.get("position")
        if isinstance(position, (int, float)) and position > 0:
            # Position 1 gets 1.0, position 10 gets 0.1
            position_score = max(0.0, min(1.0, 1.0 - (position - 1) * 0.1))
            score += position_score

        return score

    def _add_selection_metadata(self, candidate: CandidateSource, rank: int) -> None:
        """Add selection metadata to a candidate.

        Args:
            candidate: The CandidateSource to annotate.
            rank: Selection rank (1-based).
        """
        # Preserve original metadata
        original_metadata = dict(candidate.metadata)

        # Add selection metadata
        candidate.metadata["selection_rank"] = rank
        candidate.metadata["selection_reason"] = self._get_selection_reason(candidate)

    def _get_selection_reason(self, candidate: CandidateSource) -> str:
        """Generate a human-readable selection reason.

        Args:
            candidate: The CandidateSource.

        Returns:
            Selection reason string.
        """
        reasons = []

        # Source type reason
        source_type = candidate.source_type
        if source_type == SourceType.OFFICIAL:
            reasons.append("official/manufacturer source")
        elif source_type == SourceType.DOCUMENTATION:
            reasons.append("technical documentation")
        elif source_type == SourceType.REVIEW:
            reasons.append("product review")
        elif source_type == SourceType.NEWS:
            reasons.append("news article")
        elif source_type == SourceType.FORUM:
            reasons.append("community discussion")
        elif source_type == SourceType.SOCIAL:
            reasons.append("social media")
        elif source_type == SourceType.RETAILER:
            reasons.append("retailer listing")
        else:
            reasons.append("general source")

        # Brand domain match
        brand_domains = candidate.metadata.get("brand_domains", set())
        if is_brand_domain(candidate.domain, brand_domains):
            reasons.append("brand domain match")

        # High relevance
        if candidate.relevance_score >= 0.8:
            reasons.append("high relevance")

        return "; ".join(reasons) if reasons else "selected"


def select_candidates(
    candidates: List[CandidateSource],
    product_context: Optional[ProductContext] = None,
    max_selected: int = 20,
    brand_domains: Optional[List[str]] = None,
) -> List[CandidateSource]:
    """Convenience function to select candidates.

    Args:
        candidates: List of CandidateSource objects.
        product_context: Optional ProductContext for brand-aware selection.
        max_selected: Maximum number to select.
        brand_domains: Optional brand domains for matching.

    Returns:
        List of selected CandidateSource objects.
    """
    selector = CandidateSelector(
        max_selected=max_selected,
        brand_domains=brand_domains,
    )
    return selector.select(candidates, product_context)


# ---------------------------------------------------------------------------
# Singleton
# ---------------------------------------------------------------------------

_selector: Optional[CandidateSelector] = None


def get_candidate_selector() -> CandidateSelector:
    """Return the singleton CandidateSelector instance."""
    global _selector
    if _selector is None:
        _selector = CandidateSelector()
    return _selector
