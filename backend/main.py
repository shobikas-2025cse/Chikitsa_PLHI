from contextlib import asynccontextmanager
import os
import sys
from threading import Thread

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.config import get_settings
from backend.api_router import api_router
from backend.services.ocr_worker import shutdown_ocr_worker, warmup_ocr_worker


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    is_test_env = "PYTEST_CURRENT_TEST" in os.environ or "pytest" in sys.modules
    if not is_test_env:
        Thread(target=warmup_ocr_worker, daemon=True, name="ocr-warmup").start()
    try:
        yield
    finally:
        shutdown_ocr_worker()


settings = get_settings()
app = FastAPI(title=settings.app_name, lifespan=_lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept"],
)
app.include_router(api_router, prefix=settings.api_v1_prefix)
