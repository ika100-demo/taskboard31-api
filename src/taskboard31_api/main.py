"""FastAPI entry point for taskboard31-api."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from pydantic import BaseModel

from . import __version__
from .logging_config import configure_logging
from .metrics import MetricsMiddleware
from .tasks import StorageUnavailable, build_task_store
from .tasks import router as tasks_router
from .tracing import configure_tracing, tracing_enabled

configure_logging(level=os.environ.get("LOG_LEVEL", "INFO"))
if tracing_enabled():
    configure_tracing()

logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Best-effort schema bootstrap; the store retries lazily when the DB is down."""
    try:
        await run_in_threadpool(app.state.task_store.ensure_schema)
    except StorageUnavailable as exc:
        logger.warning("schema_not_ready", error=type(exc).__name__)
    yield


app = FastAPI(title="taskboard31-api", version=__version__, lifespan=lifespan)
app.state.task_store = build_task_store()
_TITLE_RULE_IDS = {
    "missing": "title-required",
    "string_too_short": "title-min",
    "string_too_long": "title-max",
}


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
    """FastAPI's default 422 body, with title errors typed by contract rule id."""
    errors = []
    for error in exc.errors():
        loc = error.get("loc", ())
        if loc and loc[-1] == "title" and error.get("type") in _TITLE_RULE_IDS:
            error = {**error, "type": _TITLE_RULE_IDS[error["type"]]}
        errors.append(error)
    return JSONResponse(status_code=422, content={"detail": jsonable_encoder(errors)})


app.include_router(tasks_router)
app.add_middleware(MetricsMiddleware)
if tracing_enabled():
    FastAPIInstrumentor.instrument_app(app)


class HealthResponse(BaseModel):
    status: str


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Liveness probe — returns 200 as long as the process is responding."""
    return HealthResponse(status="ok")


@app.get("/ready", response_model=HealthResponse)
def ready() -> HealthResponse | JSONResponse:
    """Readiness probe — 200 when the database answers, otherwise 503."""
    try:
        app.state.task_store.ping()
    except StorageUnavailable as exc:
        logger.error("storage_unavailable", error=type(exc).__name__)
        return JSONResponse(status_code=503, content={"detail": "Database unavailable"})
    return HealthResponse(status="ready")


@app.get("/ping")
def ping() -> dict[str, str]:
    """Simple ping endpoint."""
    return {"pong": "taskboard31-api"}


@app.get("/metrics")
def metrics() -> Response:
    """Prometheus scrape endpoint."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
