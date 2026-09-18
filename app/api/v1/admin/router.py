from fastapi import APIRouter
from app.api.v1.admin import (
    translations,
    books,
    verses,
    authors,
    sources,
    commentaries,
    audit,
    discovery,
    liturgy,
    audio,
)

admin_router = APIRouter(prefix="/admin")
admin_router.include_router(translations.router)
admin_router.include_router(books.router)
admin_router.include_router(verses.router)
admin_router.include_router(authors.router)
admin_router.include_router(sources.router)
admin_router.include_router(commentaries.router)
admin_router.include_router(discovery.router)
admin_router.include_router(liturgy.router)
admin_router.include_router(audio.router)
admin_router.include_router(audit.router)
