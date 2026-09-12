"""
Envelope middleware.

Wraps successful JSON responses in `{ "data": ... }` unless the
payload already contains `data` or `error` at the top level.

Error responses are produced by our exception handlers and already
carry an `error` key, so they pass through untouched.
"""

import json
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

_SKIP_PREFIXES = ("/apidocs", "/redoc", "/openapi.json", "/docs")


class EnvelopeMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)

        # Only touch successful JSON responses
        if request.url.path.startswith(_SKIP_PREFIXES):
            return response
        if response.status_code >= 400:
            return response

        ctype = response.headers.get("content-type", "")
        if "application/json" not in ctype:
            return response

        # Read the body
        body = b""
        async for chunk in response.body_iterator:
            body += chunk

        try:
            payload = json.loads(body.decode("utf-8"))
        except Exception:
            # Not parseable → pass through
            return Response(
                content=body,
                status_code=response.status_code,
                headers=dict(response.headers),
                media_type=response.media_type,
            )

        # Already wrapped? (has `data` or `error` at top level)
        if isinstance(payload, dict) and ("data" in payload or "error" in payload):
            new_body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        else:
            wrapped = {"data": payload}
            new_body = json.dumps(wrapped, ensure_ascii=False).encode("utf-8")

        headers = dict(response.headers)
        headers.pop("content-length", None)  # body length changed
        return Response(
            content=new_body,
            status_code=response.status_code,
            headers=headers,
            media_type="application/json",
        )
