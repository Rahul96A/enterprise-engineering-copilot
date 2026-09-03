from __future__ import annotations

import time
import uuid
from collections import defaultdict, deque
from datetime import datetime, timezone

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from engineering_copilot.config import get_settings
from engineering_copilot.observability.metrics import metrics
from engineering_copilot.shared.errors import AppError, RateLimited


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        request_id = request.headers.get("x-request-id") or str(uuid.uuid4())
        request.state.request_id = request_id
        start = time.perf_counter()
        try:
            response: Response = await call_next(request)
        except AppError as exc:
            response = JSONResponse(exc.to_dict(request_id), status_code=exc.status_code)
        except Exception:
            from engineering_copilot.observability.logging import get_logger

            get_logger(__name__).exception("unhandled_error", request_id=request_id)
            response = JSONResponse(
                {"error": {"code": "internal_error", "message": "Internal server error", "details": {}}, "request_id": request_id},
                status_code=500,
            )
        elapsed = time.perf_counter() - start
        route = request.url.path
        metrics.request_latency.labels(request.method, route, str(response.status_code)).observe(elapsed)
        if response.status_code >= 500:
            metrics.request_errors.labels(request.method, route, str(response.status_code)).inc()
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Cache-Control"] = "no-store"
        response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"
        if get_settings().is_production:
            response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
        return response


class RateLimitMiddleware(BaseHTTPMiddleware):
    def __init__(self, app) -> None:  # type: ignore[no-untyped-def]
        super().__init__(app)
        self.window = 60.0
        self.hits: dict[str, deque[float]] = defaultdict(deque)

    async def dispatch(self, request: Request, call_next):
        if request.url.path.startswith("/health") or request.url.path.startswith("/metrics"):
            return await call_next(request)
        limit = get_settings().rate_limit_per_minute
        key = request.client.host if request.client else "unknown"
        now = datetime.now(timezone.utc).timestamp()
        bucket = self.hits[key]
        while bucket and now - bucket[0] > self.window:
            bucket.popleft()
        if len(bucket) >= limit:
            exc = RateLimited("Rate limit exceeded")
            return JSONResponse(exc.to_dict(getattr(request.state, "request_id", None)), status_code=429)
        bucket.append(now)
        return await call_next(request)
