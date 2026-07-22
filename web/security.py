"""Small public-demo safeguards with no distributed infrastructure dependency."""

from __future__ import annotations

import re
import threading
import time
import uuid
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from math import ceil
from typing import Any
from urllib.parse import urlsplit

from fastapi import Request
from fastapi.responses import JSONResponse, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from web.config import WebSettings
from web.observability import log_request


REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{8,64}$")
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; "
    "base-uri 'self'; "
    "connect-src 'self'; "
    "font-src 'self'; "
    "form-action 'self'; "
    "frame-ancestors 'none'; "
    "img-src 'self' data:; "
    "object-src 'none'; "
    "script-src 'self'; "
    "style-src 'self'"
)


@dataclass(frozen=True)
class RateLimitDecision:
    allowed: bool
    limit: int
    remaining: int
    retry_after_seconds: int


class FixedWindowRateLimiter:
    """Bounded, process-local rate limiting appropriate for a one-instance demo."""

    def __init__(self, window_seconds: int, *, max_keys: int = 4_096) -> None:
        self.window_seconds = window_seconds
        self.max_keys = max_keys
        self._buckets: OrderedDict[tuple[str, str], tuple[int, int]] = OrderedDict()
        self._lock = threading.Lock()

    def check(
        self,
        client_key: str,
        scope: str,
        limit: int,
        *,
        now: float | None = None,
    ) -> RateLimitDecision:
        current = time.monotonic() if now is None else now
        window_number = int(current // self.window_seconds)
        key = (client_key, scope)
        with self._lock:
            previous_window, count = self._buckets.get(key, (window_number, 0))
            if previous_window != window_number:
                count = 0
            count += 1
            self._buckets[key] = (window_number, count)
            self._buckets.move_to_end(key)
            while len(self._buckets) > self.max_keys:
                self._buckets.popitem(last=False)

        retry_after = max(
            1,
            ceil(((window_number + 1) * self.window_seconds) - current),
        )
        return RateLimitDecision(
            allowed=count <= limit,
            limit=limit,
            remaining=max(0, limit - count),
            retry_after_seconds=retry_after,
        )


def request_id_from_header(value: str | None) -> str:
    if value and REQUEST_ID_PATTERN.fullmatch(value):
        return value
    return uuid.uuid4().hex


def _same_origin(request: Request, origin: str, *, https_only: bool) -> bool:
    parsed = urlsplit(origin)
    return (
        parsed.scheme in ({"https"} if https_only else {"http", "https"})
        and not parsed.username
        and not parsed.password
        and parsed.path in {"", "/"}
        and not parsed.query
        and not parsed.fragment
        and parsed.netloc.lower() == request.headers.get("host", "").lower()
    )


def _json_error(status: int, detail: str, request_id: str) -> JSONResponse:
    return JSONResponse(
        status_code=status,
        content={"detail": detail, "request_id": request_id},
    )


def _cache_stats(service: Any | None) -> tuple[int, int] | None:
    return service.cache_stats if service is not None else None


class PublicDemoMiddleware(BaseHTTPMiddleware):
    """Enforce request bounds, response headers, IDs, limits, and safe logs."""

    def __init__(
        self,
        app: Any,
        *,
        settings: WebSettings,
        service_provider: Callable[[], Any | None],
    ) -> None:
        super().__init__(app)
        self.settings = settings
        self.service_provider = service_provider
        self.rate_limiter = FixedWindowRateLimiter(settings.rate_limit_window_seconds)

    async def dispatch(
        self, request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        started = time.perf_counter()
        request_id = request_id_from_header(request.headers.get("x-request-id"))
        request.state.request_id = request_id
        request.state.error_category = None
        rate_decision: RateLimitDecision | None = None
        service_before = self.service_provider()
        cache_before = _cache_stats(service_before)

        response: Response
        if request.method not in SAFE_METHODS:
            request.state.error_category = "read_only_method"
            response = _json_error(405, "the public demo is read-only", request_id)
        elif len(request.scope.get("query_string", b"")) > self.settings.max_query_string_bytes:
            request.state.error_category = "query_too_large"
            response = _json_error(414, "query string exceeds the public demo limit", request_id)
        else:
            response = await self._bounded_request(request, call_next, request_id)
            rate_decision = getattr(request.state, "rate_decision", None)

        self._apply_headers(response, request.url.path, request_id, rate_decision)
        service_after = self.service_provider()
        cache_after = _cache_stats(service_after)
        cache_outcome = self._cache_outcome(cache_before, cache_after)
        route = getattr(request.scope.get("route"), "path", "<unmatched>")
        log_request(
            request_id=request_id,
            method=request.method,
            route=route,
            status=response.status_code,
            duration_ms=(time.perf_counter() - started) * 1_000,
            source_type=(
                service_after.source_type if service_after is not None else self.settings.source_type
            ),
            cache_outcome=cache_outcome,
            error_category=request.state.error_category,
        )
        return response

    async def _bounded_request(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
        request_id: str,
    ) -> Response:
        if request.headers.get("transfer-encoding"):
            request.state.error_category = "streamed_request_body"
            return _json_error(
                400,
                "streamed request bodies are not supported by the read-only demo",
                request_id,
            )
        content_length = request.headers.get("content-length")
        if content_length is not None:
            try:
                parsed_length = int(content_length)
            except ValueError:
                request.state.error_category = "invalid_content_length"
                return _json_error(400, "Content-Length must be an integer", request_id)
            if parsed_length < 0 or parsed_length > self.settings.max_request_body_bytes:
                request.state.error_category = "request_body_too_large"
                return _json_error(413, "request body exceeds the public demo limit", request_id)

        origin = request.headers.get("origin")
        if (
            origin
            and not _same_origin(
                request,
                origin,
                https_only=self.settings.environment == "production",
            )
            and origin not in self.settings.cors_origins
        ):
            request.state.error_category = "origin_not_allowed"
            return _json_error(403, "request origin is not allowed", request_id)

        if self.settings.rate_limit_enabled and request.url.path.startswith("/api/"):
            scope = "export" if request.url.path.startswith("/api/export/") else "api"
            limit = (
                self.settings.export_rate_limit_requests
                if scope == "export"
                else self.settings.rate_limit_requests
            )
            client_key = request.client.host if request.client else "unknown"
            decision = self.rate_limiter.check(client_key, scope, limit)
            request.state.rate_decision = decision
            if not decision.allowed:
                request.state.error_category = "rate_limited"
                response = _json_error(429, "public demo request limit exceeded", request_id)
                response.headers["Retry-After"] = str(decision.retry_after_seconds)
                return response

        try:
            return await call_next(request)
        except Exception:
            request.state.error_category = "unexpected_error"
            return _json_error(500, "unexpected server error", request_id)

    def _apply_headers(
        self,
        response: Response,
        path: str,
        request_id: str,
        rate_decision: RateLimitDecision | None,
    ) -> None:
        response.headers["X-Request-ID"] = request_id
        response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
        response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
        response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        response.headers["Permissions-Policy"] = (
            "camera=(), geolocation=(), microphone=(), payment=(), usb=()"
        )
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        if self.settings.environment == "production":
            response.headers["Strict-Transport-Security"] = (
                "max-age=31536000; includeSubDomains"
            )
        if path == "/" or path.startswith("/api/") or path.startswith("/health/"):
            response.headers["Cache-Control"] = "no-store"
        elif path.startswith("/static/"):
            response.headers["Cache-Control"] = "public, max-age=3600"
        if rate_decision is not None:
            response.headers["X-RateLimit-Limit"] = str(rate_decision.limit)
            response.headers["X-RateLimit-Remaining"] = str(rate_decision.remaining)

    @staticmethod
    def _cache_outcome(
        before: tuple[int, int] | None,
        after: tuple[int, int] | None,
    ) -> str | None:
        if before is None or after is None:
            return None
        if after[1] > before[1]:
            return "miss"
        if after[0] > before[0]:
            return "hit"
        return None
