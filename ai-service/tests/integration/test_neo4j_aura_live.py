"""Live integration tests for Neo4j Aura provider.

Skipped unless ``AI_SERVICE_RUN_INTEGRATION=1`` is set.

Run with:

    AI_SERVICE_RUN_INTEGRATION=1 .venv/bin/pytest tests/integration/test_neo4j_aura_live.py -v

These tests connect to the real Neo4j AuraDB instance configured in
the environment (``NEO4J_URI``, ``NEO4J_USERNAME``, ``NEO4J_PASSWORD``)
and verify end-to-end operations.  They clean up after themselves.
"""
from __future__ import annotations

import os

import pytest
from dotenv import load_dotenv

# Load .env before reading config
load_dotenv()

from app.services.neo4j import Neo4jAuraProvider, Neo4jConfig, get_neo4j_service
from app.services.neo4j.base import GraphNode, GraphRelationship

RUN_INTEGRATION = os.getenv("AI_SERVICE_RUN_INTEGRATION") == "1"

pytestmark = pytest.mark.skipif(
    not RUN_INTEGRATION,
    reason="set AI_SERVICE_RUN_INTEGRATION=1 to run Neo4j Aura integration tests",
)


@pytest.fixture
def aura_provider():
    """Create a real Aura provider from env config."""
    config = Neo4jConfig.from_env()
    if config.uri == "bolt://localhost:7687" or not config.uri:
        pytest.skip("NEO4J_URI not configured for Aura")
    return Neo4jAuraProvider(config=config)


@pytest.fixture
def factory_provider():
    """Get provider via factory — skips if factory returns InMemory."""
    service = get_neo4j_service()
    if not isinstance(service, Neo4jAuraProvider):
        pytest.skip("Factory returned InMemoryGraphStore — NEO4J_URI not configured")
    return service


# ===================================================================
# Live Smoke Tests
# ===================================================================

@pytest.mark.asyncio(loop_scope="module")
async def test_connect_and_disconnect(aura_provider):
    """Verify driver connects and disconnects cleanly."""
    await aura_provider.connect()
    assert await aura_provider.is_connected()
    await aura_provider.disconnect()
    assert not await aura_provider.is_connected()


@pytest.mark.asyncio(loop_scope="module")
async def test_upsert_and_get_node(aura_provider):
    """Create a node, retrieve it, clean up."""
    await aura_provider.connect()
    try:
        node = GraphNode(
            node_id="integration_test_node_001",
            labels=["IntegrationTest"],
            properties={"name": "Test Node", "created_by": "integration_test"},
        )
        result = await aura_provider.upsert_node(node)
        assert result.node_id == "integration_test_node_001"

        retrieved = await aura_provider.get_node("integration_test_node_001")
        assert retrieved is not None
        assert retrieved.properties["name"] == "Test Node"
    finally:
        await aura_provider.delete_node("integration_test_node_001")
        await aura_provider.disconnect()


@pytest.mark.asyncio(loop_scope="module")
async def test_upsert_node_idempotent(aura_provider):
    """Upserting the same node twice should not fail."""
    await aura_provider.connect()
    try:
        node = GraphNode(
            node_id="integration_test_idempotent_001",
            labels=["IntegrationTest"],
            properties={"name": "Idempotent Test", "version": 1},
        )
        await aura_provider.upsert_node(node)
        node.properties["version"] = 2
        await aura_provider.upsert_node(node)

        retrieved = await aura_provider.get_node("integration_test_idempotent_001")
        assert retrieved is not None
    finally:
        await aura_provider.delete_node("integration_test_idempotent_001")
        await aura_provider.disconnect()


@pytest.mark.asyncio(loop_scope="module")
async def test_upsert_relationship(aura_provider):
    """Create a relationship between two nodes."""
    await aura_provider.connect()
    try:
        n1 = GraphNode(
            node_id="integration_test_rel_start_001",
            labels=["IntegrationTest"],
            properties={"name": "Start"},
        )
        n2 = GraphNode(
            node_id="integration_test_rel_end_001",
            labels=["IntegrationTest"],
            properties={"name": "End"},
        )
        await aura_provider.upsert_node(n1)
        await aura_provider.upsert_node(n2)

        rel = GraphRelationship(
            relationship_id="integration_test_rel_001",
            type="HAS_ATTRIBUTE",
            start_node_id="integration_test_rel_start_001",
            end_node_id="integration_test_rel_end_001",
            properties={"confidence": 0.95},
        )
        result = await aura_provider.upsert_relationship(rel)
        assert result.relationship_id == "integration_test_rel_001"

        # Verify relationship exists via query
        rels = await aura_provider.get_relationships(
            start_node_id="integration_test_rel_start_001",
            rel_type="HAS_ATTRIBUTE",
        )
        assert len(rels) >= 1
    finally:
        await aura_provider.delete_node("integration_test_rel_start_001")
        await aura_provider.delete_node("integration_test_rel_end_001")
        await aura_provider.disconnect()


@pytest.mark.asyncio(loop_scope="module")
async def test_get_nodes_by_label(aura_provider):
    """Query nodes by label."""
    await aura_provider.connect()
    try:
        node = GraphNode(
            node_id="integration_test_label_001",
            labels=["IntegrationTest"],
            properties={"name": "Label Test"},
        )
        await aura_provider.upsert_node(node)

        nodes = await aura_provider.get_nodes_by_label("IntegrationTest")
        assert len(nodes) >= 1
        ids = [n.node_id for n in nodes]
        assert "integration_test_label_001" in ids
    finally:
        await aura_provider.delete_node("integration_test_label_001")
        await aura_provider.disconnect()


@pytest.mark.asyncio(loop_scope="module")
async def test_delete_node(aura_provider):
    """Delete a node and verify it's gone."""
    await aura_provider.connect()
    try:
        node = GraphNode(
            node_id="integration_test_delete_001",
            labels=["IntegrationTest"],
            properties={"name": "Delete Me"},
        )
        await aura_provider.upsert_node(node)
        deleted = await aura_provider.delete_node("integration_test_delete_001")
        assert deleted is True

        retrieved = await aura_provider.get_node("integration_test_delete_001")
        assert retrieved is None
    finally:
        await aura_provider.disconnect()


@pytest.mark.asyncio(loop_scope="module")
async def test_factory_provider_connects(factory_provider):
    """Verify factory-created provider can connect."""
    await factory_provider.connect()
    assert await factory_provider.is_connected()
    await factory_provider.disconnect()
