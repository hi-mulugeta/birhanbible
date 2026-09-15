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
from fastapi.responses import HTMLResponse, RedirectResponse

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

    @app.get("/", include_in_schema=False)
    def root():
        """Landing page — orients first-time visitors."""
        html = """
        <!doctype html>
        <html lang="am">
        <head>
          <meta charset="utf-8">
          <meta name="viewport" content="width=device-width, initial-scale=1">
          <title>Catena Bible Amharic — API</title>
          <link rel="preconnect" href="https://fonts.googleapis.com">
          <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
          <link href="https://fonts.googleapis.com/css2?family=Noto+Sans+Ethiopic:wght@400;600;700&display=swap" rel="stylesheet">
          <style>
            body { font-family: 'Noto Sans Ethiopic', -apple-system, sans-serif;
                   max-width: 720px; margin: 4rem auto; padding: 0 1.5rem;
                   color: #222; line-height: 1.7; }
            h1 { color: #92400e; border-bottom: 3px solid #f59e0b;
                 padding-bottom: .5rem; }
            a { color: #b45309; text-decoration: none; font-weight: 600; }
            a:hover { text-decoration: underline; }
            code { background: #fef3c7; padding: .15rem .4rem;
                   border-radius: 4px; font-size: .95em; }
            ul { padding-left: 1.4rem; }
            .links { display: flex; gap: 1rem; flex-wrap: wrap; margin: 2rem 0; }
            .links a { background: #fef3c7; padding: .6rem 1.2rem;
                       border-radius: 8px; }
          </style>
        </head>
        <body>
          <h1>ካተና መጽሐፍ ቅዱስ — Catena Bible Amharic API</h1>
          <p>Bible study platform with commentary from the Church Fathers, in Amharic.</p>

          <div class="links">
            <a href="/apidocs">📖 Swagger UI</a>
            <a href="/redoc">📚 ReDoc</a>
            <a href="/openapi.json">🧾 OpenAPI JSON</a>
            <a href="/api/health">💚 Health</a>
            <a href="/metrics">📊 Metrics</a>
          </div>

          <h2>Quick start</h2>
          <ul>
            <li><code>POST /api/auth/register</code> to create an account</li>
            <li><code>POST /api/auth/login</code> to get a JWT</li>
            <li><code>GET /api/bible/books</code> to list books</li>
            <li><code>GET /api/bible/matthew/1</code> to read a chapter</li>
            <li><code>GET /api/commentaries/matthew/1/1</code> for commentaries</li>
          </ul>

          <p style="margin-top:3rem; color:#666; font-size:.9em;">
            Running on <code>FastAPI</code>. See <code>/apidocs</code> for interactive docs.
          </p>
        </body>
        </html>
        """
        return HTMLResponse(html)

    @app.get("/docs", include_in_schema=False)
    def docs_redirect():
        """Convenience redirect — `/docs` → `/apidocs`."""
        return RedirectResponse("/apidocs", status_code=307)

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
