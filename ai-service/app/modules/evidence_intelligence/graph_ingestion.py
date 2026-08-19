"""Graph ingestion flow: Evidence → Graph Mapping → Neo4j.

Connects existing modules without duplicating logic:
- GraphMapper for domain → graph node/relationship mapping
- Neo4jService for graph persistence

Creates graph information only from actual existing domain data.
Does NOT fabricate values or create duplicate entities.
"""
from __future__ import annotations

import logging
from typing import List, Optional

from app.modules.attribute_extraction.models import ExtractedAttribute
from app.modules.attribute_extraction.resolution import (
    ResolutionMethod,
    ResolutionStatus,
    ResolvedAttribute,
)
from app.modules.evidence_acquisition.models import EvidenceItem, EvidenceItemStatus
from app.modules.evidence_intelligence.models import GraphIngestionResult
from app.modules.knowledge_graph.mapper import GraphMapper
from app.modules.knowledge_graph.models import GraphNodeType
from app.modules.source_discovery.models import CandidateSource, ProductContext
from app.services.neo4j.base import GraphNode, Neo4jService

logger = logging.getLogger(__name__)


async def ingest_to_graph(
    product_context: ProductContext,
    *,
    sources: Optional[List[CandidateSource]] = None,
    evidence_items: Optional[List[EvidenceItem]] = None,
    attributes: Optional[List[ExtractedAttribute]] = None,
    neo4j: Neo4jService,
) -> GraphIngestionResult:
    """Ingest evidence intelligence data into the knowledge graph.

    Creates graph nodes and relationships from existing domain data.
    Uses MERGE semantics (via deterministic IDs) for idempotency.

    Args:
        product_context: Product information.
        sources: Discovered sources (optional).
        evidence_items: Acquired evidence items (optional).
        attributes: Extracted attributes (optional).
        neo4j: Neo4j service for graph persistence.

    Returns:
        GraphIngestionResult with ingestion status and counts.
    """
    nodes_created = 0
    relationships_created = 0
    errors: List[str] = []

    # 1. Upsert Product node
    try:
        product_node = GraphMapper.product_to_node(product_context)
        await neo4j.upsert_node(product_node)
        nodes_created += 1

        # Upsert manufacturer relationship if present
        if product_context.manufacturer:
            mfg_node, mfg_rel = GraphMapper.product_manufactured_by_rel(
                product_node.node_id, product_context.manufacturer
            )
            await neo4j.upsert_node(mfg_node)
            await neo4j.upsert_relationship(mfg_rel)
            nodes_created += 1
            relationships_created += 1
    except Exception as exc:
        errors.append(f"Product ingestion error: {exc}")

    # 2. Ingest sources
    if sources:
        for source in sources:
            try:
                source_node = GraphMapper.source_to_node(source)
                await neo4j.upsert_node(source_node)
                nodes_created += 1
            except Exception as exc:
                errors.append(f"Source ingestion error for {source.url}: {exc}")

    # 3. Ingest evidence
    evidence_nodes = {}
    if evidence_items:
        for evidence in evidence_items:
            if evidence.status != EvidenceItemStatus.SUCCESS:
                continue
            try:
                ev_node = GraphMapper.evidence_to_node(evidence)
                await neo4j.upsert_node(ev_node)
                evidence_nodes[evidence.source_url] = ev_node
                nodes_created += 1

                # Create FROM_SOURCE relationship
                source_node = GraphMapper.source_to_node(
                    CandidateSource(
                        url=evidence.source_url,
                        source_type=evidence.source_type,
                        title=evidence.title,
                        domain=evidence.domain,
                    )
                )
                await neo4j.upsert_node(source_node)
                from_source_rel = GraphMapper.evidence_from_source_rel(
                    ev_node.node_id, source_node.node_id
                )
                await neo4j.upsert_relationship(from_source_rel)
                relationships_created += 1
            except Exception as exc:
                errors.append(f"Evidence ingestion error for {evidence.source_url}: {exc}")

    # 4. Ingest attributes
    if attributes:
        for attr in attributes:
            try:
                # Create Attribute schema node
                attr_node = GraphMapper.attribute_to_node(attr)
                await neo4j.upsert_node(attr_node)
                nodes_created += 1

                # Create HAS_ATTRIBUTE relationship
                has_attr_rel = GraphMapper.product_has_attribute_rel(
                    product_node.node_id, attr_node.node_id
                )
                await neo4j.upsert_relationship(has_attr_rel)
                relationships_created += 1

                # Create evidence node for this attribute
                ev_node = evidence_nodes.get(attr.evidence_source_url)
                if not ev_node:
                    ev_node = GraphMapper.evidence_to_node(
                        EvidenceItem(
                            source_url=attr.evidence_source_url,
                            source_type="extracted",
                        )
                    )
                    await neo4j.upsert_node(ev_node)
                    nodes_created += 1

                # Create SUPPORTED_BY relationship
                supported_by_rel = GraphMapper.attribute_supported_by_rel(
                    attr_node.node_id, ev_node.node_id, attr.confidence
                )
                await neo4j.upsert_relationship(supported_by_rel)
                relationships_created += 1

                # Persist the extracted value as an AttributeValue node
                if attr.value is not None and str(attr.value).strip() != "":
                    resolved = ResolvedAttribute(
                        attribute_name=attr.attribute_name,
                        value=str(attr.value),
                        normalized_value=attr.normalized_value,
                        unit=attr.unit,
                        status=attr.status.value,
                        resolution_status=ResolutionStatus.RESOLVED,
                        resolution_method=ResolutionMethod.NONE,
                        confidence=attr.confidence,
                        evidence_source_url=attr.evidence_source_url,
                        supporting_text=attr.supporting_text,
                    )
                    attr_value_node = GraphMapper.resolved_attribute_to_node(resolved)
                    await neo4j.upsert_node(attr_value_node)
                    nodes_created += 1

                    # Create Attribute → AttributeValue relationship
                    has_value_rel = GraphMapper.attribute_has_value_rel(
                        attr_node.node_id, attr_value_node.node_id
                    )
                    await neo4j.upsert_relationship(has_value_rel)
                    relationships_created += 1
            except Exception as exc:
                errors.append(f"Attribute ingestion error for {attr.attribute_name}: {exc}")

    # Determine status
    if errors and nodes_created == 0:
        status = "failed"
    elif errors:
        status = "partial"
    else:
        status = "completed"

    return GraphIngestionResult(
        status=status,
        nodes_created=nodes_created,
        relationships_created=relationships_created,
        errors=errors,
    )
