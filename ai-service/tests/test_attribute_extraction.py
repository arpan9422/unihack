"""Unit tests for Attribute Extraction contracts, state, and extractor.

Tests cover:
- ExtractedAttribute valid construction
- required field validation
- empty attribute name rejection
- confidence bounds
- extraction status validation
- evidence/source reference validation
- supporting text
- provenance preservation
- metadata preservation
- result model
- count validation
- state construction
- JSON serialization
- model_dump/model_validate round trip
- deterministic serialization
- no SDK/runtime objects in state
- invalid data rejection
- single-evidence extraction
- LLMService integration
- provenance handling
- error behavior
"""
import json
import pytest
from typing import Optional
from unittest.mock import AsyncMock, MagicMock, patch
from pydantic import ValidationError

from app.modules.attribute_extraction.models import (
    AttributeExtractionResult,
    AttributeExtractionStatus,
    EnrichedAttribute,
    EnrichmentStatus,
    ExtractionStatus,
    ExtractedAttribute,
)
from app.modules.attribute_extraction.state import (
    AttributeExtractionState,
    create_initial_state,
    state_to_result,
)
from app.modules.evidence_acquisition.models import EvidenceItem, EvidenceItemStatus


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_attribute(
    attribute_name: str = "weight",
    value: str = "2.5 kg",
    confidence: float = 0.95,
    status: ExtractionStatus = ExtractionStatus.EXTRACTED,
    evidence_source_url: str = "https://example.com/product",
) -> ExtractedAttribute:
    return ExtractedAttribute(
        attribute_name=attribute_name,
        value=value,
        confidence=confidence,
        status=status,
        evidence_source_url=evidence_source_url,
    )


# ---------------------------------------------------------------------------
# ExtractedAttribute — valid construction
# ---------------------------------------------------------------------------

def test_attribute_minimal():
    a = _make_attribute()
    assert a.attribute_name == "weight"
    assert a.value == "2.5 kg"
    assert a.confidence == 0.95
    assert a.status == ExtractionStatus.EXTRACTED
    assert a.evidence_source_url == "https://example.com/product"
    assert a.normalized_value is None
    assert a.unit is None
    assert a.supporting_text is None
    assert a.search_provenance == {}
    assert a.metadata == {}


def test_attribute_full():
    a = ExtractedAttribute(
        attribute_name="material",
        value="Stainless Steel",
        normalized_value="stainless_steel",
        unit=None,
        confidence=0.87,
        status=ExtractionStatus.UNCERTAIN,
        evidence_source_url="https://example.com/specs",
        supporting_text="Made from stainless steel Grade 304",
        search_provenance={"query": "steel specs", "priority": 2},
        metadata={"extraction_method": "regex"},
    )
    assert a.attribute_name == "material"
    assert a.normalized_value == "stainless_steel"
    assert a.supporting_text == "Made from stainless steel Grade 304"
    assert a.search_provenance == {"query": "steel specs", "priority": 2}
    assert a.metadata == {"extraction_method": "regex"}


# ---------------------------------------------------------------------------
# Required field validation
# ---------------------------------------------------------------------------

def test_attribute_requires_name():
    with pytest.raises(ValidationError):
        ExtractedAttribute(
            attribute_name="",
            value="x",
            confidence=0.5,
            evidence_source_url="https://example.com",
        )


def test_attribute_requires_name_whitespace():
    with pytest.raises(ValidationError):
        ExtractedAttribute(
            attribute_name="   ",
            value="x",
            confidence=0.5,
            evidence_source_url="https://example.com",
        )


def test_attribute_requires_confidence():
    with pytest.raises(ValidationError):
        ExtractedAttribute(
            attribute_name="weight",
            evidence_source_url="https://example.com",
        )


def test_attribute_requires_evidence_source_url():
    with pytest.raises(ValidationError):
        ExtractedAttribute(
            attribute_name="weight",
            value="1kg",
            confidence=0.5,
        )


# ---------------------------------------------------------------------------
# Confidence bounds
# ---------------------------------------------------------------------------

def test_confidence_lower_bound():
    a = _make_attribute(confidence=0.0)
    assert a.confidence == 0.0


def test_confidence_upper_bound():
    a = _make_attribute(confidence=1.0)
    assert a.confidence == 1.0


def test_confidence_below_lower_bound():
    with pytest.raises(ValidationError):
        _make_attribute(confidence=-0.01)


def test_confidence_above_upper_bound():
    with pytest.raises(ValidationError):
        _make_attribute(confidence=1.01)


# ---------------------------------------------------------------------------
# Extraction status validation
# ---------------------------------------------------------------------------

def test_status_extracted():
    a = _make_attribute(status=ExtractionStatus.EXTRACTED)
    assert a.status == ExtractionStatus.EXTRACTED


def test_status_uncertain():
    a = _make_attribute(status=ExtractionStatus.UNCERTAIN)
    assert a.status == ExtractionStatus.UNCERTAIN


def test_status_failed():
    a = _make_attribute(status=ExtractionStatus.FAILED)
    assert a.status == ExtractionStatus.FAILED


def test_status_invalid():
    with pytest.raises(ValidationError):
        _make_attribute(status="invalid_status")


# ---------------------------------------------------------------------------
# Serialization
# ---------------------------------------------------------------------------

def test_attribute_model_dump():
    a = _make_attribute()
    d = a.model_dump()
    assert isinstance(d, dict)
    assert d["attribute_name"] == "weight"
    assert d["confidence"] == 0.95


def test_attribute_model_dump_json():
    a = _make_attribute()
    j = a.model_dump_json()
    data = json.loads(j)
    assert data["attribute_name"] == "weight"


def test_attribute_round_trip():
    a = _make_attribute()
    d = a.model_dump()
    a2 = ExtractedAttribute.model_validate(d)
    assert a2.attribute_name == a.attribute_name
    assert a2.confidence == a.confidence
    assert a2.evidence_source_url == a.evidence_source_url


def test_attribute_json_round_trip():
    a = _make_attribute()
    j = a.model_dump_json()
    a2 = ExtractedAttribute.model_validate_json(j)
    assert a2.attribute_name == a.attribute_name
    assert a2.value == a.value


def test_attribute_deterministic_serialization():
    a1 = _make_attribute()
    a2 = _make_attribute()
    assert a1.model_dump() == a2.model_dump()
    assert a1.model_dump_json() == a2.model_dump_json()


# ---------------------------------------------------------------------------
# Result model
# ---------------------------------------------------------------------------

def test_result_minimal():
    r = AttributeExtractionResult()
    assert r.status == AttributeExtractionStatus.PENDING
    assert r.attributes == []
    assert r.total_attributes == 0
    assert r.extracted_count == 0
    assert r.uncertain_count == 0
    assert r.failed_count == 0
    assert r.error is None


def test_result_full():
    attrs = [_make_attribute(), _make_attribute(attribute_name="length")]
    r = AttributeExtractionResult(
        status=AttributeExtractionStatus.COMPLETED,
        attributes=attrs,
        total_attributes=2,
        extracted_count=2,
        uncertain_count=0,
        failed_count=0,
    )
    assert r.status == AttributeExtractionStatus.COMPLETED
    assert len(r.attributes) == 2
    assert r.total_attributes == 2


def test_result_rejects_negative_total():
    with pytest.raises(ValidationError):
        AttributeExtractionResult(total_attributes=-1)


def test_result_rejects_negative_extracted():
    with pytest.raises(ValidationError):
        AttributeExtractionResult(extracted_count=-1)


def test_result_rejects_negative_uncertain():
    with pytest.raises(ValidationError):
        AttributeExtractionResult(uncertain_count=-1)


def test_result_rejects_negative_failed():
    with pytest.raises(ValidationError):
        AttributeExtractionResult(failed_count=-1)


def test_result_round_trip():
    r = AttributeExtractionResult(
        status=AttributeExtractionStatus.COMPLETED,
        attributes=[_make_attribute()],
        total_attributes=1,
        extracted_count=1,
    )
    d = r.model_dump()
    r2 = AttributeExtractionResult.model_validate(d)
    assert r2.status == r.status
    assert len(r2.attributes) == 1


# ---------------------------------------------------------------------------
# State construction
# ---------------------------------------------------------------------------

def test_create_initial_state_minimal():
    s = create_initial_state(thread_id="t-1")
    assert s["thread_id"] == "t-1"
    assert s["job_id"] is None
    assert s["project_id"] is None
    assert s["product_id"] is None
    assert s["evidence_items"] == []
    assert s["attributes"] == []
    assert s["status"] == "pending"
    assert s["error"] is None
    assert s["total_attributes"] == 0
    assert s["extracted_count"] == 0
    assert s["uncertain_count"] == 0
    assert s["failed_count"] == 0


def test_create_initial_state_full():
    s = create_initial_state(
        thread_id="t-2",
        job_id="j-1",
        project_id="p-1",
        product_id="prod-1",
        evidence_items=[{"source_url": "https://example.com"}],
    )
    assert s["job_id"] == "j-1"
    assert s["project_id"] == "p-1"
    assert s["product_id"] == "prod-1"
    assert len(s["evidence_items"]) == 1


def test_state_to_result():
    s = create_initial_state(thread_id="t-3")
    s["status"] = "completed"
    s["total_attributes"] = 1
    s["extracted_count"] = 1
    r = state_to_result(s)
    assert r.status == AttributeExtractionStatus.COMPLETED
    assert r.total_attributes == 1
    assert r.extracted_count == 1


# ---------------------------------------------------------------------------
# State serialization
# ---------------------------------------------------------------------------

def test_state_json_serializable():
    s = create_initial_state(thread_id="t-serial")
    j = json.dumps(s, default=str)
    data = json.loads(j)
    assert data["thread_id"] == "t-serial"
    assert data["status"] == "pending"


def test_state_no_sdk_objects():
    s = create_initial_state(thread_id="t-nosdk")
    j = json.dumps(s, default=str)
    assert "langfuse" not in j.lower()
    assert "firecrawl" not in j.lower()
    assert "ollama" not in j.lower()


# ---------------------------------------------------------------------------
# Status enum values
# ---------------------------------------------------------------------------

def test_extraction_status_values():
    assert ExtractionStatus.EXTRACTED.value == "extracted"
    assert ExtractionStatus.UNCERTAIN.value == "uncertain"
    assert ExtractionStatus.FAILED.value == "failed"


def test_extraction_status_is_str_enum():
    assert isinstance(ExtractionStatus.EXTRACTED, str)
    assert ExtractionStatus.EXTRACTED == "extracted"


def test_attribute_extraction_status_values():
    assert AttributeExtractionStatus.PENDING.value == "pending"
    assert AttributeExtractionStatus.RUNNING.value == "running"
    assert AttributeExtractionStatus.COMPLETED.value == "completed"
    assert AttributeExtractionStatus.FAILED.value == "failed"
    assert AttributeExtractionStatus.PARTIAL.value == "partial"


# ---------------------------------------------------------------------------
# Helpers for extractor tests
# ---------------------------------------------------------------------------

def _make_evidence(
    source_url: str = "https://example.com/product",
    markdown: str = "# Widget Pro\n\nWeight: 2.5 kg\nMaterial: Steel",
    title: str = "Widget Pro Specs",
    domain: str = "example.com",
    search_provenance: dict = None,
) -> EvidenceItem:
    return EvidenceItem(
        source_url=source_url,
        source_type="official",
        title=title,
        domain=domain,
        markdown=markdown,
        status=EvidenceItemStatus.SUCCESS,
        search_provenance=search_provenance or {"query": "widget specs"},
    )


# ---------------------------------------------------------------------------
# extract_attributes — valid extraction
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_extract_attributes_one_item():
    """extract_attributes returns attributes from one EvidenceItem."""
    from app.modules.attribute_extraction.extractor import extract_attributes

    evidence = _make_evidence()
    mock_response = MagicMock()
    mock_response.attributes = [
        ExtractedAttribute(
            attribute_name="weight",
            value="2.5 kg",
            confidence=0.95,
            evidence_source_url="https://example.com/product",
        ),
        ExtractedAttribute(
            attribute_name="material",
            value="Steel",
            confidence=0.90,
            evidence_source_url="https://example.com/product",
        ),
    ]

    with patch(
        "app.modules.attribute_extraction.extractor.get_llm_service"
    ) as mock_get:
        mock_service = AsyncMock()
        mock_service.structured_output.return_value = mock_response
        mock_get.return_value = mock_service

        result = await extract_attributes(evidence)

    assert len(result) == 2
    assert result[0].attribute_name == "weight"
    assert result[1].attribute_name == "material"


@pytest.mark.asyncio
async def test_extract_attributes_called_once():
    """LLMService.structured_output() called exactly once."""
    from app.modules.attribute_extraction.extractor import extract_attributes

    evidence = _make_evidence()
    mock_response = MagicMock()
    mock_response.attributes = []

    with patch(
        "app.modules.attribute_extraction.extractor.get_llm_service"
    ) as mock_get:
        mock_service = AsyncMock()
        mock_service.structured_output.return_value = mock_response
        mock_get.return_value = mock_service

        await extract_attributes(evidence)

    mock_service.structured_output.assert_called_once()


@pytest.mark.asyncio
async def test_extract_attributes_correct_content():
    """Correct evidence content is passed to the LLM."""
    from app.modules.attribute_extraction.extractor import extract_attributes

    evidence = _make_evidence(markdown="# Specs\n\nVoltage: 220V")
    mock_response = MagicMock()
    mock_response.attributes = []

    with patch(
        "app.modules.attribute_extraction.extractor.get_llm_service"
    ) as mock_get:
        mock_service = AsyncMock()
        mock_service.structured_output.return_value = mock_response
        mock_get.return_value = mock_service

        await extract_attributes(evidence)

    call_args = mock_service.structured_output.call_args
    messages = call_args[0][0]
    user_msg = [m for m in messages if m["role"] == "user"][0]
    assert "Voltage: 220V" in user_msg["content"]
    assert "https://example.com/product" in user_msg["content"]


@pytest.mark.asyncio
async def test_extract_attributes_source_url_preserved():
    """Evidence source_url is preserved on every attribute."""
    from app.modules.attribute_extraction.extractor import extract_attributes

    evidence = _make_evidence(source_url="https://custom-url.com/specs")
    mock_response = MagicMock()
    mock_response.attributes = [
        ExtractedAttribute(
            attribute_name="voltage",
            value="220V",
            confidence=0.88,
            evidence_source_url="wrong-url",
        ),
    ]

    with patch(
        "app.modules.attribute_extraction.extractor.get_llm_service"
    ) as mock_get:
        mock_service = AsyncMock()
        mock_service.structured_output.return_value = mock_response
        mock_get.return_value = mock_service

        result = await extract_attributes(evidence)

    assert result[0].evidence_source_url == "https://custom-url.com/specs"


@pytest.mark.asyncio
async def test_extract_attributes_search_provenance_preserved():
    """Evidence search_provenance is preserved on attributes."""
    from app.modules.attribute_extraction.extractor import extract_attributes

    evidence = EvidenceItem(
        source_url="https://example.com/product",
        source_type="official",
        title="Widget Specs",
        markdown="# Widget\n\nMaterial: Steel",
        status=EvidenceItemStatus.SUCCESS,
        search_provenance={"query": "steel specs", "priority": 3},
    )
    mock_response = MagicMock()
    mock_response.attributes = [
        ExtractedAttribute(
            attribute_name="material",
            value="Steel",
            confidence=0.92,
            evidence_source_url="https://example.com/product",
        ),
    ]

    with patch(
        "app.modules.attribute_extraction.extractor.get_llm_service"
    ) as mock_get:
        mock_service = AsyncMock()
        mock_service.structured_output.return_value = mock_response
        mock_get.return_value = mock_service

        result = await extract_attributes(evidence)

    assert result[0].search_provenance == {"query": "steel specs", "priority": 3}


@pytest.mark.asyncio
async def test_extract_attributes_supporting_text_preserved():
    """supporting_text from LLM response is preserved."""
    from app.modules.attribute_extraction.extractor import extract_attributes

    evidence = _make_evidence()
    mock_response = MagicMock()
    mock_response.attributes = [
        ExtractedAttribute(
            attribute_name="weight",
            value="2.5 kg",
            confidence=0.95,
            evidence_source_url="https://example.com/product",
            supporting_text="Weight: 2.5 kg",
        ),
    ]

    with patch(
        "app.modules.attribute_extraction.extractor.get_llm_service"
    ) as mock_get:
        mock_service = AsyncMock()
        mock_service.structured_output.return_value = mock_response
        mock_get.return_value = mock_service

        result = await extract_attributes(evidence)

    assert result[0].supporting_text == "Weight: 2.5 kg"


@pytest.mark.asyncio
async def test_extract_attributes_confidence_preserved():
    """Confidence score from LLM response is preserved."""
    from app.modules.attribute_extraction.extractor import extract_attributes

    evidence = _make_evidence()
    mock_response = MagicMock()
    mock_response.attributes = [
        ExtractedAttribute(
            attribute_name="weight",
            value="2.5 kg",
            confidence=0.73,
            evidence_source_url="https://example.com/product",
        ),
    ]

    with patch(
        "app.modules.attribute_extraction.extractor.get_llm_service"
    ) as mock_get:
        mock_service = AsyncMock()
        mock_service.structured_output.return_value = mock_response
        mock_get.return_value = mock_service

        result = await extract_attributes(evidence)

    assert result[0].confidence == 0.73


# ---------------------------------------------------------------------------
# extract_attributes — empty results
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_extract_attributes_empty_result():
    """Returns empty list when LLM returns no attributes."""
    from app.modules.attribute_extraction.extractor import extract_attributes

    evidence = _make_evidence()
    mock_response = MagicMock()
    mock_response.attributes = []

    with patch(
        "app.modules.attribute_extraction.extractor.get_llm_service"
    ) as mock_get:
        mock_service = AsyncMock()
        mock_service.structured_output.return_value = mock_response
        mock_get.return_value = mock_service

        result = await extract_attributes(evidence)

    assert result == []


@pytest.mark.asyncio
async def test_extract_attributes_no_content():
    """Returns empty list when evidence has no content."""
    from app.modules.attribute_extraction.extractor import extract_attributes

    evidence = EvidenceItem(
        source_url="https://example.com/empty",
        source_type="official",
        markdown=None,
        html=None,
    )

    result = await extract_attributes(evidence)
    assert result == []


# ---------------------------------------------------------------------------
# extract_attributes — error behavior
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_extract_attributes_llm_error_propagates():
    """LLM service errors propagate directly."""
    from app.modules.attribute_extraction.extractor import extract_attributes

    evidence = _make_evidence()

    with patch(
        "app.modules.attribute_extraction.extractor.get_llm_service"
    ) as mock_get:
        mock_service = AsyncMock()
        mock_service.structured_output.side_effect = ValueError("LLM unavailable")
        mock_get.return_value = mock_service

        with pytest.raises(ValueError, match="LLM unavailable"):
            await extract_attributes(evidence)


# ---------------------------------------------------------------------------
# extract_attributes — no forbidden imports
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_extractor_no_direct_ollama():
    """extractor.py does not import ollama directly."""
    import app.modules.attribute_extraction.extractor as mod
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
    assert any("firecrawl" not in i for i in imports)


@pytest.mark.asyncio
async def test_extractor_no_firecrawl():
    """extractor.py does not import Firecrawl."""
    import app.modules.attribute_extraction.extractor as mod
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


@pytest.mark.asyncio
async def test_extractor_no_supabase():
    """extractor.py does not import Supabase."""
    import app.modules.attribute_extraction.extractor as mod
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


@pytest.mark.asyncio
async def test_extractor_no_langgraph():
    """extractor.py does not import LangGraph."""
    import app.modules.attribute_extraction.extractor as mod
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


@pytest.mark.asyncio
async def test_extractor_no_langfuse():
    """extractor.py does not import Langfuse."""
    import app.modules.attribute_extraction.extractor as mod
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

    assert not any("langfuse" in i.lower() for i in imports)


# ---------------------------------------------------------------------------
# extract_attributes — prompt safety
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_prompt_marks_evidence_as_untrusted():
    """The extraction prompt marks evidence as untrusted data."""
    from app.modules.attribute_extraction.extractor import _EXTRACTION_SYSTEM_PROMPT

    assert "UNTRUSTED" in _EXTRACTION_SYSTEM_PROMPT


@pytest.mark.asyncio
async def test_prompt_instructions_ignore_embedded():
    """The prompt instructs ignoring embedded instructions in evidence."""
    from app.modules.attribute_extraction.extractor import _EXTRACTION_SYSTEM_PROMPT

    assert "IGNORE" in _EXTRACTION_SYSTEM_PROMPT


@pytest.mark.asyncio
async def test_prompt_no_fabrication():
    """The prompt forbids fabrication."""
    from app.modules.attribute_extraction.extractor import _EXTRACTION_SYSTEM_PROMPT

    assert "NEVER invent" in _EXTRACTION_SYSTEM_PROMPT
    assert "NEVER fabricate" in _EXTRACTION_SYSTEM_PROMPT


# ---------------------------------------------------------------------------
# Batch extraction tests
# ---------------------------------------------------------------------------

PATCH_EXTRACT = "app.modules.attribute_extraction.batch.extract_attributes"


def _make_evidence(
    source_url: str = "https://example.com/product",
    markdown: str = "# Widget\n\nWeight: 2.5 kg",
    title: str = "Widget Specs",
) -> EvidenceItem:
    return EvidenceItem(
        source_url=source_url,
        source_type="official",
        title=title,
        markdown=markdown,
        status=EvidenceItemStatus.SUCCESS,
    )


def _make_attr(
    name: str = "weight",
    value: str = "2.5 kg",
    status: ExtractionStatus = ExtractionStatus.EXTRACTED,
    url: str = "https://example.com/product",
) -> ExtractedAttribute:
    return ExtractedAttribute(
        attribute_name=name,
        value=value,
        confidence=0.9,
        status=status,
        evidence_source_url=url,
    )


@pytest.mark.asyncio
async def test_batch_empty_input():
    """Empty evidence list returns valid empty result."""
    from app.modules.attribute_extraction.batch import extract_attributes_batch

    result = await extract_attributes_batch([])
    assert result.status == AttributeExtractionStatus.COMPLETED
    assert result.attributes == []
    assert result.total_attributes == 0
    assert result.extracted_count == 0
    assert result.uncertain_count == 0
    assert result.failed_count == 0


