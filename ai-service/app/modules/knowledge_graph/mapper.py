"""Deterministic graph mapping layer.

Maps domain models to graph node/relationship representations with:
- Deterministic IDs (no random values)
- No fabricated values
- Preserved provenance (source URL, document/chunk reference, confidence)
- No raw large document contents (references only)
"""
from __future__ import annotations

import hashlib
from typing import Any, Dict, List, Optional, Tuple

from app.modules.attribute_extraction.conflict_detector import (
    AttributeConflict,
    ConflictValue,
)
from app.modules.attribute_extraction.models import (
    EnrichedAttribute,
    ExtractedAttribute,
)
from app.modules.attribute_extraction.resolution import ResolvedAttribute
from app.modules.document_parsing.models import ParsedDocument
from app.modules.evidence_acquisition.models import EvidenceItem
from app.modules.knowledge_graph.models import (
    GraphNodeType,
    GraphRelType,
)
from app.modules.source_discovery.models import CandidateSource, ProductContext
from app.services.neo4j.base import GraphNode, GraphRelationship


def _deterministic_id(prefix: str, *parts: str) -> str:
    """Generate a deterministic ID from prefix and content parts.

    Uses SHA-256 hash of joined parts to create a stable, unique ID.
    """
    content = "|".join(parts)
    hash_suffix = hashlib.sha256(content.encode("utf-8")).hexdigest()[:16]
    return f"{prefix}_{hash_suffix}"


