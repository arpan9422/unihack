"""Tests for targeted reanalysis pipeline.

Covers:
- Empty selected sources
- Single/multiple targeted sources
- Evidence + Attribute pipeline called exactly once
- Model passed through
- Existing intelligence preserved
- Additional intelligence preserved
- Additional evidence preserved
- Targeted attribute identification
- Targeted gap matching
- Addressed/unresolved gaps
- Conflicting targeted values
- Provenance preservation
- Targeted metadata preservation
- Original intelligence/attributes not mutated
- No fabricated values
- Empty/partial/failed results
- Exception handling
- Deterministic ordering
- JSON serialization
- No direct Firecrawl/LLM/database/Graph
- No duplicate logic
"""
from __future__ import annotations

import asyncio
import copy
import json
from typing import List, Optional
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.modules.attribute_extraction.models import (
    ExtractedAttribute,
    ExtractionStatus,
    EnrichedAttribute,
)
from app.modules.attribute_extraction.pipeline import (
    AttributeIntelligenceResult,
)
from app.modules.attribute_extraction.validator import (
    AttributeValidationResult,
    ValidationStatus,
)
from app.modules.evidence_acquisition.models import (
    EvidenceAcquisitionResult,
    EvidenceAcquisitionStatus,
    EvidenceItem,
    EvidenceItemStatus,
    SelectedSource,
)
from app.modules.evidence_acquisition.pipeline import (
    EvidenceAttributePipelineResult,
    EvidenceAttributePipelineStatus,
)
from app.modules.gap_detection.models import Gap, GapSeverity, GapType
from app.modules.source_discovery.models import CandidateSource, SourceType
from app.modules.targeted_reanalysis.pipeline import (
    TargetedReanalysisError,
    TargetedReanalysisResult,
    TargetedReanalysisStatus,
    _candidate_to_selected,
    _identify_targeted_attributes,
    _match_gap_addressing,
    run_targeted_reanalysis,
)

PATCH_ACQUIRE = "app.modules.targeted_reanalysis.pipeline.acquire_and_analyze_evidence"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _existing_intelligence(
    attrs: Optional[List[ExtractedAttribute]] = None,
) -> AttributeIntelligenceResult:
    """Create a baseline AttributeIntelligenceResult."""
    if attrs is None:
        attrs = [
            ExtractedAttribute(
                attribute_name="color",
                value="red",
                confidence=0.9,
                status=ExtractionStatus.EXTRACTED,
                evidence_source_url="https://example.com/1",
            ),
        ]
    return AttributeIntelligenceResult(
        status="completed",
        attributes=attrs,
        normalized_attributes=list(attrs),
        enriched_attributes=[
            EnrichedAttribute(original=a) for a in attrs
        ],
        validation_results=[
            AttributeValidationResult(
                attribute=a,
                is_valid=True,
                validation_status=ValidationStatus.VALID,
            )
            for a in attrs
        ],
        conflicts=[],
        resolutions=[],
        total_attributes=len(attrs),
        valid_attributes=len(attrs),
        invalid_attributes=0,
        conflict_count=0,
        resolved_conflict_count=0,
        unresolved_conflict_count=0,
    )


def _candidate(
    url: str = "https://example.com/specs",
    source_type: SourceType = SourceType.OFFICIAL,
    metadata: Optional[dict] = None,
) -> CandidateSource:
    """Create a CandidateSource with targeted metadata."""
    meta = metadata or {}
    return CandidateSource(
        url=url,
        source_type=source_type,
        title="Specs",
        metadata=meta,
    )


def _selected(
    url: str = "https://example.com/specs",
    metadata: Optional[dict] = None,
) -> SelectedSource:
    """Create a SelectedSource with targeted metadata."""
    meta = metadata or {}
    return SelectedSource(
        normalized_url=url,
        source_type="official",
        title="Specs",
        selection_rank=1,
        selection_reason="targeted",
        metadata=meta,
    )


def _targeted_metadata(attribute_name: str = "weight") -> dict:
    """Create targeted gap metadata dict."""
    return {
        "query": "Acme Widget specifications",
        "targeted_gap_attribute": attribute_name,
        "targeted_gap_type": "missing",
        "targeted_gap_severity": "required",
        "targeted_query": "Acme Widget specifications",
        "targeted_query_purpose": f"Targeted search for missing attribute: {attribute_name}",
    }


