from fastapi import APIRouter
from app.api.v1 import bible, commentaries, search, auth, users

api_router = APIRouter(prefix="/api")
api_router.include_router(bible.router)
api_router.include_router(commentaries.router)
api_router.include_router(search.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)
