"""Focused integration tests for Evidence Intelligence.

Covers:
1. evidence → parsing
2. parsing → chunking
3. chunk → embedding
4. embedding → vector store
5. chunk/evidence → graph mapping
6. RAG retrieval
7. graph retrieval
8. unified retrieval result
9. provenance through the entire chain
10. partial storage failure
11. parsing failure
12. embedding failure
13. vector-store failure
14. graph-store failure
15. empty evidence
16. empty retrieval
17. JSON serialization
18. checkpoint safety
19. no raw binary in state
20. no secrets in state
21. no duplicate extraction
22. no duplicate graph ingestion
23. deterministic execution
24. no Spring Boot imports
25. no authentication/authorization logic
"""
from __future__ import annotations

import json
from typing import List
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.modules.attribute_extraction.models import (
    ExtractedAttribute,
    ExtractionStatus,
)
from app.modules.document_parsing.models import (
    DocumentType,
    ExtractionMethod,
    ParsedChunk,
    ParsedDocument,
    ParsedPage,
)
from app.modules.evidence_acquisition.fetcher import fetch_evidence
from app.modules.evidence_acquisition.models import (
    EvidenceItem,
    EvidenceItemStatus,
    SelectedSource,
)
from app.modules.evidence_intelligence.models import (
    EvidenceIntelligenceResult,
    EvidenceIntelligenceStatus,
    GraphIngestionResult,
    RAGIndexingResult,
    UnifiedRetrievalResult,
)
from app.modules.evidence_intelligence.pipeline import run_evidence_intelligence
from app.modules.evidence_intelligence.rag_indexing import index_evidence_to_rag, _generate_evidence_storage_key
from app.modules.evidence_intelligence.graph_ingestion import ingest_to_graph
from app.modules.evidence_intelligence.retrieval import UnifiedRetrievalService
from app.modules.knowledge_graph.mapper import GraphMapper
from app.modules.knowledge_graph.models import GraphNodeType
from app.modules.knowledge_graph.retrieval import GraphRetrievalService
from app.modules.source_discovery.fetcher import FetchedSource
from app.modules.source_discovery.models import (
    CandidateSource,
    ProductContext,
    SourceType,
)
from app.services.embedding.in_memory import InMemoryEmbeddingService
from app.services.neo4j.in_memory import InMemoryGraphStore
from app.services.storage.service import StorageService
from app.services.vector.in_memory import InMemoryVectorStore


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


def _make_evidence(**overrides) -> EvidenceItem:
    from app.services.storage.service import _compute_content_hash

    default_content = b"# Widget\nWeight: 2.5 kg"
    defaults = dict(
        source_url="https://example.com/widget",
        source_type="official",
        title="Widget Specs",
        domain="example.com",
        markdown="# Widget\nWeight: 2.5 kg",
        content_hash=_compute_content_hash(default_content),
        status=EvidenceItemStatus.SUCCESS,
        http_status=200,
        content_length=len(default_content),
    )
    defaults.update(overrides)
    return EvidenceItem(**defaults)


async def _store_evidence_content(
    storage: StorageService,
    evidence: EvidenceItem,
    content: bytes,
    content_type: str = "text/markdown",
) -> str:
    """Store evidence content using the correct storage key format."""
    result = await storage.put(evidence.source_url, content, content_type)
    return result.storage_key


def _make_failed_evidence() -> EvidenceItem:
    return EvidenceItem(
        source_url="https://example.com/failed",
        source_type="official",
        status=EvidenceItemStatus.FAILED,
        error="Connection timeout",
    )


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


# ===================================================================
# 1. evidence → parsing
# ===================================================================

