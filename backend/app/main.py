"""FastAPI application entry point for the incremental Python backend."""

from contextlib import asynccontextmanager
import logging
import os

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

from app.api.routes.activity import router as activity_router
from app.api.routes.alerts import router as alerts_router
from app.api.routes.anomaly import router as anomaly_router
from app.api.routes.auth import router as auth_router
from app.api.routes.health import router as health_router
from app.api.routes.health_risk import router as health_risk_router
from app.api.routes.livestock import router as livestock_router
from app.api.routes.monitoring import router as monitoring_router
from app.api.routes.records import router as records_router
from app.core.config import get_settings
from app.core.errors import (
    unhandled_exception_handler,
    validation_exception_handler,
)

logging.basicConfig(level=logging.INFO)
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Bootstrap super admin if credentials are provided in configuration/environment."""
    if settings.super_admin_email and settings.super_admin_password:
        try:
            from app.database.session import get_session_factory
            from app.services.auth import bootstrap_super_admin

            Session = get_session_factory()
            db = Session()
            try:
                bootstrap_super_admin(db)
            finally:
                db.close()
        except Exception as exc:
            logging.warning("Startup super-admin bootstrap skipped: %s", exc)
    yield


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description=(
        "Python API foundation for the AI-Driven Livestock Health Monitoring System."
    ),
    lifespan=lifespan,
)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Enforce standard HTTP security headers across all API and static responses."""

    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        return response


app.add_middleware(SecurityHeadersMiddleware)

# Keep origins explicit during development.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)

app.exception_handler(RequestValidationError)(validation_exception_handler)
app.exception_handler(Exception)(unhandled_exception_handler)
app.include_router(health_router)
app.include_router(auth_router)
app.include_router(livestock_router)
app.include_router(records_router)
app.include_router(monitoring_router)
app.include_router(anomaly_router)
app.include_router(health_risk_router)
app.include_router(alerts_router)
app.include_router(activity_router)

# Mount frontend single page application if directory exists
frontend_dir = os.path.abspath(
    os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(__file__))), "frontend")
)
if os.path.isdir(frontend_dir):
    app.mount("/ui", StaticFiles(directory=frontend_dir, html=True), name="ui")

# Ensure upload directory exists; public mounts removed to prevent tenant photo leakage.
# Authenticated retrieval is provided via GET /livestock/{id}/photo.
upload_path = os.path.abspath(settings.upload_dir)
os.makedirs(os.path.join(upload_path, "animals"), exist_ok=True)


@app.get("/", tags=["system"], summary="Describe the API")

def root() -> dict[str, str]:
    """Return a small discoverability response for local development."""

    return {
        "service": settings.app_name,
        "version": settings.app_version,
        "docs": "/docs",
        "health": "/health",
    }