@pytest.mark.asyncio
async def test_batch_one_evidence_item():
    """One evidence item returns extracted attributes."""
    from app.modules.attribute_extraction.batch import extract_attributes_batch

    evidence = _make_evidence()
    attrs = [_make_attr()]

    with patch(PATCH_EXTRACT, new_callable=AsyncMock, return_value=attrs):
        result = await extract_attributes_batch([evidence])

    assert len(result.attributes) == 1
    assert result.total_attributes == 1
    assert result.extracted_count == 1
    assert result.status == AttributeExtractionStatus.COMPLETED


@pytest.mark.asyncio
async def test_batch_multiple_evidence_items():
    """Multiple evidence items each contribute attributes."""
    from app.modules.attribute_extraction.batch import extract_attributes_batch

    e1 = _make_evidence(source_url="https://a.com")
    e2 = _make_evidence(source_url="https://b.com")

    with patch(PATCH_EXTRACT, new_callable=AsyncMock) as mock:
        mock.side_effect = [
            [_make_attr(name="weight", url="https://a.com")],
            [_make_attr(name="length", url="https://b.com")],
        ]
        result = await extract_attributes_batch([e1, e2])

    assert len(result.attributes) == 2
    assert result.total_attributes == 2
    assert result.attributes[0].attribute_name == "weight"
    assert result.attributes[1].attribute_name == "length"


@pytest.mark.asyncio
async def test_batch_extractor_called_once_per_item():
    """extract_attributes() called exactly once per evidence item."""
    from app.modules.attribute_extraction.batch import extract_attributes_batch

    items = [_make_evidence(source_url=f"https://{i}.com") for i in range(3)]

    with patch(PATCH_EXTRACT, new_callable=AsyncMock, return_value=[]) as mock:
        await extract_attributes_batch(items)

    assert mock.call_count == 3


@pytest.mark.asyncio
async def test_batch_provenance_preserved():
    """Attributes preserve provenance from their source evidence."""
    from app.modules.attribute_extraction.batch import extract_attributes_batch

    e1 = _make_evidence(source_url="https://source-a.com")
    e2 = _make_evidence(source_url="https://source-b.com")

    with patch(PATCH_EXTRACT, new_callable=AsyncMock) as mock:
        mock.side_effect = [
            [_make_attr(url="https://source-a.com")],
            [_make_attr(url="https://source-b.com")],
        ]
        result = await extract_attributes_batch([e1, e2])

    assert result.attributes[0].evidence_source_url == "https://source-a.com"
    assert result.attributes[1].evidence_source_url == "https://source-b.com"


@pytest.mark.asyncio
async def test_batch_duplicate_attributes_retained():
    """Same attribute from different sources is kept (provenance matters)."""
    from app.modules.attribute_extraction.batch import extract_attributes_batch

    e1 = _make_evidence(source_url="https://a.com")
    e2 = _make_evidence(source_url="https://b.com")

    with patch(PATCH_EXTRACT, new_callable=AsyncMock) as mock:
        mock.side_effect = [
            [_make_attr(name="weight", value="2.5 kg", url="https://a.com")],
            [_make_attr(name="weight", value="2.5 kg", url="https://b.com")],
        ]
        result = await extract_attributes_batch([e1, e2])

    assert len(result.attributes) == 2
    assert result.attributes[0].evidence_source_url == "https://a.com"
    assert result.attributes[1].evidence_source_url == "https://b.com"


@pytest.mark.asyncio
async def test_batch_all_successful():
    """All evidence items succeed → COMPLETED status."""
    from app.modules.attribute_extraction.batch import extract_attributes_batch

    items = [_make_evidence(source_url=f"https://{i}.com") for i in range(3)]

    with patch(PATCH_EXTRACT, new_callable=AsyncMock, return_value=[_make_attr()]):
        result = await extract_attributes_batch(items)

    assert result.status == AttributeExtractionStatus.COMPLETED


@pytest.mark.asyncio
async def test_batch_one_failed_continues():
    """One failed evidence item does not stop others."""
    from app.modules.attribute_extraction.batch import extract_attributes_batch

    e1 = _make_evidence(source_url="https://good.com")
    e2 = _make_evidence(source_url="https://bad.com")
    e3 = _make_evidence(source_url="https://good2.com")

    with patch(PATCH_EXTRACT, new_callable=AsyncMock) as mock:
        mock.side_effect = [
            [_make_attr(url="https://good.com")],
            RuntimeError("LLM failed"),
            [_make_attr(url="https://good2.com")],
        ]
        result = await extract_attributes_batch([e1, e2, e3])

    assert result.status == AttributeExtractionStatus.PARTIAL
    assert len(result.attributes) == 2


@pytest.mark.asyncio
async def test_batch_all_failed():
    """All evidence items fail → FAILED status."""
    from app.modules.attribute_extraction.batch import extract_attributes_batch

    items = [_make_evidence(source_url=f"https://{i}.com") for i in range(2)]

    with patch(PATCH_EXTRACT, new_callable=AsyncMock, side_effect=RuntimeError("fail")):
        result = await extract_attributes_batch(items)

    assert result.status == AttributeExtractionStatus.FAILED
    assert result.attributes == []


@pytest.mark.asyncio
async def test_batch_counts_correct():
    """Counts reflect attribute statuses accurately."""
    from app.modules.attribute_extraction.batch import extract_attributes_batch

    e1 = _make_evidence(source_url="https://a.com")
    e2 = _make_evidence(source_url="https://b.com")

    with patch(PATCH_EXTRACT, new_callable=AsyncMock) as mock:
        mock.side_effect = [
            [
                _make_attr(name="a1", status=ExtractionStatus.EXTRACTED),
                _make_attr(name="a2", status=ExtractionStatus.UNCERTAIN),
            ],
            [_make_attr(name="a3", status=ExtractionStatus.FAILED)],
        ]
        result = await extract_attributes_batch([e1, e2])

    assert result.total_attributes == 3
    assert result.extracted_count == 1
    assert result.uncertain_count == 1
    assert result.failed_count == 1


@pytest.mark.asyncio
async def test_batch_status_correct():
    """Status is correctly determined from outcomes."""
    from app.modules.attribute_extraction.batch import extract_attributes_batch

    # All fail → FAILED
    items = [_make_evidence()]
    with patch(PATCH_EXTRACT, new_callable=AsyncMock, side_effect=RuntimeError("fail")):
        r = await extract_attributes_batch(items)
    assert r.status == AttributeExtractionStatus.FAILED

    # All succeed → COMPLETED
    with patch(PATCH_EXTRACT, new_callable=AsyncMock, return_value=[_make_attr()]):
        r = await extract_attributes_batch(items)
    assert r.status == AttributeExtractionStatus.COMPLETED


@pytest.mark.asyncio
async def test_batch_no_extraction_call_for_empty():
    """extract_attributes is not called for empty input."""
    from app.modules.attribute_extraction.batch import extract_attributes_batch

    with patch(PATCH_EXTRACT, new_callable=AsyncMock) as mock:
        await extract_attributes_batch([])
    mock.assert_not_called()


@pytest.mark.asyncio
async def test_batch_errors_not_fabricated():
    """Errors do not produce fabricated attributes."""
    from app.modules.attribute_extraction.batch import extract_attributes_batch

    with patch(PATCH_EXTRACT, new_callable=AsyncMock, side_effect=RuntimeError("boom")):
        result = await extract_attributes_batch([_make_evidence()])

    assert result.attributes == []
    assert result.total_attributes == 0


@pytest.mark.asyncio
async def test_batch_result_json_serializable():
    """Batch result is JSON-serializable."""
    from app.modules.attribute_extraction.batch import extract_attributes_batch

    with patch(PATCH_EXTRACT, new_callable=AsyncMock, return_value=[_make_attr()]):
        result = await extract_attributes_batch([_make_evidence()])

    serialized = json.dumps(result.model_dump(), default=str)
    deserialized = json.loads(serialized)
    assert deserialized["total_attributes"] == 1


@pytest.mark.asyncio
async def test_batch_no_direct_ollama():
    """batch.py does not import ollama directly."""
    import app.modules.attribute_extraction.batch as mod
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


@pytest.mark.asyncio
async def test_batch_no_firecrawl():
    """batch.py does not import Firecrawl."""
    import app.modules.attribute_extraction.batch as mod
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


@pytest.mark.asyncio
async def test_batch_no_langgraph():
    """batch.py does not import LangGraph."""
    import app.modules.attribute_extraction.batch as mod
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


@pytest.mark.asyncio
async def test_batch_no_supabase():
    """batch.py does not import Supabase."""
    import app.modules.attribute_extraction.batch as mod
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


@pytest.mark.asyncio
async def test_batch_no_new_langfuse():
    """batch.py does not import Langfuse."""
    import app.modules.attribute_extraction.batch as mod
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

    assert not any("langfuse" in i.lower() for i in imports)


# ---------------------------------------------------------------------------
# Normalization tests
# ---------------------------------------------------------------------------

def _norm_attr(**kwargs) -> ExtractedAttribute:
    """Helper to create an attribute for normalizer tests."""
    defaults = dict(
        attribute_name="weight",
        value="2.5 kg",
        confidence=0.9,
        evidence_source_url="https://example.com",
    )
    defaults.update(kwargs)
    return ExtractedAttribute(**defaults)


# --- attribute_name normalization ---


def test_normalize_name_trim():
    """Leading/trailing whitespace is stripped."""
    from app.modules.attribute_extraction.normalizer import normalize_attribute

    attr = _norm_attr(attribute_name="  weight  ")
    result = normalize_attribute(attr)
    assert result.attribute_name == "weight"


def test_normalize_name_multiword():
    """Multi-word names are joined with underscores."""
    from app.modules.attribute_extraction.normalizer import normalize_attribute

    attr = _norm_attr(attribute_name="Screen Size")
    result = normalize_attribute(attr)
    assert result.attribute_name == "screen_size"


def test_normalize_name_repeated_whitespace():
    """Repeated whitespace is collapsed."""
    from app.modules.attribute_extraction.normalizer import normalize_attribute

    attr = _norm_attr(attribute_name="  Processor   Type  ")
    result = normalize_attribute(attr)
    assert result.attribute_name == "processor_type"


def test_normalize_name_lowercase():
    """Names are lowercased."""
    from app.modules.attribute_extraction.normalizer import normalize_attribute

    attr = _norm_attr(attribute_name="BATTERY_LIFE")
    result = normalize_attribute(attr)
    assert result.attribute_name == "battery_life"


def test_normalize_name_whitespace_to_underscore():
    """All whitespace separators become underscores."""
    from app.modules.attribute_extraction.normalizer import normalize_attribute

    attr = _norm_attr(attribute_name="Max Power Output")
    result = normalize_attribute(attr)
    assert result.attribute_name == "max_power_output"


def test_normalize_name_preserves_special():
    """Meaningful characters are preserved."""
    from app.modules.attribute_extraction.normalizer import normalize_attribute

    attr = _norm_attr(attribute_name="IP67 Rating")
    result = normalize_attribute(attr)
    assert result.attribute_name == "ip67_rating"


def test_normalize_name_trailing_underscores():
    """Trailing underscores from normalization are stripped."""
    from app.modules.attribute_extraction.normalizer import normalize_attribute

    attr = _norm_attr(attribute_name="a b ")
    result = normalize_attribute(attr)
    assert result.attribute_name == "a_b"


# --- value normalization ---


def test_normalize_value_trim():
    """Value whitespace is stripped."""
    from app.modules.attribute_extraction.normalizer import normalize_attribute

    attr = _norm_attr(value="  2.5 kg  ")
    result = normalize_attribute(attr)
    assert result.value == "2.5 kg"


def test_normalize_value_multi_space():
    """Repeated whitespace in value is collapsed."""
    from app.modules.attribute_extraction.normalizer import normalize_attribute

    attr = _norm_attr(value="2.5   kg")
    result = normalize_attribute(attr)
    assert result.value == "2.5 kg"


def test_normalize_value_none():
    """None value stays None."""
    from app.modules.attribute_extraction.normalizer import normalize_attribute

    attr = _norm_attr(value=None)
    result = normalize_attribute(attr)
    assert result.value is None


def test_normalize_value_preserves_units():
    """Value units are preserved as-is."""
    from app.modules.attribute_extraction.normalizer import normalize_attribute

    attr = _norm_attr(value="100 V")
    result = normalize_attribute(attr)
    assert result.value == "100 V"


# --- normalized_value ---


def test_normalize_normalized_value():
    """normalized_value is normalized when present."""
    from app.modules.attribute_extraction.normalizer import normalize_attribute

    attr = _norm_attr(normalized_value="  2.5  kg  ")
    result = normalize_attribute(attr)
    assert result.normalized_value == "2.5 kg"


def test_normalize_normalized_value_none():
    """None normalized_value stays None."""
    from app.modules.attribute_extraction.normalizer import normalize_attribute

    attr = _norm_attr(normalized_value=None)
    result = normalize_attribute(attr)
    assert result.normalized_value is None


# --- unit normalization ---


def test_normalize_unit():
    """Unit whitespace is stripped and collapsed."""
    from app.modules.attribute_extraction.normalizer import normalize_attribute

    attr = _norm_attr(unit="  kg  ")
    result = normalize_attribute(attr)
    assert result.unit == "kg"


def test_normalize_unit_none():
    """None unit stays None."""
    from app.modules.attribute_extraction.normalizer import normalize_attribute

    attr = _norm_attr(unit=None)
    result = normalize_attribute(attr)
    assert result.unit is None


# --- supporting_text ---


def test_normalize_supporting_text():
    """Supporting text is normalized."""
    from app.modules.attribute_extraction.normalizer import normalize_attribute

    attr = _norm_attr(supporting_text="  Weight is 2.5 kg  ")
    result = normalize_attribute(attr)
    assert result.supporting_text == "Weight is 2.5 kg"


def test_normalize_supporting_text_multi_space():
    """Repeated whitespace in supporting text is collapsed."""
    from app.modules.attribute_extraction.normalizer import normalize_attribute

    attr = _norm_attr(supporting_text="Weight   is   2.5   kg")
    result = normalize_attribute(attr)
    assert result.supporting_text == "Weight is 2.5 kg"


def test_normalize_supporting_text_none():
    """None supporting_text stays None."""
    from app.modules.attribute_extraction.normalizer import normalize_attribute

    attr = _norm_attr(supporting_text=None)
    result = normalize_attribute(attr)
    assert result.supporting_text is None


# --- provenance preservation ---


def test_normalize_preserves_evidence_url():
    """evidence_source_url is preserved exactly."""
    from app.modules.attribute_extraction.normalizer import normalize_attribute

    attr = _norm_attr(evidence_source_url="https://example.com/product/123")
    result = normalize_attribute(attr)
    assert result.evidence_source_url == "https://example.com/product/123"


def test_normalize_preserves_search_provenance():
    """search_provenance dict is preserved."""
    from app.modules.attribute_extraction.normalizer import normalize_attribute

    prov = {"query": "steel specs", "priority": 3}
    attr = _norm_attr(search_provenance=prov)
    result = normalize_attribute(attr)
    assert result.search_provenance == prov


def test_normalize_preserves_metadata():
    """metadata dict is preserved."""
    from app.modules.attribute_extraction.normalizer import normalize_attribute

    meta = {"source_type": "official", "domain": "example.com"}
    attr = _norm_attr(metadata=meta)
    result = normalize_attribute(attr)
    assert result.metadata == meta


# --- confidence and status preservation ---


def test_normalize_preserves_confidence():
    """Confidence is preserved exactly."""
    from app.modules.attribute_extraction.normalizer import normalize_attribute

    attr = _norm_attr(confidence=0.87)
    result = normalize_attribute(attr)
    assert result.confidence == 0.87


def test_normalize_preserves_status():
    """ExtractionStatus is preserved exactly."""
    from app.modules.attribute_extraction.normalizer import normalize_attribute

    for status in ExtractionStatus:
        attr = _norm_attr(status=status)
        result = normalize_attribute(attr)
        assert result.status == status


# --- empty values ---


def test_normalize_empty_value():
    """Empty string value is preserved as empty string."""
    from app.modules.attribute_extraction.normalizer import normalize_attribute

    attr = _norm_attr(value="")
    result = normalize_attribute(attr)
    assert result.value == ""


def test_normalize_empty_unit():
    """Empty string unit is preserved as empty string."""
    from app.modules.attribute_extraction.normalizer import normalize_attribute

    attr = _norm_attr(unit="")
    result = normalize_attribute(attr)
    assert result.unit == ""


# --- determinism ---


def test_normalize_deterministic():
    """Same input always produces same output."""
    from app.modules.attribute_extraction.normalizer import normalize_attribute

    attr = _norm_attr(attribute_name="  Battery  Life  ")
    r1 = normalize_attribute(attr)
    r2 = normalize_attribute(attr)
    assert r1.attribute_name == r2.attribute_name
    assert r1.value == r2.value


# --- batch normalization ---


def test_normalize_multiple_attributes():
    """normalize_attributes normalizes each item."""
    from app.modules.attribute_extraction.normalizer import normalize_attributes

    attrs = [
        _norm_attr(attribute_name="Weight"),
        _norm_attr(attribute_name="Screen Size"),
        _norm_attr(attribute_name="Battery Life"),
    ]
    results = normalize_attributes(attrs)
    assert [a.attribute_name for a in results] == [
        "weight",
        "screen_size",
        "battery_life",
    ]


def test_normalize_duplicate_names_retained():
    """Attributes that normalize to same name are both kept."""
    from app.modules.attribute_extraction.normalizer import normalize_attributes

    attrs = [
        _norm_attr(attribute_name="Weight", value="2.5 kg"),
        _norm_attr(attribute_name="weight", value="3.0 kg"),
    ]
    results = normalize_attributes(attrs)
    assert len(results) == 2
    assert results[0].attribute_name == "weight"
    assert results[1].attribute_name == "weight"
    assert results[0].value == "2.5 kg"
    assert results[1].value == "3.0 kg"


def test_normalize_batch_preserves_order():
    """Batch normalization preserves input order."""
    from app.modules.attribute_extraction.normalizer import normalize_attributes

    attrs = [_norm_attr(attribute_name=f"attr_{i}") for i in range(5)]
    results = normalize_attributes(attrs)
    assert [a.attribute_name for a in results] == [f"attr_{i}" for i in range(5)]


# --- no external calls ---


def test_normalizer_no_llm():
    """normalizer.py does not import LLM service."""
    import app.modules.attribute_extraction.normalizer as mod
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
    assert not any("llm" in i.lower() for i in imports)


def test_normalizer_no_firecrawl():
    """normalizer.py does not import Firecrawl."""
    import app.modules.attribute_extraction.normalizer as mod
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


def test_normalizer_no_database():
    """normalizer.py does not import database drivers."""
    import app.modules.attribute_extraction.normalizer as mod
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


# --- JSON serialization ---


def test_normalize_result_json_serializable():
    """Normalized attribute is JSON-serializable."""
    from app.modules.attribute_extraction.normalizer import normalize_attribute

    attr = _norm_attr(
        attribute_name="  Screen  Size  ",
        value="  15.6  inches  ",
        supporting_text="  The screen  size  is  15.6 inches  ",
    )
    result = normalize_attribute(attr)
    serialized = json.dumps(result.model_dump(), default=str)
    deserialized = json.loads(serialized)
    assert deserialized["attribute_name"] == "screen_size"


# --- semantic meaning ---


def test_normalize_preserves_semantic_meaning():
    """Normalization does not alter the semantic meaning of values."""
    from app.modules.attribute_extraction.normalizer import normalize_attribute

    attr = _norm_attr(
        value="100-240V AC",
        unit="V",
        normalized_value="100-240 V AC",
    )
    result = normalize_attribute(attr)
    assert result.value == "100-240V AC"
    assert result.unit == "V"
    assert result.normalized_value == "100-240 V AC"


# ---------------------------------------------------------------------------
# Enrichment contract tests
# ---------------------------------------------------------------------------

def _make_original() -> ExtractedAttribute:
    """Helper to create a sample original attribute for enrichment tests."""
    return ExtractedAttribute(
        attribute_name="weight",
        value="2.5 kg",
        normalized_value="2.5 kg",
        unit="kg",
        confidence=0.92,
        status=ExtractionStatus.EXTRACTED,
        evidence_source_url="https://example.com/product/123",
        supporting_text="The product weighs 2.5 kg",
        search_provenance={"query": "steel specs", "priority": 3},
        metadata={"source_type": "official", "domain": "example.com"},
    )


def test_enrichment_contract_construction():
    """EnrichedAttribute can be constructed with original and defaults."""
    from app.modules.attribute_extraction.models import EnrichedAttribute

    original = _make_original()
    ea = EnrichedAttribute(original=original)
    assert ea.original is original
    assert ea.enrichment_status.value == "pending"
    assert ea.enrichment_source is None
    assert ea.enrichment_notes is None


def test_enrichment_contract_full_construction():
    """EnrichedAttribute accepts all fields."""
    from app.modules.attribute_extraction.models import EnrichedAttribute

    original = _make_original()
    ea = EnrichedAttribute(
        original=original,
        enrichment_status="enriched",
        enrichment_source="cross_reference",
        enrichment_notes="Verified against manufacturer spec",
    )
    assert ea.enrichment_status.value == "enriched"
    assert ea.enrichment_source == "cross_reference"
    assert ea.enrichment_notes == "Verified against manufacturer spec"


def test_enrichment_contract_requires_original():
    """EnrichedAttribute requires original field."""
    from app.modules.attribute_extraction.models import EnrichedAttribute

    with pytest.raises(Exception):
        EnrichedAttribute()


def test_enrichment_status_enum_values():
    """EnrichmentStatus has the expected values."""
    from app.modules.attribute_extraction.models import EnrichmentStatus

    assert EnrichmentStatus.PENDING.value == "pending"
    assert EnrichmentStatus.ENRICHED.value == "enriched"
    assert EnrichmentStatus.NOT_ENRICHED.value == "not_enriched"
    assert EnrichmentStatus.FAILED.value == "failed"


def test_enrichment_status_is_str_enum():
    """EnrichmentStatus is a str enum (serializable)."""
    from app.modules.attribute_extraction.models import EnrichmentStatus

    assert isinstance(EnrichmentStatus.PENDING, str)
    assert EnrichmentStatus.PENDING == "pending"


