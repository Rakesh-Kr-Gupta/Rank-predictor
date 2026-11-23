"""FastAPI application factory."""
from __future__ import annotations

import json
import logging
import sys
import time
import uuid

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.core.errors import install_error_handlers


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        d = {"t": self.formatTime(record), "level": record.levelname, "logger": record.name, "msg": record.getMessage()}
        for k in ("request_id", "path", "status", "ms", "method", "user_id"):
            if hasattr(record, k):
                d[k] = getattr(record, k)
        if record.exc_info:
            d["exc"] = self.formatException(record.exc_info)
        return json.dumps(d)


def setup_logging() -> None:
    h = logging.StreamHandler(sys.stdout)
    h.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [h]
    root.setLevel(settings.log_level)


METRICS = {"requests": 0, "errors_5xx": 0, "latency_ms_sum": 0.0, "by_status": {}}

CSP = ("default-src 'none'; frame-ancestors 'none'; base-uri 'none'")


def create_app() -> FastAPI:
    setup_logging()
    if settings.is_production_like:
        problems = settings.validate_for_production()
        if problems:
            raise RuntimeError("Refusing to start with insecure configuration: " + "; ".join(problems))
    if settings.sentry_dsn:  # pragma: no cover - optional dependency
        try:
            import sentry_sdk

            sentry_sdk.init(dsn=settings.sentry_dsn, environment=settings.environment, traces_sample_rate=0.05, send_default_pii=False)
        except ImportError:
            logging.getLogger("app").warning("SENTRY_DSN set but sentry-sdk not installed")

    app = FastAPI(
        title=f"{settings.app_name} API",
        version="1.0.0",
        description="Admission intelligence platform API. All money values are integer paise. Errors use the envelope "
        "`{error: {code, message, details, request_id}}`.",
        openapi_url=f"{settings.api_prefix}/openapi.json",
        docs_url=f"{settings.api_prefix}/docs",
        redoc_url=f"{settings.api_prefix}/redoc",
    )
    install_error_handlers(app)
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=False,
                       allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"], allow_headers=["Authorization", "Content-Type", "Idempotency-Key"],
                       max_age=600)
    log = logging.getLogger("app.http")

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
        if not rid.isalnum() or len(rid) > 64:
            rid = uuid.uuid4().hex[:16]
        request.state.request_id = rid
        t0 = time.perf_counter()
        response = await call_next(request)
        ms = (time.perf_counter() - t0) * 1000
        METRICS["requests"] += 1
        METRICS["latency_ms_sum"] += ms
        METRICS["by_status"][response.status_code] = METRICS["by_status"].get(response.status_code, 0) + 1
        if response.status_code >= 500:
            METRICS["errors_5xx"] += 1
        response.headers["X-Request-ID"] = rid
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        if not request.url.path.startswith(f"{settings.api_prefix}/docs") and not request.url.path.startswith(f"{settings.api_prefix}/redoc"):
            response.headers["Content-Security-Policy"] = CSP
        if settings.is_production_like:
            response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains; preload"
        if request.method == "GET" and request.url.path.startswith(f"{settings.api_prefix}/public") and response.status_code == 200 \
                and "authorization" not in request.headers and "cache-control" not in response.headers:
            response.headers["Cache-Control"] = "public, max-age=60, stale-while-revalidate=300"
        elif "cache-control" not in response.headers:
            response.headers["Cache-Control"] = "no-store"
        log.info("request", extra={"request_id": rid, "path": request.url.path, "method": request.method, "status": response.status_code, "ms": round(ms, 1)})
        return response

    from app.api.v1 import auth, portals, public, student, webhooks
    from app.api.v1.admin import crud, ops

    api = APIRouter(prefix=settings.api_prefix)
    for r in (auth.router, public.router, student.router, portals.parent, portals.mentor, portals.counsellor, portals.review,
              crud.router, ops.router, webhooks.router):
        api.include_router(r)

    @api.get("/health", tags=["system"])
    def health():
        return {"status": "ok"}

    @api.get("/ready", tags=["system"])
    def ready(db: Session = Depends(get_db)):
        try:
            db.execute(text("SELECT 1"))
        except Exception:
            return JSONResponse({"status": "not_ready", "database": False}, status_code=503)
        return {"status": "ready", "database": True}

    @api.get("/metrics", tags=["system"], response_class=PlainTextResponse)
    def metrics(db: Session = Depends(get_db)):
        from app.models import Job

        q = dict(db.execute(select(Job.status, func.count()).group_by(Job.status)).all())
        lines = [f"app_http_requests_total {METRICS['requests']}", f"app_http_5xx_total {METRICS['errors_5xx']}",
                 f"app_http_latency_ms_sum {METRICS['latency_ms_sum']:.1f}"]
        lines += [f'app_http_responses_total{{status="{k}"}} {v}' for k, v in METRICS["by_status"].items()]
        lines += [f'app_jobs{{status="{k}"}} {v}' for k, v in q.items()]
        return "\n".join(lines) + "\n"

    app.include_router(api)
    return app


app = create_app()
