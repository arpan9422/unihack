"""Neo4j service abstraction base classes.

Defines the provider-independent interface for knowledge graph operations.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Graph node model
# ---------------------------------------------------------------------------

class GraphNode(BaseModel):
    """A node in the knowledge graph.

    Represents a typed entity with properties and a deterministic ID.
    """

    node_id: str = Field(
        ...,
        description="Deterministic node identifier",
    )
    labels: List[str] = Field(
        ...,
        description="Node labels (e.g. ['Product'], ['Source'])",
    )
    properties: Dict[str, Any] = Field(
        default_factory=dict,
        description="Node properties",
    )


# ---------------------------------------------------------------------------
# Graph relationship model
# ---------------------------------------------------------------------------

class GraphRelationship(BaseModel):
    """A relationship in the knowledge graph.

    Represents a typed, directed edge between two nodes.
    """

    relationship_id: str = Field(
        ...,
        description="Deterministic relationship identifier",
    )
    type: str = Field(
        ...,
        description="Relationship type (e.g. 'HAS_ATTRIBUTE', 'SUPPORTED_BY')",
    )
    start_node_id: str = Field(
        ...,
        description="ID of the source node",
    )
    end_node_id: str = Field(
        ...,
        description="ID of the target node",
    )
    properties: Dict[str, Any] = Field(
        default_factory=dict,
        description="Relationship properties",
    )


# ---------------------------------------------------------------------------
# Graph query result
# ---------------------------------------------------------------------------

class GraphQueryResult(BaseModel):
    """Result of a graph query.

    Contains nodes, relationships, and optional metadata.
    """

    nodes: List[GraphNode] = Field(
        default_factory=list,
        description="Matching nodes",
    )
    relationships: List[GraphRelationship] = Field(
        default_factory=list,
        description="Matching relationships",
    )
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Query metadata",
    )


# ---------------------------------------------------------------------------
# Exceptions
# ---------------------------------------------------------------------------

class Neo4jConnectionError(Exception):
    """Raised when Neo4j connection fails."""


class Neo4jConfigurationError(Exception):
    """Raised when Neo4j configuration is missing or invalid."""


# ---------------------------------------------------------------------------
# Abstract base class
# ---------------------------------------------------------------------------

class Neo4jService(ABC):
    """Abstract base class for Neo4j knowledge graph operations.

    All Neo4j operations must go through this interface. This keeps
    the application decoupled from any specific Neo4j driver.
    """

    @abstractmethod
    async def connect(self) -> None:
        """Establish connection to Neo4j."""

    @abstractmethod
    async def disconnect(self) -> None:
        """Close connection to Neo4j."""

    @abstractmethod
    async def is_connected(self) -> bool:
        """Check if the service is connected."""

    @abstractmethod
    async def upsert_node(self, node: GraphNode) -> GraphNode:
        """Create or update a node using MERGE semantics.

        Args:
            node: The node to upsert.

        Returns:
            The upserted node.
        """

    @abstractmethod
    async def upsert_relationship(self, rel: GraphRelationship) -> GraphRelationship:
        """Create or update a relationship using MERGE semantics.

        Args:
            rel: The relationship to upsert.

        Returns:
            The upserted relationship.
        """

    @abstractmethod
    async def get_node(self, node_id: str) -> Optional[GraphNode]:
        """Retrieve a node by its deterministic ID.

        Args:
            node_id: The node identifier.

        Returns:
            The node if found, else None.
        """

    @abstractmethod
    async def get_nodes_by_label(
        self,
        label: str,
        properties: Optional[Dict[str, Any]] = None,
    ) -> List[GraphNode]:
        """Retrieve nodes by label with optional property filters.

        Args:
            label: Node label to filter by.
            properties: Optional property filters.

        Returns:
            List of matching nodes.
        """

    @abstractmethod
    async def get_relationships(
        self,
        start_node_id: Optional[str] = None,
        end_node_id: Optional[str] = None,
        rel_type: Optional[str] = None,
    ) -> List[GraphRelationship]:
        """Retrieve relationships with optional filters.

        Args:
            start_node_id: Filter by source node ID.
            end_node_id: Filter by target node ID.
            rel_type: Filter by relationship type.

        Returns:
            List of matching relationships.
        """

    @abstractmethod
    async def delete_node(self, node_id: str) -> bool:
        """Delete a node and its relationships.

        Args:
            node_id: The node identifier.

        Returns:
            True if deleted, False if not found.
        """

    @abstractmethod
    async def clear(self) -> None:
        """Remove all nodes and relationships from the graph.

        Used for testing only.
        """