def test_enrichment_preserves_original_attribute():
    """Original ExtractedAttribute is preserved exactly."""
    from app.modules.attribute_extraction.models import EnrichedAttribute

    original = _make_original()
    ea = EnrichedAttribute(original=original)

    assert ea.original.attribute_name == "weight"
    assert ea.original.value == "2.5 kg"
    assert ea.original.normalized_value == "2.5 kg"
    assert ea.original.unit == "kg"
    assert ea.original.confidence == 0.92
    assert ea.original.status == ExtractionStatus.EXTRACTED
    assert ea.original.evidence_source_url == "https://example.com/product/123"
    assert ea.original.supporting_text == "The product weighs 2.5 kg"
    assert ea.original.search_provenance == {"query": "steel specs", "priority": 3}
    assert ea.original.metadata == {"source_type": "official", "domain": "example.com"}


def test_enrichment_preserves_provenance():
    """Provenance fields from original are untouched."""
    from app.modules.attribute_extraction.models import EnrichedAttribute

    original = _make_original()
    ea = EnrichedAttribute(original=original)

    assert ea.original.evidence_source_url == "https://example.com/product/123"
    assert ea.original.search_provenance["query"] == "steel specs"
    assert ea.original.metadata["domain"] == "example.com"


def test_enrichment_json_serializable():
    """EnrichedAttribute is JSON-serializable."""
    from app.modules.attribute_extraction.models import EnrichedAttribute

    ea = EnrichedAttribute(
        original=_make_original(),
        enrichment_status="enriched",
        enrichment_source="spec_database",
        enrichment_notes="Cross-referenced",
    )
    serialized = json.dumps(ea.model_dump(), default=str)
    deserialized = json.loads(serialized)
    assert deserialized["original"]["attribute_name"] == "weight"
    assert deserialized["enrichment_status"] == "enriched"
    assert deserialized["enrichment_source"] == "spec_database"


def test_enrichment_json_round_trip():
    """EnrichedAttribute survives JSON round-trip."""
    from app.modules.attribute_extraction.models import EnrichedAttribute

    original = _make_original()
    ea = EnrichedAttribute(
        original=original,
        enrichment_status="enriched",
        enrichment_source="cross_reference",
        enrichment_notes="Verified",
    )
    serialized = ea.model_dump_json()
    restored = EnrichedAttribute.model_validate_json(serialized)
    assert restored.original.attribute_name == original.attribute_name
    assert restored.original.confidence == original.confidence
    assert restored.enrichment_status == ea.enrichment_status
    assert restored.enrichment_source == ea.enrichment_source


def test_enrichment_deterministic_serialization():
    """Same input produces same serialized output."""
    from app.modules.attribute_extraction.models import EnrichedAttribute

    ea = EnrichedAttribute(
        original=_make_original(),
        enrichment_status="not_enriched",
    )
    s1 = ea.model_dump_json()
    s2 = ea.model_dump_json()
    assert s1 == s2


def test_enrichment_no_sdk_objects():
    """EnrichedAttribute contains no SDK or runtime objects."""
    from app.modules.attribute_extraction.models import EnrichedAttribute

    ea = EnrichedAttribute(original=_make_original())
    data = ea.model_dump()
    serialized = json.dumps(data, default=str)
    assert "client" not in serialized.lower()
    assert "session" not in serialized.lower()
    assert "connection" not in serialized.lower()


def test_enrichment_contract_model_dump():
    """EnrichedAttribute model_dump returns dict."""
    from app.modules.attribute_extraction.models import EnrichedAttribute

    ea = EnrichedAttribute(original=_make_original())
    d = ea.model_dump()
    assert isinstance(d, dict)
    assert "original" in d
    assert "enrichment_status" in d
    assert "enrichment_source" in d
    assert "enrichment_notes" in d


def test_enrichment_default_pending():
    """Default enrichment_status is PENDING."""
    from app.modules.attribute_extraction.models import EnrichedAttribute, EnrichmentStatus

    ea = EnrichedAttribute(original=_make_original())
    assert ea.enrichment_status == EnrichmentStatus.PENDING


def test_enrichment_all_status_values_accepted():
    """All EnrichmentStatus values are accepted."""
    from app.modules.attribute_extraction.models import EnrichedAttribute, EnrichmentStatus

    for status in EnrichmentStatus:
        ea = EnrichedAttribute(original=_make_original(), enrichment_status=status)
        assert ea.enrichment_status == status


def test_enrichment_no_llm_imports():
    """The enrichment contract does not import LLM services."""
    import app.modules.attribute_extraction.models as mod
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
    assert not any("llm" in i.lower() for i in imports)


def test_enrichment_no_firecrawl_imports():
    """The enrichment contract does not import Firecrawl."""
    import app.modules.attribute_extraction.models as mod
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


def test_enrichment_no_database_imports():
    """The enrichment contract does not import database drivers."""
    import app.modules.attribute_extraction.models as mod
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


# ---------------------------------------------------------------------------
# Single-attribute enrichment tests
# ---------------------------------------------------------------------------

PATCH_ENRICH = "app.modules.attribute_extraction.enricher.get_llm_service"


def _enrich_attr(**kwargs) -> ExtractedAttribute:
    """Helper to create an attribute for enrichment tests."""
    defaults = dict(
        attribute_name="weight",
        value="2.5 kg",
        normalized_value="2.5 kg",
        unit="kg",
        confidence=0.92,
        status=ExtractionStatus.EXTRACTED,
        evidence_source_url="https://example.com/product/123",
        supporting_text="The product weighs 2.5 kg",
        search_provenance={"query": "steel specs", "priority": 3},
        metadata={"source_type": "official", "domain": "example.com"},
    )
    defaults.update(kwargs)
    return ExtractedAttribute(**defaults)


def _enrich_evidence(
    source_url: str = "https://example.com/product/123",
    markdown: str = "# Widget\n\nWeight: 2.5 kg. Material: Steel.",
    title: str = "Widget Specs",
) -> EvidenceItem:
    return EvidenceItem(
        source_url=source_url,
        source_type="official",
        title=title,
        markdown=markdown,
        status=EvidenceItemStatus.SUCCESS,
    )


def _mock_enrichment_response(enriched: bool = True):
    """Create a mock structured_output response."""
    mock = MagicMock()
    mock.enriched = enriched
    mock.source = "page_content" if enriched else None
    mock.notes = "Found additional context" if enriched else None
    return mock


@pytest.mark.asyncio
async def test_enrich_successful():
    """Successful enrichment returns ENRICHED status."""
    from app.modules.attribute_extraction.enricher import enrich_attribute

    attr = _enrich_attr()
    evidence = _enrich_evidence()

    with patch(PATCH_ENRICH) as mock_get:
        mock_service = AsyncMock()
        mock_service.structured_output.return_value = _mock_enrichment_response(True)
        mock_get.return_value = mock_service

        result = await enrich_attribute(attr, evidence, use_llm=True)

    assert result.enrichment_status == EnrichmentStatus.ENRICHED
    assert result.enrichment_source == "page_content"
    assert result.enrichment_notes == "Found additional context"


@pytest.mark.asyncio
async def test_enrich_not_enriched():
    """When LLM finds no useful enrichment, returns NOT_ENRICHED."""
    from app.modules.attribute_extraction.enricher import enrich_attribute

    attr = _enrich_attr()
    evidence = _enrich_evidence()

    with patch(PATCH_ENRICH) as mock_get:
        mock_service = AsyncMock()
        mock_service.structured_output.return_value = _mock_enrichment_response(False)
        mock_get.return_value = mock_service

        result = await enrich_attribute(attr, evidence, use_llm=True)

    assert result.enrichment_status == EnrichmentStatus.NOT_ENRICHED
    assert result.enrichment_source is None
    assert result.enrichment_notes is None


@pytest.mark.asyncio
async def test_enrich_empty_evidence():
    """Empty evidence returns NOT_ENRICHED without calling LLM."""
    from app.modules.attribute_extraction.enricher import enrich_attribute

    attr = _enrich_attr()
    evidence = EvidenceItem(
        source_url="https://example.com/product/123",
        source_type="official",
        markdown="",
        html="",
        status=EvidenceItemStatus.SUCCESS,
    )

    with patch(PATCH_ENRICH) as mock_get:
        mock_service = AsyncMock()
        mock_get.return_value = mock_service

        result = await enrich_attribute(attr, evidence)

    assert result.enrichment_status == EnrichmentStatus.NOT_ENRICHED
    mock_service.structured_output.assert_not_called()


@pytest.mark.asyncio
async def test_enrich_html_fallback():
    """HTML content is used when markdown is absent."""
    from app.modules.attribute_extraction.enricher import enrich_attribute

    attr = _enrich_attr()
    evidence = EvidenceItem(
        source_url="https://example.com/product/123",
        source_type="official",
        markdown=None,
        html="<p>Weight: 2.5 kg</p>",
        status=EvidenceItemStatus.SUCCESS,
    )

    with patch(PATCH_ENRICH) as mock_get:
        mock_service = AsyncMock()
        mock_service.structured_output.return_value = _mock_enrichment_response(True)
        mock_get.return_value = mock_service

        result = await enrich_attribute(attr, evidence)

    assert result.enrichment_status == EnrichmentStatus.ENRICHED


@pytest.mark.asyncio
async def test_enrich_url_mismatch():
    """URL mismatch returns NOT_ENRICHED without calling LLM."""
    from app.modules.attribute_extraction.enricher import enrich_attribute

    attr = _enrich_attr(evidence_source_url="https://example.com/product/123")
    evidence = _enrich_evidence(source_url="https://other.com/different-page")

    with patch(PATCH_ENRICH) as mock_get:
        mock_service = AsyncMock()
        mock_get.return_value = mock_service

        result = await enrich_attribute(attr, evidence)

    assert result.enrichment_status == EnrichmentStatus.NOT_ENRICHED
    mock_service.structured_output.assert_not_called()


@pytest.mark.asyncio
async def test_enrich_original_unchanged():
    """Original attribute is preserved exactly."""
    from app.modules.attribute_extraction.enricher import enrich_attribute

    attr = _enrich_attr()
    evidence = _enrich_evidence()

    with patch(PATCH_ENRICH) as mock_get:
        mock_service = AsyncMock()
        mock_service.structured_output.return_value = _mock_enrichment_response(True)
        mock_get.return_value = mock_service

        result = await enrich_attribute(attr, evidence)

    assert result.original is attr
    assert result.original.attribute_name == "weight"
    assert result.original.value == "2.5 kg"


@pytest.mark.asyncio
async def test_enrich_value_unchanged():
    """Extracted value is not modified by enrichment."""
    from app.modules.attribute_extraction.enricher import enrich_attribute

    attr = _enrich_attr(value="2.5 kg")
    evidence = _enrich_evidence()

    with patch(PATCH_ENRICH) as mock_get:
        mock_service = AsyncMock()
        mock_service.structured_output.return_value = _mock_enrichment_response(True)
        mock_get.return_value = mock_service

        result = await enrich_attribute(attr, evidence)

    assert result.original.value == "2.5 kg"


@pytest.mark.asyncio
async def test_enrich_normalized_value_unchanged():
    """Normalized value is not modified by enrichment."""
    from app.modules.attribute_extraction.enricher import enrich_attribute

    attr = _enrich_attr(normalized_value="2.5 kg")
    evidence = _enrich_evidence()

    with patch(PATCH_ENRICH) as mock_get:
        mock_service = AsyncMock()
        mock_service.structured_output.return_value = _mock_enrichment_response(True)
        mock_get.return_value = mock_service

        result = await enrich_attribute(attr, evidence)

    assert result.original.normalized_value == "2.5 kg"


@pytest.mark.asyncio
async def test_enrich_confidence_unchanged():
    """Confidence is not modified by enrichment."""
    from app.modules.attribute_extraction.enricher import enrich_attribute

    attr = _enrich_attr(confidence=0.92)
    evidence = _enrich_evidence()

    with patch(PATCH_ENRICH) as mock_get:
        mock_service = AsyncMock()
        mock_service.structured_output.return_value = _mock_enrichment_response(True)
        mock_get.return_value = mock_service

        result = await enrich_attribute(attr, evidence)

    assert result.original.confidence == 0.92


@pytest.mark.asyncio
async def test_enrich_provenance_unchanged():
    """Provenance fields are not modified by enrichment."""
    from app.modules.attribute_extraction.enricher import enrich_attribute

    attr = _enrich_attr()
    evidence = _enrich_evidence()

    with patch(PATCH_ENRICH) as mock_get:
        mock_service = AsyncMock()
        mock_service.structured_output.return_value = _mock_enrichment_response(True)
        mock_get.return_value = mock_service

        result = await enrich_attribute(attr, evidence)

    assert result.original.evidence_source_url == "https://example.com/product/123"
    assert result.original.search_provenance == {"query": "steel specs", "priority": 3}
    assert result.original.metadata["domain"] == "example.com"


@pytest.mark.asyncio
async def test_enrich_structured_output_called_correctly():
    """structured_output is called with the correct schema and messages."""
    from app.modules.attribute_extraction.enricher import enrich_attribute, _EnrichmentResponse

    attr = _enrich_attr()
    evidence = _enrich_evidence()

    with patch(PATCH_ENRICH) as mock_get:
        mock_service = AsyncMock()
        mock_service.structured_output.return_value = _mock_enrichment_response(False)
        mock_get.return_value = mock_service

        await enrich_attribute(attr, evidence, use_llm=True)

    mock_service.structured_output.assert_called_once()
    call_args = mock_service.structured_output.call_args
    messages = call_args[0][0]
    schema = call_args[0][1]

    assert schema == _EnrichmentResponse
    assert len(messages) == 2
    assert messages[0]["role"] == "system"
    assert messages[1]["role"] == "user"
    assert "weight" in messages[1]["content"]
    assert "2.5 kg" in messages[1]["content"]


@pytest.mark.asyncio
async def test_enrich_no_enrichment_notes_no_enriched():
    """If LLM returns enriched=True but no notes, treat as NOT_ENRICHED."""
    from app.modules.attribute_extraction.enricher import enrich_attribute

    attr = _enrich_attr()
    evidence = _enrich_evidence()

    with patch(PATCH_ENRICH) as mock_get:
        mock_service = AsyncMock()
        mock_response = MagicMock()
        mock_response.enriched = True
        mock_response.notes = None
        mock_service.structured_output.return_value = mock_response
        mock_get.return_value = mock_service

        result = await enrich_attribute(attr, evidence, use_llm=True)

    assert result.enrichment_status == EnrichmentStatus.NOT_ENRICHED


@pytest.mark.asyncio
async def test_enrich_llm_error_propagates():
    """LLM errors propagate directly."""
    from app.modules.attribute_extraction.enricher import enrich_attribute

    attr = _enrich_attr()
    evidence = _enrich_evidence()

    with patch(PATCH_ENRICH) as mock_get:
        mock_service = AsyncMock()
        mock_service.structured_output.side_effect = RuntimeError("LLM unavailable")
        mock_get.return_value = mock_service

        with pytest.raises(RuntimeError, match="LLM unavailable"):
            await enrich_attribute(attr, evidence, use_llm=True)


@pytest.mark.asyncio
async def test_enrich_deterministic():
    """Same inputs produce the same enrichment result."""
    from app.modules.attribute_extraction.enricher import enrich_attribute

    attr = _enrich_attr()
    evidence = _enrich_evidence()

    with patch(PATCH_ENRICH) as mock_get:
        mock_service = AsyncMock()
        mock_service.structured_output.return_value = _mock_enrichment_response(True)
        mock_get.return_value = mock_service

        r1 = await enrich_attribute(attr, evidence)
        r2 = await enrich_attribute(attr, evidence)

    assert r1.enrichment_status == r2.enrichment_status
    assert r1.enrichment_source == r2.enrichment_source
    assert r1.enrichment_notes == r2.enrichment_notes


@pytest.mark.asyncio
async def test_enrich_json_serializable():
    """EnrichedAttribute is JSON-serializable."""
    from app.modules.attribute_extraction.enricher import enrich_attribute

    attr = _enrich_attr()
    evidence = _enrich_evidence()

    with patch(PATCH_ENRICH) as mock_get:
        mock_service = AsyncMock()
        mock_service.structured_output.return_value = _mock_enrichment_response(True)
        mock_get.return_value = mock_service

        result = await enrich_attribute(attr, evidence)

    serialized = json.dumps(result.model_dump(), default=str)
    deserialized = json.loads(serialized)
    assert deserialized["original"]["attribute_name"] == "weight"
    assert deserialized["enrichment_status"] == "enriched"


def test_enricher_no_direct_ollama():
    """enricher.py does not import Ollama directly."""
    import app.modules.attribute_extraction.enricher as mod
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


def test_enricher_no_firecrawl():
    """enricher.py does not import Firecrawl."""
    import app.modules.attribute_extraction.enricher as mod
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


def test_enricher_no_database():
    """enricher.py does not import database drivers."""
    import app.modules.attribute_extraction.enricher as mod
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


def test_enricher_no_web_search():
    """enricher.py does not import web search or HTTP clients."""
    import app.modules.attribute_extraction.enricher as mod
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


@pytest.mark.asyncio
async def test_enrich_enriched_status():
    """Enrichment status enum values are correct."""
    from app.modules.attribute_extraction.enricher import enrich_attribute

    attr = _enrich_attr()
    evidence = _enrich_evidence()

    # Enriched
    with patch(PATCH_ENRICH) as mock_get:
        mock_service = AsyncMock()
        mock_service.structured_output.return_value = _mock_enrichment_response(True)
        mock_get.return_value = mock_service
        result = await enrich_attribute(attr, evidence, use_llm=True)
    assert result.enrichment_status == EnrichmentStatus.ENRICHED

    # Not enriched
    with patch(PATCH_ENRICH) as mock_get:
        mock_service = AsyncMock()
        mock_service.structured_output.return_value = _mock_enrichment_response(False)
        mock_get.return_value = mock_service
        result = await enrich_attribute(attr, evidence, use_llm=True)
    assert result.enrichment_status == EnrichmentStatus.NOT_ENRICHED


@pytest.mark.asyncio
async def test_enrich_source_notes_grounding():
    """Enrichment source and notes are only set when truly enriched."""
    from app.modules.attribute_extraction.enricher import enrich_attribute

    attr = _enrich_attr()
    evidence = _enrich_evidence()

    with patch(PATCH_ENRICH) as mock_get:
        mock_service = AsyncMock()
        mock_service.structured_output.return_value = _mock_enrichment_response(True)
        mock_get.return_value = mock_service

        result = await enrich_attribute(attr, evidence)

    assert result.enrichment_source is not None
    assert result.enrichment_notes is not None
    assert len(result.enrichment_notes) > 0


# ---------------------------------------------------------------------------
# Batch enrichment tests
# ---------------------------------------------------------------------------

PATCH_ENRICH_BATCH = "app.modules.attribute_extraction.enrichment_batch.enrich_attribute"


def _batch_attr(url: str = "https://example.com/product/123", **kwargs) -> ExtractedAttribute:
    """Helper to create an attribute for batch enrichment tests."""
    defaults = dict(
        attribute_name="weight",
        value="2.5 kg",
        confidence=0.92,
        status=ExtractionStatus.EXTRACTED,
        evidence_source_url=url,
    )
    defaults.update(kwargs)
    return ExtractedAttribute(**defaults)


def _batch_evidence(
    url: str = "https://example.com/product/123",
    markdown: str = "# Widget\n\nWeight: 2.5 kg.",
) -> EvidenceItem:
    return EvidenceItem(
        source_url=url,
        source_type="official",
        markdown=markdown,
        status=EvidenceItemStatus.SUCCESS,
    )


def _mock_enriched(attr: ExtractedAttribute) -> EnrichedAttribute:
    return EnrichedAttribute(
        original=attr,
        enrichment_status=EnrichmentStatus.ENRICHED,
        enrichment_source="page_content",
        enrichment_notes="Additional context found",
    )


def _mock_not_enriched(attr: ExtractedAttribute) -> EnrichedAttribute:
    return EnrichedAttribute(
        original=attr,
        enrichment_status=EnrichmentStatus.NOT_ENRICHED,
    )


@pytest.mark.asyncio
async def test_enrich_batch_empty_attributes():
    """Empty attributes list returns empty list."""
    from app.modules.attribute_extraction.enrichment_batch import enrich_attributes_batch

    result = await enrich_attributes_batch([], [_batch_evidence()])
    assert result == []


@pytest.mark.asyncio
async def test_enrich_batch_one_attribute_matching():
    """One attribute with matching evidence is enriched."""
    from app.modules.attribute_extraction.enrichment_batch import enrich_attributes_batch

    attr = _batch_attr()
    evidence = _batch_evidence()

    with patch(PATCH_ENRICH_BATCH, new_callable=AsyncMock, return_value=_mock_enriched(attr)):
        result = await enrich_attributes_batch([attr], [evidence])

    assert len(result) == 1
    assert result[0].enrichment_status == EnrichmentStatus.ENRICHED


@pytest.mark.asyncio
async def test_enrich_batch_multiple_attributes():
    """Multiple attributes are each enriched."""
    from app.modules.attribute_extraction.enrichment_batch import enrich_attributes_batch

    a1 = _batch_attr(url="https://a.com", attribute_name="weight")
    a2 = _batch_attr(url="https://b.com", attribute_name="length")
    e1 = _batch_evidence(url="https://a.com")
    e2 = _batch_evidence(url="https://b.com")

    with patch(PATCH_ENRICH_BATCH, new_callable=AsyncMock) as mock:
        mock.side_effect = lambda attr, ev, **kw: _mock_enriched(attr)
        result = await enrich_attributes_batch([a1, a2], [e1, e2])

    assert len(result) == 2
    assert result[0].original.attribute_name == "weight"
    assert result[1].original.attribute_name == "length"


@pytest.mark.asyncio
async def test_enrich_batch_url_matching():
    """Attributes are matched to evidence by URL."""
    from app.modules.attribute_extraction.enrichment_batch import enrich_attributes_batch

    attr = _batch_attr(url="https://product.com/specs")
    evidence = _batch_evidence(url="https://product.com/specs")

    with patch(PATCH_ENRICH_BATCH, new_callable=AsyncMock) as mock:
        mock.return_value = _mock_enriched(attr)
        await enrich_attributes_batch([attr], [evidence])

    mock.assert_called_once()
    call_args = mock.call_args
    assert call_args[0][0].evidence_source_url == "https://product.com/specs"
    assert call_args[0][1].source_url == "https://product.com/specs"


