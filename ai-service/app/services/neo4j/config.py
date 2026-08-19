"""Neo4j configuration with environment variable support."""
from __future__ import annotations

from pydantic import BaseModel, Field


class Neo4jConfig(BaseModel):
    """Neo4j connection and behavior configuration.

    Environment variables:
        NEO4J_URI: Bolt URI (default: bolt://localhost:7687)
        NEO4J_USERNAME: Username (default: neo4j)
        NEO4J_PASSWORD: Password (default: "")
        NEO4J_DATABASE: Database name (default: neo4j)
        NEO4J_ENCRYPTED: Use encryption (default: true)
        NEO4J_MAX_CONNECTION_POOL_SIZE: Pool size (default: 50)
        NEO4J_CONNECTION_TIMEOUT: Timeout in seconds (default: 30)
    """

    uri: str = Field(
        default="bolt://localhost:7687",
        description="Neo4j bolt URI",
    )
    username: str = Field(
        default="neo4j",
        description="Neo4j username",
    )
    password: str = Field(
        default="",
        description="Neo4j password",
    )
    database: str = Field(
        default="neo4j",
        description="Neo4j database name",
    )
    encrypted: bool = Field(
        default=True,
        description="Use TLS encryption",
    )
    max_connection_pool_size: int = Field(
        default=50,
        ge=1,
        description="Maximum connection pool size",
    )
    connection_timeout: int = Field(
        default=30,
        ge=1,
        description="Connection timeout in seconds",
    )

    @classmethod
    def from_env(cls) -> "Neo4jConfig":
        """Create config from environment variables with defaults."""
        import os
        return cls(
            uri=os.getenv("NEO4J_URI", "bolt://localhost:7687"),
            username=os.getenv("NEO4J_USERNAME", "neo4j"),
            password=os.getenv("NEO4J_PASSWORD", ""),
            database=os.getenv("NEO4J_DATABASE", "neo4j"),
            encrypted=os.getenv("NEO4J_ENCRYPTED", "true").lower() == "true",
            max_connection_pool_size=int(os.getenv("NEO4J_MAX_CONNECTION_POOL_SIZE", "50")),
            connection_timeout=int(os.getenv("NEO4J_CONNECTION_TIMEOUT", "30")),
        )
