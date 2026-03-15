"""
CanvasOS – FastAPI Analytical Engine
Entry point: main.py
"""
from __future__ import annotations

import time
import uuid
import asyncio

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import structlog

from app.core.config import settings
from app.routers import analytics, ingest, websocket
from app.core.logging import configure_logging

configure_logging()
log = structlog.get_logger(__name__)

# ─── App factory ─────────────────────────────────────────────────────────────

app = FastAPI(
    title="CanvasOS Analytical Engine",
    description=(
        "Production-grade time-series analytics platform with "
        "ADF/KPSS stationarity testing, seasonal decomposition, "
        "ACF/PACF correlograms, signal-processing plugins, and "
        "foundation-model forecasting integration."
    ),
    version="1.0.0",
    docs_url="/api/docs",
    redoc_url="/api/redoc",
    openapi_url="/api/openapi.json",
)

# ─── CORS ────────────────────────────────────────────────────────────────────

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── Correlation-ID middleware ───────────────────────────────────────────────

@app.middleware("http")
async def correlation_id_middleware(request: Request, call_next):
    correlation_id = request.headers.get("x-correlation-id") or str(uuid.uuid4())
    start = time.perf_counter()

    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(
        correlation_id=correlation_id,
        method=request.method,
        path=request.url.path,
    )

    response: Response = await call_next(request)
    elapsed_ms = (time.perf_counter() - start) * 1000

    response.headers["x-correlation-id"] = correlation_id
    response.headers["x-response-time-ms"] = f"{elapsed_ms:.2f}"

    log.info(
        "request_completed",
        status_code=response.status_code,
        elapsed_ms=round(elapsed_ms, 2),
    )
    return response

# ─── Global exception handler (ensures CORS headers on 500s) ────────────────

@app.exception_handler(Exception)
async def _unhandled_exception_handler(request: Request, exc: Exception):
    log.error("unhandled_exception", error=str(exc), path=request.url.path)
    origin = request.headers.get("origin", "")
    headers = {}
    if origin in settings.cors_origins:
        headers["access-control-allow-origin"] = origin
        headers["access-control-allow-credentials"] = "true"
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
        headers=headers,
    )

# ─── Routers ─────────────────────────────────────────────────────────────────

app.include_router(analytics.router, prefix="/api/v1/analytics", tags=["Analytics"])
app.include_router(ingest.router,    prefix="/api/v1/ingest",    tags=["Ingestion"])
app.include_router(websocket.router,                             tags=["Streaming"])

# ─── Health ───────────────────────────────────────────────────────────────────

@app.get("/health", include_in_schema=False)
async def health_check():
    return {"status": "ok", "service": "canvasos-api", "version": "1.0.0"}

# ─── Startup / Shutdown ───────────────────────────────────────────────────────

@app.on_event("startup")
async def on_startup():
    log.info("canvasos_api_starting", port=settings.port, workers=settings.workers)

@app.on_event("shutdown")
async def on_shutdown():
    log.info("canvasos_api_shutting_down")