class GraphMapper:
    """Maps domain models to graph node/relationship representations.

    All methods are pure functions with no side effects. IDs are
    deterministic based on content, not random.
    """

    # -----------------------------------------------------------------------
    # Product
    # -----------------------------------------------------------------------

    @staticmethod
    def product_to_node(product: ProductContext) -> GraphNode:
        """Map a ProductContext to a graph node."""
        node_id = _deterministic_id(
            "product",
            product.product_name or "",
            product.brand or "",
            product.model_number or product.sku or product.description or "",
        )
        return GraphNode(
            node_id=node_id,
            labels=[GraphNodeType.PRODUCT.value],
            properties={
                "product_name": product.product_name,
                "brand": product.brand,
                "manufacturer": product.manufacturer,
                "model_number": product.model_number,
                "category": product.category,
                "sku": product.sku,
                "upc": product.upc,
            },
        )

    # -----------------------------------------------------------------------
    # Source
    # -----------------------------------------------------------------------

    @staticmethod
    def source_to_node(source: CandidateSource) -> GraphNode:
        """Map a CandidateSource to a graph node."""
        node_id = _deterministic_id("source", source.url)
        return GraphNode(
            node_id=node_id,
            labels=[GraphNodeType.SOURCE.value],
            properties={
                "url": source.url,
                "source_type": source.source_type.value if hasattr(source.source_type, 'value') else str(source.source_type),
                "title": source.title,
                "domain": source.domain,
            },
        )

    # -----------------------------------------------------------------------
    # Document
    # -----------------------------------------------------------------------

    @staticmethod
    def document_to_node(doc: ParsedDocument) -> GraphNode:
        """Map a ParsedDocument to a graph node (no raw content)."""
        node_id = _deterministic_id(
            "document",
            doc.source_url,
            doc.content_hash or "",
        )
        return GraphNode(
            node_id=node_id,
            labels=[GraphNodeType.DOCUMENT.value],
            properties={
                "source_url": doc.source_url,
                "content_type": doc.content_type,
                "title": doc.title,
                "document_type": doc.document_type.value if hasattr(doc.document_type, 'value') else str(doc.document_type),
                "content_hash": doc.content_hash,
                "storage_key": doc.storage_key,
                "total_pages": doc.total_pages,
                "total_chunks": doc.total_chunks,
            },
        )

    # -----------------------------------------------------------------------
    # Evidence
    # -----------------------------------------------------------------------

    @staticmethod
    def evidence_to_node(evidence: EvidenceItem) -> GraphNode:
        """Map an EvidenceItem to a graph node."""
        node_id = _deterministic_id(
            "evidence",
            evidence.source_url,
            evidence.content_hash or "",
        )
        return GraphNode(
            node_id=node_id,
            labels=[GraphNodeType.EVIDENCE.value],
            properties={
                "source_url": evidence.source_url,
                "source_type": evidence.source_type,
                "title": evidence.title,
                "domain": evidence.domain,
                "content_hash": evidence.content_hash,
            },
        )

    # -----------------------------------------------------------------------
    # Attribute (schema node)
    # -----------------------------------------------------------------------

    @staticmethod
    def attribute_to_node(attr: ExtractedAttribute) -> GraphNode:
        """Map an ExtractedAttribute to an Attribute schema node."""
        normalized_name = attr.attribute_name.strip().lower().replace(" ", "_")
        node_id = _deterministic_id("attribute", normalized_name)
        return GraphNode(
            node_id=node_id,
            labels=[GraphNodeType.ATTRIBUTE.value],
            properties={
                "attribute_name": attr.attribute_name,
                "normalized_name": normalized_name,
            },
        )

    # -----------------------------------------------------------------------
    # AttributeValue (resolved value node)
    # -----------------------------------------------------------------------

    @staticmethod
    def resolved_attribute_to_node(resolved: ResolvedAttribute) -> GraphNode:
        """Map a ResolvedAttribute to an AttributeValue node."""
        normalized_name = resolved.attribute_name.strip().lower().replace(" ", "_")
        node_id = _deterministic_id(
            "attr_value",
            normalized_name,
            resolved.value,
            resolved.evidence_source_url,
        )
        return GraphNode(
            node_id=node_id,
            labels=[GraphNodeType.ATTRIBUTE_VALUE.value],
            properties={
                "attribute_name": resolved.attribute_name,
                "value": resolved.value,
                "normalized_value": resolved.normalized_value,
                "unit": resolved.unit,
                "confidence": resolved.confidence,
                "resolution_status": resolved.resolution_status.value if hasattr(resolved.resolution_status, 'value') else str(resolved.resolution_status),
                "resolution_method": resolved.resolution_method.value if hasattr(resolved.resolution_method, 'value') else str(resolved.resolution_method),
                "resolution_reason": resolved.resolution_reason,
                "evidence_source_url": resolved.evidence_source_url,
                "supporting_text": resolved.supporting_text,
            },
        )

    @staticmethod
    def conflict_value_to_node(cv: ConflictValue) -> GraphNode:
        """Map a ConflictValue to an AttributeValue node."""
        normalized_name = ""
        node_id = _deterministic_id(
            "attr_value",
            normalized_name,
            cv.value or "",
            cv.evidence_source_url,
        )
        return GraphNode(
            node_id=node_id,
            labels=[GraphNodeType.ATTRIBUTE_VALUE.value],
            properties={
                "value": cv.value,
                "normalized_value": cv.normalized_value,
                "confidence": cv.confidence,
                "evidence_source_url": cv.evidence_source_url,
                "supporting_text": cv.supporting_text,
            },
        )

    # -----------------------------------------------------------------------
    # Relationships
    # -----------------------------------------------------------------------

    @staticmethod
    def product_has_attribute_rel(
        product_node_id: str,
        attribute_node_id: str,
    ) -> GraphRelationship:
        """Create a HAS_ATTRIBUTE relationship."""
        rel_id = _deterministic_id(
            "rel",
            GraphRelType.HAS_ATTRIBUTE.value,
            product_node_id,
            attribute_node_id,
        )
        return GraphRelationship(
            relationship_id=rel_id,
            type=GraphRelType.HAS_ATTRIBUTE.value,
            start_node_id=product_node_id,
            end_node_id=attribute_node_id,
        )

    @staticmethod
    def attribute_supported_by_rel(
        attribute_value_node_id: str,
        evidence_node_id: str,
        confidence: float = 0.0,
    ) -> GraphRelationship:
        """Create a SUPPORTED_BY relationship."""
        rel_id = _deterministic_id(
            "rel",
            GraphRelType.SUPPORTED_BY.value,
            attribute_value_node_id,
            evidence_node_id,
        )
        return GraphRelationship(
            relationship_id=rel_id,
            type=GraphRelType.SUPPORTED_BY.value,
            start_node_id=attribute_value_node_id,
            end_node_id=evidence_node_id,
            properties={"confidence": confidence},
        )

    @staticmethod
    def evidence_from_source_rel(
        evidence_node_id: str,
        source_node_id: str,
    ) -> GraphRelationship:
        """Create a FROM_SOURCE relationship."""
        rel_id = _deterministic_id(
            "rel",
            GraphRelType.FROM_SOURCE.value,
            evidence_node_id,
            source_node_id,
        )
        return GraphRelationship(
            relationship_id=rel_id,
            type=GraphRelType.FROM_SOURCE.value,
            start_node_id=evidence_node_id,
            end_node_id=source_node_id,
        )

    @staticmethod
    def source_contains_rel(
        source_node_id: str,
        document_node_id: str,
    ) -> GraphRelationship:
        """Create a CONTAINS relationship (Source contains Document)."""
        rel_id = _deterministic_id(
            "rel",
            GraphRelType.CONTAINS.value,
            source_node_id,
            document_node_id,
        )
        return GraphRelationship(
            relationship_id=rel_id,
            type=GraphRelType.CONTAINS.value,
            start_node_id=source_node_id,
            end_node_id=document_node_id,
        )

    @staticmethod
    def document_describes_product_rel(
        document_node_id: str,
        product_node_id: str,
    ) -> GraphRelationship:
        """Create a DESCRIBES relationship."""
        rel_id = _deterministic_id(
            "rel",
            GraphRelType.DESCRIBES.value,
            document_node_id,
            product_node_id,
        )
        return GraphRelationship(
            relationship_id=rel_id,
            type=GraphRelType.DESCRIBES.value,
            start_node_id=document_node_id,
            end_node_id=product_node_id,
        )

    @staticmethod
    def attribute_has_value_rel(
        attribute_node_id: str,
        attribute_value_node_id: str,
    ) -> GraphRelationship:
        """Create a HAS_VALUE relationship."""
        rel_id = _deterministic_id(
            "rel",
            GraphRelType.HAS_VALUE.value,
            attribute_node_id,
            attribute_value_node_id,
        )
        return GraphRelationship(
            relationship_id=rel_id,
            type=GraphRelType.HAS_VALUE.value,
            start_node_id=attribute_node_id,
            end_node_id=attribute_value_node_id,
        )

    @staticmethod
    def product_manufactured_by_rel(
        product_node_id: str,
        manufacturer_name: str,
    ) -> Tuple[GraphNode, GraphRelationship]:
        """Create a manufacturer node and MANUFACTURED_BY relationship.

        Returns:
            Tuple of (manufacturer node, relationship).
        """
        mfg_id = _deterministic_id("manufacturer", manufacturer_name)
        mfg_node = GraphNode(
            node_id=mfg_id,
            labels=["Organization"],
            properties={"name": manufacturer_name},
        )
        rel_id = _deterministic_id(
            "rel",
            GraphRelType.MANUFACTURED_BY.value,
            product_node_id,
            mfg_id,
        )
        rel = GraphRelationship(
            relationship_id=rel_id,
            type=GraphRelType.MANUFACTURED_BY.value,
            start_node_id=product_node_id,
            end_node_id=mfg_id,
        )
        return mfg_node, rel
