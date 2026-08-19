"""Focused tests for create_product_graph_state() (Step 9E).

These tests verify the input-preparation layer that converts a
ProductContext into a checkpoint-safe GraphState dict.

No real LLM, Firecrawl, Supabase, Langfuse, or network calls are made.
"""
import json
from unittest.mock import patch

import pytest

from app.graph.input import create_product_graph_state
from app.graph.state import GraphState
from app.modules.source_discovery.models import ProductContext


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _minimal_product() -> ProductContext:
    return ProductContext(product_name="Widget A")

def _full_product() -> ProductContext:
    return ProductContext(
        product_name="  Widget A  ",
        brand="  Acme Corp  ",
        manufacturer="  Acme Manufacturing  ",
        model_number="  WA-123  ",
        category="  Electronics  ",
        description="  A test widget  ",
        sku="  SKU-001  ",
        upc="  123456789012  ",
        extra={"color": "blue", "weight_kg": 1.5},
    )


# ---------------------------------------------------------------------------
# 1. Valid ProductContext creates valid GraphState
# ---------------------------------------------------------------------------

class TestValidInputCreatesState:
    def test_returns_dict(self):
        state = create_product_graph_state(_minimal_product(), thread_id="t1")
        assert isinstance(state, dict)

    def test_has_all_graph_state_keys(self):
        state = create_product_graph_state(_minimal_product(), thread_id="t1")
        expected_keys = set(GraphState.__annotations__.keys())
        assert set(state.keys()) == expected_keys


# ---------------------------------------------------------------------------
# 2. product_name is preserved
# ---------------------------------------------------------------------------

class TestProductNamePreserved:
    def test_minimal_name(self):
        state = create_product_graph_state(_minimal_product(), thread_id="t1")
        assert state["product_context"]["product_name"] == "Widget A"

    def test_full_name_trimmed(self):
        state = create_product_graph_state(_full_product(), thread_id="t1")
        assert state["product_context"]["product_name"] == "Widget A"


# ---------------------------------------------------------------------------
# 3. Optional product fields are preserved
# ---------------------------------------------------------------------------

class TestOptionalFieldsPreserved:
    def test_brand(self):
        state = create_product_graph_state(_full_product(), thread_id="t1")
        assert state["product_context"]["brand"] == "Acme Corp"

    def test_manufacturer(self):
        state = create_product_graph_state(_full_product(), thread_id="t1")
        assert state["product_context"]["manufacturer"] == "Acme Manufacturing"

    def test_model_number(self):
        state = create_product_graph_state(_full_product(), thread_id="t1")
        assert state["product_context"]["model_number"] == "WA-123"

    def test_category(self):
        state = create_product_graph_state(_full_product(), thread_id="t1")
        assert state["product_context"]["category"] == "Electronics"

    def test_description(self):
        state = create_product_graph_state(_full_product(), thread_id="t1")
        assert state["product_context"]["description"] == "A test widget"

    def test_sku(self):
        state = create_product_graph_state(_full_product(), thread_id="t1")
        assert state["product_context"]["sku"] == "SKU-001"

    def test_upc(self):
        state = create_product_graph_state(_full_product(), thread_id="t1")
        assert state["product_context"]["upc"] == "123456789012"

    def test_extra_preserved(self):
        state = create_product_graph_state(_full_product(), thread_id="t1")
        assert state["product_context"]["extra"] == {"color": "blue", "weight_kg": 1.5}


# ---------------------------------------------------------------------------
# 4. Product normalization uses existing normalizer
# ---------------------------------------------------------------------------

class TestNormalizationUsesExistingNormalizer:
    def test_normalizer_called(self):
        product = ProductContext(product_name="Test")
        with patch("app.graph.input.normalize_product_context") as mock_norm:
            mock_norm.return_value = product
            create_product_graph_state(product, thread_id="t1")
            mock_norm.assert_called_once()

    def test_normalizer_receives_product_fields(self):
        product = _full_product()
        with patch("app.graph.input.normalize_product_context") as mock_norm:
            mock_norm.return_value = product
            create_product_graph_state(product, thread_id="t1")
            call_kwargs = mock_norm.call_args[1]
            assert call_kwargs["product_name"] == "  Widget A  "
            assert call_kwargs["brand"] == "  Acme Corp  "


