from contextlib import asynccontextmanager

from dotenv import load_dotenv
load_dotenv()

import logging
logging.basicConfig(level=logging.INFO, format="%(levelname)s:     %(message)s")

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.db import database
from app.routes import health, jobs, products, reports
from app.services.redis import connection as redis_conn


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage async database engine, Redis client, and job worker lifecycle.

    Both resources are created lazily and only when their respective
    ``DATABASE_URL`` / ``REDIS_URL`` is configured. A missing
    configuration leaves the resource as ``None`` so liveness probes
    keep working and readiness probes report the issue clearly.
    """
    settings = get_settings()
    app.state.engine = database.get_engine() if settings.database_url else None
    app.state.redis_client = (
        redis_conn.get_redis_client() if settings.redis_url else None
    )

    # Start job worker and recover stuck jobs
    from app.services.jobs.queue import start_worker, recover_stuck_jobs
    import asyncio

    worker_task = None
    if settings.redis_url:
        try:
            recovered = await recover_stuck_jobs()
            if recovered:
                from app.core.config import get_settings as _gs
                import logging
                logger = logging.getLogger(__name__)
                logger.info("Recovered %d stuck jobs: %s", len(recovered), recovered)
        except Exception as exc:
            import logging
            logger = logging.getLogger(__name__)
            logger.warning("Failed to recover stuck jobs: %s", exc)

        worker_task = start_worker()

    try:
        yield
    finally:
        # Stop worker
        from app.services.jobs.queue import stop_worker
        stop_worker()
        if worker_task is not None:
            worker_task.cancel()
            try:
                await worker_task
            except asyncio.CancelledError:
                pass

        await redis_conn.close_redis_client()
        await database.dispose_engine()


app = FastAPI(
    title="AI Service",
    description="AI microservice for the UniHack project",
    version="0.1.0",
    lifespan=lifespan,
)

# CORS — allow all origins during development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers
app.include_router(health.router)
app.include_router(jobs.router)
app.include_router(products.router)
app.include_router(reports.router)

