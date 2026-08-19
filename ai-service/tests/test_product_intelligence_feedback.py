"""Tests for Product Intelligence Feedback Loop.

Covers 48 required test scenarios including:
- Initial intelligence execution
- Gap detection integration
- No gaps / no actionable gaps behavior
- Actionable gap handling
- Targeted discovery/re-analysis integration
- Addressed/unresolved gaps
- Multiple rounds and max_rounds enforcement
- Zero rounds behavior
- No-progress stopping
- Duplicate round protection
- Intelligence history preservation
- Original/final intelligence preservation
- Round metadata
- Gap counts and status
- Exception handling
- Determinism
- JSON serialization
- No forbidden imports/logic
"""
from __future__ import annotations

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
    PipelineStatus,
)
from app.modules.attribute_extraction.validator import (
    AttributeValidationResult,
    ValidationStatus,
)
from app.modules.evidence_acquisition.models import (
    SelectedSource,
)
from app.modules.evidence_acquisition.pipeline import (
    EvidenceAttributePipelineResult,
    EvidenceAttributePipelineStatus,
)
from app.modules.gap_detection.models import (
    ExpectedAttribute,
    Gap,
    GapDetectionResult,
    GapDetectionStatus,
    GapSeverity,
    GapType,
)
from app.modules.product_intelligence.feedback import (
    DEFAULT_EXPECTED_ATTRIBUTES,
    MAX_FEEDBACK_ROUNDS,
    ProductIntelligenceFeedbackResult,
    ProductIntelligenceFeedbackRound,
    ProductIntelligenceFeedbackStatus,
    _build_intelligence_from_reanalysis,
    _filter_actionable_gaps,
    _is_actionable,
    _run_retrieval,
    _validate_max_rounds,
    run_product_intelligence_feedback,
)
from app.modules.product_intelligence.pipeline import (
    ProductIntelligenceResult,
    ProductIntelligenceStatus,
)
from app.modules.source_discovery.models import CandidateSource, ProductContext, SourceType
from app.modules.targeted_discovery.models import TargetedDiscoveryResult, TargetedDiscoveryStatus

PATCH_PI = "app.modules.product_intelligence.feedback.run_product_intelligence"
PATCH_DETECT = "app.modules.product_intelligence.feedback.detect_attribute_gaps"
PATCH_DISCOVERY = "app.modules.product_intelligence.feedback.execute_targeted_discovery"
PATCH_REANALYSIS = "app.modules.product_intelligence.feedback.run_targeted_reanalysis"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _product() -> ProductContext:
    return ProductContext(
        product_name="Widget A",
        brand="Acme",
        model_number="WA-100",
        category="Electronics",
    )


def _attr(
    name: str = "weight",
    value: str = "2.5 kg",
    status: ExtractionStatus = ExtractionStatus.EXTRACTED,
    confidence: float = 0.85,
) -> ExtractedAttribute:
    return ExtractedAttribute(
        attribute_name=name,
        value=value,
        confidence=confidence,
        status=status,
        evidence_source_url="https://example.com/1",
    )