def _additional_intelligence(
    attrs: Optional[List[ExtractedAttribute]] = None,
) -> AttributeIntelligenceResult:
    """Create an additional AttributeIntelligenceResult from targeted sources."""
    if attrs is None:
        attrs = [
            ExtractedAttribute(
                attribute_name="weight",
                value="2.5 kg",
                confidence=0.85,
                status=ExtractionStatus.EXTRACTED,
                evidence_source_url="https://example.com/specs",
                metadata={"targeted_gap_attribute": "weight"},
            ),
        ]
    return AttributeIntelligenceResult(
        status="completed",
        attributes=attrs,
        normalized_attributes=list(attrs),
        enriched_attributes=[
            EnrichedAttribute(original=a) for a in attrs
        ],
        validation_results=[
            AttributeValidationResult(
                attribute=a,
                is_valid=True,
                validation_status=ValidationStatus.VALID,
            )
            for a in attrs
        ],
        conflicts=[],
        resolutions=[],
        total_attributes=len(attrs),
        valid_attributes=len(attrs),
        invalid_attributes=0,
        conflict_count=0,
        resolved_conflict_count=0,
        unresolved_conflict_count=0,
    )


def _evidence_result(
    intelligence: Optional[AttributeIntelligenceResult] = None,
    status: EvidenceAttributePipelineStatus = EvidenceAttributePipelineStatus.COMPLETED,
) -> EvidenceAttributePipelineResult:
    """Create an EvidenceAttributePipelineResult."""
    intel_dict = None
    if intelligence is not None:
        intel_dict = intelligence.model_dump()
    return EvidenceAttributePipelineResult(
        status=status,
        intelligence_result=intel_dict,
    )


# ---------------------------------------------------------------------------
# 1. Empty selected sources
# ---------------------------------------------------------------------------

class TestEmptySources:
    @pytest.mark.asyncio
    async def test_empty_returns_completed(self):
        result = await run_targeted_reanalysis(
            [],
            existing_intelligence=_existing_intelligence(),
        )
        assert result.status == TargetedReanalysisStatus.COMPLETED

    @pytest.mark.asyncio
    async def test_empty_preserves_existing_intelligence(self):
        existing = _existing_intelligence()
        result = await run_targeted_reanalysis(
            [],
            existing_intelligence=existing,
        )
        assert result.existing_intelligence == existing

    @pytest.mark.asyncio
    async def test_empty_no_additional_result(self):
        result = await run_targeted_reanalysis(
            [],
            existing_intelligence=_existing_intelligence(),
        )
        assert result.additional_evidence_result is None
        assert result.additional_intelligence_result is None

    @pytest.mark.asyncio
    async def test_empty_no_additional_attributes(self):
        result = await run_targeted_reanalysis(
            [],
            existing_intelligence=_existing_intelligence(),
        )
        assert result.additional_attributes == []
        assert result.targeted_attributes == []


# ---------------------------------------------------------------------------
# 2. Single targeted source
# ---------------------------------------------------------------------------

class TestSingleSource:
    @pytest.mark.asyncio
    async def test_single_source_calls_acquire(self):
        existing = _existing_intelligence()
        candidate = _candidate(metadata=_targeted_metadata())
        mock_result = _evidence_result(_additional_intelligence())

        with patch(PATCH_ACQUIRE, new_callable=AsyncMock) as mock_acquire:
            mock_acquire.return_value = mock_result
            result = await run_targeted_reanalysis(
                [candidate],
                existing_intelligence=existing,
            )

        assert result.status == TargetedReanalysisStatus.COMPLETED
        assert result.additional_evidence_result is not None

    @pytest.mark.asyncio
    async def test_single_source_additional_attributes(self):
        existing = _existing_intelligence()
        candidate = _candidate(metadata=_targeted_metadata())
        additional = _additional_intelligence()
        mock_result = _evidence_result(additional)

        with patch(PATCH_ACQUIRE, new_callable=AsyncMock) as mock_acquire:
            mock_acquire.return_value = mock_result
            result = await run_targeted_reanalysis(
                [candidate],
                existing_intelligence=existing,
            )

        assert len(result.additional_attributes) == 1
        assert result.additional_attributes[0].attribute_name == "weight"


# ---------------------------------------------------------------------------
# 3. Multiple targeted sources
# ---------------------------------------------------------------------------

class TestMultipleSources:
    @pytest.mark.asyncio
    async def test_multiple_sources_all_converted(self):
        existing = _existing_intelligence()
        c1 = _candidate(url="https://a.com", metadata=_targeted_metadata("weight"))
        c2 = _candidate(url="https://b.com", metadata=_targeted_metadata("material"))
        mock_result = _evidence_result(_additional_intelligence())

        with patch(PATCH_ACQUIRE, new_callable=AsyncMock) as mock_acquire:
            mock_acquire.return_value = mock_result
            await run_targeted_reanalysis(
                [c1, c2],
                existing_intelligence=existing,
            )

        # Verify acquire was called with 2 SelectedSource objects
        call_args = mock_acquire.call_args
        sources = call_args[0][0]
        assert len(sources) == 2
        assert all(isinstance(s, SelectedSource) for s in sources)


