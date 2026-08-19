"""Asynchronous database connectivity checks for the AI service."""
import logging
from dataclasses import asdict, dataclass
from typing import Any, Dict

from sqlalchemy import text

from app.core.config import DatabaseConfigurationError
from app.db.database import get_engine

logger = logging.getLogger(__name__)


@dataclass
class DatabaseCheckResult:
    """Clear success/failure result of a database connectivity check."""

    ok: bool
    detail: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


async def check_database_connection() -> DatabaseCheckResult:
    """Execute ``SELECT 1`` against the configured database.

    Returns a clear result and never raises; configuration and
    connectivity failures are reported through the result.
    """
    try:
        engine = get_engine()
    except DatabaseConfigurationError as exc:
        return DatabaseCheckResult(ok=False, detail=str(exc))

    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
        return DatabaseCheckResult(ok=True, detail="SELECT 1 succeeded")
    except Exception as exc:  # noqa: BLE001 - report any connectivity failure
        logger.warning("Database connectivity check failed: %s", exc)
        return DatabaseCheckResult(ok=False, detail=f"SELECT 1 failed: {exc}")