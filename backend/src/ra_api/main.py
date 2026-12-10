import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from ra_api.api import (
    conversations,
    datasets,
    embedding_configs,
    health,
    messages,
    papers,
    providers,
    runs,
    workspace,
    workspaces,
)
from ra_api.config import get_settings
from ra_api.db import (
    SessionLocal,
    engine,
    ensure_default_project,
    init_db,
    recover_interrupted_runs,
)
from ra_api.providers.base import ProviderError
from ra_api.services.parse_queue import (
    recover_interrupted_parse_tasks,
    start_parse_workers,
    stop_parse_workers,
)

settings = get_settings()

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)


@asynccontextmanager
async def lifespan(_: FastAPI):
    await init_db()
    async with SessionLocal() as session:
        project = await ensure_default_project(session)
        recovered = await recover_interrupted_runs(session)
        recovered_parse = await recover_interrupted_parse_tasks(session)
    workers = start_parse_workers()
    logger.info(
        "startup complete; project=%s recovered_runs=%s recovered_parse=%s",
        project.name,
        recovered,
        recovered_parse,
    )
    try:
        yield
    finally:
        await stop_parse_workers(workers)
        await engine.dispose()


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    lifespan=lifespan,
    docs_url=f"{settings.api_prefix}/docs",
    openapi_url=f"{settings.api_prefix}/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    # Local development only: Vite may move to 5174/5175 when a port is busy.
    # This regex still restricts CORS to loopback hosts, never LAN IPs.
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$",
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["Content-Type"],
)

app.include_router(health.router, prefix=settings.api_prefix)
app.include_router(datasets.router, prefix=settings.api_prefix)
app.include_router(providers.router, prefix=settings.api_prefix)
app.include_router(embedding_configs.router, prefix=settings.api_prefix)
app.include_router(papers.router, prefix=settings.api_prefix)
app.include_router(conversations.router, prefix=settings.api_prefix)
app.include_router(messages.router, prefix=settings.api_prefix)
app.include_router(runs.router, prefix=settings.api_prefix)
app.include_router(workspaces.router, prefix=settings.api_prefix)
app.include_router(workspace.router, prefix=settings.api_prefix)


@app.exception_handler(ProviderError)
async def provider_error_handler(_: Request, exc: ProviderError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"detail": exc.message, "code": exc.code, "retryable": exc.retryable},
    )


@app.get("/")
async def root() -> dict[str, str]:
    return {
        "name": settings.app_name,
        "version": settings.app_version,
        "docs": f"{settings.api_prefix}/docs",
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "ra_api.main:app",
        host=settings.host,
        port=settings.port,
        reload=False,
    )