# ---------------------------------------------------------------------------
# 4. Pipeline called exactly once
# ---------------------------------------------------------------------------

class TestPipelineCalledOnce:
    @pytest.mark.asyncio
    async def test_acquire_called_once(self):
        existing = _existing_intelligence()
        candidates = [_candidate(metadata=_targeted_metadata())]
        mock_result = _evidence_result(_additional_intelligence())

        with patch(PATCH_ACQUIRE, new_callable=AsyncMock) as mock_acquire:
            mock_acquire.return_value = mock_result
            await run_targeted_reanalysis(
                candidates,
                existing_intelligence=existing,
            )

        mock_acquire.assert_called_once()


# ---------------------------------------------------------------------------
# 5. Model passed through
# ---------------------------------------------------------------------------

class TestModelPassedThrough:
    @pytest.mark.asyncio
    async def test_model_passed_to_acquire(self):
        existing = _existing_intelligence()
        candidate = _candidate(metadata=_targeted_metadata())
        mock_result = _evidence_result(_additional_intelligence())

        with patch(PATCH_ACQUIRE, new_callable=AsyncMock) as mock_acquire:
            mock_acquire.return_value = mock_result
            await run_targeted_reanalysis(
                [candidate],
                existing_intelligence=existing,
                model="deepseek-r1:8b",
            )

        call_kwargs = mock_acquire.call_args[1]
        assert call_kwargs["model"] == "deepseek-r1:8b"


# ---------------------------------------------------------------------------
# 6. Existing intelligence preserved
# ---------------------------------------------------------------------------

class TestExistingIntelligencePreserved:
    @pytest.mark.asyncio
    async def test_existing_intelligence_unchanged(self):
        existing = _existing_intelligence()
        candidate = _candidate(metadata=_targeted_metadata())
        mock_result = _evidence_result(_additional_intelligence())

        with patch(PATCH_ACQUIRE, new_callable=AsyncMock) as mock_acquire:
            mock_acquire.return_value = mock_result
            result = await run_targeted_reanalysis(
                [candidate],
                existing_intelligence=existing,
            )

        # Existing intelligence is the same object values
        assert result.existing_intelligence == existing
        # But is a different object (deep copy)
        assert result.existing_intelligence is not existing

    @pytest.mark.asyncio
    async def test_existing_attributes_not_mutated(self):
        existing = _existing_intelligence()
        original_attrs = copy.deepcopy(existing.attributes)
        candidate = _candidate(metadata=_targeted_metadata())
        mock_result = _evidence_result(_additional_intelligence())

        with patch(PATCH_ACQUIRE, new_callable=AsyncMock) as mock_acquire:
            mock_acquire.return_value = mock_result
            await run_targeted_reanalysis(
                [candidate],
                existing_intelligence=existing,
            )

        assert existing.attributes == original_attrs


# ---------------------------------------------------------------------------
# 7. Additional intelligence preserved
# ---------------------------------------------------------------------------

class TestAdditionalIntelligencePreserved:
    @pytest.mark.asyncio
    async def test_additional_intelligence_result_set(self):
        existing = _existing_intelligence()
        candidate = _candidate(metadata=_targeted_metadata())
        additional = _additional_intelligence()
        mock_result = _evidence_result(additional)

        with patch(PATCH_ACQUIRE, new_callable=AsyncMock) as mock_acquire:
            mock_acquire.return_value = mock_result
            result = await run_targeted_reanalysis(
                [candidate],
                existing_intelligence=existing,
            )

        assert result.additional_intelligence_result is not None
        assert result.additional_intelligence_result.status == "completed"


# ---------------------------------------------------------------------------
# 8. Additional evidence preserved
# ---------------------------------------------------------------------------

class TestAdditionalEvidencePreserved:
    @pytest.mark.asyncio
    async def test_additional_evidence_result_set(self):
        existing = _existing_intelligence()
        candidate = _candidate(metadata=_targeted_metadata())
        mock_result = _evidence_result(_additional_intelligence())

        with patch(PATCH_ACQUIRE, new_callable=AsyncMock) as mock_acquire:
            mock_acquire.return_value = mock_result
            result = await run_targeted_reanalysis(
                [candidate],
                existing_intelligence=existing,
            )

        assert result.additional_evidence_result is not None
        assert result.additional_evidence_result.status == EvidenceAttributePipelineStatus.COMPLETED


# ---------------------------------------------------------------------------
# 9. Targeted attribute identification
# ---------------------------------------------------------------------------

