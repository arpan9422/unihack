"""Read-only database schema helpers.

The Spring Boot + Flyway migrations own the schema. Everything in this
module only reads (information_schema queries) and never creates or
modifies any database object.
"""
from dataclasses import asdict, dataclass
from typing import Any, Dict, List, Tuple

from sqlalchemy import bindparam, text

from app.db.database import get_engine

# Tables created by the Spring Boot Flyway migrations (V3-V16).
KNOWN_TABLES: Tuple[str, ...] = (
    "users",
    "organizations",
    "organization_members",
    "projects",
    "products",
    "jobs",
    "job_events",
    "sources",
    "documents",
    "product_attributes",
    "attribute_evidence",
    "conflicts",
    "conflict_candidates",
    "reports",
)


@dataclass
class SchemaCheckResult:
    """Read-only result of verifying known tables against the database."""

    ok: bool
    existing_tables: List[str]
    missing_tables: List[str]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


async def get_existing_known_tables() -> List[str]:
    """Return which ``KNOWN_TABLES`` currently exist in the public schema.

    Read-only: executes a single SELECT against information_schema.
    """
    engine = get_engine()
    query = text(
        "SELECT table_name FROM information_schema.tables "
        "WHERE table_schema = 'public' AND table_name IN :names"
    ).bindparams(bindparam("names", expanding=True))
    async with engine.connect() as connection:
        result = await connection.execute(query, {"names": list(KNOWN_TABLES)})
        return sorted(result.scalars().all())


async def verify_known_tables() -> SchemaCheckResult:
    """Confirm which expected tables exist. Never creates or modifies."""
    existing = set(await get_existing_known_tables())
    missing = sorted(set(KNOWN_TABLES) - existing)
    return SchemaCheckResult(
        ok=not missing,
        existing_tables=sorted(existing),
        missing_tables=missing,
    )