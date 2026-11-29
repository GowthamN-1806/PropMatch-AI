"""API router aggregation."""

from fastapi import APIRouter

from app.api.routes.assistant import router as assistant_router
from app.api.routes.auth import auth_router, emails_router
from app.api.routes.communities import router as communities_router
from app.api.routes.feedback import router as feedback_router
from app.api.routes.health import router as health_router
from app.api.routes.preferences import router as preferences_router
from app.api.routes.properties import router as properties_router
from app.api.routes.rag import router as rag_router
from app.api.routes.recommendations import router as recommendations_router
from app.api.routes.search import router as search_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(properties_router)
api_router.include_router(communities_router)
api_router.include_router(preferences_router)
api_router.include_router(search_router)
api_router.include_router(feedback_router)
api_router.include_router(recommendations_router)
api_router.include_router(assistant_router)
api_router.include_router(rag_router)
api_router.include_router(auth_router)
api_router.include_router(emails_router)