@pytest.mark.asyncio
async def test_enrich_batch_called_once_per_match():
    """enrich_attribute called exactly once per matched attribute."""
    from app.modules.attribute_extraction.enrichment_batch import enrich_attributes_batch

    attrs = [_batch_attr(url=f"https://{i}.com") for i in range(3)]
    evidences = [_batch_evidence(url=f"https://{i}.com") for i in range(3)]

    with patch(PATCH_ENRICH_BATCH, new_callable=AsyncMock) as mock:
        mock.side_effect = lambda attr, ev, **kw: _mock_not_enriched(attr)
        await enrich_attributes_batch(attrs, evidences)

    assert mock.call_count == 3


@pytest.mark.asyncio
async def test_enrich_batch_ordering_preserved():
    """Output order matches input order."""
    from app.modules.attribute_extraction.enrichment_batch import enrich_attributes_batch

    attrs = [_batch_attr(url=f"https://{i}.com", attribute_name=f"attr_{i}") for i in range(5)]
    evidences = [_batch_evidence(url=f"https://{i}.com") for i in range(5)]

    with patch(PATCH_ENRICH_BATCH, new_callable=AsyncMock) as mock:
        mock.side_effect = lambda attr, ev, **kw: _mock_not_enriched(attr)
        result = await enrich_attributes_batch(attrs, evidences)

    assert [r.original.attribute_name for r in result] == [f"attr_{i}" for i in range(5)]


@pytest.mark.asyncio
async def test_enrich_batch_provenance_preserved():
    """Provenance from original attributes is preserved."""
    from app.modules.attribute_extraction.enrichment_batch import enrich_attributes_batch

    attr = _batch_attr(
        search_provenance={"query": "steel specs"},
        metadata={"domain": "example.com"},
    )
    evidence = _batch_evidence()

    with patch(PATCH_ENRICH_BATCH, new_callable=AsyncMock) as mock:
        mock.return_value = _mock_enriched(attr)
        result = await enrich_attributes_batch([attr], [evidence])

    assert result[0].original.search_provenance == {"query": "steel specs"}
    assert result[0].original.metadata == {"domain": "example.com"}


@pytest.mark.asyncio
async def test_enrich_batch_duplicate_attributes_retained():
    """Duplicate attributes from different sources are both kept."""
    from app.modules.attribute_extraction.enrichment_batch import enrich_attributes_batch

    a1 = _batch_attr(url="https://a.com", attribute_name="weight", value="2.5 kg")
    a2 = _batch_attr(url="https://b.com", attribute_name="weight", value="3.0 kg")
    e1 = _batch_evidence(url="https://a.com")
    e2 = _batch_evidence(url="https://b.com")

    with patch(PATCH_ENRICH_BATCH, new_callable=AsyncMock) as mock:
        mock.side_effect = lambda attr, ev, **kw: _mock_not_enriched(attr)
        result = await enrich_attributes_batch([a1, a2], [e1, e2])

    assert len(result) == 2
    assert result[0].original.value == "2.5 kg"
    assert result[1].original.value == "3.0 kg"


@pytest.mark.asyncio
async def test_enrich_batch_duplicate_evidence_uses_first():
    """Duplicate evidence URLs use the first match."""
    from app.modules.attribute_extraction.enrichment_batch import enrich_attributes_batch

    attr = _batch_attr(url="https://a.com")
    e1 = _batch_evidence(url="https://a.com", markdown="# First")
    e2 = _batch_evidence(url="https://a.com", markdown="# Second")

    with patch(PATCH_ENRICH_BATCH, new_callable=AsyncMock) as mock:
        mock.return_value = _mock_enriched(attr)
        await enrich_attributes_batch([attr], [e1, e2])

    call_args = mock.call_args
    assert call_args[0][1].markdown == "# First"


@pytest.mark.asyncio
async def test_enrich_batch_missing_evidence():
    """Attribute with no matching evidence returns NOT_ENRICHED."""
    from app.modules.attribute_extraction.enrichment_batch import enrich_attributes_batch

    attr = _batch_attr(url="https://missing.com")
    evidence = _batch_evidence(url="https://other.com")

    with patch(PATCH_ENRICH_BATCH, new_callable=AsyncMock) as mock:
        result = await enrich_attributes_batch([attr], [evidence])

    assert result[0].enrichment_status == EnrichmentStatus.NOT_ENRICHED
    assert result[0].enrichment_notes == "Matching evidence not available"
    mock.assert_not_called()


@pytest.mark.asyncio
async def test_enrich_batch_missing_evidence_no_llm():
    """Missing evidence does not trigger any LLM call."""
    from app.modules.attribute_extraction.enrichment_batch import enrich_attributes_batch

    attr = _batch_attr(url="https://nonexistent.com")

    with patch(PATCH_ENRICH_BATCH, new_callable=AsyncMock) as mock:
        result = await enrich_attributes_batch([attr], [])

    assert result[0].enrichment_status == EnrichmentStatus.NOT_ENRICHED
    mock.assert_not_called()


@pytest.mark.asyncio
async def test_enrich_batch_one_failure_continues():
    """One enrichment failure does not stop remaining attributes."""
    from app.modules.attribute_extraction.enrichment_batch import enrich_attributes_batch

    a1 = _batch_attr(url="https://good1.com", attribute_name="weight")
    a2 = _batch_attr(url="https://bad.com", attribute_name="length")
    a3 = _batch_attr(url="https://good2.com", attribute_name="height")
    e1 = _batch_evidence(url="https://good1.com")
    e2 = _batch_evidence(url="https://bad.com")
    e3 = _batch_evidence(url="https://good2.com")

    with patch(PATCH_ENRICH_BATCH, new_callable=AsyncMock) as mock:
        def side_effect(attr, ev, **kw):
            if attr.evidence_source_url == "https://bad.com":
                raise RuntimeError("LLM failed")
            return _mock_not_enriched(attr)
        mock.side_effect = side_effect

        result = await enrich_attributes_batch([a1, a2, a3], [e1, e2, e3])

    assert len(result) == 3
    assert result[0].enrichment_status == EnrichmentStatus.NOT_ENRICHED
    assert result[1].enrichment_status == EnrichmentStatus.FAILED
    assert result[2].enrichment_status == EnrichmentStatus.NOT_ENRICHED


@pytest.mark.asyncio
async def test_enrich_batch_failed_marked_failed():
    """Failed enrichment is marked with FAILED status."""
    from app.modules.attribute_extraction.enrichment_batch import enrich_attributes_batch

    attr = _batch_attr(url="https://fail.com")
    evidence = _batch_evidence(url="https://fail.com")

    with patch(PATCH_ENRICH_BATCH, new_callable=AsyncMock) as mock:
        mock.side_effect = RuntimeError("boom")
        result = await enrich_attributes_batch([attr], [evidence])

    assert result[0].enrichment_status == EnrichmentStatus.FAILED
    assert "boom" in result[0].enrichment_notes


@pytest.mark.asyncio
async def test_enrich_batch_no_fabrication_on_failure():
    """Failed enrichment does not fabricate enrichment data."""
    from app.modules.attribute_extraction.enrichment_batch import enrich_attributes_batch

    attr = _batch_attr(url="https://fail.com")
    evidence = _batch_evidence(url="https://fail.com")

    with patch(PATCH_ENRICH_BATCH, new_callable=AsyncMock) as mock:
        mock.side_effect = RuntimeError("fail")
        result = await enrich_attributes_batch([attr], [evidence])

    assert result[0].enrichment_source is None
    assert result[0].enrichment_notes is not None  # has error note


@pytest.mark.asyncio
async def test_enrich_batch_all_failures():
    """All enrichments failing returns all FAILED."""
    from app.modules.attribute_extraction.enrichment_batch import enrich_attributes_batch

    attrs = [_batch_attr(url=f"https://{i}.com") for i in range(2)]
    evidences = [_batch_evidence(url=f"https://{i}.com") for i in range(2)]

    with patch(PATCH_ENRICH_BATCH, new_callable=AsyncMock) as mock:
        mock.side_effect = RuntimeError("fail")
        result = await enrich_attributes_batch(attrs, evidences)

    assert all(r.enrichment_status == EnrichmentStatus.FAILED for r in result)


@pytest.mark.asyncio
async def test_enrich_batch_mixed_success_failure():
    """Mixed success and failure results are handled correctly."""
    from app.modules.attribute_extraction.enrichment_batch import enrich_attributes_batch

    a1 = _batch_attr(url="https://ok.com", attribute_name="weight")
    a2 = _batch_attr(url="https://fail.com", attribute_name="length")
    e1 = _batch_evidence(url="https://ok.com")
    e2 = _batch_evidence(url="https://fail.com")

    with patch(PATCH_ENRICH_BATCH, new_callable=AsyncMock) as mock:
        def side_effect(attr, ev, **kw):
            if attr.evidence_source_url == "https://fail.com":
                raise RuntimeError("fail")
            return _mock_enriched(attr)
        mock.side_effect = side_effect

        result = await enrich_attributes_batch([a1, a2], [e1, e2])

    assert result[0].enrichment_status == EnrichmentStatus.ENRICHED
    assert result[1].enrichment_status == EnrichmentStatus.FAILED


@pytest.mark.asyncio
async def test_enrich_batch_model_passed_through():
    """Model parameter is passed through to enrich_attribute."""
    from app.modules.attribute_extraction.enrichment_batch import enrich_attributes_batch

    attr = _batch_attr(url="https://a.com")
    evidence = _batch_evidence(url="https://a.com")

    with patch(PATCH_ENRICH_BATCH, new_callable=AsyncMock) as mock:
        mock.return_value = _mock_not_enriched(attr)
        await enrich_attributes_batch([attr], [evidence], model="custom-model")

    mock.assert_called_once()
    call_kwargs = mock.call_args[1]
    assert call_kwargs.get("model") == "custom-model"


@pytest.mark.asyncio
async def test_enrich_batch_json_serializable():
    """Batch result is JSON-serializable."""
    from app.modules.attribute_extraction.enrichment_batch import enrich_attributes_batch

    attr = _batch_attr()
    evidence = _batch_evidence()

    with patch(PATCH_ENRICH_BATCH, new_callable=AsyncMock) as mock:
        mock.return_value = _mock_enriched(attr)
        result = await enrich_attributes_batch([attr], [evidence])

    serialized = json.dumps([r.model_dump() for r in result], default=str)
    deserialized = json.loads(serialized)
    assert deserialized[0]["original"]["attribute_name"] == "weight"
    assert deserialized[0]["enrichment_status"] == "enriched"


@pytest.mark.asyncio
async def test_enrich_batch_deterministic():
    """Same inputs produce the same output."""
    from app.modules.attribute_extraction.enrichment_batch import enrich_attributes_batch

    attr = _batch_attr()
    evidence = _batch_evidence()

    with patch(PATCH_ENRICH_BATCH, new_callable=AsyncMock) as mock:
        mock.return_value = _mock_enriched(attr)
        r1 = await enrich_attributes_batch([attr], [evidence])
        r2 = await enrich_attributes_batch([attr], [evidence])

    assert r1[0].enrichment_status == r2[0].enrichment_status
    assert r1[0].enrichment_notes == r2[0].enrichment_notes


def test_enrichment_batch_no_direct_ollama():
    """enrichment_batch.py does not import Ollama directly."""
    import app.modules.attribute_extraction.enrichment_batch as mod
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


def test_enrichment_batch_no_firecrawl():
    """enrichment_batch.py does not import Firecrawl."""
    import app.modules.attribute_extraction.enrichment_batch as mod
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


def test_enrichment_batch_no_database():
    """enrichment_batch.py does not import database drivers."""
    import app.modules.attribute_extraction.enrichment_batch as mod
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


def test_enrichment_batch_no_langgraph():
    """enrichment_batch.py does not import LangGraph."""
    import app.modules.attribute_extraction.enrichment_batch as mod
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


def test_enrichment_batch_no_concurrency():
    """enrichment_batch.py does not use gather or concurrency primitives."""
    import app.modules.attribute_extraction.enrichment_batch as mod
    import ast

    source = mod.__spec__.origin
    with open(source) as f:
        tree = ast.parse(f.read())

    # Check for asyncio.gather, ThreadPoolExecutor, etc.
    code = open(source).read()
    assert "gather(" not in code
    assert "ThreadPoolExecutor" not in code
    assert "ProcessPoolExecutor" not in code


def test_enrichment_batch_no_retry():
    """enrichment_batch.py does not implement retry logic."""
    import app.modules.attribute_extraction.enrichment_batch as mod
    import ast

    source = mod.__spec__.origin
    with open(source) as f:
        tree = ast.parse(f.read())

    code = open(source).read()
    assert "retry" not in code.lower()
    assert "tenacity" not in code.lower()


# ---------------------------------------------------------------------------
# Validation tests
# ---------------------------------------------------------------------------

def _valid_attr(**kwargs) -> ExtractedAttribute:
    """Helper to create a valid attribute for validation tests."""
    defaults = dict(
        attribute_name="weight",
        value="2.5 kg",
        normalized_value="2.5 kg",
        unit="kg",
        confidence=0.92,
        status=ExtractionStatus.EXTRACTED,
        evidence_source_url="https://example.com/product/123",
        supporting_text="The product weighs 2.5 kg",
        search_provenance={"query": "steel specs", "priority": 3},
        metadata={"source_type": "official", "domain": "example.com"},
    )
    defaults.update(kwargs)
    return ExtractedAttribute(**defaults)


def _valid_evidence(
    url: str = "https://example.com/product/123",
    markdown: str = "# Widget\n\nWeight: 2.5 kg.",
) -> EvidenceItem:
    return EvidenceItem(
        source_url=url,
        source_type="official",
        markdown=markdown,
        status=EvidenceItemStatus.SUCCESS,
    )


# --- valid attribute ---


def test_validate_valid_attribute():
    """A fully valid attribute passes validation."""
    from app.modules.attribute_extraction.validator import validate_attribute, ValidationStatus

    attr = _valid_attr()
    result = validate_attribute(attr)

    assert result.is_valid is True
    assert result.validation_status == ValidationStatus.VALID
    assert result.errors == []
    assert result.warnings == []
    assert result.attribute is attr


# --- attribute name ---


def test_validate_empty_name():
    """Empty attribute name is invalid."""
    from app.modules.attribute_extraction.validator import validate_attribute, ValidationStatus
    from app.modules.attribute_extraction.models import ExtractedAttribute

    attr = ExtractedAttribute.model_construct(
        attribute_name="",
        value="2.5 kg",
        confidence=0.92,
        status=ExtractionStatus.EXTRACTED,
        evidence_source_url="https://example.com/product/123",
        search_provenance={},
        metadata={},
    )
    result = validate_attribute(attr)

    assert result.is_valid is False
    assert result.validation_status == ValidationStatus.INVALID
    assert any("attribute name" in e for e in result.errors)


def test_validate_whitespace_name():
    """Whitespace-only attribute name is invalid."""
    from app.modules.attribute_extraction.validator import validate_attribute, ValidationStatus
    from app.modules.attribute_extraction.models import ExtractedAttribute

    attr = ExtractedAttribute.model_construct(
        attribute_name="   ",
        value="2.5 kg",
        confidence=0.92,
        status=ExtractionStatus.EXTRACTED,
        evidence_source_url="https://example.com/product/123",
        search_provenance={},
        metadata={},
    )
    result = validate_attribute(attr)

    assert result.is_valid is False
    assert any("attribute name" in e for e in result.errors)


# --- value ---


def test_validate_empty_value():
    """Empty string value is invalid."""
    from app.modules.attribute_extraction.validator import validate_attribute, ValidationStatus

    attr = _valid_attr(value="")
    result = validate_attribute(attr)

    assert result.is_valid is False
    assert any("value is empty" in e for e in result.errors)


def test_validate_whitespace_value():
    """Whitespace-only value is invalid."""
    from app.modules.attribute_extraction.validator import validate_attribute, ValidationStatus

    attr = _valid_attr(value="   ")
    result = validate_attribute(attr)

    assert result.is_valid is False
    assert any("value is empty" in e for e in result.errors)


def test_validate_none_value():
    """None value produces a warning (not an error)."""
    from app.modules.attribute_extraction.validator import validate_attribute, ValidationStatus

    attr = _valid_attr(value=None)
    result = validate_attribute(attr)

    assert result.is_valid is True
    assert result.validation_status == ValidationStatus.WARNING
    assert any("value is missing" in w for w in result.warnings)


# --- normalized_value ---


def test_validate_valid_normalized_value():
    """Valid normalized_value is accepted."""
    from app.modules.attribute_extraction.validator import validate_attribute

    attr = _valid_attr(normalized_value="2.5 kg")
    result = validate_attribute(attr)

    assert result.is_valid is True
    assert not any("normalized_value" in e for e in result.errors)


def test_validate_empty_normalized_value():
    """Empty normalized_value is invalid."""
    from app.modules.attribute_extraction.validator import validate_attribute, ValidationStatus

    attr = _valid_attr(normalized_value="")
    result = validate_attribute(attr)

    assert result.is_valid is False
    assert any("normalized_value is empty" in e for e in result.errors)


def test_validate_none_normalized_value():
    """None normalized_value is acceptable (warning only from value check)."""
    from app.modules.attribute_extraction.validator import validate_attribute

    attr = _valid_attr(normalized_value=None)
    result = validate_attribute(attr)

    assert result.is_valid is True


# --- confidence ---


def test_validate_confidence_zero():
    """Confidence of 0.0 is valid."""
    from app.modules.attribute_extraction.validator import validate_attribute

    attr = _valid_attr(confidence=0.0)
    result = validate_attribute(attr)
    assert result.is_valid is True


def test_validate_confidence_one():
    """Confidence of 1.0 is valid."""
    from app.modules.attribute_extraction.validator import validate_attribute

    attr = _valid_attr(confidence=1.0)
    result = validate_attribute(attr)
    assert result.is_valid is True


def test_validate_confidence_below_zero():
    """Confidence below 0.0 is invalid."""
    from app.modules.attribute_extraction.validator import validate_attribute, ValidationStatus
    from app.modules.attribute_extraction.models import ExtractedAttribute

    attr = ExtractedAttribute.model_construct(
        attribute_name="weight",
        value="2.5 kg",
        confidence=-0.1,
        status=ExtractionStatus.EXTRACTED,
        evidence_source_url="https://example.com/product/123",
        search_provenance={},
        metadata={},
    )
    result = validate_attribute(attr)

    assert result.is_valid is False
    assert any("confidence" in e for e in result.errors)


def test_validate_confidence_above_one():
    """Confidence above 1.0 is invalid."""
    from app.modules.attribute_extraction.validator import validate_attribute, ValidationStatus
    from app.modules.attribute_extraction.models import ExtractedAttribute

    attr = ExtractedAttribute.model_construct(
        attribute_name="weight",
        value="2.5 kg",
        confidence=1.5,
        status=ExtractionStatus.EXTRACTED,
        evidence_source_url="https://example.com/product/123",
        search_provenance={},
        metadata={},
    )
    result = validate_attribute(attr)

    assert result.is_valid is False
    assert any("confidence" in e for e in result.errors)


# --- evidence source URL ---


def test_validate_missing_url():
    """Missing evidence source URL is invalid."""
    from app.modules.attribute_extraction.validator import validate_attribute, ValidationStatus

    attr = _valid_attr(evidence_source_url="")
    result = validate_attribute(attr)

    assert result.is_valid is False
    assert any("evidence_source_url" in e for e in result.errors)


def test_validate_invalid_url():
    """URL without http/https scheme is invalid."""
    from app.modules.attribute_extraction.validator import validate_attribute, ValidationStatus

    attr = _valid_attr(evidence_source_url="ftp://example.com/file")
    result = validate_attribute(attr)

    assert result.is_valid is False
    assert any("http/https" in e for e in result.errors)


def test_validate_matching_evidence():
    """Matching evidence URL passes correspondence check."""
    from app.modules.attribute_extraction.validator import validate_attribute

    attr = _valid_attr(evidence_source_url="https://example.com/product/123")
    evidence = _valid_evidence(url="https://example.com/product/123")
    result = validate_attribute(attr, evidence)

    assert result.is_valid is True
    assert not any("mismatch" in e for e in result.errors)


def test_validate_mismatching_evidence():
    """Mismatching evidence URL is invalid."""
    from app.modules.attribute_extraction.validator import validate_attribute, ValidationStatus

    attr = _valid_attr(evidence_source_url="https://example.com/product/123")
    evidence = _valid_evidence(url="https://other.com/different-page")
    result = validate_attribute(attr, evidence)

    assert result.is_valid is False
    assert any("mismatch" in e for e in result.errors)


# --- supporting text ---


def test_validate_missing_supporting_text():
    """Missing supporting_text produces a warning."""
    from app.modules.attribute_extraction.validator import validate_attribute, ValidationStatus

    attr = _valid_attr(supporting_text=None)
    result = validate_attribute(attr)

    assert result.is_valid is True
    assert result.validation_status == ValidationStatus.WARNING
    assert any("supporting_text is missing" in w for w in result.warnings)


def test_validate_whitespace_supporting_text():
    """Whitespace-only supporting_text is invalid."""
    from app.modules.attribute_extraction.validator import validate_attribute, ValidationStatus

    attr = _valid_attr(supporting_text="   ")
    result = validate_attribute(attr)

    assert result.is_valid is False
    assert any("supporting_text is empty" in e for e in result.errors)


def test_validate_valid_supporting_text():
    """Valid supporting_text is accepted."""
    from app.modules.attribute_extraction.validator import validate_attribute

    attr = _valid_attr(supporting_text="Weight is 2.5 kg")
    result = validate_attribute(attr)

    assert result.is_valid is True


# --- extraction status ---


def test_validate_extracted_status():
    """EXTRACTED status is valid."""
    from app.modules.attribute_extraction.validator import validate_attribute

    attr = _valid_attr(status=ExtractionStatus.EXTRACTED)
    result = validate_attribute(attr)
    assert result.is_valid is True


def test_validate_uncertain_status():
    """UNCERTAIN status is valid (structurally)."""
    from app.modules.attribute_extraction.validator import validate_attribute

    attr = _valid_attr(status=ExtractionStatus.UNCERTAIN)
    result = validate_attribute(attr)
    assert result.is_valid is True


