"""
Global exception handlers producing a consistent JSON error envelope.
"""

import logging
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger("catenabible")


def _envelope(request: Request, code: str, am: str, en: str, status: int, extra=None):
    body = {
        "error": {
            "code": code,
            "message_am": am,
            "message_en": en,
            "request_id": getattr(request.state, "request_id", None),
        }
    }
    if extra:
        body["error"]["details"] = extra
    return JSONResponse(status_code=status, content=body)


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(HTTPException)
    async def http_exc(request: Request, exc: HTTPException):
        detail = exc.detail
        if isinstance(detail, dict):
            code = detail.get("code", "http_error")
            am = detail.get("error_am", "")
            en = detail.get("error_en", str(detail))
        else:
            code = "http_error"
            am = ""
            en = str(detail)
        return _envelope(request, code, am, en, exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def validation_exc(request: Request, exc: RequestValidationError):
        return _envelope(
            request,
            "validation_error",
            "የግቤት ስህተት",
            "Validation error",
            422,
            extra=exc.errors(),
        )

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception):
        logger.exception(
            f"Unhandled error rid={getattr(request.state, 'request_id', '-')}"
        )
        return _envelope(
            request,
            "internal_error",
            "የውስጥ ስህተት ተፈጥሯል",
            "Internal server error",
            500,
        )