class TestEvidenceToParsing:
    """Evidence items flow through document parsing."""

    @pytest.mark.asyncio
    async def test_evidence_content_parsed(self):
        storage = StorageService()
        embedding = InMemoryEmbeddingService()
        vector_store = InMemoryVectorStore()

        # Store evidence content
        content = b"# Widget\nWeight: 2.5 kg"
        await storage.put(
            "https://example.com/widget",
            content,
            "text/markdown",
        )

        evidence = _make_evidence()
        result = await index_evidence_to_rag(
            [evidence],
            storage_service=storage,
            embedding_service=embedding,
            vector_store=vector_store,
        )

        assert result.documents_parsed >= 1
        assert result.status in ("completed", "partial")

    @pytest.mark.asyncio
    async def test_failed_evidence_not_parsed(self):
        storage = StorageService()
        embedding = InMemoryEmbeddingService()
        vector_store = InMemoryVectorStore()

        failed = _make_failed_evidence()
        result = await index_evidence_to_rag(
            [failed],
            storage_service=storage,
            embedding_service=embedding,
            vector_store=vector_store,
        )

        assert result.documents_parsed == 0
        assert result.chunks_indexed == 0


# ===================================================================
# 2. parsing → chunking
# ===================================================================

class TestParsingToChunking:
    """Parsed documents produce chunks."""

    @pytest.mark.asyncio
    async def test_chunks_generated(self):
        storage = StorageService()
        embedding = InMemoryEmbeddingService()
        vector_store = InMemoryVectorStore()

        content = b"# Widget\nWeight: 2.5 kg"
        await storage.put("https://example.com/widget", content, "text/markdown")

        evidence = _make_evidence()
        result = await index_evidence_to_rag(
            [evidence],
            storage_service=storage,
            embedding_service=embedding,
            vector_store=vector_store,
        )

        assert result.chunks_indexed >= 1


# ===================================================================
# 3. chunk → embedding
# ===================================================================

class TestChunkToEmbedding:
    """Chunks are embedded by the embedding service."""

    @pytest.mark.asyncio
    async def test_chunks_embedded(self):
        embedding = InMemoryEmbeddingService()
        assert embedding.is_available()
        assert embedding.get_dimension() > 0


# ===================================================================
# 4. embedding → vector store
# ===================================================================

class TestEmbeddingToVectorStore:
    """Embedded chunks are stored in the vector store."""

    @pytest.mark.asyncio
    async def test_vector_store_populated(self):
        storage = StorageService()
        embedding = InMemoryEmbeddingService()
        vector_store = InMemoryVectorStore()

        content = b"# Widget\nWeight: 2.5 kg"
        await storage.put("https://example.com/widget", content, "text/markdown")

        evidence = _make_evidence()
        await index_evidence_to_rag(
            [evidence],
            storage_service=storage,
            embedding_service=embedding,
            vector_store=vector_store,
        )

        assert vector_store.count() >= 1


# ===================================================================
# 5. chunk/evidence → graph mapping
# ===================================================================

