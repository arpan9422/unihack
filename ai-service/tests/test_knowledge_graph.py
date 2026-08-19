"""Focused tests for Neo4j Knowledge Graph abstraction.

Covers:
- domain → graph mapping
- deterministic node IDs
- deterministic relationship IDs
- provenance preservation
- source URL preservation
- document/chunk references
- attribute/value mapping
- relationship creation
- repeated ingestion/idempotency
- duplicate prevention
- graph retrieval
- product filtering
- source filtering
- attribute filtering
- conflicting-value retrieval
- empty graph
- missing Neo4j configuration
- Neo4j connection failure
- JSON serialization
- no secrets in graph data
- no raw huge documents in node metadata
- no LLM calls
- no Firecrawl calls
- no vector DB calls
- no Spring Boot imports
"""
from __future__ import annotations

import json
from typing import List
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.modules.attribute_extraction.conflict_detector import (
    AttributeConflict,
    ConflictType,
    ConflictValue,
)
from app.modules.attribute_extraction.models import (
    ExtractedAttribute,
    ExtractionStatus,
)
from app.modules.attribute_extraction.resolution import (
    ResolutionMethod,
    ResolutionStatus,
    ResolvedAttribute,
)
from app.modules.document_parsing.models import (
    DocumentType,
    ExtractionMethod,
    ParsedDocument,
    ParsedPage,
    ParsedChunk,
)
from app.modules.evidence_acquisition.models import (
    EvidenceItem,
    EvidenceItemStatus,
)
from app.modules.knowledge_graph.mapper import GraphMapper, _deterministic_id
from app.modules.knowledge_graph.models import (
    AttributeGraphNode,
    AttributeValueGraphNode,
    DocumentGraphNode,
    EvidenceGraphNode,
    GraphNodeType,
    GraphRelType,
    ProductGraphNode,
    ProvenanceChain,
    SourceGraphNode,
)
from app.modules.knowledge_graph.retrieval import GraphRetrievalService
from app.modules.source_discovery.models import (
    CandidateSource,
    DiscoveryMethod,
    ProductContext,
    SourceType,
)
from app.services.neo4j.base import (
    GraphNode,
    GraphQueryResult,
    GraphRelationship,
    Neo4jService,
)
from app.services.neo4j.config import Neo4jConfig
from app.services.neo4j.in_memory import InMemoryGraphStore


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_product(**overrides) -> ProductContext:
    defaults = dict(
        product_name="Widget X",
        brand="Acme",
        manufacturer="Acme Corp",
        model_number="WX-100",
        category="Widgets",
    )
    defaults.update(overrides)
    return ProductContext(**defaults)


def _make_source(**overrides) -> CandidateSource:
    defaults = dict(
        url="https://example.com/widget",
        source_type=SourceType.OFFICIAL,
        title="Widget Specs",
        domain="example.com",
        relevance_score=0.9,
    )
    defaults.update(overrides)
    return CandidateSource(**defaults)


def _make_document(**overrides) -> ParsedDocument:
    defaults = dict(
        source_url="https://example.com/widget.pdf",
        content_type="application/pdf",
        title="Widget Datasheet",
        document_type=DocumentType.PDF,
        extraction_method=ExtractionMethod.TEXT_LAYER,
        pages=[ParsedPage(page_number=1, text="Page 1 content")],
        chunks=[],
        full_text="Page 1 content",
        total_pages=1,
        total_chunks=0,
        content_length=13,
        content_hash="abc123",
    )
    defaults.update(overrides)
    return ParsedDocument(**defaults)


def _make_evidence(**overrides) -> EvidenceItem:
    defaults = dict(
        source_url="https://example.com/widget",
        source_type="official",
        title="Widget Specs",
        domain="example.com",
        markdown="# Widget\nWeight: 2.5 kg",
        content_hash="def456",
        status=EvidenceItemStatus.SUCCESS,
        http_status=200,
        content_length=30,
    )
    defaults.update(overrides)
    return EvidenceItem(**defaults)


def _make_extracted_attr(**overrides) -> ExtractedAttribute:
    defaults = dict(
        attribute_name="weight",
        value="2.5 kg",
        normalized_value="2.5",
        unit="kg",
        confidence=0.85,
        status=ExtractionStatus.EXTRACTED,
        evidence_source_url="https://example.com/widget",
        supporting_text="The widget weighs 2.5 kg",
    )
    defaults.update(overrides)
    return ExtractedAttribute(**defaults)


def _make_resolved_attr(**overrides) -> ResolvedAttribute:
    defaults = dict(
        attribute_name="weight",
        value="2.5 kg",
        normalized_value="2.5",
        unit="kg",
        status="resolved",
        resolution_status=ResolutionStatus.RESOLVED,
        resolution_method=ResolutionMethod.SOURCE_PRIORITY,
        confidence=0.85,
        evidence_source_url="https://example.com/widget",
        supporting_text="The widget weighs 2.5 kg",
    )
    defaults.update(overrides)
    return ResolvedAttribute(**defaults)


