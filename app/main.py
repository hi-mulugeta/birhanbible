from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from prometheus_fastapi_instrumentator import Instrumentator

from app.core.config import settings
from app.core.logging import setup_logging
from app.core.errors import register_exception_handlers
from app.core.middleware import (
    RequestIDMiddleware,
    RequestLogMiddleware,
    SecurityHeadersMiddleware,
)
from app.core.rate_limit import limiter, SLOWAPI_AVAILABLE
from app.api.router import api_router
from app.core.envelope_mw import EnvelopeMiddleware

# ...


def create_app() -> FastAPI:
    setup_logging("DEBUG" if settings.DEBUG else "INFO")

    app = FastAPI(
        title=settings.APP_NAME,
        version="0.2.0",
        description="Catena Bible Amharic — Bible + Church Fathers commentary API",
        docs_url="/apidocs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )

    # --- Rate limiter ---
    if SLOWAPI_AVAILABLE and limiter:
        from slowapi.middleware import SlowAPIMiddleware

        app.state.limiter = limiter
        app.add_middleware(SlowAPIMiddleware)

    # --- Middleware (order matters: last-added runs first) ---
    app.add_middleware(EnvelopeMiddleware)
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestLogMiddleware)
    app.add_middleware(RequestIDMiddleware)

    # --- CORS ---
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-ID", "X-Total-Count", "ETag"],
    )

    # --- Exception handlers ---
    register_exception_handlers(app)

    # --- Routes ---
    app.include_router(api_router)

    @app.get("/api/health", tags=["Meta"])
    def health():
        return {
            "status": "ok",
            "service": "catenabible-am",
            "language": settings.DEFAULT_LANGUAGE,
            "version": app.version,
        }

    @app.get("/api/version", tags=["Meta"])
    def version():
        return {"version": app.version, "env": settings.APP_ENV}

    @app.get("/api/config", tags=["Meta"])
    def public_config():
        return {
            "default_language": settings.DEFAULT_LANGUAGE,
            "default_translation_code": settings.DEFAULT_TRANSLATION_CODE,
            "supported_languages": ["am", "en"],
        }

    @app.get("/docs", include_in_schema=False)
    def docs_redirect():
        return RedirectResponse("/apidocs")
        # --- Metrics ---

    Instrumentator(
        should_group_status_codes=False,
        should_ignore_untemplated=True,
        should_instrument_requests_inprogress=True,
        inprogress_labels=True,
    ).instrument(app).expose(
        app,
        endpoint="/metrics",
        include_in_schema=False,  # don't clutter apidocs
    )

    return app


app = create_app()