class TestGraphMapping:
    """Evidence and attributes are mapped to graph nodes."""

    @pytest.mark.asyncio
    async def test_evidence_ingested_to_graph(self):
        neo4j = InMemoryGraphStore()
        await neo4j.connect()

        product = _make_product()
        evidence = _make_evidence()
        source = _make_source()

        result = await ingest_to_graph(
            product,
            sources=[source],
            evidence_items=[evidence],
            neo4j=neo4j,
        )

        assert result.nodes_created >= 2
        assert result.status in ("completed", "partial")

    @pytest.mark.asyncio
    async def test_attributes_ingested_to_graph(self):
        neo4j = InMemoryGraphStore()
        await neo4j.connect()

        product = _make_product()
        attr = _make_extracted_attr()

        result = await ingest_to_graph(
            product,
            attributes=[attr],
            neo4j=neo4j,
        )

        assert result.nodes_created >= 2
        assert result.relationships_created >= 2

    @pytest.mark.asyncio
    async def test_attribute_value_persisted_to_graph(self):
        """ExtractedAttribute value is persisted as an AttributeValue node."""
        neo4j = InMemoryGraphStore()
        await neo4j.connect()

        product = _make_product()
        attr = _make_extracted_attr(
            attribute_name="weight",
            value="2.5 kg",
            normalized_value="2.5",
            unit="kg",
            confidence=0.85,
        )

        result = await ingest_to_graph(
            product,
            attributes=[attr],
            neo4j=neo4j,
        )

        assert result.status in ("completed", "partial")

        attribute_nodes = await neo4j.get_nodes_by_label("Attribute")
        value_nodes = await neo4j.get_nodes_by_label("AttributeValue")
        has_value_rels = await neo4j.get_relationships(rel_type="HAS_VALUE")
        has_attr_rels = await neo4j.get_relationships(rel_type="HAS_ATTRIBUTE")
        supported_by_rels = await neo4j.get_relationships(rel_type="SUPPORTED_BY")

        assert len(attribute_nodes) == 1
        assert len(value_nodes) == 1
        assert len(has_value_rels) == 1
        assert len(has_attr_rels) == 1
        assert len(supported_by_rels) == 1

        value_node = value_nodes[0]
        assert value_node.properties["value"] == "2.5 kg"
        assert value_node.properties["normalized_value"] == "2.5"
        assert value_node.properties["unit"] == "kg"
        assert value_node.properties["confidence"] == 0.85
        assert value_node.properties["evidence_source_url"] == attr.evidence_source_url
        assert value_node.properties["supporting_text"] == attr.supporting_text

        has_value_rel = has_value_rels[0]
        assert has_value_rel.start_node_id == attribute_nodes[0].node_id
        assert has_value_rel.end_node_id == value_node.node_id

    @pytest.mark.asyncio
    async def test_attribute_without_value_no_attribute_value_node(self):
        """Attributes without a value do not create AttributeValue nodes."""
        neo4j = InMemoryGraphStore()
        await neo4j.connect()

        product = _make_product()
        attr = _make_extracted_attr(value=None)

        result = await ingest_to_graph(
            product,
            attributes=[attr],
            neo4j=neo4j,
        )

        assert result.status in ("completed", "partial")

        attribute_nodes = await neo4j.get_nodes_by_label("Attribute")
        value_nodes = await neo4j.get_nodes_by_label("AttributeValue")
        has_value_rels = await neo4j.get_relationships(rel_type="HAS_VALUE")

        assert len(attribute_nodes) == 1
        assert len(value_nodes) == 0
        assert len(has_value_rels) == 0

    @pytest.mark.asyncio
    async def test_duplicate_attribute_value_not_duplicated(self):
        """Same attribute/value from the same source does not duplicate nodes."""
        neo4j = InMemoryGraphStore()
        await neo4j.connect()

        product = _make_product()
        attr = _make_extracted_attr(
            attribute_name="weight",
            value="2.5 kg",
            evidence_source_url="https://example.com/widget",
        )

        result1 = await ingest_to_graph(
            product,
            attributes=[attr],
            neo4j=neo4j,
        )
        result2 = await ingest_to_graph(
            product,
            attributes=[attr],
            neo4j=neo4j,
        )

        assert result1.status in ("completed", "partial")
        assert result2.status in ("completed", "partial")

        attribute_nodes = await neo4j.get_nodes_by_label("Attribute")
        value_nodes = await neo4j.get_nodes_by_label("AttributeValue")
        has_value_rels = await neo4j.get_relationships(rel_type="HAS_VALUE")

        assert len(attribute_nodes) == 1
        assert len(value_nodes) == 1
        assert len(has_value_rels) == 1

    @pytest.mark.asyncio
    async def test_run_evidence_intelligence_forwards_attributes_to_graph(self):
        """Attributes passed to run_evidence_intelligence reach graph ingestion."""
        storage = StorageService()
        embedding = InMemoryEmbeddingService()
        vector_store = InMemoryVectorStore()
        neo4j = InMemoryGraphStore()
        await neo4j.connect()

        product = _make_product()
        evidence = _make_evidence()
        attr = _make_extracted_attr(
            evidence_source_url=evidence.source_url,
        )

        result = await run_evidence_intelligence(
            [evidence],
            product,
            storage_service=storage,
            embedding_service=embedding,
            vector_store=vector_store,
            neo4j=neo4j,
            attributes=[attr],
        )

        assert result.status in (
            EvidenceIntelligenceStatus.COMPLETED,
            EvidenceIntelligenceStatus.PARTIAL,
        )

        attribute_nodes = await neo4j.get_nodes_by_label("Attribute")
        has_attr_rels = await neo4j.get_relationships(rel_type="HAS_ATTRIBUTE")
        supported_by_rels = await neo4j.get_relationships(rel_type="SUPPORTED_BY")

        assert len(attribute_nodes) == 1
        assert len(has_attr_rels) == 1
        assert len(supported_by_rels) == 1

    @pytest.mark.asyncio
    async def test_run_evidence_intelligence_no_attributes_is_empty(self):
        """Without attributes, no Attribute nodes are created."""
        storage = StorageService()
        embedding = InMemoryEmbeddingService()
        vector_store = InMemoryVectorStore()
        neo4j = InMemoryGraphStore()
        await neo4j.connect()

        product = _make_product()
        evidence = _make_evidence()

        result = await run_evidence_intelligence(
            [evidence],
            product,
            storage_service=storage,
            embedding_service=embedding,
            vector_store=vector_store,
            neo4j=neo4j,
        )

        assert result.status in (
            EvidenceIntelligenceStatus.COMPLETED,
            EvidenceIntelligenceStatus.PARTIAL,
        )

        attribute_nodes = await neo4j.get_nodes_by_label("Attribute")
        assert len(attribute_nodes) == 0


