from fastapi import APIRouter
from app.api.v1 import (
    bible,
    commentaries,
    commentaries_discovery,
    search,
    auth,
    users,
    comments,
    discovery,
)
from app.api.v1.admin.router import admin_router

api_router = APIRouter(prefix="/api")
api_router.include_router(bible.router)

# Register discovery first (has literals like /authors, /sources);
# then the core commentaries router with its dynamic /{commentary_id}.
api_router.include_router(commentaries_discovery.router)
api_router.include_router(commentaries.router)

api_router.include_router(comments.router)
api_router.include_router(discovery.router)
api_router.include_router(search.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(admin_router)