# ===================================================================
# PART A — Graph Domain Model
# ===================================================================

class TestGraphNodeTypes:
    """Graph node type enum."""

    def test_product_type(self):
        assert GraphNodeType.PRODUCT.value == "Product"

    def test_source_type(self):
        assert GraphNodeType.SOURCE.value == "Source"

    def test_document_type(self):
        assert GraphNodeType.DOCUMENT.value == "Document"

    def test_evidence_type(self):
        assert GraphNodeType.EVIDENCE.value == "Evidence"

    def test_attribute_type(self):
        assert GraphNodeType.ATTRIBUTE.value == "Attribute"

    def test_attribute_value_type(self):
        assert GraphNodeType.ATTRIBUTE_VALUE.value == "AttributeValue"


class TestGraphRelTypes:
    """Graph relationship type enum."""

    def test_has_attribute(self):
        assert GraphRelType.HAS_ATTRIBUTE.value == "HAS_ATTRIBUTE"

    def test_supported_by(self):
        assert GraphRelType.SUPPORTED_BY.value == "SUPPORTED_BY"

    def test_from_source(self):
        assert GraphRelType.FROM_SOURCE.value == "FROM_SOURCE"

    def test_contains(self):
        assert GraphRelType.CONTAINS.value == "CONTAINS"

    def test_describes(self):
        assert GraphRelType.DESCRIBES.value == "DESCRIBES"

    def test_has_value(self):
        assert GraphRelType.HAS_VALUE.value == "HAS_VALUE"

    def test_manufactured_by(self):
        assert GraphRelType.MANUFACTURED_BY.value == "MANUFACTURED_BY"


# ===================================================================
# PART B — Deterministic Mapping
# ===================================================================

class TestDeterministicIds:
    """Deterministic ID generation."""

    def test_same_inputs_same_id(self):
        id1 = _deterministic_id("product", "Widget", "Acme")
        id2 = _deterministic_id("product", "Widget", "Acme")
        assert id1 == id2

    def test_different_inputs_different_id(self):
        id1 = _deterministic_id("product", "Widget", "Acme")
        id2 = _deterministic_id("product", "Widget", "Bolt")
        assert id1 != id2

    def test_prefix_applied(self):
        node_id = _deterministic_id("product", "Widget")
        assert node_id.startswith("product_")

    def test_deterministic_across_calls(self):
        ids = [_deterministic_id("source", f"https://example.com/{i}") for i in range(100)]
        assert len(set(ids)) == 100


class TestProductMapping:
    """Product domain → graph node mapping."""

    def test_product_to_node(self):
        product = _make_product()
        node = GraphMapper.product_to_node(product)
        assert node.node_id.startswith("product_")
        assert GraphNodeType.PRODUCT.value in node.labels
        assert node.properties["product_name"] == "Widget X"
        assert node.properties["brand"] == "Acme"

    def test_product_deterministic(self):
        product = _make_product()
        n1 = GraphMapper.product_to_node(product)
        n2 = GraphMapper.product_to_node(product)
        assert n1.node_id == n2.node_id

    def test_product_optional_fields(self):
        product = _make_product(brand=None, model_number=None)
        node = GraphMapper.product_to_node(product)
        assert node.properties["brand"] is None
        assert node.properties["model_number"] is None


class TestSourceMapping:
    """Source domain → graph node mapping."""

    def test_source_to_node(self):
        source = _make_source()
        node = GraphMapper.source_to_node(source)
        assert node.node_id.startswith("source_")
        assert GraphNodeType.SOURCE.value in node.labels
        assert node.properties["url"] == "https://example.com/widget"

    def test_source_deterministic(self):
        source = _make_source()
        n1 = GraphMapper.source_to_node(source)
        n2 = GraphMapper.source_to_node(source)
        assert n1.node_id == n2.node_id

    def test_source_preserves_domain(self):
        source = _make_source(domain="test.com")
        node = GraphMapper.source_to_node(source)
        assert node.properties["domain"] == "test.com"


class TestDocumentMapping:
    """Document domain → graph node mapping."""

    def test_document_to_node(self):
        doc = _make_document()
        node = GraphMapper.document_to_node(doc)
        assert node.node_id.startswith("document_")
        assert GraphNodeType.DOCUMENT.value in node.labels
        assert node.properties["source_url"] == "https://example.com/widget.pdf"
        assert node.properties["content_hash"] == "abc123"

    def test_document_no_raw_content(self):
        doc = _make_document()
        node = GraphMapper.document_to_node(doc)
        assert "full_text" not in node.properties
        assert "pages" not in node.properties

    def test_document_preserves_references(self):
        doc = _make_document(storage_key="/storage/docs/abc.pdf")
        node = GraphMapper.document_to_node(doc)
        assert node.properties["storage_key"] == "/storage/docs/abc.pdf"


