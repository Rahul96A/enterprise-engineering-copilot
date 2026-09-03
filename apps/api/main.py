from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse

from apps.api.middleware import RateLimitMiddleware, RequestContextMiddleware
from apps.api.routers import auth, copilot, core, documents, knowledge, workflows
from engineering_copilot.config import get_settings
from engineering_copilot.observability.logging import configure_logging, get_logger
from engineering_copilot.observability.metrics import CONTENT_TYPE, metrics
from engineering_copilot.shared.errors import AppError

log = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    configure_logging()
    settings = get_settings()
    log.info("api_starting", env=settings.app_env, llm=settings.llm_provider)
    yield
    log.info("api_stopping")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Engineering Copilot API",
        version=settings.app_version,
        description="Shared engineering context, document intelligence, knowledge graph, and agent platform.",
        lifespan=lifespan,
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
    )
    app.add_middleware(RateLimitMiddleware)
    app.add_middleware(RequestContextMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID", "Idempotency-Key"],
    )

    @app.exception_handler(AppError)
    async def app_error_handler(request: Request, exc: AppError):
        rid = getattr(request.state, "request_id", None)
        return JSONResponse(exc.to_dict(rid), status_code=exc.status_code)

    @app.get("/health")
    async def health():
        return {"status": "ok", "version": settings.app_version}

    @app.get("/health/live")
    async def live():
        return {"status": "live"}

    @app.get("/health/ready")
    async def ready():
        from engineering_copilot.db.session import get_sync_engine

        try:
            eng = get_sync_engine()
            with eng.connect() as conn:
                conn.exec_driver_sql("SELECT 1")
            return {"status": "ready"}
        except Exception as exc:
            return JSONResponse({"status": "not_ready", "error": str(exc)}, status_code=503)

    @app.get("/metrics")
    async def prometheus_metrics():
        return PlainTextResponse(metrics.export(), media_type=CONTENT_TYPE)

    api = "/api/v1"
    app.include_router(auth.router, prefix=api)
    app.include_router(core.router, prefix=api)
    app.include_router(documents.router, prefix=api)
    app.include_router(knowledge.router, prefix=api)
    app.include_router(copilot.router, prefix=api)
    app.include_router(workflows.router, prefix=api)
    return app


app = create_app()


def run() -> None:
    import uvicorn

    s = get_settings()
    uvicorn.run("apps.api.main:app", host=s.api_host, port=s.api_port, reload=s.app_env == "development")


if __name__ == "__main__":
    run()