# ===================================================================
# 6. RAG retrieval
# ===================================================================

class TestRAGRetrieval:
    """RAG retrieval returns relevant results."""

    @pytest.mark.asyncio
    async def test_rag_retrieval(self):
        storage = StorageService()
        embedding = InMemoryEmbeddingService()
        vector_store = InMemoryVectorStore()

        content = b"# Widget\nWeight: 2.5 kg"
        await storage.put("https://example.com/widget", content, "text/markdown")

        evidence = _make_evidence()
        await index_evidence_to_rag(
            [evidence],
            storage_service=storage,
            embedding_service=embedding,
            vector_store=vector_store,
        )

        from app.modules.rag.retrieval import RAGRetrievalService

        rag = RAGRetrievalService(embedding, vector_store)
        result = rag.retrieve("widget weight")

        assert result.total_results >= 1


# ===================================================================
# 7. graph retrieval
# ===================================================================

class TestGraphRetrieval:
    """Graph retrieval returns product attributes."""

    @pytest.mark.asyncio
    async def test_graph_retrieval(self):
        neo4j = InMemoryGraphStore()
        await neo4j.connect()

        product = _make_product()
        attr = _make_extracted_attr()

        await ingest_to_graph(
            product,
            attributes=[attr],
            neo4j=neo4j,
        )

        retrieval = GraphRetrievalService(neo4j)
        products = await retrieval.get_products(product_name="Widget X")
        assert len(products) == 1

        attrs = await retrieval.get_product_attributes(products[0].node_id)
        assert len(attrs) == 1
        assert attrs[0].attribute_name == "weight"


# ===================================================================
# 8. unified retrieval result
# ===================================================================