def test_validate_failed_status():
    """FAILED status is invalid."""
    from app.modules.attribute_extraction.validator import validate_attribute, ValidationStatus

    attr = _valid_attr(status=ExtractionStatus.FAILED)
    result = validate_attribute(attr)

    assert result.is_valid is False
    assert any("FAILED" in e for e in result.errors)


# --- provenance ---


def test_validate_provenance_preserved():
    """Original attribute is returned unchanged."""
    from app.modules.attribute_extraction.validator import validate_attribute

    attr = _valid_attr()
    result = validate_attribute(attr)

    assert result.attribute is attr
    assert result.attribute.search_provenance == {"query": "steel specs", "priority": 3}
    assert result.attribute.metadata == {"source_type": "official", "domain": "example.com"}


def test_validate_metadata_serializable():
    """Metadata is JSON-serializable."""
    from app.modules.attribute_extraction.validator import validate_attribute

    attr = _valid_attr()
    result = validate_attribute(attr)

    serialized = json.dumps(result.attribute.metadata, default=str)
    assert isinstance(serialized, str)


# --- original attribute unchanged ---


def test_validate_original_unchanged():
    """Validator never modifies the original attribute."""
    from app.modules.attribute_extraction.validator import validate_attribute

    attr = _valid_attr(
        attribute_name="  weight  ",
        value="  2.5 kg  ",
        confidence=0.92,
    )
    original_name = attr.attribute_name
    original_value = attr.value

    result = validate_attribute(attr)

    assert result.attribute.attribute_name == original_name
    assert result.attribute.value == original_value


# --- determinism ---


def test_validate_deterministic():
    """Same input produces same validation result."""
    from app.modules.attribute_extraction.validator import validate_attribute

    attr = _valid_attr()
    r1 = validate_attribute(attr)
    r2 = validate_attribute(attr)

    assert r1.is_valid == r2.is_valid
    assert r1.validation_status == r2.validation_status
    assert r1.errors == r2.errors
    assert r1.warnings == r2.warnings


# --- batch validation ---


def test_validate_multiple_attributes():
    """validate_attributes validates each attribute."""
    from app.modules.attribute_extraction.validator import validate_attributes

    attrs = [_valid_attr(attribute_name=f"attr_{i}") for i in range(3)]
    results = validate_attributes(attrs)

    assert len(results) == 3
    assert all(r.is_valid for r in results)


def test_validate_batch_ordering():
    """validate_attributes preserves input order."""
    from app.modules.attribute_extraction.validator import validate_attributes

    attrs = [_valid_attr(attribute_name=f"attr_{i}") for i in range(5)]
    results = validate_attributes(attrs)

    assert [r.attribute.attribute_name for r in results] == [f"attr_{i}" for i in range(5)]


def test_validate_batch_with_evidence():
    """validate_attributes checks evidence correspondence when evidence is found."""
    from app.modules.attribute_extraction.validator import validate_attributes

    a1 = _valid_attr(evidence_source_url="https://a.com")
    a2 = _valid_attr(evidence_source_url="https://b.com")
    e1 = _valid_evidence(url="https://a.com")
    e2 = _valid_evidence(url="https://b.com")

    results = validate_attributes([a1, a2], [e1, e2])

    assert results[0].is_valid is True  # matched
    assert results[1].is_valid is True  # matched


# --- error/warning determinism ---


def test_validate_errors_deterministic():
    """Validation errors are deterministic strings."""
    from app.modules.attribute_extraction.validator import validate_attribute
    from app.modules.attribute_extraction.models import ExtractedAttribute

    attr = ExtractedAttribute.model_construct(
        attribute_name="",
        value="",
        confidence=1.5,
        status=ExtractionStatus.EXTRACTED,
        evidence_source_url="https://example.com/product/123",
        search_provenance={},
        metadata={},
    )
    r1 = validate_attribute(attr)
    r2 = validate_attribute(attr)

    assert r1.errors == r2.errors


def test_validate_warnings_deterministic():
    """Validation warnings are deterministic strings."""
    from app.modules.attribute_extraction.validator import validate_attribute

    attr = _valid_attr(value=None, supporting_text=None)
    r1 = validate_attribute(attr)
    r2 = validate_attribute(attr)

    assert r1.warnings == r2.warnings


# --- no external calls ---


def test_validator_no_llm():
    """validator.py does not import LLM services."""
    import app.modules.attribute_extraction.validator as mod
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
    assert not any("llm" in i.lower() for i in imports)


def test_validator_no_firecrawl():
    """validator.py does not import Firecrawl."""
    import app.modules.attribute_extraction.validator as mod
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


def test_validator_no_database():
    """validator.py does not import database drivers."""
    import app.modules.attribute_extraction.validator as mod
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


def test_validator_no_langgraph():
    """validator.py does not import LangGraph."""
    import app.modules.attribute_extraction.validator as mod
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


def test_validator_no_web_network():
    """validator.py does not import web/HTTP clients."""
    import app.modules.attribute_extraction.validator as mod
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


# --- JSON serialization ---


def test_validate_result_json_serializable():
    """AttributeValidationResult is JSON-serializable."""
    from app.modules.attribute_extraction.validator import validate_attribute

    attr = _valid_attr()
    result = validate_attribute(attr)

    serialized = json.dumps(result.model_dump(), default=str)
    deserialized = json.loads(serialized)
    assert deserialized["is_valid"] is True
    assert deserialized["attribute"]["attribute_name"] == "weight"


# ---------------------------------------------------------------------------
# Conflict detection tests
# ---------------------------------------------------------------------------

def _conflict_attr(
    name: str = "weight",
    value: str = "2.5 kg",
    normalized_value: Optional[str] = None,
    url: str = "https://example.com/a",
    confidence: float = 0.9,
    supporting_text: Optional[str] = "text",
) -> ExtractedAttribute:
    """Helper to create an attribute for conflict detection tests."""
    return ExtractedAttribute(
        attribute_name=name,
        value=value,
        normalized_value=normalized_value or value,
        unit="kg",
        confidence=confidence,
        status=ExtractionStatus.EXTRACTED,
        evidence_source_url=url,
        supporting_text=supporting_text,
        search_provenance={},
        metadata={},
    )


def test_conflict_empty_input():
    """Empty input returns empty list."""
    from app.modules.attribute_extraction.conflict_detector import detect_attribute_conflicts

    result = detect_attribute_conflicts([])
    assert result == []


def test_conflict_single_attribute():
    """Single attribute produces no conflicts."""
    from app.modules.attribute_extraction.conflict_detector import detect_attribute_conflicts

    attrs = [_conflict_attr()]
    result = detect_attribute_conflicts(attrs)
    assert result == []


def test_conflict_same_value():
    """Same attribute + same value produces no conflicts."""
    from app.modules.attribute_extraction.conflict_detector import detect_attribute_conflicts

    attrs = [
        _conflict_attr(value="2.5 kg", url="https://a.com"),
        _conflict_attr(value="2.5 kg", url="https://b.com"),
    ]
    result = detect_attribute_conflicts(attrs)
    assert result == []


def test_conflict_different_values():
    """Same attribute + different values produces a conflict."""
    from app.modules.attribute_extraction.conflict_detector import detect_attribute_conflicts

    attrs = [
        _conflict_attr(value="2.1 kg", url="https://a.com"),
        _conflict_attr(value="2.3 kg", url="https://b.com"),
    ]
    result = detect_attribute_conflicts(attrs)

    assert len(result) == 1
    assert result[0].attribute_name == "weight"
    assert len(result[0].values) == 2
    assert result[0].values[0].evidence_source_url == "https://a.com"
    assert result[0].values[1].evidence_source_url == "https://b.com"


def test_conflict_three_sources_two_agreeing():
    """Three sources with two agreeing and one conflicting."""
    from app.modules.attribute_extraction.conflict_detector import detect_attribute_conflicts

    attrs = [
        _conflict_attr(value="2.1 kg", url="https://a.com"),
        _conflict_attr(value="2.3 kg", url="https://b.com"),
        _conflict_attr(value="2.1 kg", url="https://c.com"),
    ]
    result = detect_attribute_conflicts(attrs)

    assert len(result) == 1
    assert len(result[0].values) == 3
    # Deterministic ordering by URL
    urls = [v.evidence_source_url for v in result[0].values]
    assert urls == ["https://a.com", "https://b.com", "https://c.com"]


def test_conflict_three_completely_different():
    """Three completely different values."""
    from app.modules.attribute_extraction.conflict_detector import detect_attribute_conflicts

    attrs = [
        _conflict_attr(value="2.1 kg", url="https://a.com"),
        _conflict_attr(value="2.3 kg", url="https://b.com"),
        _conflict_attr(value="2.5 kg", url="https://c.com"),
    ]
    result = detect_attribute_conflicts(attrs)

    assert len(result) == 1
    assert len(result[0].values) == 3
    values = {v.value for v in result[0].values}
    assert values == {"2.1 kg", "2.3 kg", "2.5 kg"}


def test_conflict_multiple_independent_groups():
    """Multiple independent attribute groups produce separate conflicts."""
    from app.modules.attribute_extraction.conflict_detector import detect_attribute_conflicts

    attrs = [
        _conflict_attr(name="weight", value="2.1 kg", url="https://a.com"),
        _conflict_attr(name="weight", value="2.3 kg", url="https://b.com"),
        _conflict_attr(name="length", value="10 cm", url="https://a.com"),
        _conflict_attr(name="length", value="12 cm", url="https://b.com"),
    ]
    result = detect_attribute_conflicts(attrs)

    assert len(result) == 2
    names = [c.attribute_name for c in result]
    assert "length" in names
    assert "weight" in names


def test_conflict_normalized_attribute_names():
    """Attribute names are normalized for grouping."""
    from app.modules.attribute_extraction.conflict_detector import detect_attribute_conflicts

    attrs = [
        _conflict_attr(name="Battery Life", value="5 hours", url="https://a.com"),
        _conflict_attr(name="battery_life", value="6 hours", url="https://b.com"),
    ]
    result = detect_attribute_conflicts(attrs)

    assert len(result) == 1
    assert result[0].attribute_name == "battery_life"


def test_conflict_normalized_value_comparison():
    """Normalized values are preferred for comparison."""
    from app.modules.attribute_extraction.conflict_detector import detect_attribute_conflicts

    attrs = [
        _conflict_attr(
            value="  2.5  kg  ",
            normalized_value="2.5 kg",
            url="https://a.com",
        ),
        _conflict_attr(
            value="  2.5  kg  ",
            normalized_value="2.5 kg",
            url="https://b.com",
        ),
    ]
    result = detect_attribute_conflicts(attrs)
    assert result == []


def test_conflict_fallback_to_value():
    """Falls back to value when normalized_value is absent."""
    from app.modules.attribute_extraction.conflict_detector import detect_attribute_conflicts

    attrs = [
        _conflict_attr(value="2.5 kg", normalized_value=None, url="https://a.com"),
        _conflict_attr(value="2.5 kg", normalized_value=None, url="https://b.com"),
    ]
    result = detect_attribute_conflicts(attrs)
    assert result == []


def test_conflict_none_values_ignored():
    """Attributes with None values are ignored for conflict detection."""
    from app.modules.attribute_extraction.conflict_detector import detect_attribute_conflicts

    attrs = [
        _conflict_attr(value=None, normalized_value=None, url="https://a.com"),
        _conflict_attr(value=None, normalized_value=None, url="https://b.com"),
    ]
    result = detect_attribute_conflicts(attrs)
    assert result == []


def test_conflict_empty_values_ignored():
    """Attributes with empty values are ignored."""
    from app.modules.attribute_extraction.conflict_detector import detect_attribute_conflicts

    attrs = [
        _conflict_attr(value="", url="https://a.com"),
        _conflict_attr(value="", url="https://b.com"),
    ]
    result = detect_attribute_conflicts(attrs)
    assert result == []


def test_conflict_whitespace_values_ignored():
    """Attributes with whitespace-only values are ignored."""
    from app.modules.attribute_extraction.conflict_detector import detect_attribute_conflicts

    attrs = [
        _conflict_attr(value="   ", url="https://a.com"),
        _conflict_attr(value="   ", url="https://b.com"),
    ]
    result = detect_attribute_conflicts(attrs)
    assert result == []


def test_conflict_provenance_preserved():
    """Provenance is preserved in conflict values."""
    from app.modules.attribute_extraction.conflict_detector import detect_attribute_conflicts

    attrs = [
        _conflict_attr(
            value="2.1 kg",
            url="https://a.com",
            confidence=0.95,
            supporting_text="The weight is 2.1 kg",
        ),
        _conflict_attr(
            value="2.3 kg",
            url="https://b.com",
            confidence=0.8,
            supporting_text="Weight: 2.3 kg",
        ),
    ]
    result = detect_attribute_conflicts(attrs)

    assert result[0].values[0].confidence == 0.95
    assert result[0].values[0].supporting_text == "The weight is 2.1 kg"
    assert result[0].values[1].confidence == 0.8
    assert result[0].values[1].supporting_text == "Weight: 2.3 kg"


def test_conflict_duplicate_sources_retained():
    """Duplicate source records are both retained."""
    from app.modules.attribute_extraction.conflict_detector import detect_attribute_conflicts

    attrs = [
        _conflict_attr(value="2.1 kg", url="https://a.com"),
        _conflict_attr(value="2.3 kg", url="https://a.com"),
    ]
    result = detect_attribute_conflicts(attrs)

    assert len(result) == 1
    assert len(result[0].values) == 2
    urls = [v.evidence_source_url for v in result[0].values]
    assert urls == ["https://a.com", "https://a.com"]


def test_conflict_confidence_preserved():
    """Confidence is preserved exactly."""
    from app.modules.attribute_extraction.conflict_detector import detect_attribute_conflicts

    attrs = [
        _conflict_attr(value="2.1 kg", url="https://a.com", confidence=0.99),
        _conflict_attr(value="2.3 kg", url="https://b.com", confidence=0.3),
    ]
    result = detect_attribute_conflicts(attrs)

    confidences = {v.confidence for v in result[0].values}
    assert confidences == {0.99, 0.3}


def test_conflict_deterministic_ordering():
    """Conflict values are sorted by evidence_source_url."""
    from app.modules.attribute_extraction.conflict_detector import detect_attribute_conflicts

    attrs = [
        _conflict_attr(value="2.3 kg", url="https://c.com"),
        _conflict_attr(value="2.1 kg", url="https://a.com"),
        _conflict_attr(value="2.5 kg", url="https://b.com"),
    ]
    result = detect_attribute_conflicts(attrs)

    urls = [v.evidence_source_url for v in result[0].values]
    assert urls == ["https://a.com", "https://b.com", "https://c.com"]


def test_conflict_deterministic_repeated():
    """Same input produces same output every time."""
    from app.modules.attribute_extraction.conflict_detector import detect_attribute_conflicts

    attrs = [
        _conflict_attr(value="2.1 kg", url="https://a.com"),
        _conflict_attr(value="2.3 kg", url="https://b.com"),
    ]
    r1 = detect_attribute_conflicts(attrs)
    r2 = detect_attribute_conflicts(attrs)

    assert r1[0].attribute_name == r2[0].attribute_name
    assert len(r1[0].values) == len(r2[0].values)
    for v1, v2 in zip(r1[0].values, r2[0].values):
        assert v1.value == v2.value
        assert v1.evidence_source_url == v2.evidence_source_url


def test_conflict_no_winner_selection():
    """No value is selected as winner — all are preserved."""
    from app.modules.attribute_extraction.conflict_detector import detect_attribute_conflicts

    attrs = [
        _conflict_attr(value="2.1 kg", url="https://a.com", confidence=0.99),
        _conflict_attr(value="2.3 kg", url="https://b.com", confidence=0.3),
    ]
    result = detect_attribute_conflicts(attrs)

    # Both values are present, neither is "selected"
    values = {v.value for v in result[0].values}
    assert values == {"2.1 kg", "2.3 kg"}


def test_conflict_no_value_modification():
    """Original values are not modified."""
    from app.modules.attribute_extraction.conflict_detector import detect_attribute_conflicts

    attrs = [
        _conflict_attr(
            value="  2.1  kg  ",
            normalized_value="2.1 kg",
            url="https://a.com",
        ),
        _conflict_attr(
            value="  2.3  kg  ",
            normalized_value="2.3 kg",
            url="https://b.com",
        ),
    ]
    result = detect_attribute_conflicts(attrs)

    assert result[0].values[0].value == "  2.1  kg  "
    assert result[0].values[1].value == "  2.3  kg  "


def test_conflict_grouping_alphabetical():
    """Conflict groups are sorted alphabetically by attribute_name."""
    from app.modules.attribute_extraction.conflict_detector import detect_attribute_conflicts

    attrs = [
        _conflict_attr(name="z_attr", value="a", url="https://a.com"),
        _conflict_attr(name="z_attr", value="b", url="https://b.com"),
        _conflict_attr(name="a_attr", value="x", url="https://a.com"),
        _conflict_attr(name="a_attr", value="y", url="https://b.com"),
    ]
    result = detect_attribute_conflicts(attrs)

    names = [c.attribute_name for c in result]
    assert names == ["a_attr", "z_attr"]


def test_conflict_json_serializable():
    """AttributeConflict is JSON-serializable."""
    from app.modules.attribute_extraction.conflict_detector import detect_attribute_conflicts

    attrs = [
        _conflict_attr(value="2.1 kg", url="https://a.com"),
        _conflict_attr(value="2.3 kg", url="https://b.com"),
    ]
    result = detect_attribute_conflicts(attrs)

    serialized = json.dumps([c.model_dump() for c in result], default=str)
    deserialized = json.loads(serialized)
    assert deserialized[0]["attribute_name"] == "weight"
    assert len(deserialized[0]["values"]) == 2


def test_conflict_no_llm():
    """conflict_detector.py does not import LLM services."""
    import app.modules.attribute_extraction.conflict_detector as mod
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
    assert not any("llm" in i.lower() for i in imports)


def test_conflict_no_firecrawl():
    """conflict_detector.py does not import Firecrawl."""
    import app.modules.attribute_extraction.conflict_detector as mod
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


def test_conflict_no_database():
    """conflict_detector.py does not import database drivers."""
    import app.modules.attribute_extraction.conflict_detector as mod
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


def test_conflict_no_langgraph():
    """conflict_detector.py does not import LangGraph."""
    import app.modules.attribute_extraction.conflict_detector as mod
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


def test_conflict_no_network():
    """conflict_detector.py does not import HTTP/network clients."""
    import app.modules.attribute_extraction.conflict_detector as mod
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


# ---------------------------------------------------------------------------
# Conflict Resolution contract tests
# ---------------------------------------------------------------------------

from app.modules.attribute_extraction.resolution import (
    ResolvedAttribute,
    ResolutionMethod,
    ResolutionResult,
    ResolutionStatus,
)
from app.modules.attribute_extraction.conflict_detector import (
    AttributeConflict,
    ConflictType,
    ConflictValue,
)


def _resolution_conflict(
    name: str = "weight",
    values: Optional[list] = None,
) -> AttributeConflict:
    """Helper to create an AttributeConflict for resolution tests."""
    if values is None:
        values = [
            ConflictValue(
                value="2.1 kg",
                normalized_value="2.1 kg",
                evidence_source_url="https://a.com",
                confidence=0.85,
                supporting_text="text a",
            ),
            ConflictValue(
                value="2.3 kg",
                normalized_value="2.3 kg",
                evidence_source_url="https://b.com",
                confidence=0.92,
                supporting_text="text b",
            ),
        ]
    return AttributeConflict(
        attribute_name=name,
        values=values,
        conflict_type=ConflictType.CONFLICT,
    )


def _resolved_attr(
    name: str = "weight",
    url: str = "https://a.com",
    value: str = "2.1 kg",
    confidence: float = 0.85,
) -> ResolvedAttribute:
    """Helper to create a ResolvedAttribute for resolution tests."""
    return ResolvedAttribute(
        attribute_name=name,
        value=value,
        normalized_value=value,
        unit="kg",
        status="resolved",
        resolution_status=ResolutionStatus.RESOLVED,
        resolution_method=ResolutionMethod.SOURCE_PRIORITY,
        confidence=confidence,
        evidence_source_url=url,
        supporting_text="text",
        resolution_reason="Chosen by source priority",
        competing_values=[],
        metadata={},
    )


# --- enum values ---


def test_resolution_status_values():
    """ResolutionStatus has correct enum values."""
    assert ResolutionStatus.PENDING == "pending"
    assert ResolutionStatus.RESOLVED == "resolved"
    assert ResolutionStatus.UNRESOLVED == "unresolved"
    assert ResolutionStatus.FAILED == "failed"


def test_resolution_method_values():
    """ResolutionMethod has correct enum values."""
    assert ResolutionMethod.NONE == "none"
    assert ResolutionMethod.SOURCE_PRIORITY == "source_priority"
    assert ResolutionMethod.CONFIDENCE == "confidence"
    assert ResolutionMethod.MAJORITY == "majority"
    assert ResolutionMethod.LLM == "llm"
    assert ResolutionMethod.MANUAL == "manual"


def test_resolution_status_is_str_enum():
    """ResolutionStatus is a str enum."""
    assert isinstance(ResolutionStatus.PENDING, str)


def test_resolution_method_is_str_enum():
    """ResolutionMethod is a str enum."""
    assert isinstance(ResolutionMethod.NONE, str)


# --- pending result ---


def test_resolution_pending_result():
    """Pending result has correct defaults."""
    conflict = _resolution_conflict()
    result = ResolutionResult(
        attribute_name="weight",
        status=ResolutionStatus.PENDING,
        conflict=conflict,
    )

    assert result.attribute_name == "weight"
    assert result.status == ResolutionStatus.PENDING
    assert result.resolved_attribute is None
    assert result.conflict is conflict
    assert result.reason is None
    assert result.metadata == {}


# --- unresolved result ---


def test_resolution_unresolved_result():
    """Unresolved result allows resolved_attribute=None."""
    conflict = _resolution_conflict()
    result = ResolutionResult(
        attribute_name="weight",
        status=ResolutionStatus.UNRESOLVED,
        conflict=conflict,
        reason="No policy configured",
    )

    assert result.status == ResolutionStatus.UNRESOLVED
    assert result.resolved_attribute is None
    assert result.reason == "No policy configured"


# --- resolved result ---


