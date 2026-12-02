from fastapi import APIRouter, Depends
from app.core.deps import get_current_user, require_roles
from app.api.v1.auth import router as auth_router
from app.api.v1.escalations import router as escalations_router
from app.api.v1.health import router as health_router
from app.api.v1.system import router as system_router
from app.api.v1.chat import router as chat_router
from app.api.v1.tickets import router as tickets_router
from app.api.v1.kb import router as kb_router
from app.api.v1.ocr import router as ocr_router
from app.api.v1.multilingual import router as multilingual_router
from app.api.v1.analytics import router as analytics_router
from app.api.v1.directory import router as directory_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(escalations_router)
api_router.include_router(system_router, dependencies=[Depends(require_roles("agent", "admin"))])
api_router.include_router(chat_router, dependencies=[Depends(get_current_user)])
api_router.include_router(tickets_router, dependencies=[Depends(require_roles("agent", "admin"))])
api_router.include_router(kb_router, dependencies=[Depends(get_current_user)])
api_router.include_router(ocr_router, dependencies=[Depends(get_current_user)])
api_router.include_router(multilingual_router, dependencies=[Depends(get_current_user)])
api_router.include_router(analytics_router, dependencies=[Depends(require_roles("agent", "admin"))])
api_router.include_router(directory_router, dependencies=[Depends(require_roles("agent", "admin"))])
