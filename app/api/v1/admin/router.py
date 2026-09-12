from fastapi import APIRouter
from app.api.v1.admin import translations, books, verses

admin_router = APIRouter(prefix="/admin")
admin_router.include_router(translations.router)
admin_router.include_router(books.router)
admin_router.include_router(verses.router)