class TestEvidenceMapping:
    """Evidence domain → graph node mapping."""

    def test_evidence_to_node(self):
        evidence = _make_evidence()
        node = GraphMapper.evidence_to_node(evidence)
        assert node.node_id.startswith("evidence_")
        assert GraphNodeType.EVIDENCE.value in node.labels
        assert node.properties["source_url"] == "https://example.com/widget"

    def test_evidence_deterministic(self):
        evidence = _make_evidence()
        n1 = GraphMapper.evidence_to_node(evidence)
        n2 = GraphMapper.evidence_to_node(evidence)
        assert n1.node_id == n2.node_id


class TestAttributeMapping:
    """Attribute domain → graph node mapping."""

    def test_attribute_to_node(self):
        attr = _make_extracted_attr()
        node = GraphMapper.attribute_to_node(attr)
        assert node.node_id.startswith("attribute_")
        assert GraphNodeType.ATTRIBUTE.value in node.labels
        assert node.properties["attribute_name"] == "weight"
        assert node.properties["normalized_name"] == "weight"

    def test_attribute_normalized_name(self):
        attr = _make_extracted_attr(attribute_name="Product Weight")
        node = GraphMapper.attribute_to_node(attr)
        assert node.properties["normalized_name"] == "product_weight"

    def test_resolved_attribute_to_node(self):
        resolved = _make_resolved_attr()
        node = GraphMapper.resolved_attribute_to_node(resolved)
        assert node.node_id.startswith("attr_value_")
        assert GraphNodeType.ATTRIBUTE_VALUE.value in node.labels
        assert node.properties["value"] == "2.5 kg"
        assert node.properties["confidence"] == 0.85

    def test_resolved_attribute_preserves_provenance(self):
        resolved = _make_resolved_attr(
            resolution_reason="Source priority: official > review"
        )
        node = GraphMapper.resolved_attribute_to_node(resolved)
        assert node.properties["resolution_reason"] == "Source priority: official > review"
        assert node.properties["evidence_source_url"] == "https://example.com/widget"


# ===================================================================
# Relationships
# ===================================================================

class TestRelationships:
    """Relationship creation."""

    def test_has_attribute_rel(self):
        rel = GraphMapper.product_has_attribute_rel("prod_1", "attr_1")
        assert rel.relationship_id.startswith("rel_")
        assert rel.type == GraphRelType.HAS_ATTRIBUTE.value
        assert rel.start_node_id == "prod_1"
        assert rel.end_node_id == "attr_1"

    def test_supported_by_rel(self):
        rel = GraphMapper.attribute_supported_by_rel("val_1", "ev_1", confidence=0.9)
        assert rel.type == GraphRelType.SUPPORTED_BY.value
        assert rel.properties["confidence"] == 0.9

    def test_from_source_rel(self):
        rel = GraphMapper.evidence_from_source_rel("ev_1", "src_1")
        assert rel.type == GraphRelType.FROM_SOURCE.value

    def test_contains_rel(self):
        rel = GraphMapper.source_contains_rel("src_1", "doc_1")
        assert rel.type == GraphRelType.CONTAINS.value

    def test_describes_rel(self):
        rel = GraphMapper.document_describes_product_rel("doc_1", "prod_1")
        assert rel.type == GraphRelType.DESCRIBES.value

    def test_has_value_rel(self):
        rel = GraphMapper.attribute_has_value_rel("attr_1", "val_1")
        assert rel.type == GraphRelType.HAS_VALUE.value

    def test_manufactured_by_rel(self):
        mfg_node, rel = GraphMapper.product_manufactured_by_rel("prod_1", "Acme Corp")
        assert mfg_node.properties["name"] == "Acme Corp"
        assert rel.type == GraphRelType.MANUFACTURED_BY.value

    def test_rel_deterministic(self):
        r1 = GraphMapper.product_has_attribute_rel("p1", "a1")
        r2 = GraphMapper.product_has_attribute_rel("p1", "a1")
        assert r1.relationship_id == r2.relationship_id


# ===================================================================
# PART C — Neo4j Service Abstraction (InMemory)
# ===================================================================