# ---------------------------------------------------------------------------
# 5. Whitespace normalization
# ---------------------------------------------------------------------------

class TestWhitespaceNormalization:
    def test_leading_trailing_trimmed(self):
        p = ProductContext(product_name="  hello  ")
        state = create_product_graph_state(p, thread_id="t1")
        assert state["product_context"]["product_name"] == "hello"

    def test_internal_whitespace_collapsed(self):
        p = ProductContext(product_name="hello   world")
        state = create_product_graph_state(p, thread_id="t1")
        assert state["product_context"]["product_name"] == "hello world"

    def test_tabs_and_newlines_collapsed(self):
        p = ProductContext(product_name="hello\t\tworld\n\nfoo")
        state = create_product_graph_state(p, thread_id="t1")
        assert state["product_context"]["product_name"] == "hello world foo"

    def test_optional_field_whitespace_trimmed(self):
        p = ProductContext(product_name="A", brand="  Acme  ")
        state = create_product_graph_state(p, thread_id="t1")
        assert state["product_context"]["brand"] == "Acme"


# ---------------------------------------------------------------------------
# 6. Blank optional fields
# ---------------------------------------------------------------------------

class TestBlankOptionalFields:
    def test_blank_brand_becomes_none(self):
        p = ProductContext(product_name="A", brand="   ")
        state = create_product_graph_state(p, thread_id="t1")
        assert state["product_context"]["brand"] is None

    def test_none_optional_fields_stay_none(self):
        state = create_product_graph_state(_minimal_product(), thread_id="t1")
        assert state["product_context"]["brand"] is None
        assert state["product_context"]["manufacturer"] is None
        assert state["product_context"]["model_number"] is None
        assert state["product_context"]["category"] is None
        assert state["product_context"]["description"] is None
        assert state["product_context"]["sku"] is None
        assert state["product_context"]["upc"] is None


# ---------------------------------------------------------------------------
# 7. Invalid/missing product_name
# ---------------------------------------------------------------------------

class TestInvalidProductName:
    def test_empty_name_raises(self):
        with pytest.raises(ValueError):
            p = ProductContext(product_name="")
            create_product_graph_state(p, thread_id="t1")

    def test_whitespace_only_name_raises(self):
        with pytest.raises(ValueError):
            p = ProductContext(product_name="   ")
            create_product_graph_state(p, thread_id="t1")


# ---------------------------------------------------------------------------
# 8–12. Identifier preservation
# ---------------------------------------------------------------------------

class TestIdentifierPreservation:
    def test_thread_id(self):
        state = create_product_graph_state(_minimal_product(), thread_id="my-thread")
        assert state["thread_id"] == "my-thread"

    def test_job_id(self):
        state = create_product_graph_state(_minimal_product(), thread_id="t1", job_id="j-123")
        assert state["job_id"] == "j-123"

    def test_project_id(self):
        state = create_product_graph_state(_minimal_product(), thread_id="t1", project_id="p-456")
        assert state["project_id"] == "p-456"

    def test_product_id(self):
        state = create_product_graph_state(_minimal_product(), thread_id="t1", product_id="prod-789")
        assert state["product_id"] == "prod-789"

    def test_environment(self):
        state = create_product_graph_state(_minimal_product(), thread_id="t1", environment="staging")
        assert state["environment"] == "staging"

    def test_tags(self):
        state = create_product_graph_state(_minimal_product(), thread_id="t1", tags=["alpha", "beta"])
        assert state["tags"] == ["alpha", "beta"]


# ---------------------------------------------------------------------------
# 13. product_context serialization
# ---------------------------------------------------------------------------