class TestTargetedAttributeIdentification:
    @pytest.mark.asyncio
    async def test_targeted_attributes_identified(self):
        existing = _existing_intelligence()
        candidate = _candidate(metadata=_targeted_metadata("weight"))
        targeted_attr = ExtractedAttribute(
            attribute_name="weight",
            value="2.5 kg",
            confidence=0.85,
            status=ExtractionStatus.EXTRACTED,
            evidence_source_url="https://example.com/specs",
            metadata={"targeted_gap_attribute": "weight"},
        )
        additional = _additional_intelligence([targeted_attr])
        mock_result = _evidence_result(additional)

        with patch(PATCH_ACQUIRE, new_callable=AsyncMock) as mock_acquire:
            mock_acquire.return_value = mock_result
            result = await run_targeted_reanalysis(
                [candidate],
                existing_intelligence=existing,
            )

        assert len(result.targeted_attributes) == 1
        assert result.targeted_attributes[0].attribute_name == "weight"

    @pytest.mark.asyncio
    async def test_non_targeted_attributes_not_in_targeted_list(self):
        existing = _existing_intelligence()
        candidate = _candidate(metadata=_targeted_metadata("weight"))
        # Attribute without targeted metadata
        regular_attr = ExtractedAttribute(
            attribute_name="color",
            value="blue",
            confidence=0.8,
            status=ExtractionStatus.EXTRACTED,
            evidence_source_url="https://example.com/specs",
        )
        additional = _additional_intelligence([regular_attr])
        mock_result = _evidence_result(additional)

        with patch(PATCH_ACQUIRE, new_callable=AsyncMock) as mock_acquire:
            mock_acquire.return_value = mock_result
            result = await run_targeted_reanalysis(
                [candidate],
                existing_intelligence=existing,
            )

        assert len(result.targeted_attributes) == 0
        assert len(result.additional_attributes) == 1


# ---------------------------------------------------------------------------
# 10. Targeted gap matching
# ---------------------------------------------------------------------------

class TestTargetedGapMatching:
    @pytest.mark.asyncio
    async def test_gap_matched_by_attribute_name(self):
        existing = _existing_intelligence()
        candidate = _candidate(metadata=_targeted_metadata("weight"))
        targeted_attr = ExtractedAttribute(
            attribute_name="weight",
            value="2.5 kg",
            confidence=0.85,
            status=ExtractionStatus.EXTRACTED,
            evidence_source_url="https://example.com/specs",
            metadata={"targeted_gap_attribute": "weight"},
        )
        additional = _additional_intelligence([targeted_attr])
        mock_result = _evidence_result(additional)

        with patch(PATCH_ACQUIRE, new_callable=AsyncMock) as mock_acquire:
            mock_acquire.return_value = mock_result
            result = await run_targeted_reanalysis(
                [candidate],
                existing_intelligence=existing,
            )

        assert "weight" in result.unresolved_gaps_addressed

    @pytest.mark.asyncio
    async def test_unmatched_gap_stays_remaining(self):
        existing = _existing_intelligence()
        # Gap for "weight" but additional intelligence has "material"
        candidate = _candidate(metadata=_targeted_metadata("weight"))
        attr = ExtractedAttribute(
            attribute_name="material",
            value="steel",
            confidence=0.8,
            status=ExtractionStatus.EXTRACTED,
            evidence_source_url="https://example.com/specs",
            metadata={"targeted_gap_attribute": "weight"},
        )
        additional = _additional_intelligence([attr])
        mock_result = _evidence_result(additional)

        with patch(PATCH_ACQUIRE, new_callable=AsyncMock) as mock_acquire:
            mock_acquire.return_value = mock_result
            result = await run_targeted_reanalysis(
                [candidate],
                existing_intelligence=existing,
            )

        # material ≠ weight, so weight stays remaining
        assert "weight" in result.unresolved_gaps_remaining


# ---------------------------------------------------------------------------
# 11. Addressed gap
# ---------------------------------------------------------------------------

class TestAddressedGap:
    @pytest.mark.asyncio
    async def test_valid_attribute_addresses_gap(self):
        existing = _existing_intelligence()
        candidate = _candidate(metadata=_targeted_metadata("weight"))
        targeted_attr = ExtractedAttribute(
            attribute_name="weight",
            value="2.5 kg",
            confidence=0.85,
            status=ExtractionStatus.EXTRACTED,
            evidence_source_url="https://example.com/specs",
            metadata={"targeted_gap_attribute": "weight"},
        )
        additional = _additional_intelligence([targeted_attr])
        mock_result = _evidence_result(additional)

        with patch(PATCH_ACQUIRE, new_callable=AsyncMock) as mock_acquire:
            mock_acquire.return_value = mock_result
            result = await run_targeted_reanalysis(
                [candidate],
                existing_intelligence=existing,
            )

        assert "weight" in result.unresolved_gaps_addressed
        assert "weight" not in result.unresolved_gaps_remaining


