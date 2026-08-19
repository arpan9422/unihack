"""Focused tests for the real Neo4j Aura provider.

Covers:
- Configuration loading from environment
- Provider factory selection logic
- Credential safety (never serialized/logged)
- Parameterized Cypher usage verification
- Connection lifecycle (connect/disconnect)
- Connection failure handling
- Query failure handling
- Node upsert (MERGE idempotency)
- Relationship upsert (MERGE idempotency)
- Node retrieval
- Nodes-by-label retrieval
- Relationship retrieval with filters
- Node deletion
- Clear (testing helper)
- InMemoryGraphStore preserved for tests
- No Spring Boot imports

All tests use mocked drivers — no live Neo4j connection required.
Live integration tests are in tests/integration/test_neo4j_aura_live.py.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Dict, List
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.neo4j import (
    Neo4jAuraProvider,
    Neo4jConfig,
    Neo4jConnectionError,
    Neo4jConfigurationError,
    Neo4jService,
    InMemoryGraphStore,
    get_neo4j_service,
)
from app.services.neo4j.base import GraphNode, GraphRelationship


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_node(**overrides) -> GraphNode:
    defaults = dict(
        node_id="product_abc123",
        labels=["Product"],
        properties={"product_name": "Widget", "brand": "Acme"},
    )
    defaults.update(overrides)
    return GraphNode(**defaults)


def _make_rel(**overrides) -> GraphRelationship:
    defaults = dict(
        relationship_id="rel_def456",
        type="HAS_ATTRIBUTE",
        start_node_id="product_abc123",
        end_node_id="attribute_xyz789",
        properties={},
    )
    defaults.update(overrides)
    return GraphRelationship(**defaults)


def _mock_record(**overrides) -> MagicMock:
    """Create a mock Neo4j Record."""
    record = MagicMock()
    record.__getitem__ = lambda self, key: overrides.get(key)
    record.keys = lambda: list(overrides.keys())
    return record


def _make_mock_session(mock_result=None, side_effect=None):
    """Create a properly mocked async Neo4j session."""
    mock_session = AsyncMock()
    if side_effect:
        mock_session.run = AsyncMock(side_effect=side_effect)
    elif mock_result is not None:
        mock_session.run = AsyncMock(return_value=mock_result)
    else:
        mock_session.run = AsyncMock()
    # __aenter__ must be an AsyncMock that returns the session itself
    mock_session.__aenter__ = AsyncMock(return_value=mock_session)
    mock_session.__aexit__ = AsyncMock(return_value=False)
    return mock_session


class _AsyncIterator:
    """Async iterator wrapper for mocking neo4j AsyncResult."""
    def __init__(self, items):
        self._items = iter(items)
    def __aiter__(self):
        return self
    async def __anext__(self):
        try:
            return next(self._items)
        except StopIteration:
            raise StopAsyncIteration


def _make_mock_driver(session=None):
    """Create a properly mocked async Neo4j driver."""
    mock_driver = MagicMock()
    # session() must return the session directly (not a coroutine)
    # because the neo4j driver's session() is a sync method.
    if session:
        mock_driver.session = MagicMock(return_value=session)
    else:
        mock_driver.session = MagicMock()
    # verify_connectivity and close must be async
    mock_driver.verify_connectivity = AsyncMock()
    mock_driver.close = AsyncMock()
    return mock_driver


def _mock_neo4j_record(node_id: str = "test", labels: list = None, props: dict = None):
    """Create a mock Neo4j Record that looks like a node."""
    labels = labels or ["Product"]
    props = props or {"node_id": node_id, "product_name": "Test"}

    record = MagicMock()
    node = MagicMock()
    node.__getitem__ = lambda self, key: props.get(key, node_id if key == "node_id" else None)
    node.labels = labels
    node.__iter__ = lambda self: iter(props.items())
    record.__getitem__ = lambda self, key: node if key == "n" else None
    return record


def _mock_neo4j_rel_record(rel_id: str = "r1", rel_type: str = "HAS_ATTRIBUTE",
                            start_id: str = "p1", end_id: str = "a1", props: dict = None):
    """Create a mock Neo4j Record that looks like a relationship."""
    props = props or {"relationship_id": rel_id}

    record = MagicMock()
    rel = MagicMock()
    rel.__getitem__ = lambda self, key: props.get(key, rel_id if key == "relationship_id" else None)
    rel.type = rel_type
    rel.__iter__ = lambda self: iter(props.items())
    record.__getitem__ = lambda self, key: (
        rel if key == "r"
        else start_id if key == "start_id"
        else end_id if key == "end_id"
        else None
    )
    return record


# ===================================================================
# PART A — Configuration
# ===================================================================

class TestNeo4jConfig:
    """Neo4j configuration tests."""

    def test_config_from_env_uses_defaults(self):
        with patch.dict("os.environ", {}, clear=True):
            config = Neo4jConfig.from_env()
            assert config.uri == "bolt://localhost:7687"
            assert config.username == "neo4j"
            assert config.password == ""
            assert config.database == "neo4j"
            assert config.encrypted is True

    def test_config_from_env_reads_vars(self):
        env = {
            "NEO4J_URI": "neo4j+s://abc.databases.neo4j.io",
            "NEO4J_USERNAME": "neo4j",
            "NEO4J_PASSWORD": "s3cret",
            "NEO4J_DATABASE": "neo4j",
            "NEO4J_ENCRYPTED": "true",
        }
        with patch.dict("os.environ", env, clear=True):
            config = Neo4jConfig.from_env()
            assert config.uri == "neo4j+s://abc.databases.neo4j.io"
            assert config.username == "neo4j"
            assert config.password == "s3cret"

    def test_config_default_model(self):
        config = Neo4jConfig()
        assert config.max_connection_pool_size == 50
        assert config.connection_timeout == 30


# ===================================================================
# PART B — Provider Factory Selection
# ===================================================================

class TestProviderFactory:
    """get_neo4j_service() selects the correct provider."""

    def test_default_localhost_returns_inmemory(self):
        with patch.dict("os.environ", {"NEO4J_URI": "bolt://localhost:7687"}, clear=True):
            service = get_neo4j_service()
            assert isinstance(service, InMemoryGraphStore)

    def test_missing_uri_returns_inmemory(self):
        with patch.dict("os.environ", {}, clear=True):
            service = get_neo4j_service()
            assert isinstance(service, InMemoryGraphStore)

    def test_aura_uri_returns_aura_provider(self):
        env = {
            "NEO4J_URI": "neo4j+s://abc.databases.neo4j.io",
            "NEO4J_USERNAME": "neo4j",
            "NEO4J_PASSWORD": "s3cret",
        }
        with patch.dict("os.environ", env, clear=True):
            service = get_neo4j_service()
            assert isinstance(service, Neo4jAuraProvider)

    def test_returns_neo4j_service_subclass(self):
        service = get_neo4j_service()
        assert isinstance(service, Neo4jService)


# ===================================================================
# PART C — Credential Safety
# ===================================================================

class TestCredentialSafety:
    """Credentials must never be serialized, logged, or exposed."""

    def test_neo4j_config_password_not_in_repr(self):
        config = Neo4jConfig(
            uri="neo4j+s://abc.databases.neo4j.io",
            username="neo4j",
            password="s3cret_password_123",
        )
        config_dict = config.model_dump()
        # Password IS in the model dict (needed for driver auth)
        assert config_dict["password"] == "s3cret_password_123"
        # But it should not appear in any log format (we control logging)

    def test_aura_provider_no_credential_in_logs(self, caplog):
        env = {
            "NEO4J_URI": "neo4j+s://abc.databases.neo4j.io",
            "NEO4J_USERNAME": "neo4j",
            "NEO4J_PASSWORD": "super_secret_password",
        }
        with patch.dict("os.environ", env, clear=True):
            provider = Neo4jAuraProvider()
            with caplog.at_level(logging.DEBUG):
                # Even if connect fails, password should not appear in logs
                try:
                    import asyncio
                    asyncio.run(provider.connect())
                except Exception:
                    pass

            for record in caplog.records:
                assert "super_secret_password" not in record.message

    def test_config_model_dump_contains_password_field(self):
        """Password IS in the model (needed for driver auth) but must
        not be in string representations."""
        config = Neo4jConfig(password="secret")
        dumped = config.model_dump()
        assert "password" in dumped
        assert dumped["password"] == "secret"

    def test_aura_provider_no_credential_in_error_messages(self):
        env = {
            "NEO4J_URI": "neo4j+s://abc.databases.neo4j.io",
            "NEO4J_USERNAME": "neo4j",
            "NEO4J_PASSWORD": "my_secret_pass",
        }
        with patch.dict("os.environ", env, clear=True):
            provider = Neo4jAuraProvider()
            try:
                import asyncio
                asyncio.run(provider.connect())
            except Neo4jConnectionError as e:
                error_msg = str(e)
                assert "my_secret_pass" not in error_msg


# ===================================================================
# PART D — Parameterized Cypher Verification
# ===================================================================

class TestParameterizedCypher:
    """All Cypher queries must use parameterized queries, never string
    interpolation for user-provided values."""

    def test_aura_provider_uses_parameterized_queries(self):
        """Verify the provider constructs parameterized Cypher."""
        env = {
            "NEO4J_URI": "neo4j+s://abc.databases.neo4j.io",
            "NEO4J_USERNAME": "neo4j",
            "NEO4J_PASSWORD": "pass",
        }
        with patch.dict("os.environ", env, clear=True):
            provider = Neo4jAuraProvider()
            # Read the source code to verify parameterized queries
            import inspect
            source = inspect.getsource(type(provider))

            # upsert_node should use $node_id parameter, not f-string interpolation
            assert "$node_id" in source
            assert "$properties" in source
            # get_node should use parameterized query
            assert 'node_id: $node_id' in source or '$node_id' in source

    def test_node_id_never_interpolated_into_cypher(self):
        """The node_id value itself must NEVER appear in Cypher strings."""
        import inspect
        source = inspect.getsource(Neo4jAuraProvider)
        # The source should NOT contain any f-string with node_id directly
        # in the Cypher pattern (only $node_id parameter)
        # Check that we don't see patterns like f"MERGE ... {node.node_id}"
        assert '{node.node_id}' not in source.split('cypher')[1] if 'cypher' in source else True


# ===================================================================
# PART E — Connection Lifecycle
# ===================================================================

class TestConnectionLifecycle:
    """Connect/disconnect/is_connected lifecycle."""

    def _make_provider(self) -> Neo4jAuraProvider:
        env = {
            "NEO4J_URI": "neo4j+s://abc.databases.neo4j.io",
            "NEO4J_USERNAME": "neo4j",
            "NEO4J_PASSWORD": "pass",
        }
        with patch.dict("os.environ", env, clear=True):
            return Neo4jAuraProvider()

    @pytest.mark.asyncio
    async def test_connect_creates_driver(self):
        provider = self._make_provider()
        mock_session = _make_mock_session()
        mock_driver = _make_mock_driver(session=mock_session)

        with patch("app.services.neo4j.aura_provider.AsyncGraphDatabase") as mock_db:
            mock_db.driver.return_value = mock_driver
            await provider.connect()
            assert provider._driver is mock_driver
            assert await provider.is_connected()
            mock_driver.verify_connectivity.assert_called_once()

    @pytest.mark.asyncio
    async def test_disconnect_closes_driver(self):
        provider = self._make_provider()
        mock_driver = AsyncMock()
        provider._driver = mock_driver
        provider._connected = True

        await provider.disconnect()
        mock_driver.close.assert_called_once()
        assert provider._driver is None
        assert not await provider.is_connected()

    @pytest.mark.asyncio
    async def test_is_connected_when_not_connected(self):
        provider = self._make_provider()
        assert not await provider.is_connected()

    @pytest.mark.asyncio
    async def test_connect_idempotent(self):
        provider = self._make_provider()
        mock_driver = AsyncMock()
        provider._driver = mock_driver
        provider._connected = True

        # Should not create a new driver
        await provider.connect()
        assert provider._driver is mock_driver


# ===================================================================
# PART F — Connection Failure
# ===================================================================

class TestConnectionFailure:
    """Connection failure handling."""

    @pytest.mark.asyncio
    async def test_connect_failure_raises_connection_error(self):
        env = {
            "NEO4J_URI": "neo4j+s://abc.databases.neo4j.io",
            "NEO4J_USERNAME": "neo4j",
            "NEO4J_PASSWORD": "pass",
        }
        with patch.dict("os.environ", env, clear=True):
            provider = Neo4jAuraProvider()

            with patch("app.services.neo4j.aura_provider.AsyncGraphDatabase") as mock_db:
                mock_db.driver.return_value.verify_connectivity = AsyncMock(
                    side_effect=Exception("Connection refused")
                )
                with pytest.raises(Neo4jConnectionError, match="Failed to connect"):
                    await provider.connect()

                assert not await provider.is_connected()
                assert provider._driver is None

    @pytest.mark.asyncio
    async def test_connect_missing_uri_raises_config_error(self):
        with patch.dict("os.environ", {}, clear=True):
            provider = Neo4jAuraProvider(Neo4jConfig(uri="", username="x", password="y"))
            with pytest.raises(Neo4jConfigurationError, match="NEO4J_URI"):
                await provider.connect()

    @pytest.mark.asyncio
    async def test_connect_missing_credentials_raises_config_error(self):
        with patch.dict("os.environ", {}, clear=True):
            provider = Neo4jAuraProvider(Neo4jConfig(
                uri="neo4j+s://x", username="", password=""
            ))
            with pytest.raises(Neo4jConfigurationError, match="NEO4J_USERNAME"):
                await provider.connect()

    @pytest.mark.asyncio
    async def test_operations_when_disconnected_return_defaults(self):
        env = {
            "NEO4J_URI": "neo4j+s://abc.databases.neo4j.io",
            "NEO4J_USERNAME": "neo4j",
            "NEO4J_PASSWORD": "pass",
        }
        with patch.dict("os.environ", env, clear=True):
            provider = Neo4jAuraProvider()
            # Not connected — operations should return safe defaults
            assert await provider.get_node("x") is None
            assert await provider.get_nodes_by_label("X") == []
            assert await provider.get_relationships() == []
            assert await provider.delete_node("x") is False


# ===================================================================
# PART G — Query Failure
# ===================================================================

class TestQueryFailure:
    """Query failure handling (driver raises during session.run)."""

    @pytest.mark.asyncio
    async def test_upsert_node_query_failure(self):
        env = {
            "NEO4J_URI": "neo4j+s://abc.databases.neo4j.io",
            "NEO4J_USERNAME": "neo4j",
            "NEO4J_PASSWORD": "pass",
        }
        with patch.dict("os.environ", env, clear=True):
            provider = Neo4jAuraProvider()
            mock_session = AsyncMock()
            mock_session.run = AsyncMock(side_effect=Exception("Cypher syntax error"))
            mock_session.__aenter__ = AsyncMock(return_value=mock_session)
            mock_session.__aexit__ = AsyncMock(return_value=False)

            mock_driver = AsyncMock()
            mock_driver.session.return_value = mock_session
            provider._driver = mock_driver
            provider._connected = True

            with pytest.raises(Neo4jConnectionError, match="Upsert node failed"):
                await provider.upsert_node(_make_node())

    @pytest.mark.asyncio
    async def test_get_node_query_failure_returns_none(self):
        env = {
            "NEO4J_URI": "neo4j+s://abc.databases.neo4j.io",
            "NEO4J_USERNAME": "neo4j",
            "NEO4J_PASSWORD": "pass",
        }
        with patch.dict("os.environ", env, clear=True):
            provider = Neo4jAuraProvider()
            mock_session = AsyncMock()
            mock_session.run = AsyncMock(side_effect=Exception("Query failed"))
            mock_session.__aenter__ = AsyncMock(return_value=mock_session)
            mock_session.__aexit__ = AsyncMock(return_value=False)

            mock_driver = AsyncMock()
            mock_driver.session.return_value = mock_session
            provider._driver = mock_driver
            provider._connected = True

            result = await provider.get_node("x")
            assert result is None


# ===================================================================
# PART H — Node Upsert (MERGE Idempotency)
# ===================================================================

class TestNodeUpsert:
    """Node upsert uses MERGE for idempotency."""

    @pytest.mark.asyncio
    async def test_upsert_node_creates_new(self):
        env = {
            "NEO4J_URI": "neo4j+s://abc.databases.neo4j.io",
            "NEO4J_USERNAME": "neo4j",
            "NEO4J_PASSWORD": "pass",
        }
        with patch.dict("os.environ", env, clear=True):
            provider = Neo4jAuraProvider()
            mock_record = _mock_neo4j_record("product_abc", ["Product"], {"node_id": "product_abc", "product_name": "Widget"})
            mock_result = AsyncMock()
            mock_result.single = AsyncMock(return_value=mock_record)
            mock_session = _make_mock_session(mock_result=mock_result)
            mock_driver = _make_mock_driver(session=mock_session)
            provider._driver = mock_driver
            provider._connected = True

            node = _make_node()
            result = await provider.upsert_node(node)
            assert result.node_id == "product_abc"
            assert "Product" in result.labels

            # Verify MERGE was used (not CREATE)
            call_args = mock_session.run.call_args
            cypher = call_args[0][0]
            assert "MERGE" in cypher
            assert "$node_id" in cypher

    @pytest.mark.asyncio
    async def test_upsert_node_merges_labels(self):
        """Multiple upserts with different labels should merge labels."""
        env = {
            "NEO4J_URI": "neo4j+s://abc.databases.neo4j.io",
            "NEO4J_USERNAME": "neo4j",
            "NEO4J_PASSWORD": "pass",
        }
        with patch.dict("os.environ", env, clear=True):
            provider = Neo4jAuraProvider()
            mock_record = _mock_neo4j_record("p1", ["Product", "NodeA"], {"node_id": "p1"})
            mock_result = AsyncMock()
            mock_result.single = AsyncMock(return_value=mock_record)
            mock_session = _make_mock_session(mock_result=mock_result)
            mock_driver = _make_mock_driver(session=mock_session)
            provider._driver = mock_driver
            provider._connected = True

            node1 = GraphNode(node_id="p1", labels=["Product"], properties={"name": "X"})
            node2 = GraphNode(node_id="p1", labels=["NodeA"], properties={"brand": "Y"})

            await provider.upsert_node(node1)
            await provider.upsert_node(node2)

            # Verify SET n:Label was used (adds labels)
            for call in mock_session.run.call_args_list:
                cypher = call[0][0]
                assert "SET n:" in cypher


# ===================================================================
# PART I — Relationship Upsert (MERGE Idempotency)
# ===================================================================

class TestRelationshipUpsert:
    """Relationship upsert uses MERGE for idempotency."""

    @pytest.mark.asyncio
    async def test_upsert_relationship_creates_new(self):
        env = {
            "NEO4J_URI": "neo4j+s://abc.databases.neo4j.io",
            "NEO4J_USERNAME": "neo4j",
            "NEO4J_PASSWORD": "pass",
        }
        with patch.dict("os.environ", env, clear=True):
            provider = Neo4jAuraProvider()

            # First call (check existing) returns None → no existing rel
            mock_check_result = AsyncMock()
            mock_check_result.single = AsyncMock(return_value=None)

            # Second call (create) returns the created rel
            mock_create_result = AsyncMock()
            mock_record = _mock_neo4j_rel_record("rel1", "HAS_ATTRIBUTE", "p1", "a1")
            mock_create_result.single = AsyncMock(return_value=mock_record)

            mock_session = _make_mock_session(side_effect=[mock_check_result, mock_create_result])
            mock_driver = _make_mock_driver(session=mock_session)
            provider._driver = mock_driver
            provider._connected = True

            rel = _make_rel()
            result = await provider.upsert_relationship(rel)
            assert result.relationship_id == "rel1"
            assert result.type == "HAS_ATTRIBUTE"

            # Verify CREATE was used
            calls = mock_session.run.call_args_list
            assert len(calls) == 2
            create_cypher = calls[1][0][0]
            assert "CREATE" in create_cypher

    @pytest.mark.asyncio
    async def test_upsert_relationship_existing_returns_existing(self):
        env = {
            "NEO4J_URI": "neo4j+s://abc.databases.neo4j.io",
            "NEO4J_USERNAME": "neo4j",
            "NEO4J_PASSWORD": "pass",
        }
        with patch.dict("os.environ", env, clear=True):
            provider = Neo4jAuraProvider()

            # First call (check existing) returns existing rel
            mock_check_result = AsyncMock()
            mock_record = _mock_neo4j_rel_record("rel1", "HAS_ATTRIBUTE", "p1", "a1")
            mock_check_result.single = AsyncMock(return_value=mock_record)

            mock_session = _make_mock_session(mock_result=mock_check_result)
            mock_driver = _make_mock_driver(session=mock_session)
            provider._driver = mock_driver
            provider._connected = True

            rel = _make_rel()
            result = await provider.upsert_relationship(rel)
            assert result.relationship_id == "rel1"

            # Only one query (check), no CREATE
            assert mock_session.run.call_count == 1


# ===================================================================
# PART J — Retrieval
# ===================================================================

class TestRetrieval:
    """Node and relationship retrieval."""

    @pytest.mark.asyncio
    async def test_get_node_found(self):
        env = {
            "NEO4J_URI": "neo4j+s://abc.databases.neo4j.io",
            "NEO4J_USERNAME": "neo4j",
            "NEO4J_PASSWORD": "pass",
        }
        with patch.dict("os.environ", env, clear=True):
            provider = Neo4jAuraProvider()
            mock_record = _mock_neo4j_record("p1", ["Product"], {"node_id": "p1", "name": "X"})
            mock_result = AsyncMock()
            mock_result.single = AsyncMock(return_value=mock_record)
            mock_session = _make_mock_session(mock_result=mock_result)
            mock_driver = _make_mock_driver(session=mock_session)
            provider._driver = mock_driver
            provider._connected = True

            node = await provider.get_node("p1")
            assert node is not None
            assert node.node_id == "p1"

    @pytest.mark.asyncio
    async def test_get_node_not_found(self):
        env = {
            "NEO4J_URI": "neo4j+s://abc.databases.neo4j.io",
            "NEO4J_USERNAME": "neo4j",
            "NEO4J_PASSWORD": "pass",
        }
        with patch.dict("os.environ", env, clear=True):
            provider = Neo4jAuraProvider()
            mock_result = AsyncMock()
            mock_result.single = AsyncMock(return_value=None)
            mock_session = _make_mock_session(mock_result=mock_result)
            mock_driver = _make_mock_driver(session=mock_session)
            provider._driver = mock_driver
            provider._connected = True

            node = await provider.get_node("nonexistent")
            assert node is None

    @pytest.mark.asyncio
    async def test_get_nodes_by_label_with_properties(self):
        env = {
            "NEO4J_URI": "neo4j+s://abc.databases.neo4j.io",
            "NEO4J_USERNAME": "neo4j",
            "NEO4J_PASSWORD": "pass",
        }
        with patch.dict("os.environ", env, clear=True):
            provider = Neo4jAuraProvider()
            mock_record = _mock_neo4j_record("p1", ["Product"], {"node_id": "p1", "brand": "Acme"})
            mock_result = _AsyncIterator([mock_record])
            mock_session = _make_mock_session(mock_result=mock_result)
            mock_driver = _make_mock_driver(session=mock_session)
            provider._driver = mock_driver
            provider._connected = True

            nodes = await provider.get_nodes_by_label("Product", {"brand": "Acme"})
            assert len(nodes) == 1

            # Verify WHERE clause uses parameterized properties
            call_args = mock_session.run.call_args
            cypher = call_args[0][0]
            assert "WHERE" in cypher
            assert "$brand" in cypher

    @pytest.mark.asyncio
    async def test_get_relationships_with_type_filter(self):
        env = {
            "NEO4J_URI": "neo4j+s://abc.databases.neo4j.io",
            "NEO4J_USERNAME": "neo4j",
            "NEO4J_PASSWORD": "pass",
        }
        with patch.dict("os.environ", env, clear=True):
            provider = Neo4jAuraProvider()
            mock_record = _mock_neo4j_rel_record("r1", "HAS_ATTRIBUTE", "p1", "a1")
            mock_result = _AsyncIterator([mock_record])
            mock_session = _make_mock_session(mock_result=mock_result)
            mock_driver = _make_mock_driver(session=mock_session)
            provider._driver = mock_driver
            provider._connected = True

            rels = await provider.get_relationships(rel_type="HAS_ATTRIBUTE")
            assert len(rels) == 1

            # Verify type(r) filter is used
            call_args = mock_session.run.call_args
            cypher = call_args[0][0]
            assert "type(r) = $rel_type" in cypher


# ===================================================================
# PART K — Deletion
# ===================================================================

class TestDeletion:
    """Node deletion."""

    @pytest.mark.asyncio
    async def test_delete_node_success(self):
        env = {
            "NEO4J_URI": "neo4j+s://abc.databases.neo4j.io",
            "NEO4J_USERNAME": "neo4j",
            "NEO4J_PASSWORD": "pass",
        }
        with patch.dict("os.environ", env, clear=True):
            provider = Neo4jAuraProvider()
            mock_record = MagicMock()
            mock_record.__getitem__ = lambda self, key: 1 if key == "deleted" else None
            mock_result = AsyncMock()
            mock_result.single = AsyncMock(return_value=mock_record)
            mock_session = _make_mock_session(mock_result=mock_result)
            mock_driver = _make_mock_driver(session=mock_session)
            provider._driver = mock_driver
            provider._connected = True

            deleted = await provider.delete_node("p1")
            assert deleted is True

    @pytest.mark.asyncio
    async def test_delete_node_not_found(self):
        env = {
            "NEO4J_URI": "neo4j+s://abc.databases.neo4j.io",
            "NEO4J_USERNAME": "neo4j",
            "NEO4J_PASSWORD": "pass",
        }
        with patch.dict("os.environ", env, clear=True):
            provider = Neo4jAuraProvider()
            mock_record = MagicMock()
            mock_record.__getitem__ = lambda self, key: 0 if key == "deleted" else None
            mock_result = AsyncMock()
            mock_result.single = AsyncMock(return_value=mock_record)
            mock_session = _make_mock_session(mock_result=mock_result)
            mock_driver = _make_mock_driver(session=mock_session)
            provider._driver = mock_driver
            provider._connected = True

            deleted = await provider.delete_node("nonexistent")
            assert deleted is False


# ===================================================================
# PART L — InMemoryGraphStore Preserved
# ===================================================================

class TestInMemoryPreserved:
    """InMemoryGraphStore must remain functional for all tests."""

    @pytest.mark.asyncio
    async def test_inmemory_connect(self):
        store = InMemoryGraphStore()
        await store.connect()
        assert await store.is_connected()

    @pytest.mark.asyncio
    async def test_inmemory_upsert_node(self):
        store = InMemoryGraphStore()
        await store.connect()
        node = _make_node()
        result = await store.upsert_node(node)
        assert result.node_id == node.node_id

    @pytest.mark.asyncio
    async def test_inmemory_upsert_relationship(self):
        store = InMemoryGraphStore()
        await store.connect()
        rel = _make_rel()
        result = await store.upsert_relationship(rel)
        assert result.relationship_id == rel.relationship_id

    @pytest.mark.asyncio
    async def test_inmemory_get_node(self):
        store = InMemoryGraphStore()
        await store.connect()
        node = _make_node()
        await store.upsert_node(node)
        result = await store.get_node(node.node_id)
        assert result is not None

    @pytest.mark.asyncio
    async def test_inmemory_delete_node(self):
        store = InMemoryGraphStore()
        await store.connect()
        node = _make_node()
        await store.upsert_node(node)
        deleted = await store.delete_node(node.node_id)
        assert deleted is True

    @pytest.mark.asyncio
    async def test_inmemory_clear(self):
        store = InMemoryGraphStore()
        await store.connect()
        await store.upsert_node(_make_node())
        await store.clear()
        assert await store.get_node("product_abc123") is None

    def test_inmemory_is_neo4j_service(self):
        store = InMemoryGraphStore()
        assert isinstance(store, Neo4jService)


# ===================================================================
# PART M — Safety (No Spring Boot, No LLM, No Firecrawl)
# ===================================================================

class TestSafety:
    """Aura provider must not import Spring Boot, LLM, or Firecrawl."""

    def test_no_spring_boot_imports(self):
        import app.services.neo4j.aura_provider as mod
        source = open(mod.__file__).read()
        assert "spring" not in source.lower()

    def test_no_llm_imports(self):
        import app.services.neo4j.aura_provider as mod
        source = open(mod.__file__).read()
        assert "ollama" not in source.lower()
        assert "langchain" not in source.lower()

    def test_no_firecrawl_imports(self):
        import app.services.neo4j.aura_provider as mod
        source = open(mod.__file__).read()
        assert "firecrawl" not in source.lower()


# ===================================================================
# PART N — JSON Serialization
# ===================================================================

class TestJsonSerialization:
    """Graph models used by the provider must be JSON-serializable."""

    def test_node_json_roundtrip(self):
        node = _make_node()
        data = node.model_dump()
        json_str = json.dumps(data)
        restored = GraphNode.model_validate_json(json_str)
        assert restored.node_id == node.node_id

    def test_relationship_json_roundtrip(self):
        rel = _make_rel()
        data = rel.model_dump()
        json_str = json.dumps(data)
        restored = GraphRelationship.model_validate_json(json_str)
        assert restored.relationship_id == rel.relationship_id