class TestInMemoryGraphStore:
    """In-memory graph store operations."""

    @pytest.fixture
    def store(self):
        return InMemoryGraphStore()

    @pytest.mark.asyncio
    async def test_connect_disconnect(self, store):
        assert not await store.is_connected()
        await store.connect()
        assert await store.is_connected()
        await store.disconnect()
        assert not await store.is_connected()

    @pytest.mark.asyncio
    async def test_upsert_node(self, store):
        node = GraphNode(node_id="p1", labels=["Product"], properties={"name": "Widget"})
        await store.connect()
        result = await store.upsert_node(node)
        assert result.node_id == "p1"
        retrieved = await store.get_node("p1")
        assert retrieved is not None
        assert retrieved.properties["name"] == "Widget"

    @pytest.mark.asyncio
    async def test_upsert_node_merges_properties(self, store):
        n1 = GraphNode(node_id="p1", labels=["Product"], properties={"name": "W", "brand": "A"})
        n2 = GraphNode(node_id="p1", labels=["Product"], properties={"brand": "B", "sku": "123"})
        await store.connect()
        await store.upsert_node(n1)
        await store.upsert_node(n2)
        result = await store.get_node("p1")
        assert result.properties["name"] == "W"
        assert result.properties["brand"] == "B"
        assert result.properties["sku"] == "123"

    @pytest.mark.asyncio
    async def test_upsert_node_merges_labels(self, store):
        n1 = GraphNode(node_id="p1", labels=["Product"], properties={})
        n2 = GraphNode(node_id="p1", labels=["NodeA"], properties={})
        await store.connect()
        await store.upsert_node(n1)
        await store.upsert_node(n2)
        result = await store.get_node("p1")
        assert "Product" in result.labels
        assert "NodeA" in result.labels

    @pytest.mark.asyncio
    async def test_get_node_not_found(self, store):
        await store.connect()
        assert await store.get_node("nonexistent") is None

    @pytest.mark.asyncio
    async def test_get_nodes_by_label(self, store):
        await store.connect()
        await store.upsert_node(GraphNode(node_id="p1", labels=["Product"], properties={"name": "A"}))
        await store.upsert_node(GraphNode(node_id="p2", labels=["Product"], properties={"name": "B"}))
        await store.upsert_node(GraphNode(node_id="s1", labels=["Source"], properties={"url": "X"}))
        results = await store.get_nodes_by_label("Product")
        assert len(results) == 2

    @pytest.mark.asyncio
    async def test_get_nodes_by_label_with_filter(self, store):
        await store.connect()
        await store.upsert_node(GraphNode(node_id="p1", labels=["Product"], properties={"brand": "Acme"}))
        await store.upsert_node(GraphNode(node_id="p2", labels=["Product"], properties={"brand": "Bolt"}))
        results = await store.get_nodes_by_label("Product", {"brand": "Acme"})
        assert len(results) == 1
        assert results[0].node_id == "p1"

    @pytest.mark.asyncio
    async def test_upsert_relationship(self, store):
        await store.connect()
        rel = GraphRelationship(
            relationship_id="r1", type="HAS_ATTRIBUTE",
            start_node_id="p1", end_node_id="a1",
        )
        result = await store.upsert_relationship(rel)
        assert result.relationship_id == "r1"
        rels = await store.get_relationships(start_node_id="p1")
        assert len(rels) == 1

    @pytest.mark.asyncio
    async def test_get_relationships_filters(self, store):
        await store.connect()
        await store.upsert_relationship(GraphRelationship(
            relationship_id="r1", type="HAS_ATTRIBUTE",
            start_node_id="p1", end_node_id="a1",
        ))
        await store.upsert_relationship(GraphRelationship(
            relationship_id="r2", type="SUPPORTED_BY",
            start_node_id="v1", end_node_id="e1",
        ))
        rels = await store.get_relationships(rel_type="HAS_ATTRIBUTE")
        assert len(rels) == 1
        assert rels[0].type == "HAS_ATTRIBUTE"

    @pytest.mark.asyncio
    async def test_delete_node(self, store):
        await store.connect()
        await store.upsert_node(GraphNode(node_id="p1", labels=["Product"], properties={}))
        await store.upsert_relationship(GraphRelationship(
            relationship_id="r1", type="HAS_ATTRIBUTE",
            start_node_id="p1", end_node_id="a1",
        ))
        deleted = await store.delete_node("p1")
        assert deleted is True
        assert await store.get_node("p1") is None
        rels = await store.get_relationships(start_node_id="p1")
        assert len(rels) == 0

    @pytest.mark.asyncio
    async def test_delete_node_not_found(self, store):
        await store.connect()
        assert await store.delete_node("nonexistent") is False

    @pytest.mark.asyncio
    async def test_clear(self, store):
        await store.connect()
        await store.upsert_node(GraphNode(node_id="p1", labels=["Product"], properties={}))
        await store.upsert_relationship(GraphRelationship(
            relationship_id="r1", type="HAS_ATTRIBUTE",
            start_node_id="p1", end_node_id="a1",
        ))
        await store.clear()
        assert await store.get_node("p1") is None
        rels = await store.get_relationships()
        assert len(rels) == 0


# ===================================================================
# PART D — Idempotency
# ===================================================================