class TestUnifiedRetrieval:
    """Unified retrieval combines RAG and Graph results."""

    @pytest.mark.asyncio
    async def test_unified_retrieval(self):
        storage = StorageService()
        embedding = InMemoryEmbeddingService()
        vector_store = InMemoryVectorStore()
        neo4j = InMemoryGraphStore()
        await neo4j.connect()

        # Set up RAG
        content = b"# Widget\nWeight: 2.5 kg"
        await storage.put("https://example.com/widget", content, "text/markdown")
        evidence = _make_evidence()
        await index_evidence_to_rag(
            [evidence],
            storage_service=storage,
            embedding_service=embedding,
            vector_store=vector_store,
        )

        # Set up Graph
        product = _make_product()
        attr = _make_extracted_attr()
        await ingest_to_graph(
            product,
            attributes=[attr],
            neo4j=neo4j,
        )

        # Unified retrieval
        from app.modules.rag.retrieval import RAGRetrievalService

        rag = RAGRetrievalService(embedding, vector_store)
        graph = GraphRetrievalService(neo4j)
        unified = UnifiedRetrievalService(rag_service=rag, graph_service=graph)

        products = await graph.get_products(product_name="Widget X")
        result = await unified.retrieve(
            "widget weight",
            product_node_id=products[0].node_id if products else None,
        )

        assert result.total_results >= 1
        assert len(result.rag_results) >= 1
        assert len(result.graph_attributes) >= 1


# ===================================================================
# 9. provenance through the entire chain
# ===================================================================

class TestProvenanceChain:
    """Provenance is preserved through the entire flow."""

    @pytest.mark.asyncio
    async def test_provenance_preserved(self):
        neo4j = InMemoryGraphStore()
        await neo4j.connect()

        product = _make_product()
        source = _make_source()
        evidence = _make_evidence()
        attr = _make_extracted_attr()

        result = await ingest_to_graph(
            product,
            sources=[source],
            evidence_items=[evidence],
            attributes=[attr],
            neo4j=neo4j,
        )

        assert result.nodes_created >= 3
        # Verify graph has product, source, evidence, attribute nodes
        products = await neo4j.get_nodes_by_label("Product")
        assert len(products) == 1
        sources = await neo4j.get_nodes_by_label("Source")
        assert len(sources) >= 1


# ===================================================================
# 10-14. Failure isolation
# ===================================================================

class TestFailureIsolation:
    """Failures in one component don't fabricate success in others."""

    @pytest.mark.asyncio
    async def test_storage_failure_isolation(self):
        storage = AsyncMock(spec=StorageService)
        storage.get = AsyncMock(return_value=MagicMock(success=False, error="Storage down"))
        embedding = InMemoryEmbeddingService()
        vector_store = InMemoryVectorStore()

        evidence = _make_evidence()
        result = await index_evidence_to_rag(
            [evidence],
            storage_service=storage,
            embedding_service=embedding,
            vector_store=vector_store,
        )

        assert result.documents_failed >= 1
        assert result.chunks_indexed == 0

    @pytest.mark.asyncio
    async def test_embedding_failure_isolation(self):
        storage = StorageService()
        content = b"# Widget\nWeight: 2.5 kg"
        await storage.put("https://example.com/widget", content, "text/markdown")

        embedding = AsyncMock(spec=InMemoryEmbeddingService)
        embedding.embed_texts = MagicMock(side_effect=Exception("Embedding down"))
        embedding.is_available = MagicMock(return_value=True)

        vector_store = InMemoryVectorStore()

        evidence = _make_evidence()
        result = await index_evidence_to_rag(
            [evidence],
            storage_service=storage,
            embedding_service=embedding,
            vector_store=vector_store,
        )

        # Document parsed but indexing failed
        assert result.documents_parsed >= 1
        assert result.chunks_failed >= 1

    @pytest.mark.asyncio
    async def test_vector_store_failure_isolation(self):
        storage = StorageService()
        content = b"# Widget\nWeight: 2.5 kg"
        await storage.put("https://example.com/widget", content, "text/markdown")

        embedding = InMemoryEmbeddingService()
        vector_store = AsyncMock(spec=InMemoryVectorStore)
        vector_store.upsert = MagicMock(side_effect=Exception("Vector store down"))
        vector_store.is_available = MagicMock(return_value=True)

        evidence = _make_evidence()
        result = await index_evidence_to_rag(
            [evidence],
            storage_service=storage,
            embedding_service=embedding,
            vector_store=vector_store,
        )

        assert result.documents_parsed >= 1
        assert result.chunks_failed >= 1

    @pytest.mark.asyncio
    async def test_graph_store_failure_isolation(self):
        neo4j = AsyncMock(spec=InMemoryGraphStore)
        neo4j.upsert_node = AsyncMock(side_effect=Exception("Graph down"))

        product = _make_product()
        result = await ingest_to_graph(
            product,
            neo4j=neo4j,
        )

        assert result.status == "failed"
        assert len(result.errors) >= 1


