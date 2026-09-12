"""
ETag + Cache-Control helpers.
"""

import hashlib
import json
from fastapi import Request
from fastapi.responses import Response


def make_etag(payload) -> str:
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
    return '"' + hashlib.md5(raw.encode("utf-8")).hexdigest() + '"'


def not_modified(request: Request, etag: str) -> bool:
    inm = request.headers.get("if-none-match")
    return bool(inm and inm == etag)


def set_cache_headers(
    response: Response,
    etag: str | None = None,
    max_age: int = 300,
    public: bool = True,
) -> None:
    if etag:
        response.headers["ETag"] = etag
    scope = "public" if public else "private"
    response.headers["Cache-Control"] = f"{scope}, max-age={max_age}"