# ---------------------------------------------------------------------------
# 12. Unresolved gap
# ---------------------------------------------------------------------------

class TestUnresolvedGap:
    @pytest.mark.asyncio
    async def test_uncertain_attribute_stays_unresolved(self):
        existing = _existing_intelligence()
        candidate = _candidate(metadata=_targeted_metadata("weight"))
        uncertain_attr = ExtractedAttribute(
            attribute_name="weight",
            value=None,
            confidence=0.3,
            status=ExtractionStatus.UNCERTAIN,
            evidence_source_url="https://example.com/specs",
            metadata={"targeted_gap_attribute": "weight"},
        )
        additional = _additional_intelligence([uncertain_attr])
        mock_result = _evidence_result(additional)

        with patch(PATCH_ACQUIRE, new_callable=AsyncMock) as mock_acquire:
            mock_acquire.return_value = mock_result
            result = await run_targeted_reanalysis(
                [candidate],
                existing_intelligence=existing,
            )

        assert "weight" in result.unresolved_gaps_remaining
        assert "weight" not in result.unresolved_gaps_addressed


# ---------------------------------------------------------------------------
# 13. Conflicting targeted values
# ---------------------------------------------------------------------------

class TestConflictingValues:
    @pytest.mark.asyncio
    async def test_conflicting_values_stay_unresolved(self):
        existing = _existing_intelligence()
        candidate = _candidate(metadata=_targeted_metadata("weight"))
        # Create additional intelligence with a conflict
        from app.modules.attribute_extraction.conflict_detector import (
            AttributeConflict,
            ConflictValue,
        )
        from app.modules.attribute_extraction.resolution import (
            ResolutionResult,
            ResolutionStatus,
        )

        attr1 = ExtractedAttribute(
            attribute_name="weight",
            value="2.5 kg",
            confidence=0.8,
            status=ExtractionStatus.EXTRACTED,
            evidence_source_url="https://a.com",
            metadata={"targeted_gap_attribute": "weight"},
        )
        attr2 = ExtractedAttribute(
            attribute_name="weight",
            value="3.0 kg",
            confidence=0.8,
            status=ExtractionStatus.EXTRACTED,
            evidence_source_url="https://b.com",
            metadata={"targeted_gap_attribute": "weight"},
        )
        conflict = AttributeConflict(
            attribute_name="weight",
            values=[
                ConflictValue(value="2.5 kg", evidence_source_url="https://a.com", confidence=0.8),
                ConflictValue(value="3.0 kg", evidence_source_url="https://b.com", confidence=0.8),
            ],
        )
        resolution = ResolutionResult(
            attribute_name="weight",
            status=ResolutionStatus.UNRESOLVED,
            resolved_attribute=None,
            conflict=conflict,
        )

        additional = AttributeIntelligenceResult(
            status="completed",
            attributes=[attr1, attr2],
            normalized_attributes=[attr1, attr2],
            enriched_attributes=[],
            validation_results=[],
            conflicts=[conflict],
            resolutions=[resolution],
            total_attributes=2,
            valid_attributes=2,
            invalid_attributes=0,
            conflict_count=1,
            resolved_conflict_count=0,
            unresolved_conflict_count=1,
        )
        mock_result = _evidence_result(additional)

        with patch(PATCH_ACQUIRE, new_callable=AsyncMock) as mock_acquire:
            mock_acquire.return_value = mock_result
            result = await run_targeted_reanalysis(
                [candidate],
                existing_intelligence=existing,
            )

        assert "weight" in result.unresolved_gaps_remaining


# ---------------------------------------------------------------------------
# 14. Provenance preservation
# ---------------------------------------------------------------------------

class TestProvenancePreservation:
    @pytest.mark.asyncio
    async def test_evidence_source_url_preserved(self):
        existing = _existing_intelligence()
        candidate = _candidate(
            url="https://targeted.com/specs",
            metadata=_targeted_metadata("weight"),
        )
        targeted_attr = ExtractedAttribute(
            attribute_name="weight",
            value="2.5 kg",
            confidence=0.85,
            status=ExtractionStatus.EXTRACTED,
            evidence_source_url="https://targeted.com/specs",
            metadata={"targeted_gap_attribute": "weight"},
        )
        additional = _additional_intelligence([targeted_attr])
        mock_result = _evidence_result(additional)

        with patch(PATCH_ACQUIRE, new_callable=AsyncMock) as mock_acquire:
            mock_acquire.return_value = mock_result
            result = await run_targeted_reanalysis(
                [candidate],
                existing_intelligence=existing,
            )

        assert result.additional_attributes[0].evidence_source_url == "https://targeted.com/specs"


