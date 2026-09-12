"""
Custom middleware: request ID, security headers, logging.
"""

import time
import uuid
import logging
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

logger = logging.getLogger("catenabible")


class RequestIDMiddleware(BaseHTTPMiddleware):
    """Adds X-Request-ID to every request/response."""

    async def dispatch(self, request: Request, call_next):
        rid = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        request.state.request_id = rid
        response = await call_next(request)
        response.headers["X-Request-ID"] = rid
        return response


class RequestLogMiddleware(BaseHTTPMiddleware):
    """Structured access log."""

    async def dispatch(self, request: Request, call_next):
        start = time.perf_counter()
        try:
            response = await call_next(request)
            status = response.status_code
        except Exception:
            status = 500
            raise
        finally:
            dur_ms = (time.perf_counter() - start) * 1000
            rid = getattr(request.state, "request_id", "-")
            logger.info(
                f"{request.method} {request.url.path} "
                f"status={status} dur_ms={dur_ms:.1f} rid={rid}"
            )
        return response


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Adds baseline security headers."""

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        return response
