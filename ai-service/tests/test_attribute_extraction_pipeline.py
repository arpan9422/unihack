"""Unit tests for Attribute Intelligence Pipeline.

Tests cover:
- Empty input handling
- Single/multiple evidence items
- Stage invocation and ordering
- Data preservation across stages
- Conflict detection and resolution
- Summary counts
- Error handling
- Deterministic execution
- JSON serialization
- No forbidden imports
"""
import json
import pytest
from typing import List
from unittest.mock import AsyncMock, MagicMock, patch

from app.modules.attribute_extraction.models import (
    AttributeExtractionResult,
    AttributeExtractionStatus,
    EnrichedAttribute,
    EnrichmentStatus,
    ExtractionStatus,
    ExtractedAttribute,
)
from app.modules.attribute_extraction.conflict_detector import (
    AttributeConflict,
    ConflictType,
    ConflictValue,
)
from app.modules.attribute_extraction.resolution import (
    ResolutionResult,
    ResolutionStatus,
)
from app.modules.attribute_extraction.validator import (
    AttributeValidationResult,
    ValidationStatus,
)
from app.modules.attribute_extraction.pipeline import (
    AttributeIntelligenceResult,
    PipelineStatus,
    run_attribute_intelligence,
)
from app.modules.evidence_acquisition.models import (
    EvidenceItem,
    EvidenceItemStatus,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

PATCH_EXTRACT = "app.modules.attribute_extraction.pipeline.extract_attributes_batch"
PATCH_NORMALIZE = "app.modules.attribute_extraction.pipeline.normalize_attributes"
PATCH_ENRICH = "app.modules.attribute_extraction.pipeline.enrich_attributes_batch"
PATCH_VALIDATE = "app.modules.attribute_extraction.pipeline.validate_attributes"
PATCH_DETECT = "app.modules.attribute_extraction.pipeline.detect_attribute_conflicts"
PATCH_RESOLVE = "app.modules.attribute_extraction.pipeline.resolve_conflict"


def _evidence(
    url: str = "https://example.com/product/123",
    markdown: str = "# Widget\n\nWeight: 2.5 kg.",
) -> EvidenceItem:
    return EvidenceItem(
        source_url=url,
        source_type="official",
        markdown=markdown,
        status=EvidenceItemStatus.SUCCESS,
    )


def _attr(
    name: str = "weight",
    value: str = "2.5 kg",
    url: str = "https://example.com/product/123",
    confidence: float = 0.92,
) -> ExtractedAttribute:
    return ExtractedAttribute(
        attribute_name=name,
        value=value,
        normalized_value=value,
        unit="kg",
        confidence=confidence,
        status=ExtractionStatus.EXTRACTED,
        evidence_source_url=url,
        supporting_text="The product weighs 2.5 kg",
        search_provenance={},
        metadata={},
    )


def _extraction_result(
    attributes: List[ExtractedAttribute],
    status: AttributeExtractionStatus = AttributeExtractionStatus.COMPLETED,
) -> AttributeExtractionResult:
    return AttributeExtractionResult(
        status=status,
        attributes=attributes,
        total_attributes=len(attributes),
        extracted_count=len(attributes),
        uncertain_count=0,
        failed_count=0,
    )


def _enriched(attr: ExtractedAttribute) -> EnrichedAttribute:
    return EnrichedAttribute(
        original=attr,
        enrichment_status=EnrichmentStatus.NOT_ENRICHED,
    )


def _validation_result(
    attr: ExtractedAttribute,
    is_valid: bool = True,
) -> AttributeValidationResult:
    return AttributeValidationResult(
        attribute=attr,
        is_valid=is_valid,
        validation_status=ValidationStatus.VALID if is_valid else ValidationStatus.INVALID,
        errors=[] if is_valid else ["error"],
        warnings=[],
    )


def _conflict(
    name: str = "weight",
    values: List[ConflictValue] = None,
) -> AttributeConflict:
    if values is None:
        values = [
            ConflictValue(
                value="2.1 kg",
                normalized_value="2.1 kg",
                evidence_source_url="https://a.com",
                confidence=0.85,
                supporting_text="text a",
                source_type="official",
                search_provenance={},
                metadata={},
            ),
            ConflictValue(
                value="2.3 kg",
                normalized_value="2.3 kg",
                evidence_source_url="https://b.com",
                confidence=0.92,
                supporting_text="text b",
                source_type="forum",
                search_provenance={},
                metadata={},
            ),
        ]
    return AttributeConflict(
        attribute_name=name,
        values=values,
        conflict_type=ConflictType.CONFLICT,
    )


def _resolution(
    name: str = "weight",
    resolved: bool = True,
) -> ResolutionResult:
    conflict = _conflict(name)
    if resolved:
        return ResolutionResult(
            attribute_name=name,
            status=ResolutionStatus.RESOLVED,
            conflict=conflict,
            reason="Resolved by source priority",
        )
    return ResolutionResult(
        attribute_name=name,
        status=ResolutionStatus.UNRESOLVED,
        conflict=conflict,
        reason="Tie on highest priority",
    )


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_empty_evidence():
    """Empty evidence returns valid empty result."""
    result = await run_attribute_intelligence([])

    assert result.status == PipelineStatus.COMPLETED
    assert result.attributes == []
    assert result.normalized_attributes == []
    assert result.enriched_attributes == []
    assert result.validation_results == []
    assert result.conflicts == []
    assert result.resolutions == []
    assert result.total_attributes == 0
    assert result.error is None


@pytest.mark.asyncio
async def test_single_evidence_item():
    """Single evidence item is processed correctly."""
    evidence = [_evidence()]
    attrs = [_attr()]

    with patch(PATCH_EXTRACT, new_callable=AsyncMock) as mock_extract, \
         patch(PATCH_NORMALIZE) as mock_normalize, \
         patch(PATCH_ENRICH, new_callable=AsyncMock) as mock_enrich, \
         patch(PATCH_VALIDATE) as mock_validate, \
         patch(PATCH_DETECT) as mock_detect, \
         patch(PATCH_RESOLVE) as mock_resolve:

        mock_extract.return_value = _extraction_result(attrs)
        mock_normalize.return_value = attrs
        mock_enrich.return_value = [_enriched(attrs[0])]
        mock_validate.return_value = [_validation_result(attrs[0])]
        mock_detect.return_value = []
        mock_resolve.return_value = _resolution()

        result = await run_attribute_intelligence(evidence)

    assert result.status == PipelineStatus.COMPLETED
    assert result.total_attributes == 1


@pytest.mark.asyncio
async def test_multiple_evidence_items():
    """Multiple evidence items are processed."""
    evidence = [_evidence(url=f"https://example.com/{i}") for i in range(3)]
    attrs = [_attr(url=f"https://example.com/{i}") for i in range(3)]

    with patch(PATCH_EXTRACT, new_callable=AsyncMock) as mock_extract, \
         patch(PATCH_NORMALIZE) as mock_normalize, \
         patch(PATCH_ENRICH, new_callable=AsyncMock) as mock_enrich, \
         patch(PATCH_VALIDATE) as mock_validate, \
         patch(PATCH_DETECT) as mock_detect:

        mock_extract.return_value = _extraction_result(attrs)
        mock_normalize.return_value = attrs
        mock_enrich.return_value = [_enriched(a) for a in attrs]
        mock_validate.return_value = [_validation_result(a) for a in attrs]
        mock_detect.return_value = []

        result = await run_attribute_intelligence(evidence)

    assert result.total_attributes == 3
    assert len(result.normalized_attributes) == 3
    assert len(result.enriched_attributes) == 3
    assert len(result.validation_results) == 3


@pytest.mark.asyncio
async def test_extraction_called_once():
    """extract_attributes_batch is called exactly once."""
    evidence = [_evidence()]

    with patch(PATCH_EXTRACT, new_callable=AsyncMock) as mock_extract, \
         patch(PATCH_NORMALIZE) as mock_normalize, \
         patch(PATCH_ENRICH, new_callable=AsyncMock) as mock_enrich, \
         patch(PATCH_VALIDATE) as mock_validate, \
         patch(PATCH_DETECT) as mock_detect:

        mock_extract.return_value = _extraction_result([])
        mock_normalize.return_value = []
        mock_enrich.return_value = []
        mock_validate.return_value = []
        mock_detect.return_value = []

        await run_attribute_intelligence(evidence)

    mock_extract.assert_called_once_with(evidence)


@pytest.mark.asyncio
async def test_normalization_called():
    """normalize_attributes is called with extracted attributes."""
    evidence = [_evidence()]
    attrs = [_attr()]

    with patch(PATCH_EXTRACT, new_callable=AsyncMock) as mock_extract, \
         patch(PATCH_NORMALIZE) as mock_normalize, \
         patch(PATCH_ENRICH, new_callable=AsyncMock) as mock_enrich, \
         patch(PATCH_VALIDATE) as mock_validate, \
         patch(PATCH_DETECT) as mock_detect:

        mock_extract.return_value = _extraction_result(attrs)
        mock_normalize.return_value = attrs
        mock_enrich.return_value = []
        mock_validate.return_value = []
        mock_detect.return_value = []

        await run_attribute_intelligence(evidence)

    mock_normalize.assert_called_once_with(attrs)


@pytest.mark.asyncio
async def test_enrichment_called():
    """enrich_attributes_batch is called with normalized attributes."""
    evidence = [_evidence()]
    attrs = [_attr()]

    with patch(PATCH_EXTRACT, new_callable=AsyncMock) as mock_extract, \
         patch(PATCH_NORMALIZE) as mock_normalize, \
         patch(PATCH_ENRICH, new_callable=AsyncMock) as mock_enrich, \
         patch(PATCH_VALIDATE) as mock_validate, \
         patch(PATCH_DETECT) as mock_detect:

        mock_extract.return_value = _extraction_result(attrs)
        mock_normalize.return_value = attrs
        mock_enrich.return_value = []
        mock_validate.return_value = []
        mock_detect.return_value = []

        await run_attribute_intelligence(evidence)

    mock_enrich.assert_called_once_with(attrs, evidence, model=None)


@pytest.mark.asyncio
async def test_validation_called():
    """validate_attributes is called with normalized attributes."""
    evidence = [_evidence()]
    attrs = [_attr()]

    with patch(PATCH_EXTRACT, new_callable=AsyncMock) as mock_extract, \
         patch(PATCH_NORMALIZE) as mock_normalize, \
         patch(PATCH_ENRICH, new_callable=AsyncMock) as mock_enrich, \
         patch(PATCH_VALIDATE) as mock_validate, \
         patch(PATCH_DETECT) as mock_detect:

        mock_extract.return_value = _extraction_result(attrs)
        mock_normalize.return_value = attrs
        mock_enrich.return_value = []
        mock_validate.return_value = []
        mock_detect.return_value = []

        await run_attribute_intelligence(evidence)

    mock_validate.assert_called_once_with(attrs, evidence)


@pytest.mark.asyncio
async def test_conflict_detection_called():
    """detect_attribute_conflicts is called with normalized attributes."""
    evidence = [_evidence()]
    attrs = [_attr()]

    with patch(PATCH_EXTRACT, new_callable=AsyncMock) as mock_extract, \
         patch(PATCH_NORMALIZE) as mock_normalize, \
         patch(PATCH_ENRICH, new_callable=AsyncMock) as mock_enrich, \
         patch(PATCH_VALIDATE) as mock_validate, \
         patch(PATCH_DETECT) as mock_detect:

        mock_extract.return_value = _extraction_result(attrs)
        mock_normalize.return_value = attrs
        mock_enrich.return_value = []
        mock_validate.return_value = []
        mock_detect.return_value = []

        await run_attribute_intelligence(evidence)

    mock_detect.assert_called_once_with(attrs)


@pytest.mark.asyncio
async def test_resolver_called_per_conflict():
    """resolve_conflict is called once per detected conflict."""
    evidence = [_evidence()]
    attrs = [_attr()]
    c1 = _conflict("weight")
    c2 = _conflict("length")
    r1 = _resolution("weight")
    r2 = _resolution("length", resolved=False)

    with patch(PATCH_EXTRACT, new_callable=AsyncMock) as mock_extract, \
         patch(PATCH_NORMALIZE) as mock_normalize, \
         patch(PATCH_ENRICH, new_callable=AsyncMock) as mock_enrich, \
         patch(PATCH_VALIDATE) as mock_validate, \
         patch(PATCH_DETECT) as mock_detect, \
         patch(PATCH_RESOLVE) as mock_resolve:

        mock_extract.return_value = _extraction_result(attrs)
        mock_normalize.return_value = attrs
        mock_enrich.return_value = []
        mock_validate.return_value = []
        mock_detect.return_value = [c1, c2]
        mock_resolve.side_effect = [r1, r2]

        result = await run_attribute_intelligence(evidence)

    assert mock_resolve.call_count == 2
    assert len(result.resolutions) == 2
    assert result.conflict_count == 2
    assert result.resolved_conflict_count == 1
    assert result.unresolved_conflict_count == 1


@pytest.mark.asyncio
async def test_stage_ordering():
    """Stages execute in the correct order."""
    evidence = [_evidence()]
    attrs = [_attr()]
    call_order = []

    def track_extract(e):
        call_order.append("extract")
        return _extraction_result(attrs)

    def track_normalize(a):
        call_order.append("normalize")
        return a

    def track_enrich(a, e, model=None):
        call_order.append("enrich")
        return []

    def track_validate(a, e=None):
        call_order.append("validate")
        return []

    def track_detect(a):
        call_order.append("detect")
        return []

    with patch(PATCH_EXTRACT, side_effect=track_extract), \
         patch(PATCH_NORMALIZE, side_effect=track_normalize), \
         patch(PATCH_ENRICH, side_effect=track_enrich), \
         patch(PATCH_VALIDATE, side_effect=track_validate), \
         patch(PATCH_DETECT, side_effect=track_detect):

        await run_attribute_intelligence(evidence)

    assert call_order == ["extract", "normalize", "enrich", "validate", "detect"]


@pytest.mark.asyncio
async def test_attributes_preserved():
    """Extracted attributes are preserved in the result."""
    evidence = [_evidence()]
    attrs = [_attr()]

    with patch(PATCH_EXTRACT, new_callable=AsyncMock) as mock_extract, \
         patch(PATCH_NORMALIZE) as mock_normalize, \
         patch(PATCH_ENRICH, new_callable=AsyncMock) as mock_enrich, \
         patch(PATCH_VALIDATE) as mock_validate, \
         patch(PATCH_DETECT) as mock_detect:

        mock_extract.return_value = _extraction_result(attrs)
        mock_normalize.return_value = attrs
        mock_enrich.return_value = [_enriched(attrs[0])]
        mock_validate.return_value = [_validation_result(attrs[0])]
        mock_detect.return_value = []

        result = await run_attribute_intelligence(evidence)

    assert result.attributes[0].attribute_name == "weight"
    assert result.attributes[0].value == "2.5 kg"


@pytest.mark.asyncio
async def test_enriched_attributes_preserved():
    """Enriched attributes are preserved in the result."""
    evidence = [_evidence()]
    attrs = [_attr()]

    with patch(PATCH_EXTRACT, new_callable=AsyncMock) as mock_extract, \
         patch(PATCH_NORMALIZE) as mock_normalize, \
         patch(PATCH_ENRICH, new_callable=AsyncMock) as mock_enrich, \
         patch(PATCH_VALIDATE) as mock_validate, \
         patch(PATCH_DETECT) as mock_detect:

        mock_extract.return_value = _extraction_result(attrs)
        mock_normalize.return_value = attrs
        mock_enrich.return_value = [_enriched(attrs[0])]
        mock_validate.return_value = [_validation_result(attrs[0])]
        mock_detect.return_value = []

        result = await run_attribute_intelligence(evidence)

    assert len(result.enriched_attributes) == 1
    assert result.enriched_attributes[0].original.attribute_name == "weight"


@pytest.mark.asyncio
async def test_validation_results_preserved():
    """Validation results are preserved in the result."""
    evidence = [_evidence()]
    attrs = [_attr()]

    with patch(PATCH_EXTRACT, new_callable=AsyncMock) as mock_extract, \
         patch(PATCH_NORMALIZE) as mock_normalize, \
         patch(PATCH_ENRICH, new_callable=AsyncMock) as mock_enrich, \
         patch(PATCH_VALIDATE) as mock_validate, \
         patch(PATCH_DETECT) as mock_detect:

        mock_extract.return_value = _extraction_result(attrs)
        mock_normalize.return_value = attrs
        mock_enrich.return_value = []
        mock_validate.return_value = [_validation_result(attrs[0])]
        mock_detect.return_value = []

        result = await run_attribute_intelligence(evidence)

    assert len(result.validation_results) == 1


@pytest.mark.asyncio
async def test_conflicts_preserved():
    """Detected conflicts are preserved in the result."""
    evidence = [_evidence()]
    attrs = [_attr()]
    c = _conflict()

    with patch(PATCH_EXTRACT, new_callable=AsyncMock) as mock_extract, \
         patch(PATCH_NORMALIZE) as mock_normalize, \
         patch(PATCH_ENRICH, new_callable=AsyncMock) as mock_enrich, \
         patch(PATCH_VALIDATE) as mock_validate, \
         patch(PATCH_DETECT) as mock_detect, \
         patch(PATCH_RESOLVE) as mock_resolve:

        mock_extract.return_value = _extraction_result(attrs)
        mock_normalize.return_value = attrs
        mock_enrich.return_value = []
        mock_validate.return_value = []
        mock_detect.return_value = [c]
        mock_resolve.return_value = _resolution()

        result = await run_attribute_intelligence(evidence)

    assert len(result.conflicts) == 1
    assert result.conflicts[0].attribute_name == "weight"


@pytest.mark.asyncio
async def test_resolutions_preserved():
    """Resolution results are preserved in the result."""
    evidence = [_evidence()]
    attrs = [_attr()]
    c = _conflict()
    r = _resolution()

    with patch(PATCH_EXTRACT, new_callable=AsyncMock) as mock_extract, \
         patch(PATCH_NORMALIZE) as mock_normalize, \
         patch(PATCH_ENRICH, new_callable=AsyncMock) as mock_enrich, \
         patch(PATCH_VALIDATE) as mock_validate, \
         patch(PATCH_DETECT) as mock_detect, \
         patch(PATCH_RESOLVE) as mock_resolve:

        mock_extract.return_value = _extraction_result(attrs)
        mock_normalize.return_value = attrs
        mock_enrich.return_value = []
        mock_validate.return_value = []
        mock_detect.return_value = [c]
        mock_resolve.return_value = r

        result = await run_attribute_intelligence(evidence)

    assert len(result.resolutions) == 1
    assert result.resolutions[0].status == ResolutionStatus.RESOLVED


@pytest.mark.asyncio
async def test_resolved_conflict_count():
    """Resolved conflict count is computed correctly."""
    evidence = [_evidence()]
    attrs = [_attr()]

    with patch(PATCH_EXTRACT, new_callable=AsyncMock) as mock_extract, \
         patch(PATCH_NORMALIZE) as mock_normalize, \
         patch(PATCH_ENRICH, new_callable=AsyncMock) as mock_enrich, \
         patch(PATCH_VALIDATE) as mock_validate, \
         patch(PATCH_DETECT) as mock_detect, \
         patch(PATCH_RESOLVE) as mock_resolve:

        mock_extract.return_value = _extraction_result(attrs)
        mock_normalize.return_value = attrs
        mock_enrich.return_value = []
        mock_validate.return_value = []
        mock_detect.return_value = [_conflict("a"), _conflict("b")]
        mock_resolve.side_effect = [
            _resolution("a", resolved=True),
            _resolution("b", resolved=False),
        ]

        result = await run_attribute_intelligence(evidence)

    assert result.resolved_conflict_count == 1
    assert result.unresolved_conflict_count == 1


@pytest.mark.asyncio
async def test_valid_invalid_counts():
    """Valid/invalid counts are computed correctly."""
    evidence = [_evidence()]
    attrs = [_attr()]

    with patch(PATCH_EXTRACT, new_callable=AsyncMock) as mock_extract, \
         patch(PATCH_NORMALIZE) as mock_normalize, \
         patch(PATCH_ENRICH, new_callable=AsyncMock) as mock_enrich, \
         patch(PATCH_VALIDATE) as mock_validate, \
         patch(PATCH_DETECT) as mock_detect:

        mock_extract.return_value = _extraction_result(attrs)
        mock_normalize.return_value = attrs
        mock_enrich.return_value = []
        mock_validate.return_value = [
            _validation_result(attrs[0], is_valid=True),
        ]
        mock_detect.return_value = []

        result = await run_attribute_intelligence(evidence)

    assert result.valid_attributes == 1
    assert result.invalid_attributes == 0


@pytest.mark.asyncio
async def test_completed_status():
    """Completed extraction yields COMPLETED pipeline status."""
    evidence = [_evidence()]

    with patch(PATCH_EXTRACT, new_callable=AsyncMock) as mock_extract, \
         patch(PATCH_NORMALIZE) as mock_normalize, \
         patch(PATCH_ENRICH, new_callable=AsyncMock) as mock_enrich, \
         patch(PATCH_VALIDATE) as mock_validate, \
         patch(PATCH_DETECT) as mock_detect:

        mock_extract.return_value = _extraction_result(
            [], status=AttributeExtractionStatus.COMPLETED
        )
        mock_normalize.return_value = []
        mock_enrich.return_value = []
        mock_validate.return_value = []
        mock_detect.return_value = []

        result = await run_attribute_intelligence(evidence)

    assert result.status == PipelineStatus.COMPLETED


@pytest.mark.asyncio
async def test_partial_status():
    """Partial extraction yields PARTIAL pipeline status."""
    evidence = [_evidence()]

    with patch(PATCH_EXTRACT, new_callable=AsyncMock) as mock_extract, \
         patch(PATCH_NORMALIZE) as mock_normalize, \
         patch(PATCH_ENRICH, new_callable=AsyncMock) as mock_enrich, \
         patch(PATCH_VALIDATE) as mock_validate, \
         patch(PATCH_DETECT) as mock_detect:

        mock_extract.return_value = _extraction_result(
            [], status=AttributeExtractionStatus.PARTIAL
        )
        mock_normalize.return_value = []
        mock_enrich.return_value = []
        mock_validate.return_value = []
        mock_detect.return_value = []

        result = await run_attribute_intelligence(evidence)

    assert result.status == PipelineStatus.PARTIAL


@pytest.mark.asyncio
async def test_failure_status():
    """Failed extraction yields FAILED pipeline status."""
    evidence = [_evidence()]

    with patch(PATCH_EXTRACT, new_callable=AsyncMock) as mock_extract, \
         patch(PATCH_NORMALIZE) as mock_normalize, \
         patch(PATCH_ENRICH, new_callable=AsyncMock) as mock_enrich, \
         patch(PATCH_VALIDATE) as mock_validate, \
         patch(PATCH_DETECT) as mock_detect:

        mock_extract.return_value = _extraction_result(
            [], status=AttributeExtractionStatus.FAILED
        )
        mock_normalize.return_value = []
        mock_enrich.return_value = []
        mock_validate.return_value = []
        mock_detect.return_value = []

        result = await run_attribute_intelligence(evidence)

    assert result.status == PipelineStatus.FAILED


@pytest.mark.asyncio
async def test_no_fabrication_after_failure():
    """No fabricated results after extraction failure."""
    evidence = [_evidence()]

    with patch(PATCH_EXTRACT, new_callable=AsyncMock) as mock_extract:
        mock_extract.side_effect = RuntimeError("LLM unavailable")

        result = await run_attribute_intelligence(evidence)

    assert result.status == PipelineStatus.FAILED
    assert "LLM unavailable" in result.error
    assert result.attributes == []
    assert result.conflicts == []


@pytest.mark.asyncio
async def test_deterministic_execution():
    """Same inputs produce identical results."""
    evidence = [_evidence()]
    attrs = [_attr()]

    async def run_once():
        with patch(PATCH_EXTRACT, new_callable=AsyncMock) as mock_extract, \
             patch(PATCH_NORMALIZE) as mock_normalize, \
             patch(PATCH_ENRICH, new_callable=AsyncMock) as mock_enrich, \
             patch(PATCH_VALIDATE) as mock_validate, \
             patch(PATCH_DETECT) as mock_detect:

            mock_extract.return_value = _extraction_result(attrs)
            mock_normalize.return_value = attrs
            mock_enrich.return_value = [_enriched(attrs[0])]
            mock_validate.return_value = [_validation_result(attrs[0])]
            mock_detect.return_value = []

            return await run_attribute_intelligence(evidence)

    r1 = await run_once()
    r2 = await run_once()

    assert r1.status == r2.status
    assert r1.total_attributes == r2.total_attributes
    assert r1.conflict_count == r2.conflict_count


@pytest.mark.asyncio
async def test_json_serializable():
    """AttributeIntelligenceResult is JSON-serializable."""
    evidence = [_evidence()]
    attrs = [_attr()]

    with patch(PATCH_EXTRACT, new_callable=AsyncMock) as mock_extract, \
         patch(PATCH_NORMALIZE) as mock_normalize, \
         patch(PATCH_ENRICH, new_callable=AsyncMock) as mock_enrich, \
         patch(PATCH_VALIDATE) as mock_validate, \
         patch(PATCH_DETECT) as mock_detect:

        mock_extract.return_value = _extraction_result(attrs)
        mock_normalize.return_value = attrs
        mock_enrich.return_value = [_enriched(attrs[0])]
        mock_validate.return_value = [_validation_result(attrs[0])]
        mock_detect.return_value = []

        result = await run_attribute_intelligence(evidence)

    serialized = json.dumps(result.model_dump(), default=str)
    deserialized = json.loads(serialized)
    assert deserialized["status"] == "completed"
    assert deserialized["total_attributes"] == 1


@pytest.mark.asyncio
async def test_json_round_trip():
    """AttributeIntelligenceResult survives JSON round-trip."""
    evidence = [_evidence()]

    with patch(PATCH_EXTRACT, new_callable=AsyncMock) as mock_extract, \
         patch(PATCH_NORMALIZE) as mock_normalize, \
         patch(PATCH_ENRICH, new_callable=AsyncMock) as mock_enrich, \
         patch(PATCH_VALIDATE) as mock_validate, \
         patch(PATCH_DETECT) as mock_detect:

        mock_extract.return_value = _extraction_result([])
        mock_normalize.return_value = []
        mock_enrich.return_value = []
        mock_validate.return_value = []
        mock_detect.return_value = []

        result = await run_attribute_intelligence(evidence)

    serialized = json.dumps(result.model_dump(), default=str)
    deserialized = json.loads(serialized)
    restored = AttributeIntelligenceResult.model_validate(deserialized)
    assert restored.status == PipelineStatus.COMPLETED
    assert restored.total_attributes == 0


@pytest.mark.asyncio
async def test_no_duplicate_attributes():
    """Pipeline does not introduce duplicate attributes."""
    evidence = [_evidence()]
    attrs = [_attr()]

    with patch(PATCH_EXTRACT, new_callable=AsyncMock) as mock_extract, \
         patch(PATCH_NORMALIZE) as mock_normalize, \
         patch(PATCH_ENRICH, new_callable=AsyncMock) as mock_enrich, \
         patch(PATCH_VALIDATE) as mock_validate, \
         patch(PATCH_DETECT) as mock_detect:

        mock_extract.return_value = _extraction_result(attrs)
        mock_normalize.return_value = attrs
        mock_enrich.return_value = [_enriched(attrs[0])]
        mock_validate.return_value = [_validation_result(attrs[0])]
        mock_detect.return_value = []

        result = await run_attribute_intelligence(evidence)

    assert len(result.attributes) == 1
    assert len(result.normalized_attributes) == 1
    assert len(result.enriched_attributes) == 1


@pytest.mark.asyncio
async def test_conflicting_values_preserved():
    """Conflicting values are preserved through resolution."""
    evidence = [_evidence()]
    attrs = [_attr()]
    c = _conflict()

    with patch(PATCH_EXTRACT, new_callable=AsyncMock) as mock_extract, \
         patch(PATCH_NORMALIZE) as mock_normalize, \
         patch(PATCH_ENRICH, new_callable=AsyncMock) as mock_enrich, \
         patch(PATCH_VALIDATE) as mock_validate, \
         patch(PATCH_DETECT) as mock_detect, \
         patch(PATCH_RESOLVE) as mock_resolve:

        mock_extract.return_value = _extraction_result(attrs)
        mock_normalize.return_value = attrs
        mock_enrich.return_value = []
        mock_validate.return_value = []
        mock_detect.return_value = [c]
        mock_resolve.return_value = _resolution()

        result = await run_attribute_intelligence(evidence)

    assert len(result.conflicts[0].values) == 2
    assert result.conflicts[0].values[0].value == "2.1 kg"
    assert result.conflicts[0].values[1].value == "2.3 kg"


@pytest.mark.asyncio
async def test_unresolved_conflicts_preserved():
    """Unresolved conflicts are preserved."""
    evidence = [_evidence()]
    attrs = [_attr()]
    c = _conflict()

    with patch(PATCH_EXTRACT, new_callable=AsyncMock) as mock_extract, \
         patch(PATCH_NORMALIZE) as mock_normalize, \
         patch(PATCH_ENRICH, new_callable=AsyncMock) as mock_enrich, \
         patch(PATCH_VALIDATE) as mock_validate, \
         patch(PATCH_DETECT) as mock_detect, \
         patch(PATCH_RESOLVE) as mock_resolve:

        mock_extract.return_value = _extraction_result(attrs)
        mock_normalize.return_value = attrs
        mock_enrich.return_value = []
        mock_validate.return_value = []
        mock_detect.return_value = [c]
        mock_resolve.return_value = _resolution(resolved=False)

        result = await run_attribute_intelligence(evidence)

    assert result.resolutions[0].status == ResolutionStatus.UNRESOLVED
    assert result.resolutions[0].resolved_attribute is None
    assert result.unresolved_conflict_count == 1


@pytest.mark.asyncio
async def test_model_parameter_passed_through():
    """Model parameter is passed through to enrichment."""
    evidence = [_evidence()]
    attrs = [_attr()]

    with patch(PATCH_EXTRACT, new_callable=AsyncMock) as mock_extract, \
         patch(PATCH_NORMALIZE) as mock_normalize, \
         patch(PATCH_ENRICH, new_callable=AsyncMock) as mock_enrich, \
         patch(PATCH_VALIDATE) as mock_validate, \
         patch(PATCH_DETECT) as mock_detect:

        mock_extract.return_value = _extraction_result(attrs)
        mock_normalize.return_value = attrs
        mock_enrich.return_value = []
        mock_validate.return_value = []
        mock_detect.return_value = []

        await run_attribute_intelligence(evidence, model="custom-model")

    mock_enrich.assert_called_once_with(attrs, evidence, model="custom-model")


# --- no forbidden imports ---


def test_pipeline_no_ollama():
    """pipeline.py does not import Ollama."""
    import app.modules.attribute_extraction.pipeline as mod
    import ast

    source = mod.__spec__.origin
    with open(source) as f:
        tree = ast.parse(f.read())

    imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imports.append(node.module)

    assert "ollama" not in imports


def test_pipeline_no_firecrawl():
    """pipeline.py does not import Firecrawl."""
    import app.modules.attribute_extraction.pipeline as mod
    import ast

    source = mod.__spec__.origin
    with open(source) as f:
        tree = ast.parse(f.read())

    imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imports.append(node.module)

    assert not any("firecrawl" in i.lower() for i in imports)


def test_pipeline_no_database():
    """pipeline.py does not import database drivers."""
    import app.modules.attribute_extraction.pipeline as mod
    import ast

    source = mod.__spec__.origin
    with open(source) as f:
        tree = ast.parse(f.read())

    imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imports.append(node.module)

    assert not any("supabase" in i.lower() for i in imports)
    assert not any("neo4j" in i.lower() for i in imports)


def test_pipeline_no_langgraph():
    """pipeline.py does not import LangGraph."""
    import app.modules.attribute_extraction.pipeline as mod
    import ast

    source = mod.__spec__.origin
    with open(source) as f:
        tree = ast.parse(f.read())

    imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imports.append(node.module)

    assert not any("langgraph" in i.lower() for i in imports)


def test_pipeline_no_network():
    """pipeline.py does not import HTTP/network clients."""
    import app.modules.attribute_extraction.pipeline as mod
    import ast

    source = mod.__spec__.origin
    with open(source) as f:
        tree = ast.parse(f.read())

    imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imports.append(node.module)

    assert not any("httpx" in i.lower() for i in imports)
    assert not any("aiohttp" in i.lower() for i in imports)
    assert not any("requests" in i.lower() for i in imports)


def test_pipeline_no_new_retry():
    """pipeline.py does not implement retry logic."""
    import app.modules.attribute_extraction.pipeline as mod

    source = mod.__spec__.origin
    with open(source) as f:
        source_code = f.read()

    assert "retry" not in source_code.lower()
    assert "tenacity" not in source_code.lower()


def test_pipeline_no_new_resolution():
    """pipeline.py does not implement new resolution strategy."""
    import app.modules.attribute_extraction.pipeline as mod
    import ast

    source = mod.__spec__.origin
    with open(source) as f:
        tree = ast.parse(f.read())

    imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imports.append(node.module)

    # Should use resolver module, not implement its own logic
    assert "app.modules.attribute_extraction.resolver" in imports
    assert "app.modules.attribute_extraction.conflict_detector" in imports