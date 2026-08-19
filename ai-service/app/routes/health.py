from typing import Any, Dict

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.db.connect import check_database_connection
from app.services.redis.connection import check_redis_connection

router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check():
    """Liveness probe — lightweight, does not touch external services."""
    return {"status": "ok"}


@router.get("/health/ready")
async def health_ready():
    """Readiness probe — verifies database and Redis connectivity.

    Returns 200 only when both checks pass. Returns 503 if either
    database or Redis is unhealthy.
    """
    db_result = await check_database_connection()
    redis_result = await check_redis_connection()

    body: Dict[str, Any] = {
        "database": db_result.to_dict(),
        "redis": redis_result.to_dict(),
    }
    all_ok = db_result.ok and redis_result.ok
    status_code = 200 if all_ok else 503

    return JSONResponse(content=body, status_code=status_code)