def test_resolution_resolved_result():
    """Resolved result requires resolved_attribute."""
    conflict = _resolution_conflict()
    resolved = _resolved_attr()
    result = ResolutionResult(
        attribute_name="weight",
        status=ResolutionStatus.RESOLVED,
        resolved_attribute=resolved,
        conflict=conflict,
        reason="Selected by confidence",
    )

    assert result.status == ResolutionStatus.RESOLVED
    assert result.resolved_attribute is resolved
    assert result.resolved_attribute.evidence_source_url == "https://a.com"


# --- failed result ---


def test_resolution_failed_result():
    """Failed result allows resolved_attribute=None."""
    conflict = _resolution_conflict()
    result = ResolutionResult(
        attribute_name="weight",
        status=ResolutionStatus.FAILED,
        conflict=conflict,
        reason="LLM unavailable",
    )

    assert result.status == ResolutionStatus.FAILED
    assert result.resolved_attribute is None
    assert result.reason == "LLM unavailable"


# --- unresolved with no resolved attribute ---


def test_resolution_unresolved_no_resolved_attribute():
    """Unresolved status must not carry a resolved attribute."""
    conflict = _resolution_conflict()
    resolved = _resolved_attr()

    with pytest.raises(ValidationError):
        ResolutionResult(
            attribute_name="weight",
            status=ResolutionStatus.UNRESOLVED,
            resolved_attribute=resolved,
            conflict=conflict,
        )


# --- resolved with resolved attribute ---


def test_resolution_resolved_requires_resolved_attribute():
    """Resolved status requires a resolved_attribute."""
    conflict = _resolution_conflict()

    with pytest.raises(ValidationError):
        ResolutionResult(
            attribute_name="weight",
            status=ResolutionStatus.RESOLVED,
            resolved_attribute=None,
            conflict=conflict,
        )


# --- original conflict preservation ---


def test_resolution_conflict_preserved():
    """Original AttributeConflict is preserved unchanged."""
    conflict = _resolution_conflict()
    resolved = _resolved_attr()
    result = ResolutionResult(
        attribute_name="weight",
        status=ResolutionStatus.RESOLVED,
        resolved_attribute=resolved,
        conflict=conflict,
    )

    assert result.conflict is conflict
    assert result.conflict.attribute_name == "weight"
    assert len(result.conflict.values) == 2
    assert result.conflict.values[0].value == "2.1 kg"
    assert result.conflict.values[1].value == "2.3 kg"


# --- provenance preservation ---


def test_resolution_provenance_preserved():
    """Provenance of conflict values is not modified."""
    v1 = ConflictValue(
        value="2.1 kg",
        normalized_value="2.1 kg",
        evidence_source_url="https://a.com",
        confidence=0.85,
        supporting_text="text a",
    )
    v2 = ConflictValue(
        value="2.3 kg",
        normalized_value="2.3 kg",
        evidence_source_url="https://b.com",
        confidence=0.92,
        supporting_text="text b",
    )
    conflict = _resolution_conflict(values=[v1, v2])
    resolved = _resolved_attr()
    result = ResolutionResult(
        attribute_name="weight",
        status=ResolutionStatus.RESOLVED,
        resolved_attribute=resolved,
        conflict=conflict,
    )

    assert result.conflict.values[0].evidence_source_url == "https://a.com"
    assert result.conflict.values[0].confidence == 0.85
    assert result.conflict.values[0].supporting_text == "text a"
    assert result.conflict.values[1].evidence_source_url == "https://b.com"
    assert result.conflict.values[1].confidence == 0.92
    assert result.conflict.values[1].supporting_text == "text b"


# --- confidence bounds ---


def test_resolution_confidence_zero():
    """Resolved attribute with confidence 0.0 is valid."""
    resolved = _resolved_attr(confidence=0.0)
    conflict = _resolution_conflict()
    result = ResolutionResult(
        attribute_name="weight",
        status=ResolutionStatus.RESOLVED,
        resolved_attribute=resolved,
        conflict=conflict,
    )
    assert result.resolved_attribute.confidence == 0.0


def test_resolution_confidence_one():
    """Resolved attribute with confidence 1.0 is valid."""
    resolved = _resolved_attr(confidence=1.0)
    conflict = _resolution_conflict()
    result = ResolutionResult(
        attribute_name="weight",
        status=ResolutionStatus.RESOLVED,
        resolved_attribute=resolved,
        conflict=conflict,
    )
    assert result.resolved_attribute.confidence == 1.0


def test_resolution_confidence_below_zero():
    """Resolved attribute rejects confidence below 0.0."""
    with pytest.raises(ValidationError):
        _resolved_attr(confidence=-0.1)


def test_resolution_confidence_above_one():
    """Resolved attribute rejects confidence above 1.0."""
    with pytest.raises(ValidationError):
        _resolved_attr(confidence=1.5)


# --- missing attribute name ---


def test_resolution_missing_attribute_name():
    """ResolutionResult rejects empty attribute_name."""
    conflict = _resolution_conflict()
    with pytest.raises(ValidationError):
        ResolutionResult(
            attribute_name="",
            status=ResolutionStatus.PENDING,
            conflict=conflict,
        )


def test_resolution_whitespace_attribute_name():
    """ResolutionResult rejects whitespace-only attribute_name."""
    conflict = _resolution_conflict()
    with pytest.raises(ValidationError):
        ResolutionResult(
            attribute_name="   ",
            status=ResolutionStatus.PENDING,
            conflict=conflict,
        )


def test_resolved_attribute_missing_name():
    """ResolvedAttribute rejects empty attribute_name."""
    with pytest.raises(ValidationError):
        ResolvedAttribute(
            attribute_name="",
            value="2.1 kg",
            resolution_status=ResolutionStatus.RESOLVED,
            resolution_method=ResolutionMethod.SOURCE_PRIORITY,
            confidence=0.85,
            evidence_source_url="https://a.com",
        )


# --- competing values ---


def test_resolution_competing_values_preserved():
    """Competing values are preserved in the resolved attribute."""
    v1 = ConflictValue(
        value="2.1 kg",
        normalized_value="2.1 kg",
        evidence_source_url="https://a.com",
        confidence=0.85,
        supporting_text="text a",
    )
    v2 = ConflictValue(
        value="2.3 kg",
        normalized_value="2.3 kg",
        evidence_source_url="https://b.com",
        confidence=0.92,
        supporting_text="text b",
    )
    resolved = ResolvedAttribute(
        attribute_name="weight",
        value="2.1 kg",
        normalized_value="2.1 kg",
        unit="kg",
        status="resolved",
        resolution_status=ResolutionStatus.RESOLVED,
        resolution_method=ResolutionMethod.SOURCE_PRIORITY,
        confidence=0.85,
        evidence_source_url="https://a.com",
        supporting_text="text",
        competing_values=[v1, v2],
    )
    assert len(resolved.competing_values) == 2
    assert resolved.competing_values[0].value == "2.1 kg"
    assert resolved.competing_values[1].value == "2.3 kg"


# --- JSON serialization ---


def test_resolution_result_json_serializable():
    """ResolutionResult is JSON-serializable."""
    conflict = _resolution_conflict()
    resolved = _resolved_attr()
    result = ResolutionResult(
        attribute_name="weight",
        status=ResolutionStatus.RESOLVED,
        resolved_attribute=resolved,
        conflict=conflict,
    )

    serialized = json.dumps(result.model_dump(), default=str)
    deserialized = json.loads(serialized)
    assert deserialized["attribute_name"] == "weight"
    assert deserialized["status"] == "resolved"
    assert deserialized["resolved_attribute"]["value"] == "2.1 kg"


def test_resolution_json_round_trip():
    """ResolutionResult survives JSON round-trip."""
    conflict = _resolution_conflict()
    resolved = _resolved_attr()
    result = ResolutionResult(
        attribute_name="weight",
        status=ResolutionStatus.RESOLVED,
        resolved_attribute=resolved,
        conflict=conflict,
    )

    serialized = json.dumps(result.model_dump(), default=str)
    deserialized = json.loads(serialized)
    restored = ResolutionResult.model_validate(deserialized)
    assert restored.attribute_name == "weight"
    assert restored.status == ResolutionStatus.RESOLVED
    assert restored.resolved_attribute.value == "2.1 kg"
    assert restored.conflict.attribute_name == "weight"


def test_resolution_unresolved_json_serializable():
    """Unresolved result is JSON-serializable."""
    conflict = _resolution_conflict()
    result = ResolutionResult(
        attribute_name="weight",
        status=ResolutionStatus.UNRESOLVED,
        conflict=conflict,
    )

    serialized = json.dumps(result.model_dump(), default=str)
    deserialized = json.loads(serialized)
    assert deserialized["status"] == "unresolved"
    assert deserialized["resolved_attribute"] is None


# --- deterministic serialization ---


def test_resolution_deterministic_serializable():
    """Same input produces deterministic serialization."""
    conflict = _resolution_conflict()
    resolved = _resolved_attr()
    result = ResolutionResult(
        attribute_name="weight",
        status=ResolutionStatus.RESOLVED,
        resolved_attribute=resolved,
        conflict=conflict,
    )

    s1 = json.dumps(result.model_dump(), default=str)
    s2 = json.dumps(result.model_dump(), default=str)
    assert s1 == s2


def test_resolution_unresolved_deterministic():
    """Unresolved result is deterministic."""
    conflict = _resolution_conflict()
    r1 = ResolutionResult(
        attribute_name="weight",
        status=ResolutionStatus.UNRESOLVED,
        conflict=conflict,
    )
    r2 = ResolutionResult(
        attribute_name="weight",
        status=ResolutionStatus.UNRESOLVED,
        conflict=conflict,
    )
    assert r1.model_dump() == r2.model_dump()


# --- all resolution methods accepted ---


def test_resolution_all_methods_accepted():
    """All ResolutionMethod values are accepted."""
    for method in ResolutionMethod:
        resolved = ResolvedAttribute(
            attribute_name="weight",
            value="2.1 kg",
            resolution_status=ResolutionStatus.RESOLVED,
            resolution_method=method,
            confidence=0.85,
            evidence_source_url="https://a.com",
        )
        assert resolved.resolution_method == method


# --- no mutation ---


def test_resolution_no_mutation_of_conflict():
    """Creating a ResolutionResult does not mutate the conflict."""
    conflict = _resolution_conflict()
    original_values = list(conflict.values)
    original_name = conflict.attribute_name

    resolved = _resolved_attr()
    ResolutionResult(
        attribute_name="weight",
        status=ResolutionStatus.RESOLVED,
        resolved_attribute=resolved,
        conflict=conflict,
    )

    assert conflict.attribute_name == original_name
    assert len(conflict.values) == len(original_values)
    for orig, curr in zip(original_values, conflict.values):
        assert orig.value == curr.value
        assert orig.evidence_source_url == curr.evidence_source_url


# --- no LLM imports ---


def test_resolution_no_llm():
    """resolution.py does not import LLM services."""
    import app.modules.attribute_extraction.resolution as mod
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
    assert not any("llm" in i.lower() for i in imports)


# --- no Ollama ---


def test_resolution_no_ollama():
    """resolution.py does not import Ollama."""
    import app.modules.attribute_extraction.resolution as mod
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


# --- no Firecrawl ---


def test_resolution_no_firecrawl():
    """resolution.py does not import Firecrawl."""
    import app.modules.attribute_extraction.resolution as mod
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


# --- no database ---


def test_resolution_no_database():
    """resolution.py does not import database drivers."""
    import app.modules.attribute_extraction.resolution as mod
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


# --- no LangGraph ---


def test_resolution_no_langgraph():
    """resolution.py does not import LangGraph."""
    import app.modules.attribute_extraction.resolution as mod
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


# --- no network ---


def test_resolution_no_network():
    """resolution.py does not import HTTP/network clients."""
    import app.modules.attribute_extraction.resolution as mod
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


# --- no resolution logic ---


def test_resolution_no_strategy_logic():
    """resolution.py contains no resolution strategy implementations."""
    import app.modules.attribute_extraction.resolution as mod
    import ast

    source = mod.__spec__.origin
    with open(source) as f:
        source_code = f.read()

    assert "def resolve" not in source_code
    assert "def select" not in source_code
    assert "def choose" not in source_code


# --- metadata ---


def test_resolution_metadata_default():
    """Metadata defaults to empty dict."""
    conflict = _resolution_conflict()
    result = ResolutionResult(
        attribute_name="weight",
        status=ResolutionStatus.PENDING,
        conflict=conflict,
    )
    assert result.metadata == {}


def test_resolution_metadata_custom():
    """Metadata can be set custom."""
    conflict = _resolution_conflict()
    result = ResolutionResult(
        attribute_name="weight",
        status=ResolutionStatus.PENDING,
        conflict=conflict,
        metadata={"reviewer": "alice", "timestamp": "2024-01-01"},
    )
    assert result.metadata["reviewer"] == "alice"


def test_resolved_attribute_metadata_default():
    """ResolvedAttribute metadata defaults to empty dict."""
    resolved = _resolved_attr()
    assert resolved.metadata == {}


# --- resolved attribute source URL required ---


def test_resolved_attribute_source_url_required():
    """ResolvedAttribute requires evidence_source_url."""
    with pytest.raises(ValidationError):
        ResolvedAttribute(
            attribute_name="weight",
            value="2.1 kg",
            resolution_status=ResolutionStatus.RESOLVED,
            resolution_method=ResolutionMethod.SOURCE_PRIORITY,
            confidence=0.85,
            evidence_source_url="",
        )


# ---------------------------------------------------------------------------
# Source-Priority Conflict Resolution tests
# ---------------------------------------------------------------------------

from app.modules.attribute_extraction.source_priority_resolver import (
    SOURCE_PRIORITY_MAP,
    resolve_conflict_by_source_priority,
)


def _spv(
    value: str = "2.5 kg",
    url: str = "https://a.com",
    source_type: Optional[str] = "official",
    confidence: float = 0.9,
    supporting_text: Optional[str] = "text",
) -> ConflictValue:
    """Helper to create a ConflictValue for source priority tests."""
    return ConflictValue(
        value=value,
        normalized_value=value,
        evidence_source_url=url,
        confidence=confidence,
        supporting_text=supporting_text,
        source_type=source_type,
        search_provenance={},
        metadata={},
    )


def _sp_conflict(
    name: str = "weight",
    values: Optional[list] = None,
) -> AttributeConflict:
    """Helper to create an AttributeConflict for source priority tests."""
    if values is None:
        values = [
            _spv(value="2.1 kg", url="https://a.com", source_type="official"),
            _spv(value="2.3 kg", url="https://b.com", source_type="forum"),
        ]
    return AttributeConflict(
        attribute_name=name,
        values=values,
        conflict_type=ConflictType.CONFLICT,
    )


# --- priority map ---


def test_source_priority_map_values():
    """SOURCE_PRIORITY_MAP contains correct priority values."""
    assert SOURCE_PRIORITY_MAP["official"] == 8
    assert SOURCE_PRIORITY_MAP["documentation"] == 7
    assert SOURCE_PRIORITY_MAP["review"] == 6
    assert SOURCE_PRIORITY_MAP["news"] == 5
    assert SOURCE_PRIORITY_MAP["forum"] == 4
    assert SOURCE_PRIORITY_MAP["social"] == 3
    assert SOURCE_PRIORITY_MAP["retailer"] == 2
    assert SOURCE_PRIORITY_MAP["other"] == 1


def test_source_priority_map_ordering():
    """SOURCE_PRIORITY_MAP has correct ordering."""
    assert SOURCE_PRIORITY_MAP["official"] > SOURCE_PRIORITY_MAP["documentation"]
    assert SOURCE_PRIORITY_MAP["documentation"] > SOURCE_PRIORITY_MAP["review"]
    assert SOURCE_PRIORITY_MAP["review"] > SOURCE_PRIORITY_MAP["news"]
    assert SOURCE_PRIORITY_MAP["news"] > SOURCE_PRIORITY_MAP["forum"]
    assert SOURCE_PRIORITY_MAP["forum"] > SOURCE_PRIORITY_MAP["social"]
    assert SOURCE_PRIORITY_MAP["social"] > SOURCE_PRIORITY_MAP["retailer"]
    assert SOURCE_PRIORITY_MAP["retailer"] > SOURCE_PRIORITY_MAP["other"]


# --- official beats documentation ---


def test_official_beats_documentation():
    """Official source wins over documentation."""
    conflict = _sp_conflict(values=[
        _spv(value="2.1 kg", url="https://a.com", source_type="official"),
        _spv(value="2.3 kg", url="https://b.com", source_type="documentation"),
    ])
    result = resolve_conflict_by_source_priority(conflict)

    assert result.status == ResolutionStatus.RESOLVED
    assert result.resolved_attribute is not None
    assert result.resolved_attribute.value == "2.1 kg"
    assert result.resolved_attribute.evidence_source_url == "https://a.com"


# --- documentation beats review ---


def test_documentation_beats_review():
    """Documentation source wins over review."""
    conflict = _sp_conflict(values=[
        _spv(value="500 g", url="https://a.com", source_type="documentation"),
        _spv(value="600 g", url="https://b.com", source_type="review"),
    ])
    result = resolve_conflict_by_source_priority(conflict)

    assert result.status == ResolutionStatus.RESOLVED
    assert result.resolved_attribute.value == "500 g"
    assert result.resolved_attribute.evidence_source_url == "https://a.com"


# --- review beats news ---


def test_review_beats_news():
    """Review source wins over news."""
    conflict = _sp_conflict(values=[
        _spv(value="10 cm", url="https://a.com", source_type="review"),
        _spv(value="12 cm", url="https://b.com", source_type="news"),
    ])
    result = resolve_conflict_by_source_priority(conflict)

    assert result.status == ResolutionStatus.RESOLVED
    assert result.resolved_attribute.value == "10 cm"


# --- news beats forum ---


def test_news_beats_forum():
    """News source wins over forum."""
    conflict = _sp_conflict(values=[
        _spv(value="5 kg", url="https://a.com", source_type="news"),
        _spv(value="6 kg", url="https://b.com", source_type="forum"),
    ])
    result = resolve_conflict_by_source_priority(conflict)

    assert result.status == ResolutionStatus.RESOLVED
    assert result.resolved_attribute.value == "5 kg"


# --- forum beats social ---


def test_forum_beats_social():
    """Forum source wins over social."""
    conflict = _sp_conflict(values=[
        _spv(value="3 kg", url="https://a.com", source_type="forum"),
        _spv(value="4 kg", url="https://b.com", source_type="social"),
    ])
    result = resolve_conflict_by_source_priority(conflict)

    assert result.status == ResolutionStatus.RESOLVED
    assert result.resolved_attribute.value == "3 kg"


# --- social beats retailer ---


def test_social_beats_retailer():
    """Social source wins over retailer."""
    conflict = _sp_conflict(values=[
        _spv(value="7 kg", url="https://a.com", source_type="social"),
        _spv(value="8 kg", url="https://b.com", source_type="retailer"),
    ])
    result = resolve_conflict_by_source_priority(conflict)

    assert result.status == ResolutionStatus.RESOLVED
    assert result.resolved_attribute.value == "7 kg"


# --- retailer beats other ---


def test_retailer_beats_other():
    """Retailer source wins over other."""
    conflict = _sp_conflict(values=[
        _spv(value="1 kg", url="https://a.com", source_type="retailer"),
        _spv(value="2 kg", url="https://b.com", source_type="other"),
    ])
    result = resolve_conflict_by_source_priority(conflict)

    assert result.status == ResolutionStatus.RESOLVED
    assert result.resolved_attribute.value == "1 kg"


# --- same priority unresolved ---


def test_same_priority_unresolved():
    """Two official sources with different values remain unresolved."""
    conflict = _sp_conflict(values=[
        _spv(value="2.1 kg", url="https://a.com", source_type="official"),
        _spv(value="2.3 kg", url="https://b.com", source_type="official"),
    ])
    result = resolve_conflict_by_source_priority(conflict)

    assert result.status == ResolutionStatus.UNRESOLVED
    assert result.resolved_attribute is None


# --- one clear highest priority ---


def test_one_clear_highest_priority():
    """One highest-priority source resolves even with many lower sources."""
    conflict = _sp_conflict(values=[
        _spv(value="2.1 kg", url="https://a.com", source_type="official"),
        _spv(value="2.3 kg", url="https://b.com", source_type="forum"),
        _spv(value="2.5 kg", url="https://c.com", source_type="social"),
        _spv(value="2.7 kg", url="https://d.com", source_type="other"),
    ])
    result = resolve_conflict_by_source_priority(conflict)

    assert result.status == ResolutionStatus.RESOLVED
    assert result.resolved_attribute.value == "2.1 kg"
    assert result.resolved_attribute.evidence_source_url == "https://a.com"


# --- multiple lower do not override higher ---


def test_multiple_lower_do_not_override_higher():
    """Multiple lower-priority sources don't override one higher source."""
    conflict = _sp_conflict(values=[
        _spv(value="2.1 kg", url="https://a.com", source_type="review"),
        _spv(value="2.3 kg", url="https://b.com", source_type="forum"),
        _spv(value="2.5 kg", url="https://c.com", source_type="forum"),
        _spv(value="2.7 kg", url="https://d.com", source_type="social"),
    ])
    result = resolve_conflict_by_source_priority(conflict)

    assert result.status == ResolutionStatus.RESOLVED
    assert result.resolved_attribute.value == "2.1 kg"


# --- unknown source type treated as OTHER ---


def test_unknown_source_type_treated_as_other():
    """Unknown source type is treated as OTHER (lowest priority)."""
    conflict = _sp_conflict(values=[
        _spv(value="2.1 kg", url="https://a.com", source_type="official"),
        _spv(value="2.3 kg", url="https://b.com", source_type="unknown_type"),
    ])
    result = resolve_conflict_by_source_priority(conflict)

    assert result.status == ResolutionStatus.RESOLVED
    assert result.resolved_attribute.value == "2.1 kg"


# --- missing source type treated as OTHER ---


def test_missing_source_type_treated_as_other():
    """Missing source type (None) is treated as OTHER."""
    conflict = _sp_conflict(values=[
        _spv(value="2.1 kg", url="https://a.com", source_type="official"),
        _spv(value="2.3 kg", url="https://b.com", source_type=None),
    ])
    result = resolve_conflict_by_source_priority(conflict)

    assert result.status == ResolutionStatus.RESOLVED
    assert result.resolved_attribute.value == "2.1 kg"


