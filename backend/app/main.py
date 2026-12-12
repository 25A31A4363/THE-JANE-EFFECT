"""FastAPI application entrypoint for The Jane Effect V2.0 backend."""

from __future__ import annotations

import logging
import time
import uuid
from collections import defaultdict, deque
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import (
    admin,
    auth,
    cases,
    chatbot,
    connections,
    documents,
    evidence,
    investigation,
    search,
    system,
)
from app.config import get_settings
from app.database.connection import init_db

logger = logging.getLogger("jane_effect")
if not logger.handlers:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    settings.validate_startup()
    init_db()
    logger.info("The Jane Effect V%s started (provider=%s)", settings.app_version, settings.llm_provider)
    yield
    logger.info("The Jane Effect shutting down cleanly.")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="The Jane Effect — Criminal Investigation & Evidence Intelligence API",
        version=settings.app_version,
        description=(
            "Document-grounded criminal investigation intelligence platform. "
            "Every connection must have evidence. Every answer must have a source."
        ),
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    rate_buckets: dict[str, deque[float]] = defaultdict(deque)

    @app.middleware("http")
    async def request_context_and_rate_limit(request: Request, call_next):
        req_id = request.headers.get("X-Request-ID") or f"req_{uuid.uuid4().hex[:12]}"
        request.state.request_id = req_id

        # Lightweight sliding-window rate limiter per client IP
        client_ip = request.client.host if request.client else "unknown"
        now = time.monotonic()
        bucket = rate_buckets[client_ip]
        while bucket and now - bucket[0] > 60.0:
            bucket.popleft()
        if len(bucket) >= settings.rate_limit_requests_per_minute:
            return JSONResponse(
                status_code=429,
                content={"detail": "Rate limit exceeded. Try again shortly.", "request_id": req_id},
                headers={"X-Request-ID": req_id},
            )
        bucket.append(now)

        try:
            response = await call_next(request)
        except Exception as exc:
            logger.exception("Unhandled error for request_id=%s: %s", req_id, exc)
            return JSONResponse(
                status_code=500,
                content={"detail": "An internal error occurred.", "request_id": req_id},
                headers={"X-Request-ID": req_id},
            )

        response.headers["X-Request-ID"] = req_id
        if request.headers.get("access-control-request-private-network") == "true":
            response.headers["Access-Control-Allow-Private-Network"] = "true"
        return response

    app.include_router(system.router)
    app.include_router(admin.router)
    app.include_router(auth.router)
    app.include_router(cases.router)
    app.include_router(documents.router)
    app.include_router(search.router)
    app.include_router(evidence.router)
    app.include_router(connections.router)
    app.include_router(chatbot.router)
    app.include_router(investigation.router)

    return app


app = create_app()