# ---------------------------------------------------------------------------
# 15. Targeted metadata preservation
# ---------------------------------------------------------------------------

class TestTargetedMetadataPreservation:
    @pytest.mark.asyncio
    async def test_targeted_gap_metadata_on_attributes(self):
        existing = _existing_intelligence()
        candidate = _candidate(metadata=_targeted_metadata("weight"))
        targeted_attr = ExtractedAttribute(
            attribute_name="weight",
            value="2.5 kg",
            confidence=0.85,
            status=ExtractionStatus.EXTRACTED,
            evidence_source_url="https://example.com/specs",
            metadata={"targeted_gap_attribute": "weight"},
        )
        additional = _additional_intelligence([targeted_attr])
        mock_result = _evidence_result(additional)

        with patch(PATCH_ACQUIRE, new_callable=AsyncMock) as mock_acquire:
            mock_acquire.return_value = mock_result
            result = await run_targeted_reanalysis(
                [candidate],
                existing_intelligence=existing,
            )

        assert result.targeted_attributes[0].metadata["targeted_gap_attribute"] == "weight"


# ---------------------------------------------------------------------------
# 16. Original intelligence not mutated
# ---------------------------------------------------------------------------

class TestOriginalIntelligenceNotMutated:
    @pytest.mark.asyncio
    async def test_deep_copy_prevents_mutation(self):
        existing = _existing_intelligence()
        original_attrs = copy.deepcopy(existing.attributes)
        original_resolutions = copy.deepcopy(existing.resolutions)
        candidate = _candidate(metadata=_targeted_metadata("weight"))
        mock_result = _evidence_result(_additional_intelligence())

        with patch(PATCH_ACQUIRE, new_callable=AsyncMock) as mock_acquire:
            mock_acquire.return_value = mock_result
            await run_targeted_reanalysis(
                [candidate],
                existing_intelligence=existing,
            )

        assert existing.attributes == original_attrs
        assert existing.resolutions == original_resolutions


# ---------------------------------------------------------------------------
# 17. Original attributes not mutated
# ---------------------------------------------------------------------------

class TestOriginalAttributesNotMutated:
    @pytest.mark.asyncio
    async def test_existing_attributes_list_identity(self):
        existing = _existing_intelligence()
        original_attr = copy.deepcopy(existing.attributes[0])
        candidate = _candidate(metadata=_targeted_metadata("weight"))
        mock_result = _evidence_result(_additional_intelligence())

        with patch(PATCH_ACQUIRE, new_callable=AsyncMock) as mock_acquire:
            mock_acquire.return_value = mock_result
            await run_targeted_reanalysis(
                [candidate],
                existing_intelligence=existing,
            )

        # Existing attribute is unchanged
        assert existing.attributes[0].attribute_name == original_attr.attribute_name
        assert existing.attributes[0].value == original_attr.value


# ---------------------------------------------------------------------------
# 18. No fabricated values
# ---------------------------------------------------------------------------

class TestNoFabrication:
    @pytest.mark.asyncio
    async def test_no_attributes_added_to_existing(self):
        existing = _existing_intelligence()
        candidate = _candidate(metadata=_targeted_metadata("weight"))
        mock_result = _evidence_result(_additional_intelligence())

        with patch(PATCH_ACQUIRE, new_callable=AsyncMock) as mock_acquire:
            mock_acquire.return_value = mock_result
            result = await run_targeted_reanalysis(
                [candidate],
                existing_intelligence=existing,
            )

        # Existing intelligence still has only its original attributes
        assert len(result.existing_intelligence.attributes) == 1
        assert result.existing_intelligence.attributes[0].attribute_name == "color"


# ---------------------------------------------------------------------------
# 19. Empty additional result
# ---------------------------------------------------------------------------

class TestEmptyAdditionalResult:
    @pytest.mark.asyncio
    async def test_empty_additional_attributes(self):
        existing = _existing_intelligence()
        candidate = _candidate(metadata=_targeted_metadata("weight"))
        additional = _additional_intelligence(attrs=[])
        mock_result = _evidence_result(additional)

        with patch(PATCH_ACQUIRE, new_callable=AsyncMock) as mock_acquire:
            mock_acquire.return_value = mock_result
            result = await run_targeted_reanalysis(
                [candidate],
                existing_intelligence=existing,
            )

        assert result.additional_attributes == []
        assert result.targeted_attributes == []
        # Gap remains unresolved
        assert "weight" in result.unresolved_gaps_remaining


# ---------------------------------------------------------------------------
# 20. Partial result
# ---------------------------------------------------------------------------