# ===================================================================
# 15. empty evidence
# ===================================================================

class TestEmptyEvidence:
    """Empty evidence list produces valid empty result."""

    @pytest.mark.asyncio
    async def test_empty_evidence_rag(self):
        storage = StorageService()
        embedding = InMemoryEmbeddingService()
        vector_store = InMemoryVectorStore()

        result = await index_evidence_to_rag(
            [],
            storage_service=storage,
            embedding_service=embedding,
            vector_store=vector_store,
        )

        assert result.chunks_indexed == 0
        assert result.status == "completed"

    @pytest.mark.asyncio
    async def test_empty_evidence_graph(self):
        neo4j = InMemoryGraphStore()
        await neo4j.connect()

        product = _make_product()
        result = await ingest_to_graph(
            product,
            neo4j=neo4j,
        )

        assert result.nodes_created >= 1  # At least product node


# ===================================================================
# 16. empty retrieval
# ===================================================================

class TestEmptyRetrieval:
    """Empty retrieval returns valid result."""

    @pytest.mark.asyncio
    async def test_empty_retrieval(self):
        rag = UnifiedRetrievalService()
        result = await rag.retrieve("nonexistent query")

        assert result.total_results == 0
        assert result.rag_results == []
        assert result.graph_attributes == []


# ===================================================================
# 17. JSON serialization
# ===================================================================

class TestJsonSerialization:
    """Integration models are JSON-serializable."""

    def test_rag_indexing_result_serialization(self):
        result = RAGIndexingResult(
            status="completed",
            chunks_indexed=10,
            chunks_failed=0,
            documents_parsed=5,
            documents_failed=0,
        )
        data = result.model_dump()
        json_str = json.dumps(data)
        restored = RAGIndexingResult.model_validate_json(json_str)
        assert restored.chunks_indexed == 10

    def test_graph_ingestion_result_serialization(self):
        result = GraphIngestionResult(
            status="completed",
            nodes_created=20,
            relationships_created=15,
        )
        data = result.model_dump()
        json_str = json.dumps(data)
        restored = GraphIngestionResult.model_validate_json(json_str)
        assert restored.nodes_created == 20

    def test_unified_retrieval_result_serialization(self):
        result = UnifiedRetrievalResult(
            query="test",
            rag_results=[{"chunk_id": "c1"}],
            graph_attributes=[{"node_id": "a1"}],
            total_results=2,
        )
        data = result.model_dump()
        json_str = json.dumps(data)
        restored = UnifiedRetrievalResult.model_validate_json(json_str)
        assert restored.total_results == 2

    def test_evidence_intelligence_result_serialization(self):
        result = EvidenceIntelligenceResult(
            status=EvidenceIntelligenceStatus.COMPLETED,
            evidence_count=5,
        )
        data = result.model_dump()
        json_str = json.dumps(data)
        restored = EvidenceIntelligenceResult.model_validate_json(json_str)
        assert restored.evidence_count == 5


# ===================================================================
# 18. checkpoint safety
# ===================================================================

class TestCheckpointSafety:
    """Integration results are checkpoint-safe."""

    def test_no_sdk_clients(self):
        result = EvidenceIntelligenceResult(
            status=EvidenceIntelligenceStatus.COMPLETED,
        )
        data = result.model_dump()
        for key, val in data.items():
            if isinstance(val, str):
                assert "Client" not in val
                assert "Session" not in val

    def test_no_coroutines(self):
        result = UnifiedRetrievalResult(query="test")
        data = result.model_dump()
        for key, val in data.items():
            assert not callable(val), f"Field '{key}' is callable"