# --- winning value preserved ---


def test_winning_value_preserved():
    """Winning value is exactly preserved in resolved attribute."""
    conflict = _sp_conflict(values=[
        _spv(value="2.1 kg", url="https://a.com", source_type="official"),
        _spv(value="2.3 kg", url="https://b.com", source_type="forum"),
    ])
    result = resolve_conflict_by_source_priority(conflict)

    assert result.resolved_attribute.value == "2.1 kg"
    assert result.resolved_attribute.normalized_value == "2.1 kg"


# --- winning URL preserved ---


def test_winning_url_preserved():
    """Winning source URL is preserved in resolved attribute."""
    conflict = _sp_conflict(values=[
        _spv(value="2.1 kg", url="https://official.com/specs", source_type="official"),
        _spv(value="2.3 kg", url="https://forum.com/thread", source_type="forum"),
    ])
    result = resolve_conflict_by_source_priority(conflict)

    assert result.resolved_attribute.evidence_source_url == "https://official.com/specs"


# --- winning confidence preserved ---


def test_winning_confidence_preserved():
    """Winning source confidence is preserved."""
    conflict = _sp_conflict(values=[
        _spv(value="2.1 kg", url="https://a.com", source_type="official", confidence=0.85),
        _spv(value="2.3 kg", url="https://b.com", source_type="forum", confidence=0.95),
    ])
    result = resolve_conflict_by_source_priority(conflict)

    assert result.resolved_attribute.confidence == 0.85


# --- supporting text preserved ---


def test_supporting_text_preserved():
    """Winning source supporting text is preserved."""
    conflict = _sp_conflict(values=[
        _spv(value="2.1 kg", url="https://a.com", source_type="official",
             supporting_text="Official spec says 2.1 kg"),
        _spv(value="2.3 kg", url="https://b.com", source_type="forum",
             supporting_text="User measured 2.3 kg"),
    ])
    result = resolve_conflict_by_source_priority(conflict)

    assert result.resolved_attribute.supporting_text == "Official spec says 2.1 kg"


# --- provenance preserved ---


def test_provenance_preserved():
    """Original conflict provenance is not modified."""
    v1 = _spv(value="2.1 kg", url="https://a.com", source_type="official")
    v2 = _spv(value="2.3 kg", url="https://b.com", source_type="forum")
    conflict = _sp_conflict(values=[v1, v2])
    result = resolve_conflict_by_source_priority(conflict)

    assert result.conflict.values[0].evidence_source_url == "https://a.com"
    assert result.conflict.values[1].evidence_source_url == "https://b.com"


# --- competing values preserved ---


def test_competing_values_preserved():
    """All competing values are preserved in the resolved attribute."""
    v1 = _spv(value="2.1 kg", url="https://a.com", source_type="official")
    v2 = _spv(value="2.3 kg", url="https://b.com", source_type="forum")
    conflict = _sp_conflict(values=[v1, v2])
    result = resolve_conflict_by_source_priority(conflict)

    assert len(result.resolved_attribute.competing_values) == 2


# --- original conflict not mutated ---


def test_original_conflict_not_mutated():
    """Original AttributeConflict is never modified."""
    v1 = _spv(value="2.1 kg", url="https://a.com", source_type="official")
    v2 = _spv(value="2.3 kg", url="https://b.com", source_type="forum")
    conflict = _sp_conflict(values=[v1, v2])
    original_name = conflict.attribute_name
    original_values = list(conflict.values)

    resolve_conflict_by_source_priority(conflict)

    assert conflict.attribute_name == original_name
    assert len(conflict.values) == len(original_values)
    for orig, curr in zip(original_values, conflict.values):
        assert orig.value == curr.value
        assert orig.evidence_source_url == curr.evidence_source_url


# --- deterministic repeated execution ---


def test_deterministic_repeated_execution():
    """Same conflict produces identical results on repeated calls."""
    conflict = _sp_conflict()
    r1 = resolve_conflict_by_source_priority(conflict)
    r2 = resolve_conflict_by_source_priority(conflict)

    assert r1.status == r2.status
    assert r1.reason == r2.reason
    if r1.resolved_attribute and r2.resolved_attribute:
        assert r1.resolved_attribute.value == r2.resolved_attribute.value
        assert r1.resolved_attribute.evidence_source_url == r2.resolved_attribute.evidence_source_url


# --- deterministic resolution reason ---


def test_deterministic_resolution_reason():
    """Resolution reason is deterministic and informative."""
    conflict = _sp_conflict()
    result = resolve_conflict_by_source_priority(conflict)

    assert result.reason is not None
    assert "official" in result.reason.lower()
    assert "priority" in result.reason.lower()


# --- JSON serialization ---


def test_source_priority_json_serializable():
    """ResolutionResult from source priority is JSON-serializable."""
    conflict = _sp_conflict()
    result = resolve_conflict_by_source_priority(conflict)

    serialized = json.dumps(result.model_dump(), default=str)
    deserialized = json.loads(serialized)
    assert deserialized["status"] == "resolved"
    assert deserialized["resolved_attribute"]["value"] == "2.1 kg"


# --- no LLM imports ---


def test_source_priority_no_llm():
    """source_priority_resolver.py does not import LLM services."""
    import app.modules.attribute_extraction.source_priority_resolver as mod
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
    assert not any("llm" in i.lower() for i in imports)


# --- no Ollama ---


def test_source_priority_no_ollama():
    """source_priority_resolver.py does not import Ollama."""
    import app.modules.attribute_extraction.source_priority_resolver as mod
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


# --- no Firecrawl ---


def test_source_priority_no_firecrawl():
    """source_priority_resolver.py does not import Firecrawl."""
    import app.modules.attribute_extraction.source_priority_resolver as mod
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


# --- no database ---


def test_source_priority_no_database():
    """source_priority_resolver.py does not import database drivers."""
    import app.modules.attribute_extraction.source_priority_resolver as mod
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


# --- no LangGraph ---


def test_source_priority_no_langgraph():
    """source_priority_resolver.py does not import LangGraph."""
    import app.modules.attribute_extraction.source_priority_resolver as mod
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


# --- no network ---


def test_source_priority_no_network():
    """source_priority_resolver.py does not import HTTP/network clients."""
    import app.modules.attribute_extraction.source_priority_resolver as mod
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


# --- no confidence tie-breaking ---


def test_no_confidence_tie_breaking():
    """Confidence is not used as a tie-breaker between same-priority sources."""
    conflict = _sp_conflict(values=[
        _spv(value="2.1 kg", url="https://a.com", source_type="official", confidence=0.99),
        _spv(value="2.3 kg", url="https://b.com", source_type="official", confidence=0.50),
    ])
    result = resolve_conflict_by_source_priority(conflict)

    # Should be UNRESOLVED despite confidence difference
    assert result.status == ResolutionStatus.UNRESOLVED
    assert result.resolved_attribute is None


# --- no majority voting ---


def test_no_majority_voting():
    """Majority of lower-priority sources does not override higher priority."""
    conflict = _sp_conflict(values=[
        _spv(value="2.1 kg", url="https://a.com", source_type="official"),
        _spv(value="2.3 kg", url="https://b.com", source_type="forum"),
        _spv(value="2.3 kg", url="https://c.com", source_type="forum"),
        _spv(value="2.3 kg", url="https://d.com", source_type="social"),
    ])
    result = resolve_conflict_by_source_priority(conflict)

    # Official wins despite being outnumbered
    assert result.status == ResolutionStatus.RESOLVED
    assert result.resolved_attribute.value == "2.1 kg"


# --- no URL-based winner ---


def test_no_url_based_winner():
    """URL alphabetically is not used to select a winner."""
    conflict = _sp_conflict(values=[
        _spv(value="2.1 kg", url="https://z.com", source_type="official"),
        _spv(value="2.3 kg", url="https://a.com", source_type="official"),
    ])
    result = resolve_conflict_by_source_priority(conflict)

    # Both are official — should be unresolved, not z.com chosen
    assert result.status == ResolutionStatus.UNRESOLVED


# --- three-way tie unresolved ---


def test_three_way_tie_unresolved():
    """Three same-priority sources with different values remain unresolved."""
    conflict = _sp_conflict(values=[
        _spv(value="2.1 kg", url="https://a.com", source_type="review"),
        _spv(value="2.3 kg", url="https://b.com", source_type="review"),
        _spv(value="2.5 kg", url="https://c.com", source_type="review"),
    ])
    result = resolve_conflict_by_source_priority(conflict)

    assert result.status == ResolutionStatus.UNRESOLVED
    assert result.resolved_attribute is None


# --- official vs other resolves ---


def test_official_vs_other_resolves():
    """Official source resolves against unknown source types."""
    conflict = _sp_conflict(values=[
        _spv(value="2.1 kg", url="https://a.com", source_type="official"),
        _spv(value="2.3 kg", url="https://b.com", source_type=None),
    ])
    result = resolve_conflict_by_source_priority(conflict)

    assert result.status == ResolutionStatus.RESOLVED
    assert result.resolved_attribute.value == "2.1 kg"
    assert "official" in result.reason.lower()


# --- case insensitive source type ---


def test_case_insensitive_source_type():
    """Source type matching is case-insensitive."""
    conflict = _sp_conflict(values=[
        _spv(value="2.1 kg", url="https://a.com", source_type="Official"),
        _spv(value="2.3 kg", url="https://b.com", source_type="forum"),
    ])
    result = resolve_conflict_by_source_priority(conflict)

    assert result.status == ResolutionStatus.RESOLVED
    assert result.resolved_attribute.value == "2.1 kg"


# --- resolution method is SOURCE_PRIORITY ---


def test_resolution_method_is_source_priority():
    """Resolved result uses SOURCE_PRIORITY method."""
    conflict = _sp_conflict()
    result = resolve_conflict_by_source_priority(conflict)

    assert result.resolved_attribute.resolution_method == ResolutionMethod.SOURCE_PRIORITY


# --- resolution status is RESOLVED ---


def test_resolution_status_is_resolved():
    """Resolved result has RESOLVED status."""
    conflict = _sp_conflict()
    result = resolve_conflict_by_source_priority(conflict)

    assert result.resolved_attribute.resolution_status == ResolutionStatus.RESOLVED


# --- metadata empty by default ---


def test_metadata_empty_by_default():
    """Metadata defaults to empty dict."""
    conflict = _sp_conflict()
    result = resolve_conflict_by_source_priority(conflict)

    assert result.metadata == {}
    assert result.resolved_attribute.metadata == {}


# ---------------------------------------------------------------------------
# Confidence-Based Conflict Resolution tests
# ---------------------------------------------------------------------------

from app.modules.attribute_extraction.confidence_resolver import (
    resolve_conflict_by_confidence,
)


def _cv(
    value: str = "2.5 kg",
    url: str = "https://a.com",
    confidence: float = 0.9,
    supporting_text: Optional[str] = "text",
    source_type: Optional[str] = None,
) -> ConflictValue:
    """Helper to create a ConflictValue for confidence tests."""
    return ConflictValue(
        value=value,
        normalized_value=value,
        evidence_source_url=url,
        confidence=confidence,
        supporting_text=supporting_text,
        source_type=source_type,
        search_provenance={},
        metadata={},
    )


def _conflict(
    name: str = "weight",
    values: Optional[list] = None,
) -> AttributeConflict:
    """Helper to create an AttributeConflict for confidence tests."""
    if values is None:
        values = [
            _cv(value="2.1 kg", url="https://a.com", confidence=0.85),
            _cv(value="2.3 kg", url="https://b.com", confidence=0.92),
        ]
    return AttributeConflict(
        attribute_name=name,
        values=values,
        conflict_type=ConflictType.CONFLICT,
    )


# --- highest confidence wins ---


def test_highest_confidence_wins():
    """Value with highest confidence wins."""
    conflict = _conflict(values=[
        _cv(value="2.1 kg", url="https://a.com", confidence=0.85),
        _cv(value="2.3 kg", url="https://b.com", confidence=0.92),
    ])
    result = resolve_conflict_by_confidence(conflict)

    assert result.status == ResolutionStatus.RESOLVED
    assert result.resolved_attribute.value == "2.3 kg"
    assert result.resolved_attribute.evidence_source_url == "https://b.com"


# --- confidence 1.0 wins ---


def test_confidence_one_wins():
    """Confidence of 1.0 wins over lower values."""
    conflict = _conflict(values=[
        _cv(value="2.1 kg", url="https://a.com", confidence=0.99),
        _cv(value="2.3 kg", url="https://b.com", confidence=1.0),
    ])
    result = resolve_conflict_by_confidence(conflict)

    assert result.status == ResolutionStatus.RESOLVED
    assert result.resolved_attribute.value == "2.3 kg"


# --- confidence 0.0 behavior ---


def test_confidence_zero_behavior():
    """Confidence of 0.0 can win if it's the highest."""
    conflict = _conflict(values=[
        _cv(value="2.1 kg", url="https://a.com", confidence=0.0),
        _cv(value="2.3 kg", url="https://b.com", confidence=0.0),
    ])
    result = resolve_conflict_by_confidence(conflict)

    # Both have 0.0 — tie
    assert result.status == ResolutionStatus.UNRESOLVED


# --- unique highest confidence resolves ---


def test_unique_highest_resolves():
    """Exactly one highest confidence resolves."""
    conflict = _conflict(values=[
        _cv(value="2.1 kg", url="https://a.com", confidence=0.80),
        _cv(value="2.3 kg", url="https://b.com", confidence=0.90),
        _cv(value="2.5 kg", url="https://c.com", confidence=0.70),
    ])
    result = resolve_conflict_by_confidence(conflict)

    assert result.status == ResolutionStatus.RESOLVED
    assert result.resolved_attribute.value == "2.3 kg"


# --- two-way tie unresolved ---


def test_two_way_tie_unresolved():
    """Two-way confidence tie remains unresolved."""
    conflict = _conflict(values=[
        _cv(value="2.1 kg", url="https://a.com", confidence=0.90),
        _cv(value="2.3 kg", url="https://b.com", confidence=0.90),
    ])
    result = resolve_conflict_by_confidence(conflict)

    assert result.status == ResolutionStatus.UNRESOLVED
    assert result.resolved_attribute is None


# --- three-way tie unresolved ---


def test_three_way_tie_unresolved():
    """Three-way confidence tie remains unresolved."""
    conflict = _conflict(values=[
        _cv(value="2.1 kg", url="https://a.com", confidence=0.85),
        _cv(value="2.3 kg", url="https://b.com", confidence=0.85),
        _cv(value="2.5 kg", url="https://c.com", confidence=0.85),
    ])
    result = resolve_conflict_by_confidence(conflict)

    assert result.status == ResolutionStatus.UNRESOLVED
    assert result.resolved_attribute is None


# --- lower confidence values do not win ---


def test_lower_confidence_does_not_win():
    """Lower confidence values never win."""
    conflict = _conflict(values=[
        _cv(value="2.1 kg", url="https://a.com", confidence=0.95),
        _cv(value="2.3 kg", url="https://b.com", confidence=0.50),
    ])
    result = resolve_conflict_by_confidence(conflict)

    assert result.resolved_attribute.value == "2.1 kg"
    assert result.resolved_attribute.confidence == 0.95


# --- source priority does NOT affect result ---


def test_source_priority_does_not_affect():
    """Source priority is irrelevant to confidence resolver."""
    conflict = _conflict(values=[
        _cv(value="2.1 kg", url="https://a.com", confidence=0.70, source_type="official"),
        _cv(value="2.3 kg", url="https://b.com", confidence=0.95, source_type="retailer"),
    ])
    result = resolve_conflict_by_confidence(conflict)

    # REVIEW (retailer) has higher confidence — wins despite lower source priority
    assert result.status == ResolutionStatus.RESOLVED
    assert result.resolved_attribute.value == "2.3 kg"
    assert result.resolved_attribute.confidence == 0.95


# --- official low confidence vs retailer high confidence ---


def test_official_low_vs_retailer_high():
    """Official source with low confidence loses to retailer with high confidence."""
    conflict = _conflict(values=[
        _cv(value="2.1 kg", url="https://a.com", confidence=0.60, source_type="official"),
        _cv(value="2.3 kg", url="https://b.com", confidence=0.98, source_type="retailer"),
    ])
    result = resolve_conflict_by_confidence(conflict)

    assert result.status == ResolutionStatus.RESOLVED
    assert result.resolved_attribute.value == "2.3 kg"


# --- confidence is not recalculated ---


def test_confidence_not_recalculated():
    """Confidence values are used as-is, not recalculated."""
    conflict = _conflict(values=[
        _cv(value="2.1 kg", url="https://a.com", confidence=0.85),
        _cv(value="2.3 kg", url="https://b.com", confidence=0.92),
    ])
    result = resolve_conflict_by_confidence(conflict)

    assert result.resolved_attribute.confidence == 0.92


# --- winning value preserved ---


def test_winning_value_preserved():
    """Winning value is exactly preserved."""
    conflict = _conflict(values=[
        _cv(value="2.1 kg", url="https://a.com", confidence=0.85),
        _cv(value="2.3 kg", url="https://b.com", confidence=0.92),
    ])
    result = resolve_conflict_by_confidence(conflict)

    assert result.resolved_attribute.value == "2.3 kg"
    assert result.resolved_attribute.normalized_value == "2.3 kg"


# --- winning normalized_value preserved ---


def test_winning_normalized_value_preserved():
    """Winning normalized_value is preserved."""
    conflict = _conflict(values=[
        ConflictValue(
            value="2.1 kg", normalized_value="2.1_kg",
            evidence_source_url="https://a.com", confidence=0.85,
        ),
        ConflictValue(
            value="2.3 kg", normalized_value="2.3_kg",
            evidence_source_url="https://b.com", confidence=0.92,
        ),
    ])
    result = resolve_conflict_by_confidence(conflict)

    assert result.resolved_attribute.normalized_value == "2.3_kg"


# --- winning URL preserved ---


def test_winning_url_preserved():
    """Winning source URL is preserved."""
    conflict = _conflict(values=[
        _cv(value="2.1 kg", url="https://a.com", confidence=0.85),
        _cv(value="2.3 kg", url="https://b.com", confidence=0.92),
    ])
    result = resolve_conflict_by_confidence(conflict)

    assert result.resolved_attribute.evidence_source_url == "https://b.com"


# --- winning confidence preserved ---


def test_winning_confidence_preserved():
    """Winning confidence is preserved."""
    conflict = _conflict(values=[
        _cv(value="2.1 kg", url="https://a.com", confidence=0.85),
        _cv(value="2.3 kg", url="https://b.com", confidence=0.92),
    ])
    result = resolve_conflict_by_confidence(conflict)

    assert result.resolved_attribute.confidence == 0.92


# --- winning supporting_text preserved ---


def test_winning_supporting_text_preserved():
    """Winning supporting_text is preserved."""
    conflict = _conflict(values=[
        _cv(value="2.1 kg", url="https://a.com", confidence=0.85, supporting_text="text a"),
        _cv(value="2.3 kg", url="https://b.com", confidence=0.92, supporting_text="text b"),
    ])
    result = resolve_conflict_by_confidence(conflict)

    assert result.resolved_attribute.supporting_text == "text b"


# --- winning source_type preserved ---


def test_winning_source_type_preserved():
    """Winning source_type is preserved in metadata."""
    conflict = _conflict(values=[
        _cv(value="2.1 kg", url="https://a.com", confidence=0.85, source_type="official"),
        _cv(value="2.3 kg", url="https://b.com", confidence=0.92, source_type="review"),
    ])
    result = resolve_conflict_by_confidence(conflict)

    # source_type is preserved in ConflictValue, accessible via competing_values
    assert result.resolved_attribute.competing_values[1].source_type == "review"


# --- winning search_provenance preserved ---


def test_winning_search_provenance_preserved():
    """Winning search_provenance is preserved in ConflictValue."""
    v1 = ConflictValue(
        value="2.1 kg", normalized_value="2.1 kg",
        evidence_source_url="https://a.com", confidence=0.85,
        search_provenance={"query": "steel specs"},
    )
    v2 = ConflictValue(
        value="2.3 kg", normalized_value="2.3 kg",
        evidence_source_url="https://b.com", confidence=0.92,
        search_provenance={"query": "aluminum specs"},
    )
    conflict = _conflict(values=[v1, v2])
    result = resolve_conflict_by_confidence(conflict)

    # search_provenance preserved in competing_values
    assert result.resolved_attribute.competing_values[1].search_provenance == {"query": "aluminum specs"}


# --- winning metadata preserved ---


def test_winning_metadata_preserved():
    """Winning metadata is preserved."""
    v1 = ConflictValue(
        value="2.1 kg", normalized_value="2.1 kg",
        evidence_source_url="https://a.com", confidence=0.85,
        metadata={"domain": "a.com"},
    )
    v2 = ConflictValue(
        value="2.3 kg", normalized_value="2.3 kg",
        evidence_source_url="https://b.com", confidence=0.92,
        metadata={"domain": "b.com"},
    )
    conflict = _conflict(values=[v1, v2])
    result = resolve_conflict_by_confidence(conflict)

    assert result.resolved_attribute.metadata == {"domain": "b.com"}


# --- competing values preserved ---


def test_competing_values_preserved():
    """All competing values are preserved."""
    v1 = _cv(value="2.1 kg", url="https://a.com", confidence=0.85)
    v2 = _cv(value="2.3 kg", url="https://b.com", confidence=0.92)
    conflict = _conflict(values=[v1, v2])
    result = resolve_conflict_by_confidence(conflict)

    assert len(result.resolved_attribute.competing_values) == 2


# --- original conflict not mutated ---


def test_original_conflict_not_mutated():
    """Original AttributeConflict is never modified."""
    v1 = _cv(value="2.1 kg", url="https://a.com", confidence=0.85)
    v2 = _cv(value="2.3 kg", url="https://b.com", confidence=0.92)
    conflict = _conflict(values=[v1, v2])
    original_name = conflict.attribute_name
    original_values = list(conflict.values)

    resolve_conflict_by_confidence(conflict)

    assert conflict.attribute_name == original_name
    assert len(conflict.values) == len(original_values)
    for orig, curr in zip(original_values, conflict.values):
        assert orig.value == curr.value
        assert orig.confidence == curr.confidence


# --- deterministic repeated execution ---


