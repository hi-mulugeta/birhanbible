from fastapi import APIRouter
from app.api.v1 import (
    bible,
    chat,
    commentaries,
    commentaries_discovery,
    search,
    auth,
    users,
    comments,
    discovery,
    liturgy,
    audio,
)
from app.api.v1.admin.router import admin_router

api_router = APIRouter(prefix="/api")
api_router.include_router(bible.router)
api_router.include_router(commentaries_discovery.router)
api_router.include_router(commentaries.router)
api_router.include_router(comments.router)
api_router.include_router(discovery.router)
api_router.include_router(liturgy.router)
api_router.include_router(audio.router)
api_router.include_router(search.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(chat.router)
api_router.include_router(admin_router)