class TestProductContextSerialization:
    def test_product_context_is_plain_dict(self):
        state = create_product_graph_state(_minimal_product(), thread_id="t1")
        assert isinstance(state["product_context"], dict)

    def test_product_context_not_pydantic_model(self):
        state = create_product_graph_state(_minimal_product(), thread_id="t1")
        assert not hasattr(state["product_context"], "model_dump")

    def test_product_context_dict_matches_normalized_model(self):
        product = _full_product()
        state = create_product_graph_state(product, thread_id="t1")
        # The state dict should match the normalized version of the product
        from app.modules.source_discovery.normalizer import normalize_product_context
        normalized = normalize_product_context(
            product_name=product.product_name,
            brand=product.brand,
            manufacturer=product.manufacturer,
            model_number=product.model_number,
            category=product.category,
            description=product.description,
            sku=product.sku,
            upc=product.upc,
            extra=product.extra,
        )
        assert state["product_context"] == normalized.model_dump()


# ---------------------------------------------------------------------------
# 14. Complete GraphState JSON serialization
# ---------------------------------------------------------------------------

class TestJsonSerialization:
    def test_json_dumps_succeeds(self):
        state = create_product_graph_state(_full_product(), thread_id="t1")
        serialized = json.dumps(state)
        assert isinstance(serialized, str)

    def test_json_round_trip(self):
        state = create_product_graph_state(_full_product(), thread_id="t1")
        serialized = json.dumps(state)
        deserialized = json.loads(serialized)
        assert deserialized["product_context"]["product_name"] == "Widget A"

    def test_json_succeeds_without_default_str(self):
        state = create_product_graph_state(_full_product(), thread_id="t1")
        # This should NOT raise — no default=str needed
        json.dumps(state)


# ---------------------------------------------------------------------------
# 15. No Pydantic objects in serialized state
# ---------------------------------------------------------------------------

class TestNoPydanticInState:
    def _assert_no_pydantic(self, obj, path=""):
        if isinstance(obj, dict):
            for k, v in obj.items():
                self._assert_no_pydantic(v, f"{path}.{k}")
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                self._assert_no_pydantic(v, f"{path}[{i}]")
        else:
            assert not hasattr(obj, "model_dump"), (
                f"Pydantic model found at {path}"
            )

    def test_no_pydantic_objects_in_state(self):
        state = create_product_graph_state(_full_product(), thread_id="t1")
        self._assert_no_pydantic(state)


# ---------------------------------------------------------------------------
# 16. No SDK/runtime objects in state
# ---------------------------------------------------------------------------

class TestNoSdkObjects:
    def test_no_langfuse_in_state(self):
        state = create_product_graph_state(_minimal_product(), thread_id="t1")
        serialized = json.dumps(state)
        assert "langfuse" not in serialized.lower()

    def test_no_firecrawl_in_state(self):
        state = create_product_graph_state(_minimal_product(), thread_id="t1")
        serialized = json.dumps(state)
        assert "firecrawl" not in serialized.lower()

    def test_no_ollama_in_state(self):
        state = create_product_graph_state(_minimal_product(), thread_id="t1")
        serialized = json.dumps(state)
        assert "ollama" not in serialized.lower()

    def test_no_coroutines_in_state(self):
        state = create_product_graph_state(_minimal_product(), thread_id="t1")
        for k, v in state.items():
            assert not callable(v), f"Callable found at key '{k}'"


# ---------------------------------------------------------------------------
# 17. Deterministic state creation
# ---------------------------------------------------------------------------

class TestDeterministicCreation:
    def test_same_input_same_output(self):
        product = _full_product()
        s1 = create_product_graph_state(product, thread_id="t1")
        s2 = create_product_graph_state(product, thread_id="t1")
        assert s1 == s2

    def test_different_thread_ids(self):
        product = _minimal_product()
        s1 = create_product_graph_state(product, thread_id="a")
        s2 = create_product_graph_state(product, thread_id="b")
        assert s1["thread_id"] != s2["thread_id"]
        assert s1["product_context"] == s2["product_context"]


# ---------------------------------------------------------------------------
# 18. Product Intelligence fields initialized
# ---------------------------------------------------------------------------