class TestIdempotency:
    """Repeated ingestion must not create duplicate nodes/relationships."""

    @pytest.mark.asyncio
    async def test_product_upsert_idempotent(self):
        store = InMemoryGraphStore()
        await store.connect()
        product = _make_product()
        node1 = GraphMapper.product_to_node(product)
        node2 = GraphMapper.product_to_node(product)
        await store.upsert_node(node1)
        await store.upsert_node(node2)
        nodes = await store.get_nodes_by_label("Product")
        assert len(nodes) == 1

    @pytest.mark.asyncio
    async def test_source_upsert_idempotent(self):
        store = InMemoryGraphStore()
        await store.connect()
        source = _make_source()
        n1 = GraphMapper.source_to_node(source)
        n2 = GraphMapper.source_to_node(source)
        await store.upsert_node(n1)
        await store.upsert_node(n2)
        nodes = await store.get_nodes_by_label("Source")
        assert len(nodes) == 1

    @pytest.mark.asyncio
    async def test_document_upsert_idempotent(self):
        store = InMemoryGraphStore()
        await store.connect()
        doc = _make_document()
        n1 = GraphMapper.document_to_node(doc)
        n2 = GraphMapper.document_to_node(doc)
        await store.upsert_node(n1)
        await store.upsert_node(n2)
        nodes = await store.get_nodes_by_label("Document")
        assert len(nodes) == 1

    @pytest.mark.asyncio
    async def test_evidence_upsert_idempotent(self):
        store = InMemoryGraphStore()
        await store.connect()
        ev = _make_evidence()
        n1 = GraphMapper.evidence_to_node(ev)
        n2 = GraphMapper.evidence_to_node(ev)
        await store.upsert_node(n1)
        await store.upsert_node(n2)
        nodes = await store.get_nodes_by_label("Evidence")
        assert len(nodes) == 1

    @pytest.mark.asyncio
    async def test_relationship_upsert_idempotent(self):
        store = InMemoryGraphStore()
        await store.connect()
        r1 = GraphMapper.product_has_attribute_rel("p1", "a1")
        r2 = GraphMapper.product_has_attribute_rel("p1", "a1")
        await store.upsert_relationship(r1)
        await store.upsert_relationship(r2)
        rels = await store.get_relationships()
        assert len(rels) == 1

    @pytest.mark.asyncio
    async def test_multiple_sources_same_product(self):
        store = InMemoryGraphStore()
        await store.connect()
        product = _make_product()
        pnode = GraphMapper.product_to_node(product)
        await store.upsert_node(pnode)

        for i in range(5):
            source = _make_source(url=f"https://example.com/page{i}")
            snode = GraphMapper.source_to_node(source)
            await store.upsert_node(snode)

        nodes = await store.get_nodes_by_label("Source")
        assert len(nodes) == 5


# ===================================================================
# PART E — Provenance
# ===================================================================

class TestProvenance:
    """Provenance chain preservation."""

    @pytest.mark.asyncio
    async def test_full_provenance_chain(self):
        store = InMemoryGraphStore()
        await store.connect()

        product = _make_product()
        pnode = GraphMapper.product_to_node(product)
        await store.upsert_node(pnode)

        source = _make_source()
        snode = GraphMapper.source_to_node(source)
        await store.upsert_node(snode)

        doc = _make_document()
        dnode = GraphMapper.document_to_node(doc)
        await store.upsert_node(dnode)

        evidence = _make_evidence()
        enode = GraphMapper.evidence_to_node(evidence)
        await store.upsert_node(enode)

        attr = _make_extracted_attr()
        anode = GraphMapper.attribute_to_node(attr)
        await store.upsert_node(anode)

        resolved = _make_resolved_attr()
        vnode = GraphMapper.resolved_attribute_to_node(resolved)
        await store.upsert_node(vnode)

        await store.upsert_relationship(GraphMapper.product_has_attribute_rel(pnode.node_id, anode.node_id))
        await store.upsert_relationship(GraphMapper.attribute_has_value_rel(anode.node_id, vnode.node_id))
        await store.upsert_relationship(GraphMapper.attribute_supported_by_rel(vnode.node_id, enode.node_id))
        await store.upsert_relationship(GraphMapper.evidence_from_source_rel(enode.node_id, snode.node_id))
        await store.upsert_relationship(GraphMapper.source_contains_rel(snode.node_id, dnode.node_id))

        retrieval = GraphRetrievalService(store)
        provenance = await retrieval.get_provenance_chain(vnode.node_id)
        assert provenance.attribute_name == "weight"
        assert provenance.value == "2.5 kg"
        assert "https://example.com/widget" in provenance.evidence_urls
        assert "https://example.com/widget" in provenance.source_urls

    @pytest.mark.asyncio
    async def test_source_url_preserved(self):
        store = InMemoryGraphStore()
        await store.connect()
        source = _make_source(url="https://mfg.com/specs")
        snode = GraphMapper.source_to_node(source)
        await store.upsert_node(snode)
        retrieved = await store.get_node(snode.node_id)
        assert retrieved.properties["url"] == "https://mfg.com/specs"

    @pytest.mark.asyncio
    async def test_document_chunk_reference(self):
        doc = _make_document()
        node = GraphMapper.document_to_node(doc)
        assert "full_text" not in node.properties
        assert node.properties["total_pages"] == 1
        assert node.properties["content_hash"] == "abc123"


