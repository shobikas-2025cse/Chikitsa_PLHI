"""Chikitsa FastAPI application entrypoint with hardened middleware and error handlers."""

from __future__ import annotations

import logging

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.config import Settings, get_settings
from backend.logging_config import configure_logging, configure_sentry
from backend.routes import (
    auth,
    doctor_briefs,
    documents,
    health,
    hospital_locations,
    privacy,
    shares,
    symptoms,
)
from backend.schemas.common import ErrorResponse
from backend.security import SecurityHeadersMiddleware
from backend.services.store import StoreUnavailableError

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build configured FastAPI application instance."""
    cfg = settings or get_settings()
    configure_logging(cfg.log_level)
    configure_sentry(cfg.sentry_dsn, cfg.app_env, cfg.sentry_traces_sample_rate)

    docs_enabled = cfg.app_env in {"development", "test"}
    app = FastAPI(
        title="Chikitsa PLHI API",
        version="1.0.0",
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )

    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
    )

    @app.exception_handler(HTTPException)
    async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None)
        return JSONResponse(
            status_code=exc.status_code,
            content=ErrorResponse(
                error="http_error",
                detail=str(exc.detail),
                request_id=request_id,
            ).model_dump(),
            headers=exc.headers,
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, _exc: RequestValidationError
    ) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None)
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=ErrorResponse(
                error="validation_error",
                detail="Request payload failed validation.",
                request_id=request_id,
            ).model_dump(),
        )

    @app.exception_handler(StoreUnavailableError)
    async def store_unavailable_handler(
        request: Request, _exc: StoreUnavailableError
    ) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None)
        logger.error("Upstream database/storage unavailable", extra={"extra_fields": {"request_id": request_id}})
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content=ErrorResponse(
                error="service_unavailable",
                detail="Service is temporarily unavailable. Please try again shortly.",
                request_id=request_id,
            ).model_dump(),
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None)
        logger.error(
            "Unhandled server exception",
            extra={"extra_fields": {"request_id": request_id, "error_class": type(exc).__name__}},
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=ErrorResponse(
                error="internal_error",
                detail="An unexpected error occurred.",
                request_id=request_id,
            ).model_dump(),
        )

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(documents.router)
    app.include_router(shares.router)
    app.include_router(privacy.router)
    app.include_router(symptoms.router)
    app.include_router(doctor_briefs.router)
    app.include_router(hospital_locations.hospitals_router)
    app.include_router(hospital_locations.settings_router)
    app.include_router(hospital_locations.notifications_router)
    app.include_router(hospital_locations.events_router)
    return app


app = create_app()
