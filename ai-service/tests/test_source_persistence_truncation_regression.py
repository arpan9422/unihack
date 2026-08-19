"""Regression test suite for source persistence truncation and S3 metadata ASCII sanitization.

Verifies:
1. >512 character source titles (e.g. 2414 chars scraped from Facebook/aggregators)
   are concisely cleaned and truncated to <= 512 characters for DB sources.title.
2. The full original title is preserved intact in metadata['raw_title'].
3. Source domain names >255 characters are truncated safely.
4. PostgreSQL sources insertion succeeds with >512-character titles without error.
5. S3 storage metadata sanitizes non-ASCII characters (e.g. ®, ™, accented chars, newlines)
   into ASCII-safe strings for S3 HTTP headers without modifying actual content bytes.
"""
from typing import Any, Dict
from unittest.mock import MagicMock
from uuid import uuid4

import pytest

from app.modules.evidence_acquisition.models import (
    EvidenceItem,
    EvidenceItemStatus,
    SelectedSource,
)
from app.modules.product_intelligence.persistence.mapper import (
    DBSourceType,
    SourceRow,
    _clean_and_truncate_domain,
    _clean_and_truncate_title,
    map_candidate_source,
    map_evidence_item,
    map_selected_source,
)
from app.modules.source_discovery.models import CandidateSource, SourceType
from app.services.jobs.persistence import _insert_source
from app.services.storage.s3_storage import (
    S3Storage,
    _sanitize_s3_metadata,
    _sanitize_s3_metadata_value,
)


class TestSourceTitleAndDomainTruncation:
    """Test unit mapping of oversized source titles and domains."""

    def test_clean_and_truncate_title_short(self):
        title, meta = _clean_and_truncate_title("Normal Title", max_len=512)
        assert title == "Normal Title"
        assert meta is None

    def test_clean_and_truncate_title_oversized(self):
        huge_title = "Frigidaire Dishwasher Model PDSH4816AF " + ("Scraped aggregator text content " * 100)
        assert len(huge_title) > 2000

        title, meta = _clean_and_truncate_title(huge_title, max_len=512, metadata={"domain": "facebook.com"})
        assert len(title) == 512
        assert title.startswith("Frigidaire Dishwasher Model PDSH4816AF")
        assert meta["raw_title"] == huge_title
        assert meta["domain"] == "facebook.com"

    def test_clean_and_truncate_title_normalizes_newlines(self):
        multiline_title = "Title Line 1\n\nTitle Line 2\t\tTitle Line 3"
        title, meta = _clean_and_truncate_title(multiline_title, max_len=512)
        assert title == "Title Line 1 Title Line 2 Title Line 3"

    def test_clean_and_truncate_domain_oversized(self):
        huge_domain = "a" * 300 + ".com"
        truncated = _clean_and_truncate_domain(huge_domain, max_len=255)
        assert len(truncated) == 255

    def test_map_candidate_source_oversized_title(self):
        huge_title = "A" * 2414
        candidate = CandidateSource(
            url="https://example.com/item",
            source_type=SourceType.SOCIAL,
            title=huge_title,
            domain="example.com",
            metadata={"existing": "value"},
        )
        row = map_candidate_source(uuid4(), candidate)
        assert len(row.title) == 512
        assert row.metadata["raw_title"] == huge_title
        assert row.metadata["existing"] == "value"

    def test_map_selected_source_oversized_title(self):
        huge_title = "S" * 1500
        selected = SelectedSource(
            normalized_url="https://example.com/s",
            original_url="https://example.com/s",
            source_type="retailer",
            selection_rank=1,
            selection_reason="Best match",
            title=huge_title,
            domain="example.com",
        )
        row = map_selected_source(uuid4(), selected)
        assert len(row.title) == 512
        assert row.metadata["raw_title"] == huge_title

    def test_map_evidence_item_oversized_title(self):
        huge_title = "E" * 2414
        evidence = EvidenceItem(
            source_url="https://example.com/e",
            source_type=SourceType.REVIEW.value,
            title=huge_title,
            domain="example.com",
            content_hash="abc123hash",
        )
        row = map_evidence_item(uuid4(), evidence)
        assert len(row.title) == 512
        assert row.metadata["raw_title"] == huge_title


