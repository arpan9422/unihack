"""Provider-independent graph retrieval service.

Answers questions about product attributes, sources, evidence, and
provenance by querying the Neo4j service abstraction. Returns typed
results without performing LLM reasoning or conflict resolution.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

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
from app.services.neo4j.base import GraphNode, Neo4jService


class GraphRetrievalService:
    """Retrieves graph facts and provenance from the knowledge graph.

    Does NOT perform LLM reasoning, conflict resolution, or vector search.
    Returns raw graph facts for the caller to reason about.
    """

    def __init__(self, neo4j: Neo4jService) -> None:
        self._neo4j = neo4j

    # -----------------------------------------------------------------------
    # Product queries
    # -----------------------------------------------------------------------

    async def get_product(self, product_node_id: str) -> Optional[ProductGraphNode]:
        """Retrieve a product node by ID."""
        node = await self._neo4j.get_node(product_node_id)
        if not node or GraphNodeType.PRODUCT.value not in node.labels:
            return None
        return ProductGraphNode(
            node_id=node.node_id,
            product_name=node.properties.get("product_name", ""),
            brand=node.properties.get("brand"),
            manufacturer=node.properties.get("manufacturer"),
            model_number=node.properties.get("model_number"),
            category=node.properties.get("category"),
            sku=node.properties.get("sku"),
            upc=node.properties.get("upc"),
            extra=node.properties.get("extra", {}),
        )

    async def get_products(
        self,
        product_name: Optional[str] = None,
        brand: Optional[str] = None,
    ) -> List[ProductGraphNode]:
        """Retrieve products with optional filters."""
        props: Dict[str, Any] = {}
        if product_name:
            props["product_name"] = product_name
        if brand:
            props["brand"] = brand
        nodes = await self._neo4j.get_nodes_by_label(
            GraphNodeType.PRODUCT.value,
            props if props else None,
        )
        return [
            ProductGraphNode(
                node_id=n.node_id,
                product_name=n.properties.get("product_name", ""),
                brand=n.properties.get("brand"),
                manufacturer=n.properties.get("manufacturer"),
                model_number=n.properties.get("model_number"),
                category=n.properties.get("category"),
                sku=n.properties.get("sku"),
                upc=n.properties.get("upc"),
                extra=n.properties.get("extra", {}),
            )
            for n in nodes
        ]

    # -----------------------------------------------------------------------
    # Attribute queries
    # -----------------------------------------------------------------------

    async def get_product_attributes(
        self,
        product_node_id: str,
    ) -> List[AttributeGraphNode]:
        """What attributes are known for this product?

        Traverses: Product -[HAS_ATTRIBUTE]-> Attribute
        """
        rels = await self._neo4j.get_relationships(
            start_node_id=product_node_id,
            rel_type=GraphRelType.HAS_ATTRIBUTE.value,
        )
        attr_ids = {r.end_node_id for r in rels}
        attributes: List[AttributeGraphNode] = []
        for aid in attr_ids:
            node = await self._neo4j.get_node(aid)
            if node and GraphNodeType.ATTRIBUTE.value in node.labels:
                attributes.append(
                    AttributeGraphNode(
                        node_id=node.node_id,
                        attribute_name=node.properties.get("attribute_name", ""),
                        normalized_name=node.properties.get("normalized_name", ""),
                    )
                )
        return attributes

    async def get_attribute_values(
        self,
        attribute_node_id: str,
    ) -> List[AttributeValueGraphNode]:
        """Which values exist for an attribute?

        Traverses: Attribute -[HAS_VALUE]-> AttributeValue
        """
        rels = await self._neo4j.get_relationships(
            start_node_id=attribute_node_id,
            rel_type=GraphRelType.HAS_VALUE.value,
        )
        value_ids = {r.end_node_id for r in rels}
        values: List[AttributeValueGraphNode] = []
        for vid in value_ids:
            node = await self._neo4j.get_node(vid)
            if node and GraphNodeType.ATTRIBUTE_VALUE.value in node.labels:
                values.append(
                    AttributeValueGraphNode(
                        node_id=node.node_id,
                        attribute_name=node.properties.get("attribute_name", ""),
                        value=node.properties.get("value"),
                        normalized_value=node.properties.get("normalized_value"),
                        unit=node.properties.get("unit"),
                        confidence=node.properties.get("confidence", 0.0),
                        resolution_status=node.properties.get("resolution_status"),
                        resolution_method=node.properties.get("resolution_method"),
                        resolution_reason=node.properties.get("resolution_reason"),
                        evidence_source_url=node.properties.get("evidence_source_url"),
                        supporting_text=node.properties.get("supporting_text"),
                    )
                )
        return values

    # -----------------------------------------------------------------------
    # Evidence/source queries
    # -----------------------------------------------------------------------

    async def get_value_evidence(
        self,
        attribute_value_node_id: str,
    ) -> List[EvidenceGraphNode]:
        """Which evidence supports a value?

        Traverses: AttributeValue -[SUPPORTED_BY]-> Evidence
        """
        rels = await self._neo4j.get_relationships(
            start_node_id=attribute_value_node_id,
            rel_type=GraphRelType.SUPPORTED_BY.value,
        )
        evidence_ids = {r.end_node_id for r in rels}
        evidence_list: List[EvidenceGraphNode] = []
        for eid in evidence_ids:
            node = await self._neo4j.get_node(eid)
            if node and GraphNodeType.EVIDENCE.value in node.labels:
                evidence_list.append(
                    EvidenceGraphNode(
                        node_id=node.node_id,
                        source_url=node.properties.get("source_url", ""),
                        source_type=node.properties.get("source_type"),
                        title=node.properties.get("title"),
                        domain=node.properties.get("domain"),
                        content_hash=node.properties.get("content_hash"),
                        confidence=node.properties.get("confidence"),
                    )
                )
        return evidence_list

    async def get_evidence_source(
        self,
        evidence_node_id: str,
    ) -> Optional[SourceGraphNode]:
        """Which source does evidence come from?

        Traverses: Evidence -[FROM_SOURCE]-> Source
        """
        rels = await self._neo4j.get_relationships(
            start_node_id=evidence_node_id,
            rel_type=GraphRelType.FROM_SOURCE.value,
        )
        if not rels:
            return None
        source_id = rels[0].end_node_id
        node = await self._neo4j.get_node(source_id)
        if not node or GraphNodeType.SOURCE.value not in node.labels:
            return None
        return SourceGraphNode(
            node_id=node.node_id,
            url=node.properties.get("url", ""),
            source_type=node.properties.get("source_type"),
            title=node.properties.get("title"),
            domain=node.properties.get("domain"),
        )

    async def get_source_documents(
        self,
        source_node_id: str,
    ) -> List[DocumentGraphNode]:
        """Which documents does a source contain?

        Traverses: Source -[CONTAINS]-> Document
        """
        rels = await self._neo4j.get_relationships(
            start_node_id=source_node_id,
            rel_type=GraphRelType.CONTAINS.value,
        )
        doc_ids = {r.end_node_id for r in rels}
        documents: List[DocumentGraphNode] = []
        for did in doc_ids:
            node = await self._neo4j.get_node(did)
            if node and GraphNodeType.DOCUMENT.value in node.labels:
                documents.append(
                    DocumentGraphNode(
                        node_id=node.node_id,
                        source_url=node.properties.get("source_url", ""),
                        content_type=node.properties.get("content_type"),
                        title=node.properties.get("title"),
                        document_type=node.properties.get("document_type"),
                        content_hash=node.properties.get("content_hash"),
                        storage_key=node.properties.get("storage_key"),
                        total_pages=node.properties.get("total_pages", 0),
                        total_chunks=node.properties.get("total_chunks", 0),
                    )
                )
        return documents

    # -----------------------------------------------------------------------
    # Conflict queries
    # -----------------------------------------------------------------------

    async def get_conflicting_values(
        self,
        product_node_id: str,
        attribute_name: str,
    ) -> List[AttributeValueGraphNode]:
        """Which values have conflicting evidence for an attribute?

        Returns all AttributeValue nodes for the given attribute name
        under the product, which may represent conflicting sources.
        """
        attr_rels = await self._neo4j.get_relationships(
            start_node_id=product_node_id,
            rel_type=GraphRelType.HAS_ATTRIBUTE.value,
        )
        conflicting: List[AttributeValueGraphNode] = []
        for attr_rel in attr_rels:
            attr_node = await self._neo4j.get_node(attr_rel.end_node_id)
            if not attr_node or GraphNodeType.ATTRIBUTE.value not in attr_node.labels:
                continue
            if attr_node.properties.get("normalized_name") != attribute_name:
                continue
            value_rels = await self._neo4j.get_relationships(
                start_node_id=attr_node.node_id,
                rel_type=GraphRelType.HAS_VALUE.value,
            )
            for vrel in value_rels:
                vnode = await self._neo4j.get_node(vrel.end_node_id)
                if vnode and GraphNodeType.ATTRIBUTE_VALUE.value in vnode.labels:
                    conflicting.append(
                        AttributeValueGraphNode(
                            node_id=vnode.node_id,
                            attribute_name=vnode.properties.get("attribute_name", ""),
                            value=vnode.properties.get("value"),
                            normalized_value=vnode.properties.get("normalized_value"),
                            unit=vnode.properties.get("unit"),
                            confidence=vnode.properties.get("confidence", 0.0),
                            resolution_status=vnode.properties.get("resolution_status"),
                            resolution_method=vnode.properties.get("resolution_method"),
                            resolution_reason=vnode.properties.get("resolution_reason"),
                            evidence_source_url=vnode.properties.get("evidence_source_url"),
                            supporting_text=vnode.properties.get("supporting_text"),
                        )
                    )
        return conflicting

    # -----------------------------------------------------------------------
    # Provenance queries
    # -----------------------------------------------------------------------

    async def get_provenance_chain(
        self,
        attribute_value_node_id: str,
    ) -> ProvenanceChain:
        """Trace full provenance for an attribute value.

        Chain: AttributeValue -> Evidence -> Source
        """
        vnode = await self._neo4j.get_node(attribute_value_node_id)
        if not vnode:
            return ProvenanceChain(
                attribute_name="",
                value="",
            )

        evidence_urls: List[str] = []
        source_urls: List[str] = []
        supporting_texts: List[str] = []

        evidence_rels = await self._neo4j.get_relationships(
            start_node_id=attribute_value_node_id,
            rel_type=GraphRelType.SUPPORTED_BY.value,
        )
        for erel in evidence_rels:
            enode = await self._neo4j.get_node(erel.end_node_id)
            if enode and GraphNodeType.EVIDENCE.value in enode.labels:
                evidence_urls.append(enode.properties.get("source_url", ""))
                source_rels = await self._neo4j.get_relationships(
                    start_node_id=enode.node_id,
                    rel_type=GraphRelType.FROM_SOURCE.value,
                )
                for srel in source_rels:
                    snode = await self._neo4j.get_node(srel.end_node_id)
                    if snode and GraphNodeType.SOURCE.value in snode.labels:
                        source_urls.append(snode.properties.get("url", ""))

        return ProvenanceChain(
            attribute_name=vnode.properties.get("attribute_name", ""),
            value=vnode.properties.get("value", ""),
            normalized_value=vnode.properties.get("normalized_value"),
            unit=vnode.properties.get("unit"),
            confidence=vnode.properties.get("confidence", 0.0),
            evidence_urls=evidence_urls,
            source_urls=source_urls,
            supporting_texts=supporting_texts,
        )

    # -----------------------------------------------------------------------
    # Related entities
    # -----------------------------------------------------------------------

    async def get_related_entities(
        self,
        node_id: str,
    ) -> List[GraphNode]:
        """What related attributes/entities exist?

        Returns all nodes directly connected to the given node.
        """
        rels_out = await self._neo4j.get_relationships(start_node_id=node_id)
        rels_in = await self._neo4j.get_relationships(end_node_id=node_id)
        connected_ids = set()
        for r in rels_out:
            connected_ids.add(r.end_node_id)
        for r in rels_in:
            connected_ids.add(r.start_node_id)
        connected_ids.discard(node_id)
        nodes: List[GraphNode] = []
        for cid in connected_ids:
            node = await self._neo4j.get_node(cid)
            if node:
                nodes.append(node)
        return nodes
