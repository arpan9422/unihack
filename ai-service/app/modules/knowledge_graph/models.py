"""Knowledge Graph domain models.

Defines typed graph contracts for the AI domain. Every graph entity
retains enough provenance to trace information back to the originating
evidence/source.

Node types:
    Product, Source, Document, Evidence, Attribute, AttributeValue

Relationship types:
    HAS_ATTRIBUTE, SUPPORTED_BY, FROM_SOURCE, CONTAINS, DESCRIBES,
    HAS_VALUE, MANUFACTURED_BY
"""
from __future__ import annotations

from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class GraphNodeType(str, Enum):
    """Types of graph nodes in the knowledge graph."""

    PRODUCT = "Product"
    SOURCE = "Source"
    DOCUMENT = "Document"
    EVIDENCE = "Evidence"
    ATTRIBUTE = "Attribute"
    ATTRIBUTE_VALUE = "AttributeValue"


class GraphRelType(str, Enum):
    """Types of relationships in the knowledge graph."""

    HAS_ATTRIBUTE = "HAS_ATTRIBUTE"
    SUPPORTED_BY = "SUPPORTED_BY"
    FROM_SOURCE = "FROM_SOURCE"
    CONTAINS = "CONTAINS"
    DESCRIBES = "DESCRIBES"
    HAS_VALUE = "HAS_VALUE"
    MANUFACTURED_BY = "MANUFACTURED_BY"


# ---------------------------------------------------------------------------
# Typed graph node models (for retrieval results)
# ---------------------------------------------------------------------------

class ProductGraphNode(BaseModel):
    """A Product node from the graph."""

    model_config = {"protected_namespaces": ()}

    node_id: str
    product_name: str
    brand: Optional[str] = None
    manufacturer: Optional[str] = None
    model_number: Optional[str] = None
    category: Optional[str] = None
    sku: Optional[str] = None
    upc: Optional[str] = None
    extra: Dict[str, Any] = Field(default_factory=dict)


class SourceGraphNode(BaseModel):
    """A Source node from the graph."""

    node_id: str
    url: str
    source_type: Optional[str] = None
    title: Optional[str] = None
    domain: Optional[str] = None


class DocumentGraphNode(BaseModel):
    """A Document node from the graph."""

    node_id: str
    source_url: str
    content_type: Optional[str] = None
    title: Optional[str] = None
    document_type: Optional[str] = None
    content_hash: Optional[str] = None
    storage_key: Optional[str] = None
    total_pages: int = 0
    total_chunks: int = 0


class EvidenceGraphNode(BaseModel):
    """An Evidence node from the graph."""

    node_id: str
    source_url: str
    source_type: Optional[str] = None
    title: Optional[str] = None
    domain: Optional[str] = None
    content_hash: Optional[str] = None
    confidence: Optional[float] = None


class AttributeGraphNode(BaseModel):
    """An Attribute node from the graph."""

    node_id: str
    attribute_name: str
    normalized_name: str


class AttributeValueGraphNode(BaseModel):
    """An AttributeValue node from the graph."""

    node_id: str
    attribute_name: str
    value: Optional[str] = None
    normalized_value: Optional[str] = None
    unit: Optional[str] = None
    confidence: float = 0.0
    resolution_status: Optional[str] = None
    resolution_method: Optional[str] = None
    resolution_reason: Optional[str] = None
    evidence_source_url: Optional[str] = None
    supporting_text: Optional[str] = None


# ---------------------------------------------------------------------------
# Provenance chain result
# ---------------------------------------------------------------------------

class ProvenanceChain(BaseModel):
    """Full provenance chain for an attribute value.

    Traces: ResolvedValue → Attribute → Evidence → Document → Source
    """

    attribute_name: str
    value: str
    normalized_value: Optional[str] = None
    unit: Optional[str] = None
    confidence: float = 0.0
    evidence_urls: List[str] = Field(default_factory=list)
    document_ids: List[str] = Field(default_factory=list)
    source_urls: List[str] = Field(default_factory=list)
    supporting_texts: List[str] = Field(default_factory=list)