class TestS3MetadataASCIISanitization:
    """Test S3 user metadata header sanitization for non-ASCII characters."""

    def test_sanitize_registered_and_trademark_symbols(self):
        val = "Frigidaire® Dishwasher™ with UltraClean™ Technology"
        sanitized = _sanitize_s3_metadata_value(val)
        assert "®" not in sanitized
        assert "™" not in sanitized
        assert all(ord(c) < 128 for c in sanitized)

    def test_sanitize_accented_characters(self):
        val = "Café & Crème Brûlée"
        sanitized = _sanitize_s3_metadata_value(val)
        assert sanitized == "Cafe & Creme Brulee"
        assert all(ord(c) < 128 for c in sanitized)

    def test_sanitize_newlines_and_control_characters(self):
        val = "Line 1\nLine 2\r\nLine 3\tEnd"
        sanitized = _sanitize_s3_metadata_value(val)
        assert "\n" not in sanitized
        assert "\r" not in sanitized
        assert "\t" not in sanitized
        assert sanitized == "Line 1 Line 2 Line 3 End"
        assert all(ord(c) < 128 for c in sanitized)

    def test_sanitize_metadata_dict(self):
        meta = {
            "title": "Grundfos® CR15-8 Pump™",
            "source_type": "official",
            "notes": "High efficiency—50Hz version",
        }
        sanitized = _sanitize_s3_metadata(meta)
        assert sanitized["source_type"] == "official"
        assert all(ord(c) < 128 for v in sanitized.values() for c in v)
        assert all(ord(c) < 128 for k in sanitized.keys() for c in k)

    def test_s3_storage_put_passes_sanitized_metadata_to_client(self):
        storage = S3Storage(bucket="test-bucket")
        mock_client = MagicMock()
        storage._client = mock_client

        data = b"evidence raw markdown bytes containing \xc2\xae and \xe2\x84\xa2"
        meta = {
            "title": "Frigidaire® Professional™",
            "source_type": "retailer",
        }

        res = storage.put(
            key="products/123/evidence/item.md",
            data=data,
            content_type="text/markdown",
            metadata=meta,
        )

        assert res.success is True
        mock_client.put_object.assert_called_once()
        _, kwargs = mock_client.put_object.call_args
        assert kwargs["Bucket"] == "test-bucket"
        assert kwargs["Key"] == "products/123/evidence/item.md"
        assert kwargs["Body"] == data  # Raw bytes intact!
        assert all(ord(c) < 128 for c in kwargs["Metadata"]["title"])  # Pure ASCII!


@pytest.mark.asyncio
class TestPostgreSQLSourcePersistenceDefensiveBoundary:
    """Test SQL query execution with >512-character titles."""

    async def test_insert_source_defensive_truncation(self):
        mock_session = MagicMock()

        # In asyncpg/SQLAlchemy, execute is an awaitable
        async def async_execute(sql, params):
            # Assert parameters sent to DB obey varchar bounds
            assert len(params["title"]) <= 512
            assert len(params["domain_name"]) <= 255
            assert params["metadata"] is not None
            return None

        mock_session.execute = MagicMock(side_effect=async_execute)

        oversized_row = SourceRow(
            id=uuid4(),
            product_id=uuid4(),
            job_id=uuid4(),
            source_type=DBSourceType.AGGREGATOR,
            url="https://facebook.com/posts/12345",
            title="A" * 2414,
            domain_name="facebook.com",
            reliability_score=0.7,
            content_hash="hash123",
            metadata={"orig": "data"},
        )

        await _insert_source(mock_session, oversized_row)
        assert mock_session.execute.called