class TestPartialResult:
    @pytest.mark.asyncio
    async def test_partial_evidence_status(self):
        existing = _existing_intelligence()
        candidate = _candidate(metadata=_targeted_metadata("weight"))
        mock_result = _evidence_result(
            _additional_intelligence(),
            status=EvidenceAttributePipelineStatus.PARTIAL,
        )

        with patch(PATCH_ACQUIRE, new_callable=AsyncMock) as mock_acquire:
            mock_acquire.return_value = mock_result
            result = await run_targeted_reanalysis(
                [candidate],
                existing_intelligence=existing,
            )

        assert result.status == TargetedReanalysisStatus.PARTIAL


# ---------------------------------------------------------------------------
# 21. Failed result
# ---------------------------------------------------------------------------

class TestFailedResult:
    @pytest.mark.asyncio
    async def test_failed_evidence_status(self):
        existing = _existing_intelligence()
        candidate = _candidate(metadata=_targeted_metadata("weight"))
        mock_result = _evidence_result(
            status=EvidenceAttributePipelineStatus.FAILED,
        )

        with patch(PATCH_ACQUIRE, new_callable=AsyncMock) as mock_acquire:
            mock_acquire.return_value = mock_result
            result = await run_targeted_reanalysis(
                [candidate],
                existing_intelligence=existing,
            )

        assert result.status == TargetedReanalysisStatus.FAILED
        assert result.existing_intelligence == existing


# ---------------------------------------------------------------------------
# 22. Exception handling
# ---------------------------------------------------------------------------

class TestExceptionHandling:
    @pytest.mark.asyncio
    async def test_acquire_exception_returns_failed(self):
        existing = _existing_intelligence()
        candidate = _candidate(metadata=_targeted_metadata())

        with patch(PATCH_ACQUIRE, new_callable=AsyncMock) as mock_acquire:
            mock_acquire.side_effect = RuntimeError("network error")
            result = await run_targeted_reanalysis(
                [candidate],
                existing_intelligence=existing,
            )

        assert result.status == TargetedReanalysisStatus.FAILED
        assert "network error" in result.error
        assert result.existing_intelligence == existing

    @pytest.mark.asyncio
    async def test_exception_preserves_existing_intelligence(self):
        existing = _existing_intelligence()
        candidate = _candidate(metadata=_targeted_metadata())

        with patch(PATCH_ACQUIRE, new_callable=AsyncMock) as mock_acquire:
            mock_acquire.side_effect = RuntimeError("firecrawl down")
            result = await run_targeted_reanalysis(
                [candidate],
                existing_intelligence=existing,
            )

        assert result.existing_intelligence.attributes == existing.attributes

    @pytest.mark.asyncio
    async def test_unsupported_source_type_returns_error(self):
        existing = _existing_intelligence()

        with pytest.raises(TargetedReanalysisError):
            await run_targeted_reanalysis(
                ["not_a_valid_source"],
                existing_intelligence=existing,
            )


# ---------------------------------------------------------------------------
# 23. Deterministic ordering
# ---------------------------------------------------------------------------

class TestDeterministicOrdering:
    @pytest.mark.asyncio
    async def test_same_input_same_output(self):
        existing = _existing_intelligence()
        candidates = [
            _candidate(url="https://a.com", metadata=_targeted_metadata("weight")),
            _candidate(url="https://b.com", metadata=_targeted_metadata("material")),
        ]
        additional = _additional_intelligence()
        mock_result = _evidence_result(additional)

        with patch(PATCH_ACQUIRE, new_callable=AsyncMock) as mock_acquire:
            mock_acquire.return_value = mock_result
            r1 = await run_targeted_reanalysis(
                list(candidates),
                existing_intelligence=existing,
            )
            r2 = await run_targeted_reanalysis(
                list(candidates),
                existing_intelligence=existing,
            )

        assert r1.unresolved_gaps_remaining == r2.unresolved_gaps_remaining
        assert r1.unresolved_gaps_addressed == r2.unresolved_gaps_addressed


# ---------------------------------------------------------------------------
# 24. Deterministic repeated execution
# ---------------------------------------------------------------------------

class TestDeterministicRepeated:
    @pytest.mark.asyncio
    async def test_repeated_5_times_identical(self):
        existing = _existing_intelligence()
        candidate = _candidate(metadata=_targeted_metadata("weight"))
        mock_result = _evidence_result(_additional_intelligence())

        results = []
        for _ in range(5):
            with patch(PATCH_ACQUIRE, new_callable=AsyncMock) as mock_acquire:
                mock_acquire.return_value = mock_result
                r = await run_targeted_reanalysis(
                    [candidate],
                    existing_intelligence=existing,
                )
                results.append(r.status)

        assert len(set(results)) == 1


# ---------------------------------------------------------------------------
# 25. JSON serialization
# ---------------------------------------------------------------------------