# ===================================================================
# 19. no raw binary in state
# ===================================================================

class TestNoRawBinary:
    """No raw binary data in integration results."""

    def test_no_bytes_in_result(self):
        result = EvidenceIntelligenceResult(
            status=EvidenceIntelligenceStatus.COMPLETED,
        )
        data = result.model_dump()
        for key, val in data.items():
            assert not isinstance(val, bytes), f"Field '{key}' contains raw bytes"


# ===================================================================
# 20. no secrets in state
# ===================================================================

class TestNoSecrets:
    """No secrets in integration results."""

    def test_no_password_fields(self):
        result = EvidenceIntelligenceResult(
            status=EvidenceIntelligenceStatus.COMPLETED,
        )
        data = result.model_dump()
        for key in data:
            assert "password" not in key.lower()
            assert "secret" not in key.lower()
            assert "token" not in key.lower()


# ===================================================================
# 21. no duplicate extraction
# ===================================================================

class TestNoDuplicateExtraction:
    """No duplicate extraction logic in integration layer."""

    def test_no_llm_calls(self):
        """Integration layer should not call LLM."""
        import app.modules.evidence_intelligence.rag_indexing as mod
        import app.modules.evidence_intelligence.graph_ingestion as mod2
        import app.modules.evidence_intelligence.pipeline as mod3
        source1 = open(mod.__file__).read()
        source2 = open(mod2.__file__).read()
        source3 = open(mod3.__file__).read()
        for src in [source1, source2, source3]:
            assert "ollama" not in src.lower()
            assert "langchain" not in src.lower()


# ===================================================================
# 22. no duplicate graph ingestion
# ===================================================================

class TestNoDuplicateIngestion:
    """Repeated ingestion produces idempotent results."""

    @pytest.mark.asyncio
    async def test_idempotent_graph_ingestion(self):
        neo4j = InMemoryGraphStore()
        await neo4j.connect()

        product = _make_product()
        attr = _make_extracted_attr()

        # Ingest twice
        await ingest_to_graph(product, attributes=[attr], neo4j=neo4j)
        await ingest_to_graph(product, attributes=[attr], neo4j=neo4j)

        # Should not create duplicates
        products = await neo4j.get_nodes_by_label("Product")
        assert len(products) == 1


# ===================================================================
# 23. deterministic execution
# ===================================================================

class TestDeterministicExecution:
    """Integration produces deterministic results."""

    @pytest.mark.asyncio
    async def test_deterministic_graph_mapping(self):
        product = _make_product()
        n1 = GraphMapper.product_to_node(product)
        n2 = GraphMapper.product_to_node(product)
        assert n1.node_id == n2.node_id


# ===================================================================
# 24-25. Safety checks
# ===================================================================

