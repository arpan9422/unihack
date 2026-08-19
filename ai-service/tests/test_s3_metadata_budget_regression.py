"""Regression tests for S3 user metadata header budget and size safeguard.

Reproduces and verifies fix for AWS S3 MetadataTooLarge errors caused by
long scraped page titles (e.g., Facebook videos/aggregators with >2KB metadata),
multiple search provenance fields, Unicode characters, and control characters.
"""
from __future__ import annotations

import string
from unittest.mock import MagicMock, patch

import pytest

from app.services.storage.s3_storage import (
    S3_MAX_TOTAL_METADATA_BYTES,
    S3_KEY_VALUE_LIMITS,
    S3_DEFAULT_MAX_METADATA_VALUE_BYTES,
    S3Storage,
    _get_metadata_priority,
    _sanitize_s3_metadata,
    _sanitize_s3_metadata_value,
)
from app.services.storage.service import StorageService, StorageBackend


class TestS3MetadataBudgetSafeguard:
    """Test S3 metadata header budget enforcement and prioritization."""

    def test_sanitize_s3_metadata_value_ascii_and_control_characters(self):
        """Sanitizes non-ASCII, accents, symbols, newlines, and tabs."""
        raw_val = "Frigidaire® 24\" Stainless™ Dishwasher\n\r\tCafé Style — Model #PDSH4816AF \x00\x1f"
        sanitized = _sanitize_s3_metadata_value(raw_val)
        assert all(32 <= ord(c) <= 126 for c in sanitized)
        assert "®" not in sanitized
        assert "™" not in sanitized
        assert "\n" not in sanitized
        assert "\r" not in sanitized
        assert "\t" not in sanitized
        assert "Cafe Style" in sanitized

    def test_reproduce_facebook_long_title_metadata_truncation(self):
        """Reproduce Facebook URL metadata with ~2400-character title and prove safe budget."""
        facebook_url = (
            "https://www.facebook.com/BillandRodsAppliance/videos/"
            "frigidaire-professional-24-stainless-steel-dishwasher-pdsh4816af-bill-rods-appli/1485076056189924/"
        )
        # Scraped page content placed into title (2414 characters with unicode symbols)
        long_title = (
            "Frigidaire Professional 24'' Stainless Steel Dishwasher PDSH4816AF "
            "— Bill & Rod's Appliance™: Watch this complete walkthrough review of the "
            "newest Frigidaire Professional dishwasher with CleanBoost™ technology, "
            "MaxBoost Dry™, 14 place settings, orbital wash arm, 47 dBA quiet sound level... "
        ) * 15  # ~2500+ characters

        metadata = {
            "source_url": facebook_url,
            "source_type": "aggregator",
            "domain": "facebook.com",
            "title": long_title,
            "content_hash": "bd031c9ebe57ec6d6a47defce28b51b866683aed88d03bf3223dcc7660e9d87b",
            "query": "Frigidaire PDSH4816AF dishwasher specifications dimensions manual",
            "query_purpose": "specification",
            "selection_rank": "1",
            "selection_reason": "Facebook video demonstration for Frigidaire PDSH4816AF dishwasher",
            "search_provenance": "google_search_result_rank_1_page_1_snippet_details",
            "extra_description": "Additional scraped metadata and comments " * 30,
        }

        sanitized = _sanitize_s3_metadata(metadata)

        # 1. Total metadata size must be strictly within S3_MAX_TOTAL_METADATA_BYTES (<= 1800 bytes)
        total_bytes = sum(len(k.encode("ascii")) + len(v.encode("ascii")) for k, v in sanitized.items())
        assert total_bytes <= S3_MAX_TOTAL_METADATA_BYTES
        assert total_bytes <= 2048  # AWS S3 hard limit

        # 2. Highest priority keys are preserved
        assert "source_url" in sanitized
        assert "source_type" in sanitized
        assert "domain" in sanitized
        assert "title" in sanitized
        assert "content_hash" in sanitized

        # 3. Title is truncated to per-key limit (<= 512 bytes)
        assert len(sanitized["title"]) <= S3_KEY_VALUE_LIMITS["title"]
        assert len(sanitized["title"]) <= 512
        assert all(32 <= ord(c) <= 126 for c in sanitized["title"])

        # 4. All keys and values are pure ASCII single-line strings
        for k, v in sanitized.items():
            assert all(32 <= ord(c) <= 126 for c in k)
            assert all(32 <= ord(c) <= 126 for c in v)

    def test_metadata_budget_drops_lower_priority_keys_when_exceeded(self):
        """Verify that when many metadata fields exceed the budget, low-priority keys are dropped first."""
        large_metadata = {
            # Priority 1: Core provenance
            "source_url": "https://example.com/products/item-12345",
            "source_type": "official",
            "domain": "example.com",
            "title": "Official Product Specifications Manual",
            "content_hash": "a" * 64,
            # Priority 2: Query context
            "query": "exact model search query specifications",
            "selection_rank": "2",
            "selection_reason": "Official manufacturer documentation page",
            # Priority 3 (Lower): Large descriptive fields
            "low_priority_field_1": "x" * 400,
            "low_priority_field_2": "y" * 400,
            "low_priority_field_3": "z" * 400,
            "low_priority_field_4": "w" * 400,
            "low_priority_field_5": "v" * 400,
        }

        sanitized = _sanitize_s3_metadata(large_metadata, max_total_bytes=1000)

        # High priority keys preserved
        assert "source_url" in sanitized
        assert "source_type" in sanitized
        assert "domain" in sanitized
        assert "title" in sanitized
        assert "content_hash" in sanitized

        # Total size strictly within 1000 bytes budget
        total_bytes = sum(len(k.encode("ascii")) + len(v.encode("ascii")) for k, v in sanitized.items())
        assert total_bytes <= 1000

        # At least some lower-priority fields dropped
        dropped_count = sum(
            1 for key in ("low_priority_field_1", "low_priority_field_2", "low_priority_field_3", "low_priority_field_4", "low_priority_field_5")
            if key not in sanitized
        )
        assert dropped_count >= 2

    def test_s3_storage_put_never_modifies_data_bytes(self):
        """Verify that S3Storage.put() passes the exact raw data bytes to boto3 put_object untouched."""
        storage = S3Storage(bucket="test-evidence-bucket")
        mock_client = MagicMock()
        storage._client = mock_client

        # Raw multi-byte markdown payload containing unicode and binary
        raw_markdown_bytes = (
            "# Frigidaire® Dishwasher™ PDSH4816AF\n\n"
            "Features:\n"
            "- CleanBoost™ Technology\n"
            "- MaxBoost Dry™ (50°C—75°C)\n"
            "- Dimensions: 24\" x 35\" x 25\"\n"
            "Special characters: é, ñ, ®, ™, €, 🚀\n"
        ).encode("utf-8")

        large_metadata = {
            "title": "Frigidaire® Professional™ " + ("Long description " * 100),
            "source_type": "aggregator",
            "source_url": "https://www.facebook.com/videos/1485076056189924/",
            "domain": "facebook.com",
            "content_hash": "bd031c9ebe57ec6d6a47defce28b51b866683aed88d03bf3223dcc7660e9d87b",
        }

        result = storage.put(
            key="evidence/facebook/item.md",
            data=raw_markdown_bytes,
            content_type="text/markdown",
            metadata=large_metadata,
        )

        assert result.success is True
        assert result.content_length == len(raw_markdown_bytes)
        assert result.content_hash is not None

        mock_client.put_object.assert_called_once()
        _, kwargs = mock_client.put_object.call_args

        # 1. Object body bytes must match the exact original input bytes
        assert kwargs["Body"] == raw_markdown_bytes
        assert len(kwargs["Body"]) == len(raw_markdown_bytes)

        # 2. Metadata must be ASCII and within budget
        meta = kwargs["Metadata"]
        assert meta["source_type"] == "aggregator"
        assert meta["domain"] == "facebook.com"
        assert meta["source_url"] == "https://www.facebook.com/videos/1485076056189924/"
        total_meta_bytes = sum(len(k.encode("ascii")) + len(v.encode("ascii")) for k, v in meta.items())
        assert total_meta_bytes <= S3_MAX_TOTAL_METADATA_BYTES
        for k, v in meta.items():
            assert all(32 <= ord(c) <= 126 for c in k)
            assert all(32 <= ord(c) <= 126 for c in v)

    @pytest.mark.asyncio
    async def test_storage_service_put_facebook_evidence_end_to_end(self):
        """Test StorageService.put() end-to-end with S3 backend for the exact Facebook URL."""
        mock_s3 = MagicMock()
        mock_client = MagicMock()
        mock_s3._client = mock_client

        service = StorageService(backend=StorageBackend.IN_MEMORY)
        # Inject mock S3 storage backend
        s3_backend = S3Storage(bucket="prism-evidence-production")
        s3_backend._client = mock_client
        service._s3 = s3_backend
        service._backend = StorageBackend.S3

        facebook_url = (
            "https://www.facebook.com/BillandRodsAppliance/videos/"
            "frigidaire-professional-24-stainless-steel-dishwasher-pdsh4816af-bill-rods-appli/1485076056189924/"
        )
        content_bytes = b"# Facebook Video Spec Sheet\n\nDishwasher PDSH4816AF details"
        long_title = "Frigidaire Professional 24'' Stainless Steel Dishwasher " * 50

        res = await service.put(
            original_url=facebook_url,
            content=content_bytes,
            content_type="text/markdown",
            source_id=facebook_url,
            metadata={
                "source_type": "aggregator",
                "title": long_title,
                "domain": "facebook.com",
                "selection_reason": "Facebook product video",
            },
        )

        assert res.success is True
        mock_client.put_object.assert_called_once()
        _, kwargs = mock_client.put_object.call_args

        # Ensure object Body is unmodified
        assert kwargs["Body"] == content_bytes
        # Ensure Metadata headers are safe
        meta = kwargs["Metadata"]
        assert all(32 <= ord(c) <= 126 for k in meta for c in k)
        assert all(32 <= ord(c) <= 126 for v in meta.values() for c in v)
        total_meta_bytes = sum(len(k.encode("ascii")) + len(v.encode("ascii")) for k, v in meta.items())
        assert total_meta_bytes <= S3_MAX_TOTAL_METADATA_BYTES
