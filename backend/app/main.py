"""FastAPI application factory."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.alerts import build_sender
from app.alerts_api import router as alerts_router
from app.api import router
from app.config import Settings
from app.db import build_session_factory, upgrade_schema
from app.limiting import SlidingWindowLimiter

EXEMPT_PATHS = {"/", "/health", "/openapi.json", "/docs", "/redoc"}


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, limiter: SlidingWindowLimiter) -> None:
        super().__init__(app)
        self.limiter = limiter

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        if path in EXEMPT_PATHS:
            return await call_next(request)
        # client.host is the visitor only when uvicorn is run with
        # --proxy-headers and the load balancer is listed in --forwarded-allow-ips.
        host = request.client.host if request.client else "unknown"
        if not self.limiter.allow(host):
            return JSONResponse(
                {"detail": "Rate limit exceeded. Try again in a minute."},
                status_code=429,
            )
        return await call_next(request)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()
    engine, factory = build_session_factory(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Postgres is migrated by `python -m app.migrate` before this process
        # starts. Doing it here as well races the scheduler on an empty database.
        # SQLite, used by the tests, still creates its tables in-process.
        if app.state.engine.dialect.name != "postgresql":
            upgrade_schema(app.state.engine)
        yield
        app.state.engine.dispose()

    app = FastAPI(title="GB Power Market", version="0.1.0", lifespan=lifespan)
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = factory
    app.state.email_sender = build_sender(settings)
    app.state.subscribe_limiter = SlidingWindowLimiter(
        settings.alert_subscribe_per_hour, window_seconds=3600
    )
    if settings.cors_origin_list:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origin_list,
            allow_methods=["GET", "POST"],
            allow_headers=["Content-Type"],
        )
    if settings.rate_limit_per_minute > 0:
        app.add_middleware(
            RateLimitMiddleware,
            limiter=SlidingWindowLimiter(settings.rate_limit_per_minute),
        )
    app.include_router(router)
    app.include_router(alerts_router)
    return app


app = create_app()