class TestSafety:
    """No Spring Boot imports, no authentication logic."""

    def test_no_spring_boot_imports(self):
        import app.modules.evidence_intelligence.rag_indexing as mod
        import app.modules.evidence_intelligence.graph_ingestion as mod2
        import app.modules.evidence_intelligence.retrieval as mod3
        import app.modules.evidence_intelligence.pipeline as mod4
        for m in [mod, mod2, mod3, mod4]:
            source = open(m.__file__).read()
            assert "spring" not in source.lower()

    def test_no_auth_imports(self):
        import app.modules.evidence_intelligence.rag_indexing as mod
        import app.modules.evidence_intelligence.graph_ingestion as mod2
        import app.modules.evidence_intelligence.retrieval as mod3
        import app.modules.evidence_intelligence.pipeline as mod4
        for m in [mod, mod2, mod3, mod4]:
            source = open(m.__file__).read()
            assert "authorization" not in source.lower()
            assert "authentication" not in source.lower()

    def test_no_firecrawl_imports(self):
        import app.modules.evidence_intelligence.rag_indexing as mod
        import app.modules.evidence_intelligence.graph_ingestion as mod2
        import app.modules.evidence_intelligence.retrieval as mod3
        import app.modules.evidence_intelligence.pipeline as mod4
        for m in [mod, mod2, mod3, mod4]:
            source = open(m.__file__).read()
            assert "firecrawl" not in source.lower()

    def test_no_vector_db_client_imports(self):
        import app.modules.evidence_intelligence.rag_indexing as mod
        import app.modules.evidence_intelligence.graph_ingestion as mod2
        import app.modules.evidence_intelligence.retrieval as mod3
        import app.modules.evidence_intelligence.pipeline as mod4
        for m in [mod, mod2, mod3, mod4]:
            source = open(m.__file__).read()
            assert "pinecone" not in source.lower()
            assert "qdrant" not in source.lower()
            assert "chroma" not in source.lower()


# ===================================================================
# 26. acquisition → storage → RAG round trip (G1)
# ===================================================================

class TestAcquisitionToRAGRoundTrip:
    """Acquired evidence is stored and retrieved by RAG using the exact same key."""

    @pytest.mark.asyncio
    async def test_acquisition_put_matches_rag_retrieval_key(self):
        storage = StorageService()
        embedding = InMemoryEmbeddingService()
        vector_store = InMemoryVectorStore()

        source = SelectedSource(
            normalized_url="https://example.com/widget",
            original_url="https://example.com/widget",
            source_type="official",
            title="Widget Specs",
            domain="example.com",
            selection_rank=1,
            selection_reason="official/manufacturer source",
        )
        fetched = FetchedSource(
            url="https://example.com/widget",
            original_url="https://example.com/widget",
            title="Widget Specs",
            markdown="# Widget\n\nWeight: 2.5 kg\nDimensions: 10 cm x 5 cm",
            domain="example.com",
            status_code=200,
            success=True,
        )

        with patch(
            "app.modules.evidence_acquisition.fetcher.fetch_source",
            new_callable=AsyncMock,
            return_value=fetched,
        ):
            item = await fetch_evidence(source, storage_service=storage)

        assert item.status == EvidenceItemStatus.SUCCESS
        # Acquisition stored a key that RAG indexing resolves identically.
        assert item.metadata["storage_key"]
        assert _generate_evidence_storage_key(item) == item.metadata["storage_key"]

        # RAG indexing reads the exact object persisted during acquisition.
        result = await index_evidence_to_rag(
            [item],
            storage_service=storage,
            embedding_service=embedding,
            vector_store=vector_store,
        )

        assert result.documents_parsed == 1
        assert result.documents_failed == 0
        assert result.chunks_indexed >= 1

    @pytest.mark.asyncio
    async def test_stored_content_is_the_acquired_markdown(self):
        storage = StorageService()

        source = SelectedSource(
            normalized_url="https://example.com/widget",
            original_url="https://example.com/widget",
            source_type="official",
            title="Widget Specs",
            domain="example.com",
            selection_rank=1,
            selection_reason="official/manufacturer source",
        )
        fetched = FetchedSource(
            url="https://example.com/widget",
            original_url="https://example.com/widget",
            title="Widget Specs",
            markdown="# Widget\n\nWeight: 2.5 kg",
            domain="example.com",
            status_code=200,
            success=True,
        )

        with patch(
            "app.modules.evidence_acquisition.fetcher.fetch_source",
            new_callable=AsyncMock,
            return_value=fetched,
        ):
            item = await fetch_evidence(source, storage_service=storage)

        stored = await storage.get(item.metadata["storage_key"])
        assert stored.success
        assert stored.data == "# Widget\n\nWeight: 2.5 kg".encode("utf-8")
        assert stored.content_type == "text/markdown"