def _intelligence(
    attrs: Optional[List[ExtractedAttribute]] = None,
    status: PipelineStatus = PipelineStatus.COMPLETED,
) -> AttributeIntelligenceResult:
    if attrs is None:
        attrs = [_attr()]
    return AttributeIntelligenceResult(
        status=status,
        attributes=attrs,
        normalized_attributes=list(attrs),
        enriched_attributes=[EnrichedAttribute(original=a) for a in attrs],
        validation_results=[
            AttributeValidationResult(attribute=a, is_valid=True, validation_status=ValidationStatus.VALID)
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


def _expected() -> List[ExpectedAttribute]:
    return [
        ExpectedAttribute(name="weight", required=True),
        ExpectedAttribute(name="color", required=False),
    ]


def _pi_result(
    intelligence: Optional[AttributeIntelligenceResult] = None,
    status: ProductIntelligenceStatus = ProductIntelligenceStatus.COMPLETED,
    error: Optional[str] = None,
) -> ProductIntelligenceResult:
    if intelligence is None:
        intelligence = _intelligence()
    return ProductIntelligenceResult(
        status=status,
        product_context=_product(),
        error=error,
        evidence_result=EvidenceAttributePipelineResult(
            status=EvidenceAttributePipelineStatus.COMPLETED,
            intelligence_result=intelligence.model_dump(),
        ) if status != ProductIntelligenceStatus.FAILED else None,
    )


def _discovery_result(
    selected: Optional[List[CandidateSource]] = None,
    status: TargetedDiscoveryStatus = TargetedDiscoveryStatus.COMPLETED,
) -> TargetedDiscoveryResult:
    if selected is None:
        selected = [
            CandidateSource(
                url="https://targeted.com/specs",
                source_type=SourceType.OFFICIAL,
                title="Specs",
            ),
        ]
    return TargetedDiscoveryResult(
        status=status,
        selected_candidates=[c.model_dump() for c in selected],
        total_gaps=1,
        gaps_attempted=1,
        sources_found=len(selected),
        sources_selected=len(selected),
    )


def _gap_result(
    gaps: Optional[List[Gap]] = None,
    status: GapDetectionStatus = GapDetectionStatus.COMPLETED,
) -> GapDetectionResult:
    if gaps is None:
        gaps = []
    return GapDetectionResult(
        gaps=gaps,
        total_expected=2,
        present_count=0,
        missing_count=len([g for g in gaps if g.gap_type == GapType.MISSING]),
        uncertain_count=len([g for g in gaps if g.gap_type == GapType.UNCERTAIN]),
        invalid_count=len([g for g in gaps if g.gap_type == GapType.INVALID]),
        conflict_count=len([g for g in gaps if g.gap_type == GapType.CONFLICT]),
        status=status,
    )


def _gap(
    attribute_name: str = "weight",
    gap_type: GapType = GapType.MISSING,
    severity: GapSeverity = GapSeverity.REQUIRED,
) -> Gap:
    return Gap(
        attribute_name=attribute_name,
        gap_type=gap_type,
        severity=severity,
        reason=f"No value for {attribute_name}",
    )


def _reanalysis_result(
    existing: Optional[AttributeIntelligenceResult] = None,
    additional: Optional[AttributeIntelligenceResult] = None,
    addressed: Optional[List[str]] = None,
    remaining: Optional[List[str]] = None,
) -> "TargetedReanalysisResult":
    from app.modules.targeted_reanalysis.pipeline import (
        TargetedReanalysisResult,
        TargetedReanalysisStatus,
    )
    if existing is None:
        existing = _intelligence()
    return TargetedReanalysisResult(
        status=TargetedReanalysisStatus.COMPLETED,
        existing_intelligence=existing,
        additional_intelligence_result=additional,
        unresolved_gaps_addressed=addressed or [],
        unresolved_gaps_remaining=remaining or [],
    )


# ---------------------------------------------------------------------------
# 1. Initial intelligence execution
# ---------------------------------------------------------------------------

class TestInitialIntelligence:
    @pytest.mark.asyncio
    async def test_initial_intelligence_called(self):
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.return_value = _gap_result()
                await run_product_intelligence_feedback(_product(), expected_attributes=_expected())
                mock_pi.assert_called_once()

    @pytest.mark.asyncio
    async def test_initial_intelligence_result_used(self):
        intel = _intelligence([_attr("color", "blue")])
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result(intel)
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.return_value = _gap_result()
                result = await run_product_intelligence_feedback(
                    _product(), expected_attributes=_expected(),
                )
                assert result.initial_intelligence == intel


# ---------------------------------------------------------------------------
# 2. Initial gap detection
# ---------------------------------------------------------------------------

class TestInitialGapDetection:
    @pytest.mark.asyncio
    async def test_gap_detection_called(self):
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.return_value = _gap_result()
                await run_product_intelligence_feedback(
                    _product(), expected_attributes=_expected(),
                )
                mock_detect.assert_called()


# ---------------------------------------------------------------------------
# 3. No gaps → no targeted discovery
# ---------------------------------------------------------------------------

class TestNoGapsNoDiscovery:
    @pytest.mark.asyncio
    async def test_no_gaps_no_discovery(self):
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.return_value = _gap_result([])
                result = await run_product_intelligence_feedback(
                    _product(), expected_attributes=_expected(),
                )
                assert result.status == ProductIntelligenceFeedbackStatus.COMPLETED
                assert result.gaps_initial == 0


# ---------------------------------------------------------------------------
# 4. No actionable gaps → no targeted discovery
# ---------------------------------------------------------------------------

class TestNoActionableGaps:
    @pytest.mark.asyncio
    async def test_optional_only_no_discovery(self):
        optional_gap = _gap("color", severity=GapSeverity.OPTIONAL)
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.return_value = _gap_result([optional_gap])
                result = await run_product_intelligence_feedback(
                    _product(), expected_attributes=_expected(),
                )
                assert result.gaps_initial == 0


# ---------------------------------------------------------------------------
# 5. One actionable gap
# ---------------------------------------------------------------------------

class TestOneActionableGap:
    @pytest.mark.asyncio
    async def test_one_actionable_gap(self):
        gap = _gap("weight")
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.side_effect = [
                    _gap_result([gap]),
                    _gap_result([]),
                ]
                with patch(PATCH_DISCOVERY, new_callable=AsyncMock) as mock_disc:
                    mock_disc.return_value = _discovery_result()
                    with patch(PATCH_REANALYSIS, new_callable=AsyncMock) as mock_rea:
                        mock_rea.return_value = _reanalysis_result(
                            additional=_intelligence([_attr("weight", "2.5 kg")]),
                            addressed=["weight"],
                        )
                        result = await run_product_intelligence_feedback(
                            _product(), expected_attributes=_expected(),
                        )
                        assert result.gaps_initial == 1
                        assert "weight" in result.gaps_addressed


# ---------------------------------------------------------------------------
# 6. Targeted discovery called with correct gaps
# ---------------------------------------------------------------------------

class TestDiscoveryCalledWithCorrectGaps:
    @pytest.mark.asyncio
    async def test_discovery_receives_actionable_gaps(self):
        gap = _gap("weight")
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.side_effect = [_gap_result([gap]), _gap_result([])]
                with patch(PATCH_DISCOVERY, new_callable=AsyncMock) as mock_disc:
                    mock_disc.return_value = _discovery_result()
                    with patch(PATCH_REANALYSIS, new_callable=AsyncMock) as mock_rea:
                        mock_rea.return_value = _reanalysis_result(
                            additional=_intelligence([_attr("weight")]),
                            addressed=["weight"],
                        )
                        await run_product_intelligence_feedback(
                            _product(), expected_attributes=_expected(),
                        )
                        call_args = mock_disc.call_args
                        passed_gaps = call_args[0][1]
                        assert any(g.attribute_name == "weight" for g in passed_gaps)


# ---------------------------------------------------------------------------
# 7. Targeted re-analysis called with selected sources
# ---------------------------------------------------------------------------

class TestReanalysisCalledWithSources:
    @pytest.mark.asyncio
    async def test_reanalysis_receives_sources(self):
        gap = _gap("weight")
        candidate = CandidateSource(url="https://a.com", source_type=SourceType.OFFICIAL)
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.side_effect = [_gap_result([gap]), _gap_result([])]
                with patch(PATCH_DISCOVERY, new_callable=AsyncMock) as mock_disc:
                    mock_disc.return_value = _discovery_result([candidate])
                    with patch(PATCH_REANALYSIS, new_callable=AsyncMock) as mock_rea:
                        mock_rea.return_value = _reanalysis_result(
                            additional=_intelligence([_attr("weight")]),
                            addressed=["weight"],
                        )
                        await run_product_intelligence_feedback(
                            _product(), expected_attributes=_expected(),
                        )
                        mock_rea.assert_called_once()
                        call_args = mock_rea.call_args
                        sources = call_args[0][0]
                        assert len(sources) == 1


# ---------------------------------------------------------------------------
# 8. Addressed gap
# ---------------------------------------------------------------------------

class TestAddressedGap:
    @pytest.mark.asyncio
    async def test_addressed_gap_counted(self):
        gap = _gap("weight")
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.side_effect = [_gap_result([gap]), _gap_result([])]
                with patch(PATCH_DISCOVERY, new_callable=AsyncMock) as mock_disc:
                    mock_disc.return_value = _discovery_result()
                    with patch(PATCH_REANALYSIS, new_callable=AsyncMock) as mock_rea:
                        mock_rea.return_value = _reanalysis_result(
                            additional=_intelligence([_attr("weight")]),
                            addressed=["weight"],
                        )
                        result = await run_product_intelligence_feedback(
                            _product(), expected_attributes=_expected(),
                        )
                        assert "weight" in result.gaps_addressed


# ---------------------------------------------------------------------------
# 9. Unresolved gap
# ---------------------------------------------------------------------------

class TestUnresolvedGap:
    @pytest.mark.asyncio
    async def test_unresolved_gap_remaining(self):
        gap = _gap("weight")
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.side_effect = [_gap_result([gap]), _gap_result([gap])]
                with patch(PATCH_DISCOVERY, new_callable=AsyncMock) as mock_disc:
                    mock_disc.return_value = _discovery_result()
                    with patch(PATCH_REANALYSIS, new_callable=AsyncMock) as mock_rea:
                        mock_rea.return_value = _reanalysis_result(
                            remaining=["weight"],
                        )
                        result = await run_product_intelligence_feedback(
                            _product(), expected_attributes=_expected(),
                        )
                        assert "weight" in result.gaps_remaining


# ---------------------------------------------------------------------------
# 10. Multiple gaps
# ---------------------------------------------------------------------------

class TestMultipleGaps:
    @pytest.mark.asyncio
    async def test_multiple_gaps(self):
        gaps = [_gap("weight"), _gap("color", severity=GapSeverity.IMPORTANT)]
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.side_effect = [_gap_result(gaps), _gap_result([])]
                with patch(PATCH_DISCOVERY, new_callable=AsyncMock) as mock_disc:
                    mock_disc.return_value = _discovery_result()
                    with patch(PATCH_REANALYSIS, new_callable=AsyncMock) as mock_rea:
                        mock_rea.return_value = _reanalysis_result(
                            additional=_intelligence([_attr("weight"), _attr("color", "red")]),
                            addressed=["weight", "color"],
                        )
                        result = await run_product_intelligence_feedback(
                            _product(), expected_attributes=_expected(),
                        )
                        assert result.gaps_initial == 2


# ---------------------------------------------------------------------------
# 11. Multiple rounds
# ---------------------------------------------------------------------------

class TestMultipleRounds:
    @pytest.mark.asyncio
    async def test_multiple_rounds(self):
        gap1 = _gap("weight")
        gap2 = _gap("color", severity=GapSeverity.IMPORTANT)
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.side_effect = [
                    _gap_result([gap1, gap2]),
                    _gap_result([gap2]),
                    _gap_result([]),
                ]
                with patch(PATCH_DISCOVERY, new_callable=AsyncMock) as mock_disc:
                    mock_disc.return_value = _discovery_result()
                    with patch(PATCH_REANALYSIS, new_callable=AsyncMock) as mock_rea:
                        mock_rea.side_effect = [
                            _reanalysis_result(
                                additional=_intelligence([_attr("weight")]),
                                addressed=["weight"],
                                remaining=["color"],
                            ),
                            _reanalysis_result(
                                additional=_intelligence([_attr("color", "red")]),
                                addressed=["color"],
                            ),
                        ]
                        result = await run_product_intelligence_feedback(
                            _product(), expected_attributes=_expected(), max_rounds=3,
                        )
                        assert result.total_rounds == 2


# ---------------------------------------------------------------------------
# 12. max_rounds enforcement
# ---------------------------------------------------------------------------

class TestMaxRoundsEnforcement:
    @pytest.mark.asyncio
    async def test_max_rounds_enforced(self):
        gap = _gap("weight")
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.side_effect = [_gap_result([gap])] * 10
                with patch(PATCH_DISCOVERY, new_callable=AsyncMock) as mock_disc:
                    mock_disc.return_value = _discovery_result()
                    with patch(PATCH_REANALYSIS, new_callable=AsyncMock) as mock_rea:
                        mock_rea.return_value = _reanalysis_result(remaining=["weight"])
                        result = await run_product_intelligence_feedback(
                            _product(), expected_attributes=_expected(), max_rounds=2,
                        )
                        assert result.total_rounds <= 2


# ---------------------------------------------------------------------------
# 13. max_rounds upper bound
# ---------------------------------------------------------------------------

class TestMaxRoundsUpperBound:
    def test_max_rounds_clamped(self):
        assert _validate_max_rounds(100) == MAX_FEEDBACK_ROUNDS

    def test_max_rounds_at_limit(self):
        assert _validate_max_rounds(MAX_FEEDBACK_ROUNDS) == MAX_FEEDBACK_ROUNDS


# ---------------------------------------------------------------------------
# 14. Zero rounds behavior
# ---------------------------------------------------------------------------

class TestZeroRounds:
    @pytest.mark.asyncio
    async def test_zero_rounds_no_discovery(self):
        gap = _gap("weight")
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.return_value = _gap_result([gap])
                result = await run_product_intelligence_feedback(
                    _product(), expected_attributes=_expected(), max_rounds=0,
                )
                assert result.total_rounds == 0
                assert result.gaps_final == 1


# ---------------------------------------------------------------------------
# 15. No-progress stopping
# ---------------------------------------------------------------------------

class TestNoProgressStopping:
    @pytest.mark.asyncio
    async def test_no_progress_stops(self):
        gap = _gap("weight")
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.side_effect = [_gap_result([gap]), _gap_result([gap])]
                with patch(PATCH_DISCOVERY, new_callable=AsyncMock) as mock_disc:
                    mock_disc.return_value = _discovery_result()
                    with patch(PATCH_REANALYSIS, new_callable=AsyncMock) as mock_rea:
                        mock_rea.return_value = _reanalysis_result(remaining=["weight"])
                        result = await run_product_intelligence_feedback(
                            _product(), expected_attributes=_expected(), max_rounds=3,
                        )
                        assert result.total_rounds == 1
                        last_round = result.rounds[-1]
                        assert not last_round.progress_made


# ---------------------------------------------------------------------------
# 16. Duplicate round protection
# ---------------------------------------------------------------------------

class TestDuplicateRoundProtection:
    @pytest.mark.asyncio
    async def test_duplicate_gap_skipped(self):
        gap = _gap("weight")
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.side_effect = [_gap_result([gap]), _gap_result([gap])]
                with patch(PATCH_DISCOVERY, new_callable=AsyncMock) as mock_disc:
                    mock_disc.return_value = _discovery_result()
                    with patch(PATCH_REANALYSIS, new_callable=AsyncMock) as mock_rea:
                        mock_rea.return_value = _reanalysis_result(remaining=["weight"])
                        result = await run_product_intelligence_feedback(
                            _product(), expected_attributes=_expected(), max_rounds=3,
                        )
                        # Second round should see no novel gaps
                        assert result.total_rounds <= 2


# ---------------------------------------------------------------------------
# 17. Intelligence history preservation
# ---------------------------------------------------------------------------

class TestIntelligenceHistory:
    @pytest.mark.asyncio
    async def test_rounds_preserved(self):
        gap = _gap("weight")
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.side_effect = [_gap_result([gap]), _gap_result([])]
                with patch(PATCH_DISCOVERY, new_callable=AsyncMock) as mock_disc:
                    mock_disc.return_value = _discovery_result()
                    with patch(PATCH_REANALYSIS, new_callable=AsyncMock) as mock_rea:
                        mock_rea.return_value = _reanalysis_result(
                            additional=_intelligence([_attr("weight")]),
                            addressed=["weight"],
                        )
                        result = await run_product_intelligence_feedback(
                            _product(), expected_attributes=_expected(),
                        )
                        assert len(result.rounds) >= 1
                        assert result.rounds[0].round_number == 1


# ---------------------------------------------------------------------------
# 18. Original intelligence preserved
# ---------------------------------------------------------------------------

class TestOriginalIntelligencePreserved:
    @pytest.mark.asyncio
    async def test_initial_intelligence_unchanged(self):
        intel = _intelligence([_attr("color", "blue")])
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result(intel)
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.return_value = _gap_result()
                result = await run_product_intelligence_feedback(
                    _product(), expected_attributes=_expected(),
                )
                assert result.initial_intelligence == intel
                assert result.initial_intelligence is not intel  # deep copy


# ---------------------------------------------------------------------------
# 19. Final intelligence preserved
# ---------------------------------------------------------------------------

class TestFinalIntelligencePreserved:
    @pytest.mark.asyncio
    async def test_final_intelligence_set(self):
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.return_value = _gap_result()
                result = await run_product_intelligence_feedback(
                    _product(), expected_attributes=_expected(),
                )
                assert result.final_intelligence is not None


# ---------------------------------------------------------------------------
# 20. Round metadata preserved
# ---------------------------------------------------------------------------

class TestRoundMetadata:
    @pytest.mark.asyncio
    async def test_round_has_metadata(self):
        gap = _gap("weight")
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.side_effect = [_gap_result([gap]), _gap_result([])]
                with patch(PATCH_DISCOVERY, new_callable=AsyncMock) as mock_disc:
                    mock_disc.return_value = _discovery_result()
                    with patch(PATCH_REANALYSIS, new_callable=AsyncMock) as mock_rea:
                        mock_rea.return_value = _reanalysis_result(
                            additional=_intelligence([_attr("weight")]),
                            addressed=["weight"],
                        )
                        result = await run_product_intelligence_feedback(
                            _product(), expected_attributes=_expected(),
                        )
                        for r in result.rounds:
                            assert r.gaps_before >= 0
                            assert isinstance(r.gaps_addressed, list)
                            assert isinstance(r.gaps_remaining, list)


# ---------------------------------------------------------------------------
# 21. Gap counts
# ---------------------------------------------------------------------------

class TestGapCounts:
    @pytest.mark.asyncio
    async def test_gap_counts_correct(self):
        gaps = [_gap("weight"), _gap("color")]
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.side_effect = [_gap_result(gaps), _gap_result([])]
                with patch(PATCH_DISCOVERY, new_callable=AsyncMock) as mock_disc:
                    mock_disc.return_value = _discovery_result()
                    with patch(PATCH_REANALYSIS, new_callable=AsyncMock) as mock_rea:
                        mock_rea.return_value = _reanalysis_result(
                            additional=_intelligence([_attr("weight"), _attr("color")]),
                            addressed=["weight", "color"],
                        )
                        result = await run_product_intelligence_feedback(
                            _product(), expected_attributes=_expected(),
                        )
                        assert result.gaps_initial == 2
                        assert result.gaps_final == 0


# ---------------------------------------------------------------------------
# 22. Addressed count
# ---------------------------------------------------------------------------

class TestAddressedCount:
    @pytest.mark.asyncio
    async def test_addressed_count(self):
        gap = _gap("weight")
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.side_effect = [_gap_result([gap]), _gap_result([])]
                with patch(PATCH_DISCOVERY, new_callable=AsyncMock) as mock_disc:
                    mock_disc.return_value = _discovery_result()
                    with patch(PATCH_REANALYSIS, new_callable=AsyncMock) as mock_rea:
                        mock_rea.return_value = _reanalysis_result(
                            additional=_intelligence([_attr("weight")]),
                            addressed=["weight"],
                        )
                        result = await run_product_intelligence_feedback(
                            _product(), expected_attributes=_expected(),
                        )
                        assert len(result.gaps_addressed) == 1


# ---------------------------------------------------------------------------
# 23. Remaining count
# ---------------------------------------------------------------------------

class TestRemainingCount:
    @pytest.mark.asyncio
    async def test_remaining_count(self):
        gap = _gap("weight")
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.side_effect = [_gap_result([gap]), _gap_result([gap])]
                with patch(PATCH_DISCOVERY, new_callable=AsyncMock) as mock_disc:
                    mock_disc.return_value = _discovery_result()
                    with patch(PATCH_REANALYSIS, new_callable=AsyncMock) as mock_rea:
                        mock_rea.return_value = _reanalysis_result(remaining=["weight"])
                        result = await run_product_intelligence_feedback(
                            _product(), expected_attributes=_expected(),
                        )
                        assert len(result.gaps_remaining) == 1


# ---------------------------------------------------------------------------
# 24. New gaps
# ---------------------------------------------------------------------------

class TestNewGaps:
    @pytest.mark.asyncio
    async def test_new_gaps_detected(self):
        gap1 = _gap("weight")
        gap2 = _gap("voltage")
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                # Round 1: weight gap exists
                # After round 1: weight addressed, voltage newly appears
                mock_detect.side_effect = [
                    _gap_result([gap1]),
                    _gap_result([gap2]),
                ]
                with patch(PATCH_DISCOVERY, new_callable=AsyncMock) as mock_disc:
                    mock_disc.return_value = _discovery_result()
                    with patch(PATCH_REANALYSIS, new_callable=AsyncMock) as mock_rea:
                        mock_rea.return_value = _reanalysis_result(
                            additional=_intelligence([_attr("weight")]),
                            addressed=["weight"],
                        )
                        result = await run_product_intelligence_feedback(
                            _product(), expected_attributes=_expected(), max_rounds=2,
                        )
                        assert result.total_rounds >= 1
                        round1 = result.rounds[0]
                        assert "voltage" in round1.new_gaps


# ---------------------------------------------------------------------------
# 25. Status COMPLETED
# ---------------------------------------------------------------------------

class TestStatusCompleted:
    @pytest.mark.asyncio
    async def test_status_completed(self):
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.return_value = _gap_result([])
                result = await run_product_intelligence_feedback(
                    _product(), expected_attributes=_expected(),
                )
                assert result.status == ProductIntelligenceFeedbackStatus.COMPLETED


# ---------------------------------------------------------------------------
# 26. Status PARTIAL
# ---------------------------------------------------------------------------

class TestStatusPartial:
    @pytest.mark.asyncio
    async def test_status_partial(self):
        gap = _gap("weight")
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.side_effect = [_gap_result([gap]), _gap_result([gap])]
                with patch(PATCH_DISCOVERY, new_callable=AsyncMock) as mock_disc:
                    mock_disc.return_value = _discovery_result()
                    with patch(PATCH_REANALYSIS, new_callable=AsyncMock) as mock_rea:
                        mock_rea.return_value = _reanalysis_result(remaining=["weight"])
                        result = await run_product_intelligence_feedback(
                            _product(), expected_attributes=_expected(),
                        )
                        assert result.status == ProductIntelligenceFeedbackStatus.PARTIAL


# ---------------------------------------------------------------------------
# 27. Status FAILED
# ---------------------------------------------------------------------------

class TestStatusFailed:
    @pytest.mark.asyncio
    async def test_status_failed_on_initial_error(self):
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result(status=ProductIntelligenceStatus.FAILED, error="LLM down")
            result = await run_product_intelligence_feedback(
                _product(), expected_attributes=_expected(),
            )
            assert result.status == ProductIntelligenceFeedbackStatus.FAILED


# ---------------------------------------------------------------------------
# 28. Initial pipeline failure
# ---------------------------------------------------------------------------

class TestInitialPipelineFailure:
    @pytest.mark.asyncio
    async def test_initial_pi_exception(self):
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.side_effect = RuntimeError("network error")
            result = await run_product_intelligence_feedback(
                _product(), expected_attributes=_expected(),
            )
            assert result.status == ProductIntelligenceFeedbackStatus.FAILED
            assert "network error" in result.error


# ---------------------------------------------------------------------------
# 29. Targeted discovery failure
# ---------------------------------------------------------------------------

class TestDiscoveryFailure:
    @pytest.mark.asyncio
    async def test_discovery_failure_stops_loop(self):
        gap = _gap("weight")
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.side_effect = [_gap_result([gap]), _gap_result([gap])]
                with patch(PATCH_DISCOVERY, new_callable=AsyncMock) as mock_disc:
                    mock_disc.side_effect = RuntimeError("search failed")
                    result = await run_product_intelligence_feedback(
                        _product(), expected_attributes=_expected(),
                    )
                    assert result.total_rounds == 1
                    last_round = result.rounds[-1]
                    assert last_round.status == "failed"


# ---------------------------------------------------------------------------
# 30. Targeted re-analysis failure
# ---------------------------------------------------------------------------

class TestReanalysisFailure:
    @pytest.mark.asyncio
    async def test_reanalysis_failure_stops_loop(self):
        gap = _gap("weight")
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.side_effect = [_gap_result([gap]), _gap_result([gap])]
                with patch(PATCH_DISCOVERY, new_callable=AsyncMock) as mock_disc:
                    mock_disc.return_value = _discovery_result()
                    with patch(PATCH_REANALYSIS, new_callable=AsyncMock) as mock_rea:
                        mock_rea.side_effect = RuntimeError("analysis failed")
                        result = await run_product_intelligence_feedback(
                            _product(), expected_attributes=_expected(),
                        )
                        assert result.total_rounds == 1
                        last_round = result.rounds[-1]
                        assert last_round.status == "failed"


# ---------------------------------------------------------------------------
# 31. Deterministic repeated execution
# ---------------------------------------------------------------------------

class TestDeterminism:
    @pytest.mark.asyncio
    async def test_same_input_same_output(self):
        gap = _gap("weight")
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.side_effect = [_gap_result([gap]), _gap_result([])]
                with patch(PATCH_DISCOVERY, new_callable=AsyncMock) as mock_disc:
                    mock_disc.return_value = _discovery_result()
                    with patch(PATCH_REANALYSIS, new_callable=AsyncMock) as mock_rea:
                        mock_rea.return_value = _reanalysis_result(
                            additional=_intelligence([_attr("weight")]),
                            addressed=["weight"],
                        )
                        r1 = await run_product_intelligence_feedback(
                            _product(), expected_attributes=_expected(),
                        )
                with patch(PATCH_DETECT) as mock_detect2:
                    mock_detect2.side_effect = [_gap_result([gap]), _gap_result([])]
                    with patch(PATCH_DISCOVERY, new_callable=AsyncMock) as mock_disc2:
                        mock_disc2.return_value = _discovery_result()
                        with patch(PATCH_REANALYSIS, new_callable=AsyncMock) as mock_rea2:
                            mock_rea2.return_value = _reanalysis_result(
                                additional=_intelligence([_attr("weight")]),
                                addressed=["weight"],
                            )
                            r2 = await run_product_intelligence_feedback(
                                _product(), expected_attributes=_expected(),
                            )
        assert r1.gaps_initial == r2.gaps_initial
        assert r1.gaps_final == r2.gaps_final
        assert r1.total_rounds == r2.total_rounds


# ---------------------------------------------------------------------------
# 32. JSON serialization
# ---------------------------------------------------------------------------

class TestJsonSerialization:
    @pytest.mark.asyncio
    async def test_result_json(self):
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.return_value = _gap_result()
                result = await run_product_intelligence_feedback(
                    _product(), expected_attributes=_expected(),
                )
                d = result.model_dump()
                assert isinstance(d, dict)
                assert "status" in d
                assert "rounds" in d


# ---------------------------------------------------------------------------
# 33. JSON round-trip
# ---------------------------------------------------------------------------

class TestJsonRoundTrip:
    @pytest.mark.asyncio
    async def test_round_trip(self):
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.return_value = _gap_result()
                result = await run_product_intelligence_feedback(
                    _product(), expected_attributes=_expected(),
                )
                json_str = json.dumps(result.model_dump())
                restored = ProductIntelligenceFeedbackResult.model_validate(
                    json.loads(json_str)
                )
                assert restored.status == result.status
                assert restored.total_rounds == result.total_rounds


# ---------------------------------------------------------------------------
# 34. No fabricated intelligence
# ---------------------------------------------------------------------------

class TestNoFabrication:
    @pytest.mark.asyncio
    async def test_no_attributes_out_of_thin_air(self):
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.return_value = _gap_result([])
                result = await run_product_intelligence_feedback(
                    _product(), expected_attributes=_expected(),
                )
                # No discovery/re-analysis was called, intelligence unchanged
                assert result.initial_intelligence == result.final_intelligence


# ---------------------------------------------------------------------------
# 35–38. No forbidden imports
# ---------------------------------------------------------------------------

class TestNoForbiddenImports:
    def test_no_direct_llm(self):
        import app.modules.product_intelligence.feedback as mod
        source = open(mod.__file__).read()
        lines = [l.strip() for l in source.splitlines() if l.strip().startswith("import") or l.strip().startswith("from")]
        import_text = "\n".join(lines)
        assert "ollama" not in import_text.lower()
        assert "get_llm_service" not in import_text

    def test_no_direct_firecrawl(self):
        import app.modules.product_intelligence.feedback as mod
        source = open(mod.__file__).read()
        lines = [l.strip() for l in source.splitlines() if l.strip().startswith("import") or l.strip().startswith("from")]
        import_text = "\n".join(lines)
        assert "firecrawl" not in import_text.lower()

    def test_no_database(self):
        import app.modules.product_intelligence.feedback as mod
        source = open(mod.__file__).read()
        lines = [l.strip() for l in source.splitlines() if l.strip().startswith("import") or l.strip().startswith("from")]
        import_text = "\n".join(lines)
        assert "supabase" not in import_text.lower()

    def test_no_langgraph(self):
        import app.modules.product_intelligence.feedback as mod
        source = open(mod.__file__).read()
        lines = [l.strip() for l in source.splitlines() if l.strip().startswith("import") or l.strip().startswith("from")]
        import_text = "\n".join(lines)
        assert "langgraph" not in import_text.lower()


# ---------------------------------------------------------------------------
# 39–42. No duplicate logic
# ---------------------------------------------------------------------------

class TestNoDuplicateLogic:
    def test_no_extraction_function(self):
        import app.modules.product_intelligence.feedback as mod
        source = open(mod.__file__).read()
        assert "def extract" not in source

    def test_no_gap_detection_function(self):
        import app.modules.product_intelligence.feedback as mod
        source = open(mod.__file__).read()
        # Should call detect_attribute_gaps, not implement its own
        assert "def detect" not in source

    def test_no_discovery_function(self):
        import app.modules.product_intelligence.feedback as mod
        source = open(mod.__file__).read()
        assert "def search" not in source
        assert "def discover" not in source

    def test_no_reanalysis_function(self):
        import app.modules.product_intelligence.feedback as mod
        source = open(mod.__file__).read()
        assert "def reanalyze" not in source
        assert "def re_analysis" not in source


# ---------------------------------------------------------------------------
# 43. Provenance preservation
# ---------------------------------------------------------------------------

class TestProvenancePreservation:
    @pytest.mark.asyncio
    async def test_intelligence_result_has_provenance(self):
        attr = _attr("weight")
        attr.search_provenance = {"query": "widget weight"}
        attr.metadata = {"targeted_gap_attribute": "weight"}
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result(_intelligence([attr]))
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.return_value = _gap_result()
                result = await run_product_intelligence_feedback(
                    _product(), expected_attributes=_expected(),
                )
                final_attr = result.final_intelligence.normalized_attributes[0]
                assert final_attr.search_provenance == {"query": "widget weight"}
                assert final_attr.metadata.get("targeted_gap_attribute") == "weight"


# ---------------------------------------------------------------------------
# 44. Targeted gap provenance
# ---------------------------------------------------------------------------

class TestTargetedGapProvenance:
    @pytest.mark.asyncio
    async def test_round_preserves_targeted_metadata(self):
        gap = _gap("weight")
        attr = _attr("weight")
        attr.metadata = {"targeted_gap_attribute": "weight"}
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.side_effect = [_gap_result([gap]), _gap_result([])]
                with patch(PATCH_DISCOVERY, new_callable=AsyncMock) as mock_disc:
                    mock_disc.return_value = _discovery_result()
                    with patch(PATCH_REANALYSIS, new_callable=AsyncMock) as mock_rea:
                        mock_rea.return_value = _reanalysis_result(
                            additional=_intelligence([attr]),
                            addressed=["weight"],
                        )
                        result = await run_product_intelligence_feedback(
                            _product(), expected_attributes=_expected(),
                        )
                        r1 = result.rounds[0]
                        assert r1.targeted_reanalysis is not None


# ---------------------------------------------------------------------------
# 45. No unnecessary second round
# ---------------------------------------------------------------------------

class TestNoUnnecessaryRound:
    @pytest.mark.asyncio
    async def test_no_second_round_when_no_gaps(self):
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.return_value = _gap_result([])
                result = await run_product_intelligence_feedback(
                    _product(), expected_attributes=_expected(), max_rounds=3,
                )
                assert result.total_rounds == 0


# ---------------------------------------------------------------------------
# 46. Progress-based continuation
# ---------------------------------------------------------------------------

class TestProgressBasedContinuation:
    @pytest.mark.asyncio
    async def test_continues_while_progressing(self):
        gap1 = _gap("weight")
        gap2 = _gap("color")
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.side_effect = [
                    _gap_result([gap1, gap2]),
                    _gap_result([gap2]),
                    _gap_result([]),
                ]
                with patch(PATCH_DISCOVERY, new_callable=AsyncMock) as mock_disc:
                    mock_disc.return_value = _discovery_result()
                    with patch(PATCH_REANALYSIS, new_callable=AsyncMock) as mock_rea:
                        mock_rea.side_effect = [
                            _reanalysis_result(
                                additional=_intelligence([_attr("weight")]),
                                addressed=["weight"],
                                remaining=["color"],
                            ),
                            _reanalysis_result(
                                additional=_intelligence([_attr("color", "red")]),
                                addressed=["color"],
                            ),
                        ]
                        result = await run_product_intelligence_feedback(
                            _product(), expected_attributes=_expected(), max_rounds=3,
                        )
                        assert result.total_rounds == 2


# ---------------------------------------------------------------------------
# 47. Stop after max rounds
# ---------------------------------------------------------------------------

class TestStopAfterMaxRounds:
    @pytest.mark.asyncio
    async def test_stops_at_max(self):
        gap1 = _gap("weight")
        gap2 = _gap("color")
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.side_effect = [
                    _gap_result([gap1, gap2]),  # initial
                    _gap_result([gap2]),         # round 1: weight addressed
                    _gap_result([gap2]),         # round 2: color still there
                ]
                with patch(PATCH_DISCOVERY, new_callable=AsyncMock) as mock_disc:
                    mock_disc.return_value = _discovery_result()
                    with patch(PATCH_REANALYSIS, new_callable=AsyncMock) as mock_rea:
                        mock_rea.side_effect = [
                            _reanalysis_result(
                                additional=_intelligence([_attr("weight")]),
                                addressed=["weight"],
                                remaining=["color"],
                            ),
                            _reanalysis_result(
                                additional=_intelligence(),
                                remaining=["color"],
                            ),
                        ]
                        result = await run_product_intelligence_feedback(
                            _product(), expected_attributes=_expected(), max_rounds=2,
                        )
                        assert result.total_rounds == 2


# ---------------------------------------------------------------------------
# 48. Optional gaps behavior
# ---------------------------------------------------------------------------

class TestOptionalGapsBehavior:
    @pytest.mark.asyncio
    async def test_optional_gaps_not_actionable(self):
        optional_gap = _gap("color", severity=GapSeverity.OPTIONAL)
        required_gap = _gap("weight", severity=GapSeverity.REQUIRED)
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.side_effect = [
                    _gap_result([optional_gap, required_gap]),
                    _gap_result([optional_gap]),
                ]
                with patch(PATCH_DISCOVERY, new_callable=AsyncMock) as mock_disc:
                    mock_disc.return_value = _discovery_result()
                    with patch(PATCH_REANALYSIS, new_callable=AsyncMock) as mock_rea:
                        mock_rea.return_value = _reanalysis_result(
                            additional=_intelligence([_attr("weight")]),
                            addressed=["weight"],
                        )
                        result = await run_product_intelligence_feedback(
                            _product(), expected_attributes=_expected(),
                        )
                        # Only weight was actionable and addressed
                        assert "weight" in result.gaps_addressed
                        # Optional gaps don't count as actionable, so gaps_initial=1
                        assert result.gaps_initial == 1
                        # Optional gap remains in final_gaps but not in gaps_remaining
                        final_gap_names = [g.attribute_name for g in result.final_gaps.gaps]
                        assert "color" in final_gap_names


# ---------------------------------------------------------------------------
# 49-52. RAG retrieval wiring (feedback/query integration point)
# ---------------------------------------------------------------------------

class TestRetrievalWiring:
    """The feedback loop is the production caller of the existing RAG retrieval."""

    @pytest.mark.asyncio
    async def test_retrieval_invoked_with_services(self):
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.return_value = _gap_result()
                with patch(
                    "app.modules.product_intelligence.feedback._run_retrieval",
                    new_callable=AsyncMock,
                ) as mock_retrieval:
                    mock_retrieval.return_value = {"query": "Acme WA-100", "total_results": 0}
                    result = await run_product_intelligence_feedback(
                        _product(),
                        expected_attributes=_expected(),
                        embedding_service=object(),
                        vector_store=object(),
                    )
                    assert mock_retrieval.await_count == 1
                    assert result.retrieval_result == {
                        "query": "Acme WA-100",
                        "total_results": 0,
                    }

    @pytest.mark.asyncio
    async def test_retrieval_not_invoked_without_services(self):
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.return_value = _gap_result()
                result = await run_product_intelligence_feedback(
                    _product(),
                    expected_attributes=_expected(),
                )
                assert result.retrieval_result is None

    @pytest.mark.asyncio
    async def test_retrieval_result_survives_json_round_trip(self):
        with patch(PATCH_PI, new_callable=AsyncMock) as mock_pi:
            mock_pi.return_value = _pi_result()
            with patch(PATCH_DETECT) as mock_detect:
                mock_detect.return_value = _gap_result()
                with patch(
                    "app.modules.product_intelligence.feedback._run_retrieval",
                    new_callable=AsyncMock,
                ) as mock_retrieval:
                    mock_retrieval.return_value = {
                        "query": "Acme WA-100",
                        "rag_results": [{"chunk_id": "c1", "score": 0.9}],
                    }
                    result = await run_product_intelligence_feedback(
                        _product(),
                        expected_attributes=_expected(),
                        embedding_service=object(),
                        vector_store=object(),
                    )
                    restored = ProductIntelligenceFeedbackResult.model_validate(
                        json.loads(json.dumps(result.model_dump()))
                    )
                    assert restored.retrieval_result["rag_results"][0]["chunk_id"] == "c1"

    @pytest.mark.asyncio
    async def test_run_retrieval_returns_none_without_services(self):
        result = await _run_retrieval(_product())
        assert result is None

    @pytest.mark.asyncio
    async def test_run_retrieval_with_services(self):
        from app.services.embedding.in_memory import InMemoryEmbeddingService
        from app.services.vector.in_memory import InMemoryVectorStore

        embedding = InMemoryEmbeddingService()
        vector_store = InMemoryVectorStore()
        result = await _run_retrieval(
            _product(),
            embedding_service=embedding,
            vector_store=vector_store,
        )
        assert result is not None
        assert result["query"] == "Acme WA-100 Widget A Electronics"
        assert "rag_results" in result
        assert "total_results" in result
