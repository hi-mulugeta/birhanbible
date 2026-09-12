from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.openapi.utils import get_openapi

from app.core.config import settings
from app.api.router import api_router


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.APP_NAME,
        version="0.1.0",
        description="Catena Bible Amharic — Bible + Church Fathers commentary API",
        docs_url="/apidocs",  # Swagger UI (auto-generated — finally!)
        redoc_url="/redoc",  # Alternative ReDoc UI
        openapi_url="/openapi.json",
    )

    # --- CORS ---
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # --- Routes ---
    app.include_router(api_router)

    @app.get("/api/health", tags=["Health"])
    def health():
        return {
            "status": "ok",
            "service": "catenabible-am",
            "language": settings.DEFAULT_LANGUAGE,
        }

    # --- Global error handler (bilingual) ---
    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        # Let HTTPException bubble up normally
        from fastapi import HTTPException

        if isinstance(exc, HTTPException):
            return JSONResponse(
                status_code=exc.status_code, content={"detail": exc.detail}
            )
        return JSONResponse(
            status_code=500,
            content={
                "error_am": "የውስጥ ስህተት ተፈጥሯል",
                "error_en": "Internal server error",
                "detail": str(exc) if settings.DEBUG else None,
            },
        )

    return app


app = create_app()