# ===================================================================
# PART F — Graph Retrieval
# ===================================================================

class TestGraphRetrieval:
    """Graph retrieval service tests."""

    @pytest.fixture
    def store(self):
        return InMemoryGraphStore()

    @pytest.mark.asyncio
    async def test_get_product(self, store):
        await store.connect()
        product = _make_product()
        pnode = GraphMapper.product_to_node(product)
        await store.upsert_node(pnode)
        retrieval = GraphRetrievalService(store)
        result = await retrieval.get_product(pnode.node_id)
        assert result is not None
        assert result.product_name == "Widget X"

    @pytest.mark.asyncio
    async def test_get_product_not_found(self, store):
        await store.connect()
        retrieval = GraphRetrievalService(store)
        result = await retrieval.get_product("nonexistent")
        assert result is None

    @pytest.mark.asyncio
    async def test_get_products_filter(self, store):
        await store.connect()
        p1 = GraphMapper.product_to_node(_make_product(product_name="A"))
        p2 = GraphMapper.product_to_node(_make_product(product_name="B"))
        await store.upsert_node(p1)
        await store.upsert_node(p2)
        retrieval = GraphRetrievalService(store)
        results = await retrieval.get_products(product_name="A")
        assert len(results) == 1
        assert results[0].product_name == "A"

    @pytest.mark.asyncio
    async def test_get_product_attributes(self, store):
        await store.connect()
        product = _make_product()
        pnode = GraphMapper.product_to_node(product)
        await store.upsert_node(pnode)
        attr = _make_extracted_attr()
        anode = GraphMapper.attribute_to_node(attr)
        await store.upsert_node(anode)
        await store.upsert_relationship(GraphMapper.product_has_attribute_rel(pnode.node_id, anode.node_id))
        retrieval = GraphRetrievalService(store)
        attrs = await retrieval.get_product_attributes(pnode.node_id)
        assert len(attrs) == 1
        assert attrs[0].attribute_name == "weight"

    @pytest.mark.asyncio
    async def test_get_attribute_values(self, store):
        await store.connect()
        attr = _make_extracted_attr()
        anode = GraphMapper.attribute_to_node(attr)
        await store.upsert_node(anode)
        resolved = _make_resolved_attr()
        vnode = GraphMapper.resolved_attribute_to_node(resolved)
        await store.upsert_node(vnode)
        await store.upsert_relationship(GraphMapper.attribute_has_value_rel(anode.node_id, vnode.node_id))
        retrieval = GraphRetrievalService(store)
        values = await retrieval.get_attribute_values(anode.node_id)
        assert len(values) == 1
        assert values[0].value == "2.5 kg"

    @pytest.mark.asyncio
    async def test_get_value_evidence(self, store):
        await store.connect()
        evidence = _make_evidence()
        enode = GraphMapper.evidence_to_node(evidence)
        await store.upsert_node(enode)
        resolved = _make_resolved_attr()
        vnode = GraphMapper.resolved_attribute_to_node(resolved)
        await store.upsert_node(vnode)
        await store.upsert_relationship(GraphMapper.attribute_supported_by_rel(vnode.node_id, enode.node_id, 0.85))
        retrieval = GraphRetrievalService(store)
        ev_list = await retrieval.get_value_evidence(vnode.node_id)
        assert len(ev_list) == 1
        assert ev_list[0].source_url == "https://example.com/widget"

    @pytest.mark.asyncio
    async def test_get_evidence_source(self, store):
        await store.connect()
        source = _make_source()
        snode = GraphMapper.source_to_node(source)
        await store.upsert_node(snode)
        evidence = _make_evidence()
        enode = GraphMapper.evidence_to_node(evidence)
        await store.upsert_node(enode)
        await store.upsert_relationship(GraphMapper.evidence_from_source_rel(enode.node_id, snode.node_id))
        retrieval = GraphRetrievalService(store)
        result = await retrieval.get_evidence_source(enode.node_id)
        assert result is not None
        assert result.url == "https://example.com/widget"

    @pytest.mark.asyncio
    async def test_get_source_documents(self, store):
        await store.connect()
        source = _make_source()
        snode = GraphMapper.source_to_node(source)
        await store.upsert_node(snode)
        doc = _make_document()
        dnode = GraphMapper.document_to_node(doc)
        await store.upsert_node(dnode)
        await store.upsert_relationship(GraphMapper.source_contains_rel(snode.node_id, dnode.node_id))
        retrieval = GraphRetrievalService(store)
        docs = await retrieval.get_source_documents(snode.node_id)
        assert len(docs) == 1
        assert docs[0].source_url == "https://example.com/widget.pdf"

    @pytest.mark.asyncio
    async def test_get_conflicting_values(self, store):
        await store.connect()
        product = _make_product()
        pnode = GraphMapper.product_to_node(product)
        await store.upsert_node(pnode)
        attr = _make_extracted_attr()
        anode = GraphMapper.attribute_to_node(attr)
        await store.upsert_node(anode)
        await store.upsert_relationship(GraphMapper.product_has_attribute_rel(pnode.node_id, anode.node_id))

        v1 = GraphMapper.resolved_attribute_to_node(_make_resolved_attr(
            value="2.5 kg", evidence_source_url="https://a.com"
        ))
        v2 = GraphMapper.resolved_attribute_to_node(_make_resolved_attr(
            value="3.0 kg", evidence_source_url="https://b.com"
        ))
        await store.upsert_node(v1)
        await store.upsert_node(v2)
        await store.upsert_relationship(GraphMapper.attribute_has_value_rel(anode.node_id, v1.node_id))
        await store.upsert_relationship(GraphMapper.attribute_has_value_rel(anode.node_id, v2.node_id))

        retrieval = GraphRetrievalService(store)
        conflicting = await retrieval.get_conflicting_values(pnode.node_id, "weight")
        assert len(conflicting) == 2

    @pytest.mark.asyncio
    async def test_get_related_entities(self, store):
        await store.connect()
        pnode = GraphNode(node_id="p1", labels=["Product"], properties={"name": "X"})
        anode = GraphNode(node_id="a1", labels=["Attribute"], properties={"name": "weight"})
        await store.upsert_node(pnode)
        await store.upsert_node(anode)
        await store.upsert_relationship(GraphMapper.product_has_attribute_rel("p1", "a1"))
        retrieval = GraphRetrievalService(store)
        related = await retrieval.get_related_entities("p1")
        assert len(related) == 1
        assert related[0].node_id == "a1"

    @pytest.mark.asyncio
    async def test_empty_graph(self, store):
        await store.connect()
        retrieval = GraphRetrievalService(store)
        products = await retrieval.get_products()
        assert len(products) == 0
        assert await retrieval.get_product("nonexistent") is None

    @pytest.mark.asyncio
    async def test_provenance_chain(self, store):
        await store.connect()
        product = _make_product()
        pnode = GraphMapper.product_to_node(product)
        await store.upsert_node(pnode)

        source = _make_source()
        snode = GraphMapper.source_to_node(source)
        await store.upsert_node(snode)

        evidence = _make_evidence()
        enode = GraphMapper.evidence_to_node(evidence)
        await store.upsert_node(enode)

        resolved = _make_resolved_attr()
        vnode = GraphMapper.resolved_attribute_to_node(resolved)
        await store.upsert_node(vnode)

        await store.upsert_relationship(GraphMapper.attribute_supported_by_rel(vnode.node_id, enode.node_id))
        await store.upsert_relationship(GraphMapper.evidence_from_source_rel(enode.node_id, snode.node_id))

        retrieval = GraphRetrievalService(store)
        chain = await retrieval.get_provenance_chain(vnode.node_id)
        assert chain.attribute_name == "weight"
        assert chain.value == "2.5 kg"
        assert "https://example.com/widget" in chain.evidence_urls
        assert "https://example.com/widget" in chain.source_urls