class TestJsonSerialization:
    @pytest.mark.asyncio
    async def test_result_json(self):
        existing = _existing_intelligence()
        candidate = _candidate(metadata=_targeted_metadata("weight"))
        mock_result = _evidence_result(_additional_intelligence())

        with patch(PATCH_ACQUIRE, new_callable=AsyncMock) as mock_acquire:
            mock_acquire.return_value = mock_result
            result = await run_targeted_reanalysis(
                [candidate],
                existing_intelligence=existing,
            )

        d = result.model_dump()
        assert isinstance(d, dict)
        assert d["status"] == "completed"
        assert "existing_intelligence" in d
        assert "additional_intelligence_result" in d


# ---------------------------------------------------------------------------
# 26. JSON round-trip
# ---------------------------------------------------------------------------

class TestJsonRoundTrip:
    @pytest.mark.asyncio
    async def test_round_trip(self):
        existing = _existing_intelligence()
        candidate = _candidate(metadata=_targeted_metadata("weight"))
        mock_result = _evidence_result(_additional_intelligence())

        with patch(PATCH_ACQUIRE, new_callable=AsyncMock) as mock_acquire:
            mock_acquire.return_value = mock_result
            result = await run_targeted_reanalysis(
                [candidate],
                existing_intelligence=existing,
            )

        json_str = json.dumps(result.model_dump())
        restored = TargetedReanalysisResult.model_validate(json.loads(json_str))
        assert restored.status == result.status
        assert restored.existing_intelligence == result.existing_intelligence
        assert len(restored.additional_attributes) == len(result.additional_attributes)


# ---------------------------------------------------------------------------
# 27–30. No forbidden imports
# ---------------------------------------------------------------------------

class TestNoForbiddenImports:
    def test_no_firecrawl_import(self):
        import app.modules.targeted_reanalysis.pipeline as mod
        source = open(mod.__file__).read()
        # Check for actual import statements, not docstring comments
        lines = [l.strip() for l in source.splitlines() if l.strip().startswith("import") or l.strip().startswith("from")]
        import_text = "\n".join(lines)
        assert "firecrawl" not in import_text.lower()

    def test_no_llm_import(self):
        import app.modules.targeted_reanalysis.pipeline as mod
        source = open(mod.__file__).read()
        lines = [l.strip() for l in source.splitlines() if l.strip().startswith("import") or l.strip().startswith("from")]
        import_text = "\n".join(lines)
        assert "ollama" not in import_text.lower()
        assert "get_llm_service" not in import_text

    def test_no_database_import(self):
        import app.modules.targeted_reanalysis.pipeline as mod
        source = open(mod.__file__).read()
        lines = [l.strip() for l in source.splitlines() if l.strip().startswith("import") or l.strip().startswith("from")]
        import_text = "\n".join(lines)
        assert "supabase" not in import_text.lower()

    def test_no_langgraph_import(self):
        import app.modules.targeted_reanalysis.pipeline as mod
        source = open(mod.__file__).read()
        lines = [l.strip() for l in source.splitlines() if l.strip().startswith("import") or l.strip().startswith("from")]
        import_text = "\n".join(lines)
        assert "langgraph" not in import_text.lower()


# ---------------------------------------------------------------------------
# 31. No new retries
# ---------------------------------------------------------------------------

class TestNoNewRetries:
    def test_no_retry_import(self):
        import app.modules.targeted_reanalysis.pipeline as mod
        source = open(mod.__file__).read()
        lines = [l.strip() for l in source.splitlines() if l.strip().startswith("import") or l.strip().startswith("from")]
        import_text = "\n".join(lines)
        assert "tenacity" not in import_text.lower()


# ---------------------------------------------------------------------------
# 32. No duplicate extraction logic
# ---------------------------------------------------------------------------

class TestNoDuplicateExtraction:
    def test_no_extraction_function(self):
        import app.modules.targeted_reanalysis.pipeline as mod
        source = open(mod.__file__).read()
        assert "extract_attributes" not in source
        assert "def extract" not in source


# ---------------------------------------------------------------------------
# 33. No duplicate validation logic
# ---------------------------------------------------------------------------

class TestNoDuplicateValidation:
    def test_no_validation_function(self):
        import app.modules.targeted_reanalysis.pipeline as mod
        source = open(mod.__file__).read()
        assert "validate_attribute" not in source
        assert "def validate" not in source


# ---------------------------------------------------------------------------
# 34. No duplicate resolution logic
# ---------------------------------------------------------------------------

class TestNoDuplicateResolution:
    def test_no_resolution_function(self):
        import app.modules.targeted_reanalysis.pipeline as mod
        source = open(mod.__file__).read()
        assert "resolve_conflict" not in source
        assert "def resolve" not in source
