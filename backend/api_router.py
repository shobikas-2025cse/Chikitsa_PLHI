from fastapi import APIRouter

from backend.routes.health import router as health_router
from backend.routes.records import router as records_router
from backend.routes.trends import router as trends_router
from backend.routes.assistant import router as assistant_router
from backend.routes.comparison import router as comparison_router
from backend.routes.dashboard import router as dashboard_router
from backend.routes.documents import router as documents_router
from backend.routes.profiles import router as profiles_router
from backend.routes.doctor_shares import router as doctor_shares_router

api_router = APIRouter()
api_router.include_router(health_router)
api_router.include_router(records_router)
api_router.include_router(trends_router)
api_router.include_router(assistant_router)
api_router.include_router(comparison_router)
api_router.include_router(dashboard_router)
api_router.include_router(documents_router)
api_router.include_router(profiles_router)
api_router.include_router(doctor_shares_router)