class TestProductIntelligenceFields:
    def test_product_context_set(self):
        state = create_product_graph_state(_minimal_product(), thread_id="t1")
        assert state["product_context"] is not None
        assert state["product_context"]["product_name"] == "Widget A"

    def test_result_none(self):
        state = create_product_graph_state(_minimal_product(), thread_id="t1")
        assert state["product_intelligence_result"] is None

    def test_status_none(self):
        state = create_product_graph_state(_minimal_product(), thread_id="t1")
        assert state["product_intelligence_status"] is None

    def test_error_none(self):
        state = create_product_graph_state(_minimal_product(), thread_id="t1")
        assert state["product_intelligence_error"] is None

    def test_model_passed(self):
        state = create_product_graph_state(
            _minimal_product(), thread_id="t1", product_intelligence_model="deepseek-r1"
        )
        assert state["product_intelligence_model"] == "deepseek-r1"

    def test_model_none_by_default(self):
        state = create_product_graph_state(_minimal_product(), thread_id="t1")
        assert state["product_intelligence_model"] is None

    def test_max_selected_passed(self):
        state = create_product_graph_state(
            _minimal_product(), thread_id="t1", product_intelligence_max_selected=10
        )
        assert state["product_intelligence_max_selected"] == 10

    def test_max_selected_none_by_default(self):
        state = create_product_graph_state(_minimal_product(), thread_id="t1")
        assert state["product_intelligence_max_selected"] is None


# ---------------------------------------------------------------------------
# 19. Existing GraphState defaults remain compatible
# ---------------------------------------------------------------------------

class TestGraphStateCompatibility:
    def test_execution_fields_initialized(self):
        state = create_product_graph_state(_minimal_product(), thread_id="t1")
        assert state["stage"] == "pending"
        assert state["message"] == "not started"
        assert state["counter"] == 0
        assert state["history"] == []

    def test_evidence_fields_initialized(self):
        state = create_product_graph_state(_minimal_product(), thread_id="t1")
        assert state["selected_sources"] is None
        assert state["evidence_items"] is None
        assert state["evidence_status"] is None
        assert state["evidence_error"] is None
        assert state["total_sources"] is None
        assert state["successful_sources"] is None
        assert state["failed_sources"] is None

    def test_identifier_fields_initialized(self):
        state = create_product_graph_state(_minimal_product(), thread_id="t1")
        assert state["job_id"] is None
        assert state["project_id"] is None
        assert state["product_id"] is None
        assert state["environment"] is None
        assert state["tags"] is None


# ---------------------------------------------------------------------------
# 20. No LLM / Firecrawl / Database / Network calls
# ---------------------------------------------------------------------------

class TestNoExternalCalls:
    @staticmethod
    def _import_lines(module_path: str) -> list[str]:
        """Extract only import/from lines from source, ignoring comments."""
        with open(module_path) as f:
            lines = f.readlines()
        return [
            l.strip() for l in lines
            if (l.strip().startswith("from ") or l.strip().startswith("import "))
        ]

    def test_no_llm_import(self):
        import app.graph.input as mod
        imports = self._import_lines(mod.__file__)
        for imp in imports:
            assert "ollama" not in imp.lower(), f"Ollama import found: {imp}"

    def test_no_firecrawl_import(self):
        import app.graph.input as mod
        imports = self._import_lines(mod.__file__)
        for imp in imports:
            assert "firecrawl" not in imp.lower(), f"Firecrawl import found: {imp}"

    def test_no_database_import(self):
        import app.graph.input as mod
        imports = self._import_lines(mod.__file__)
        for imp in imports:
            assert "supabase" not in imp.lower(), f"Supabase import found: {imp}"
            assert "database" not in imp.lower(), f"Database import found: {imp}"

    def test_no_langgraph_import_at_module_level(self):
        import app.graph.input as mod
        imports = self._import_lines(mod.__file__)
        for imp in imports:
            assert "langgraph" not in imp.lower(), f"LangGraph import found: {imp}"

    def test_no_network_calls(self):
        import app.graph.input as mod
        imports = self._import_lines(mod.__file__)
        for imp in imports:
            assert "requests" not in imp.lower(), f"Requests import found: {imp}"
            assert "httpx" not in imp.lower(), f"HTTPX import found: {imp}"
            assert "aiohttp" not in imp.lower(), f"AIOHTTP import found: {imp}"