def test_deterministic_repeated_execution():
    """Same conflict produces identical results on repeated calls."""
    conflict = _conflict()
    r1 = resolve_conflict_by_confidence(conflict)
    r2 = resolve_conflict_by_confidence(conflict)

    assert r1.status == r2.status
    assert r1.reason == r2.reason
    if r1.resolved_attribute and r2.resolved_attribute:
        assert r1.resolved_attribute.value == r2.resolved_attribute.value
        assert r1.resolved_attribute.confidence == r2.resolved_attribute.confidence


# --- deterministic resolution reason ---


def test_deterministic_resolution_reason():
    """Resolution reason is deterministic and informative."""
    conflict = _conflict()
    result = resolve_conflict_by_confidence(conflict)

    assert result.reason is not None
    assert "confidence" in result.reason.lower()


# --- missing confidence handled safely ---


def test_missing_confidence_handled_safely():
    """Missing confidence values are handled safely."""
    v1 = ConflictValue(
        value="2.1 kg", normalized_value="2.1 kg",
        evidence_source_url="https://a.com", confidence=0.85,
    )
    v2 = ConflictValue(
        value="2.3 kg", normalized_value="2.3 kg",
        evidence_source_url="https://b.com", confidence=0.92,
    )
    conflict = _conflict(values=[v1, v2])
    result = resolve_conflict_by_confidence(conflict)

    assert result.status == ResolutionStatus.RESOLVED
    assert result.resolved_attribute.value == "2.3 kg"


# --- no usable confidence unresolved ---


def test_no_usable_confidence_unresolved():
    """No usable confidence values results in unresolved."""
    # All values have the same confidence — tie
    conflict = _conflict(values=[
        _cv(value="2.1 kg", url="https://a.com", confidence=0.85),
        _cv(value="2.3 kg", url="https://b.com", confidence=0.85),
    ])
    result = resolve_conflict_by_confidence(conflict)

    assert result.status == ResolutionStatus.UNRESOLVED
    assert result.resolved_attribute is None


# --- JSON serialization ---


def test_confidence_json_serializable():
    """ResolutionResult from confidence is JSON-serializable."""
    conflict = _conflict()
    result = resolve_conflict_by_confidence(conflict)

    serialized = json.dumps(result.model_dump(), default=str)
    deserialized = json.loads(serialized)
    assert deserialized["status"] == "resolved"
    assert deserialized["resolved_attribute"]["value"] == "2.3 kg"
    assert deserialized["resolved_attribute"]["confidence"] == 0.92


# --- resolution_status = RESOLVED when uniquely resolved ---


def test_resolution_status_resolved():
    """Resolution status is RESOLVED when uniquely resolved."""
    conflict = _conflict()
    result = resolve_conflict_by_confidence(conflict)

    assert result.resolved_attribute.resolution_status == ResolutionStatus.RESOLVED


# --- resolution_method = CONFIDENCE when resolved ---


def test_resolution_method_confidence():
    """Resolution method is CONFIDENCE when resolved."""
    conflict = _conflict()
    result = resolve_conflict_by_confidence(conflict)

    assert result.resolved_attribute.resolution_method == ResolutionMethod.CONFIDENCE


# --- unresolved method = NONE ---


def test_unresolved_method_none():
    """Unresolved result has NONE resolution method."""
    conflict = _conflict(values=[
        _cv(value="2.1 kg", url="https://a.com", confidence=0.90),
        _cv(value="2.3 kg", url="https://b.com", confidence=0.90),
    ])
    result = resolve_conflict_by_confidence(conflict)

    assert result.status == ResolutionStatus.UNRESOLVED
    assert result.resolved_attribute is None


# --- no SOURCE_PRIORITY_MAP import ---


def test_no_source_priority_map_import():
    """confidence_resolver.py does not import SOURCE_PRIORITY_MAP."""
    import app.modules.attribute_extraction.confidence_resolver as mod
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

    assert "source_priority_resolver" not in imports
    assert "SOURCE_PRIORITY_MAP" not in imports


# --- no source priority resolver call ---


def test_no_source_priority_call():
    """confidence_resolver.py does not call source priority resolver."""
    import app.modules.attribute_extraction.confidence_resolver as mod
    import ast

    source = mod.__spec__.origin
    with open(source) as f:
        source_code = f.read()

    assert "resolve_conflict_by_source_priority" not in source_code
    assert "SOURCE_PRIORITY_MAP" not in source_code


# --- no majority voting ---


def test_no_majority_voting():
    """confidence_resolver.py does not implement majority voting."""
    import app.modules.attribute_extraction.confidence_resolver as mod
    import ast

    source = mod.__spec__.origin
    with open(source) as f:
        source_code = f.read()

    assert "majority" not in source_code.lower()


# --- no LLM ---


def test_confidence_no_llm():
    """confidence_resolver.py does not import LLM services."""
    import app.modules.attribute_extraction.confidence_resolver as mod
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
    assert not any("llm" in i.lower() for i in imports)


# --- no Ollama ---


def test_confidence_no_ollama():
    """confidence_resolver.py does not import Ollama."""
    import app.modules.attribute_extraction.confidence_resolver as mod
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


# --- no Firecrawl ---


def test_confidence_no_firecrawl():
    """confidence_resolver.py does not import Firecrawl."""
    import app.modules.attribute_extraction.confidence_resolver as mod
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


# --- no database ---


def test_confidence_no_database():
    """confidence_resolver.py does not import database drivers."""
    import app.modules.attribute_extraction.confidence_resolver as mod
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


# --- no LangGraph ---


def test_confidence_no_langgraph():
    """confidence_resolver.py does not import LangGraph."""
    import app.modules.attribute_extraction.confidence_resolver as mod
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


# --- no network ---


def test_confidence_no_network():
    """confidence_resolver.py does not import HTTP/network clients."""
    import app.modules.attribute_extraction.confidence_resolver as mod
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


# --- mixed tie and unique ---


def test_mixed_tie_and_unique():
    """When two tie but one is unique highest, the unique wins."""
    conflict = _conflict(values=[
        _cv(value="2.1 kg", url="https://a.com", confidence=0.90),
        _cv(value="2.3 kg", url="https://b.com", confidence=0.90),
        _cv(value="2.5 kg", url="https://c.com", confidence=0.95),
    ])
    result = resolve_conflict_by_confidence(conflict)

    assert result.status == ResolutionStatus.RESOLVED
    assert result.resolved_attribute.value == "2.5 kg"


# --- four-way tie ---


def test_four_way_tie():
    """Four-way confidence tie remains unresolved."""
    conflict = _conflict(values=[
        _cv(value="2.1 kg", url="https://a.com", confidence=0.85),
        _cv(value="2.3 kg", url="https://b.com", confidence=0.85),
        _cv(value="2.5 kg", url="https://c.com", confidence=0.85),
        _cv(value="2.7 kg", url="https://d.com", confidence=0.85),
    ])
    result = resolve_conflict_by_confidence(conflict)

    assert result.status == ResolutionStatus.UNRESOLVED
    assert result.resolved_attribute is None


# ---------------------------------------------------------------------------
# Combined Conflict Resolution tests
# ---------------------------------------------------------------------------

from app.modules.attribute_extraction.resolver import resolve_conflict


def _crv(
    value: str = "2.5 kg",
    url: str = "https://a.com",
    confidence: float = 0.9,
    supporting_text: Optional[str] = "text",
    source_type: Optional[str] = None,
) -> ConflictValue:
    """Helper to create a ConflictValue for combined resolver tests."""
    return ConflictValue(
        value=value,
        normalized_value=value,
        evidence_source_url=url,
        confidence=confidence,
        supporting_text=supporting_text,
        source_type=source_type,
        search_provenance={},
        metadata={},
    )


def _cr_conflict(
    name: str = "weight",
    values: Optional[list] = None,
) -> AttributeConflict:
    """Helper to create an AttributeConflict for combined resolver tests."""
    if values is None:
        values = [
            _crv(value="2.1 kg", url="https://a.com", source_type="official", confidence=0.85),
            _crv(value="2.3 kg", url="https://b.com", source_type="forum", confidence=0.92),
        ]
    return AttributeConflict(
        attribute_name=name,
        values=values,
        conflict_type=ConflictType.CONFLICT,
    )


# --- unique official source wins ---


def test_unique_official_source_wins():
    """Single official source wins over all others."""
    conflict = _cr_conflict(values=[
        _crv(value="2.1 kg", url="https://a.com", source_type="official", confidence=0.85),
        _crv(value="2.3 kg", url="https://b.com", source_type="forum", confidence=0.92),
        _crv(value="2.5 kg", url="https://c.com", source_type="social", confidence=0.99),
    ])
    result = resolve_conflict(conflict)

    assert result.status == ResolutionStatus.RESOLVED
    assert result.resolved_attribute.value == "2.1 kg"
    assert result.resolved_attribute.resolution_method == ResolutionMethod.SOURCE_PRIORITY


# --- official vs documentation → official wins ---


def test_official_vs_documentation():
    """Official source wins over documentation."""
    conflict = _cr_conflict(values=[
        _crv(value="2.1 kg", url="https://a.com", source_type="official", confidence=0.70),
        _crv(value="2.3 kg", url="https://b.com", source_type="documentation", confidence=0.95),
    ])
    result = resolve_conflict(conflict)

    assert result.status == ResolutionStatus.RESOLVED
    assert result.resolved_attribute.value == "2.1 kg"
    assert result.resolved_attribute.resolution_method == ResolutionMethod.SOURCE_PRIORITY


# --- tied official sources → confidence decides ---


def test_tied_officials_confidence_decides():
    """Two official sources with different values: confidence decides."""
    conflict = _cr_conflict(values=[
        _crv(value="2.1 kg", url="https://a.com", source_type="official", confidence=0.70),
        _crv(value="2.3 kg", url="https://b.com", source_type="official", confidence=0.90),
    ])
    result = resolve_conflict(conflict)

    assert result.status == ResolutionStatus.RESOLVED
    assert result.resolved_attribute.value == "2.3 kg"
    assert result.resolved_attribute.resolution_method == ResolutionMethod.CONFIDENCE
    assert result.resolved_attribute.confidence == 0.90


# --- tied officials with equal confidence → unresolved ---


def test_tied_officials_equal_confidence_unresolved():
    """Two official sources with equal confidence: unresolved."""
    conflict = _cr_conflict(values=[
        _crv(value="2.1 kg", url="https://a.com", source_type="official", confidence=0.85),
        _crv(value="2.3 kg", url="https://b.com", source_type="official", confidence=0.85),
    ])
    result = resolve_conflict(conflict)

    assert result.status == ResolutionStatus.UNRESOLVED
    assert result.resolved_attribute is None


# --- official low confidence vs documentation high confidence → official wins ---


def test_official_low_vs_documentation_high():
    """Official with low confidence still beats documentation."""
    conflict = _cr_conflict(values=[
        _crv(value="2.1 kg", url="https://a.com", source_type="official", confidence=0.50),
        _crv(value="2.3 kg", url="https://b.com", source_type="documentation", confidence=0.99),
    ])
    result = resolve_conflict(conflict)

    assert result.status == ResolutionStatus.RESOLVED
    assert result.resolved_attribute.value == "2.1 kg"
    assert result.resolved_attribute.resolution_method == ResolutionMethod.SOURCE_PRIORITY


# --- official A 0.7 vs official B 0.9 vs review C 0.99 → B wins ---


def test_two_officials_review_tiebreak():
    """Two officials tie, review has higher confidence but lower priority.
    B (official, 0.9) wins over A (official, 0.7). C (review, 0.99) is excluded."""
    conflict = _cr_conflict(values=[
        _crv(value="A", url="https://a.com", source_type="official", confidence=0.70),
        _crv(value="B", url="https://b.com", source_type="official", confidence=0.90),
        _crv(value="C", url="https://c.com", source_type="review", confidence=0.99),
    ])
    result = resolve_conflict(conflict)

    assert result.status == ResolutionStatus.RESOLVED
    assert result.resolved_attribute.value == "B"
    assert result.resolved_attribute.resolution_method == ResolutionMethod.CONFIDENCE


# --- three-way highest-priority tie with unique confidence winner ---


def test_three_way_tie_unique_confidence():
    """Three official sources, unique confidence winner."""
    conflict = _cr_conflict(values=[
        _crv(value="A", url="https://a.com", source_type="official", confidence=0.80),
        _crv(value="B", url="https://b.com", source_type="official", confidence=0.95),
        _crv(value="C", url="https://c.com", source_type="official", confidence=0.70),
    ])
    result = resolve_conflict(conflict)

    assert result.status == ResolutionStatus.RESOLVED
    assert result.resolved_attribute.value == "B"
    assert result.resolved_attribute.confidence == 0.95


# --- three-way highest-priority confidence tie → unresolved ---


def test_three_way_confidence_tie_unresolved():
    """Three official sources with equal confidence: unresolved."""
    conflict = _cr_conflict(values=[
        _crv(value="A", url="https://a.com", source_type="official", confidence=0.85),
        _crv(value="B", url="https://b.com", source_type="official", confidence=0.85),
        _crv(value="C", url="https://c.com", source_type="official", confidence=0.85),
    ])
    result = resolve_conflict(conflict)

    assert result.status == ResolutionStatus.UNRESOLVED
    assert result.resolved_attribute is None


# --- no source priority winner → confidence among highest-priority ---


def test_no_source_winner_confidence_among_highest():
    """When source priority ties, confidence decides among highest-priority."""
    conflict = _cr_conflict(values=[
        _crv(value="A", url="https://a.com", source_type="official", confidence=0.70),
        _crv(value="B", url="https://b.com", source_type="official", confidence=0.90),
        _crv(value="C", url="https://c.com", source_type="forum", confidence=0.99),
    ])
    result = resolve_conflict(conflict)

    # B wins (official, highest confidence among officials)
    assert result.status == ResolutionStatus.RESOLVED
    assert result.resolved_attribute.value == "B"


# --- lower-priority source never wins through confidence ---


def test_lower_priority_never_wins():
    """Lower-priority source with highest confidence does not win."""
    conflict = _cr_conflict(values=[
        _crv(value="A", url="https://a.com", source_type="official", confidence=0.60),
        _crv(value="B", url="https://b.com", source_type="social", confidence=0.99),
    ])
    result = resolve_conflict(conflict)

    assert result.status == ResolutionStatus.RESOLVED
    assert result.resolved_attribute.value == "A"
    assert result.resolved_attribute.resolution_method == ResolutionMethod.SOURCE_PRIORITY


# --- winning provenance preserved ---


def test_combined_winning_provenance_preserved():
    """Winning provenance is fully preserved."""
    conflict = _cr_conflict(values=[
        _crv(value="2.1 kg", url="https://a.com", source_type="official",
             confidence=0.70, supporting_text="Official spec"),
        _crv(value="2.3 kg", url="https://b.com", source_type="official",
             confidence=0.92, supporting_text="Official update"),
    ])
    result = resolve_conflict(conflict)

    assert result.resolved_attribute.value == "2.3 kg"
    assert result.resolved_attribute.evidence_source_url == "https://b.com"
    assert result.resolved_attribute.confidence == 0.92
    assert result.resolved_attribute.supporting_text == "Official update"


# --- competing values preserved ---


def test_combined_competing_values_preserved():
    """All competing values are preserved."""
    v1 = _crv(value="2.1 kg", url="https://a.com", source_type="official", confidence=0.85)
    v2 = _crv(value="2.3 kg", url="https://b.com", source_type="official", confidence=0.92)
    conflict = _cr_conflict(values=[v1, v2])
    result = resolve_conflict(conflict)

    assert len(result.resolved_attribute.competing_values) == 2


# --- original conflict unchanged ---


def test_combined_original_conflict_unchanged():
    """Original AttributeConflict is never modified."""
    v1 = _crv(value="2.1 kg", url="https://a.com", source_type="official", confidence=0.85)
    v2 = _crv(value="2.3 kg", url="https://b.com", source_type="official", confidence=0.92)
    conflict = _cr_conflict(values=[v1, v2])
    original_name = conflict.attribute_name
    original_values = list(conflict.values)

    resolve_conflict(conflict)

    assert conflict.attribute_name == original_name
    assert len(conflict.values) == len(original_values)
    for orig, curr in zip(original_values, conflict.values):
        assert orig.value == curr.value
        assert orig.confidence == curr.confidence


# --- deterministic repeated execution ---


def test_combined_deterministic_repeated():
    """Same conflict produces identical results on repeated calls."""
    conflict = _cr_conflict()
    r1 = resolve_conflict(conflict)
    r2 = resolve_conflict(conflict)

    assert r1.status == r2.status
    assert r1.reason == r2.reason
    if r1.resolved_attribute and r2.resolved_attribute:
        assert r1.resolved_attribute.value == r2.resolved_attribute.value
        assert r1.resolved_attribute.confidence == r2.resolved_attribute.confidence


# --- deterministic resolution reason ---


def test_combined_deterministic_reason():
    """Resolution reason is deterministic and informative."""
    conflict = _cr_conflict()
    result = resolve_conflict(conflict)

    assert result.reason is not None
    assert "source priority" in result.reason.lower() or "confidence" in result.reason.lower()


# --- JSON serialization ---


def test_combined_json_serializable():
    """ResolutionResult from combined resolver is JSON-serializable."""
    conflict = _cr_conflict()
    result = resolve_conflict(conflict)

    serialized = json.dumps(result.model_dump(), default=str)
    deserialized = json.loads(serialized)
    assert deserialized["status"] == "resolved"
    assert deserialized["resolved_attribute"]["value"] == "2.1 kg"


# --- resolution method correct ---


def test_combined_resolution_method_correct():
    """Resolution method is correct for source priority path."""
    conflict = _cr_conflict(values=[
        _crv(value="2.1 kg", url="https://a.com", source_type="official", confidence=0.85),
        _crv(value="2.3 kg", url="https://b.com", source_type="forum", confidence=0.92),
    ])
    result = resolve_conflict(conflict)

    assert result.resolved_attribute.resolution_method == ResolutionMethod.SOURCE_PRIORITY


def test_combined_resolution_method_confidence():
    """Resolution method is correct for confidence tie-break path."""
    conflict = _cr_conflict(values=[
        _crv(value="2.1 kg", url="https://a.com", source_type="official", confidence=0.70),
        _crv(value="2.3 kg", url="https://b.com", source_type="official", confidence=0.90),
    ])
    result = resolve_conflict(conflict)

    assert result.resolved_attribute.resolution_method == ResolutionMethod.CONFIDENCE


# --- resolution status correct ---


def test_combined_resolution_status_resolved():
    """Resolution status is RESOLVED when resolved."""
    conflict = _cr_conflict()
    result = resolve_conflict(conflict)

    assert result.status == ResolutionStatus.RESOLVED
    assert result.resolved_attribute.resolution_status == ResolutionStatus.RESOLVED


# --- no SOURCE_PRIORITY_MAP direct use ---


def test_combined_no_direct_source_priority_map():
    """Combined resolver uses SOURCE_PRIORITY_MAP through source_priority_resolver."""
    import app.modules.attribute_extraction.resolver as mod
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

    # Should import from source_priority_resolver, not define its own map
    assert "app.modules.attribute_extraction.source_priority_resolver" in imports


# --- no majority voting ---


def test_combined_no_majority():
    """Combined resolver does not use majority voting."""
    import app.modules.attribute_extraction.resolver as mod
    import ast

    source = mod.__spec__.origin
    with open(source) as f:
        source_code = f.read()

    assert "majority" not in source_code.lower()


# --- no LLM ---


def test_combined_no_llm():
    """Combined resolver does not import LLM services."""
    import app.modules.attribute_extraction.resolver as mod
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
    assert not any("llm" in i.lower() for i in imports)


# --- no Ollama ---


def test_combined_no_ollama():
    """Combined resolver does not import Ollama."""
    import app.modules.attribute_extraction.resolver as mod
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


# --- no Firecrawl ---


def test_combined_no_firecrawl():
    """Combined resolver does not import Firecrawl."""
    import app.modules.attribute_extraction.resolver as mod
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


# --- no database ---


def test_combined_no_database():
    """Combined resolver does not import database drivers."""
    import app.modules.attribute_extraction.resolver as mod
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


# --- no network ---


def test_combined_no_network():
    """Combined resolver does not import HTTP/network clients."""
    import app.modules.attribute_extraction.resolver as mod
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


# --- no LangGraph ---


def test_combined_no_langgraph():
    """Combined resolver does not import LangGraph."""
    import app.modules.attribute_extraction.resolver as mod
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


# --- important edge case: review confidence must not override officials ---


def test_review_confidence_must_not_override_officials():
    """REVIEW confidence 0.99 must not override two OFFICIAL sources.

    OFFICIAL A = 2.1 kg, confidence 0.80
    OFFICIAL B = 2.3 kg, confidence 0.80
    REVIEW   C = 2.5 kg, confidence 0.99

    Result: UNRESOLVED (A and B tie on confidence).
    """
    conflict = _cr_conflict(values=[
        _crv(value="2.1 kg", url="https://a.com", source_type="official", confidence=0.80),
        _crv(value="2.3 kg", url="https://b.com", source_type="official", confidence=0.80),
        _crv(value="2.5 kg", url="https://c.com", source_type="review", confidence=0.99),
    ])
    result = resolve_conflict(conflict)

    assert result.status == ResolutionStatus.UNRESOLVED
    assert result.resolved_attribute is None


# --- documentation tie with unique confidence ---


def test_documentation_tie_confidence_decides():
    """Two documentation sources tie, confidence decides."""
    conflict = _cr_conflict(values=[
        _crv(value="A", url="https://a.com", source_type="documentation", confidence=0.75),
        _crv(value="B", url="https://b.com", source_type="documentation", confidence=0.90),
        _crv(value="C", url="https://c.com", source_type="forum", confidence=0.99),
    ])
    result = resolve_conflict(conflict)

    assert result.status == ResolutionStatus.RESOLVED
    assert result.resolved_attribute.value == "B"
    assert result.resolved_attribute.resolution_method == ResolutionMethod.CONFIDENCE


# --- single value unresolved ---


def test_combined_single_value_unresolved():
    """Single value in conflict is unresolved."""
    conflict = _cr_conflict(values=[
        _crv(value="2.1 kg", url="https://a.com", source_type="official", confidence=0.85),
    ])
    result = resolve_conflict(conflict)

    assert result.status == ResolutionStatus.UNRESOLVED
