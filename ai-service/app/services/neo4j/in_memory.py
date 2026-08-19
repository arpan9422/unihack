"""In-memory graph store for testing.

Implements the Neo4jService interface using Python dictionaries.
Provides deterministic behavior without requiring a live Neo4j server.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from app.services.neo4j.base import (
    GraphNode,
    GraphRelationship,
    Neo4jService,
)


class InMemoryGraphStore(Neo4jService):
    """In-memory graph store for unit tests.

    Stores nodes and relationships in dictionaries keyed by their IDs.
    Supports MERGE semantics (upsert) for idempotent operations.
    """

    def __init__(self) -> None:
        self._nodes: Dict[str, GraphNode] = {}
        self._relationships: Dict[str, GraphRelationship] = {}
        self._connected: bool = False

    async def connect(self) -> None:
        self._connected = True

    async def disconnect(self) -> None:
        self._connected = False

    async def is_connected(self) -> bool:
        return self._connected

    async def upsert_node(self, node: GraphNode) -> GraphNode:
        existing = self._nodes.get(node.node_id)
        if existing:
            merged_props = {**existing.properties, **node.properties}
            merged_labels = list(dict.fromkeys(existing.labels + node.labels))
            updated = node.model_copy(update={"properties": merged_props, "labels": merged_labels})
            self._nodes[node.node_id] = updated
            return updated
        self._nodes[node.node_id] = node
        return node

    async def upsert_relationship(self, rel: GraphRelationship) -> GraphRelationship:
        existing = self._relationships.get(rel.relationship_id)
        if existing:
            merged_props = {**existing.properties, **rel.properties}
            updated = rel.model_copy(update={"properties": merged_props})
            self._relationships[rel.relationship_id] = updated
            return updated
        self._relationships[rel.relationship_id] = rel
        return rel

    async def get_node(self, node_id: str) -> Optional[GraphNode]:
        return self._nodes.get(node_id)

    async def get_nodes_by_label(
        self,
        label: str,
        properties: Optional[Dict[str, Any]] = None,
    ) -> List[GraphNode]:
        results: List[GraphNode] = []
        for node in self._nodes.values():
            if label not in node.labels:
                continue
            if properties:
                match = all(node.properties.get(k) == v for k, v in properties.items())
                if not match:
                    continue
            results.append(node)
        return results

    async def get_relationships(
        self,
        start_node_id: Optional[str] = None,
        end_node_id: Optional[str] = None,
        rel_type: Optional[str] = None,
    ) -> List[GraphRelationship]:
        results: List[GraphRelationship] = []
        for rel in self._relationships.values():
            if start_node_id and rel.start_node_id != start_node_id:
                continue
            if end_node_id and rel.end_node_id != end_node_id:
                continue
            if rel_type and rel.type != rel_type:
                continue
            results.append(rel)
        return results

    async def delete_node(self, node_id: str) -> bool:
        if node_id not in self._nodes:
            return False
        del self._nodes[node_id]
        to_delete = [
            rid for rid, rel in self._relationships.items()
            if rel.start_node_id == node_id or rel.end_node_id == node_id
        ]
        for rid in to_delete:
            del self._relationships[rid]
        return True

    async def clear(self) -> None:
        self._nodes.clear()
        self._relationships.clear()