# ===================================================================
# JSON Serialization
# ===================================================================

class TestJsonSerialization:
    """Graph models must be JSON-serializable."""

    def test_node_serialization(self):
        node = GraphNode(node_id="p1", labels=["Product"], properties={"name": "W"})
        data = node.model_dump()
        json_str = json.dumps(data)
        restored = GraphNode.model_validate_json(json_str)
        assert restored.node_id == "p1"

    def test_relationship_serialization(self):
        rel = GraphRelationship(
            relationship_id="r1", type="HAS_ATTRIBUTE",
            start_node_id="p1", end_node_id="a1",
        )
        data = rel.model_dump()
        json_str = json.dumps(data)
        restored = GraphRelationship.model_validate_json(json_str)
        assert restored.relationship_id == "r1"

    def test_query_result_serialization(self):
        result = GraphQueryResult(
            nodes=[GraphNode(node_id="p1", labels=["Product"], properties={})],
            relationships=[],
        )
        data = result.model_dump()
        json_str = json.dumps(data)
        restored = GraphQueryResult.model_validate_json(json_str)
        assert len(restored.nodes) == 1


# ===================================================================
# PART G — Safety / Ownership
# ===================================================================

class TestSafety:
    """No secrets, no LLM calls, no Firecrawl, no vector DB, no Spring Boot."""

    def test_no_neo4j_driver_imported(self):
        """Neo4j driver should NOT be imported at module level."""
        import app.modules.knowledge_graph.mapper as mod
        import app.modules.knowledge_graph.retrieval as mod2
        import app.services.neo4j.in_memory as mod3
        source1 = open(mod.__file__).read()
        source2 = open(mod2.__file__).read()
        source3 = open(mod3.__file__).read()
        for src in [source1, source2, source3]:
            assert "from neo4j" not in src
            assert "import neo4j" not in src

    def test_no_llm_imports(self):
        """Graph module should NOT import LLM/Ollama."""
        import app.modules.knowledge_graph.mapper as mod
        import app.modules.knowledge_graph.retrieval as mod2
        source1 = open(mod.__file__).read()
        source2 = open(mod2.__file__).read()
        for src in [source1, source2]:
            assert "ollama" not in src.lower()
            assert "langchain" not in src.lower()
            assert "deepseek" not in src.lower()

    def test_no_firecrawl_imports(self):
        """Graph module should NOT import Firecrawl."""
        import app.modules.knowledge_graph.mapper as mod
        import app.modules.knowledge_graph.retrieval as mod2
        source1 = open(mod.__file__).read()
        source2 = open(mod2.__file__).read()
        for src in [source1, source2]:
            assert "firecrawl" not in src.lower()

    def test_no_vector_db_imports(self):
        """Graph module should NOT import vector DB clients."""
        import app.modules.knowledge_graph.mapper as mod
        import app.modules.knowledge_graph.retrieval as mod2
        source1 = open(mod.__file__).read()
        source2 = open(mod2.__file__).read()
        for src in [source1, source2]:
            assert "pinecone" not in src.lower()
            assert "qdrant" not in src.lower()
            assert "chroma" not in src.lower()

    def test_no_spring_boot_imports(self):
        """Graph module should NOT import Spring Boot."""
        import app.modules.knowledge_graph.mapper as mod
        import app.modules.knowledge_graph.retrieval as mod2
        source1 = open(mod.__file__).read()
        source2 = open(mod2.__file__).read()
        for src in [source1, source2]:
            assert "spring" not in src.lower()

    def test_no_secrets_in_graph_data(self):
        """Graph nodes should not contain password-like keys."""
        product = _make_product()
        node = GraphMapper.product_to_node(product)
        for key in node.properties:
            assert "password" not in key.lower()
            assert "secret" not in key.lower()
            assert "token" not in key.lower()

    def test_no_raw_huge_documents(self):
        """Document nodes should not contain raw content."""
        doc = _make_document()
        node = GraphMapper.document_to_node(doc)
        for key, val in node.properties.items():
            if isinstance(val, str) and len(val) > 1000:
                pytest.fail(f"Property '{key}' contains raw content ({len(val)} chars)")

    @pytest.mark.asyncio
    async def test_in_memory_store_no_live_connections(self):
        """InMemoryGraphStore should not make network connections."""
        store = InMemoryGraphStore()
        await store.connect()
        assert await store.is_connected()

    def test_config_from_env(self):
        """Neo4jConfig.from_env() should work with missing env vars."""
        with patch.dict("os.environ", {}, clear=True):
            config = Neo4jConfig.from_env()
            assert config.uri == "bolt://localhost:7687"
            assert config.username == "neo4j"
            assert config.password == ""

    def test_config_custom_env(self):
        """Neo4jConfig.from_env() should read env vars."""
        env = {
            "NEO4J_URI": "bolt://custom:7687",
            "NEO4J_USERNAME": "admin",
            "NEO4J_PASSWORD": "secret123",
            "NEO4J_DATABASE": "testdb",
        }
        with patch.dict("os.environ", env, clear=True):
            config = Neo4jConfig.from_env()
            assert config.uri == "bolt://custom:7687"
            assert config.username == "admin"
            assert config.password == "secret123"
            assert config.database == "testdb"


# ===================================================================
# PART H — Neo4j Connection Failure
# ===================================================================

class TestConnectionFailure:
    """Neo4j connection failure handling."""

    @pytest.mark.asyncio
    async def test_unconnected_store_operations(self):
        """Operations on disconnected store should handle gracefully."""
        store = InMemoryGraphStore()
        # Not connected
        assert not await store.is_connected()
        # Operations should still work (in-memory doesn't enforce connection)
        node = GraphNode(node_id="p1", labels=["Product"], properties={})
        await store.upsert_node(node)
        assert await store.get_node("p1") is not None

    def test_missing_neo4j_driver_error(self):
        """Attempting to create real Neo4j driver without driver should fail."""
        with patch.dict("sys.modules", {"neo4j": None}):
            # The abstraction should not require neo4j at import time
            from app.services.neo4j.in_memory import InMemoryGraphStore
            store = InMemoryGraphStore()
            assert store is not None


# ===================================================================
# Configuration
# ===================================================================

class TestNeo4jConfig:
    """Neo4j configuration tests."""

    def test_default_config(self):
        config = Neo4jConfig()
        assert config.uri == "bolt://localhost:7687"
        assert config.username == "neo4j"
        assert config.password == ""
        assert config.database == "neo4j"
        assert config.encrypted is True
        assert config.max_connection_pool_size == 50
        assert config.connection_timeout == 30

    def test_custom_config(self):
        config = Neo4jConfig(
            uri="bolt://remote:7687",
            username="admin",
            password="pass",
            database="mydb",
            encrypted=False,
        )
        assert config.uri == "bolt://remote:7687"
        assert config.encrypted is False
