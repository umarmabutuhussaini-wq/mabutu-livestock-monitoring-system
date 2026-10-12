"""API routes package."""

from app.api.routes.activity import router as activity_router
from app.api.routes.alerts import router as alerts_router
from app.api.routes.anomaly import router as anomaly_router
from app.api.routes.auth import router as auth_router
from app.api.routes.health import router as health_router
from app.api.routes.health_risk import router as health_risk_router
from app.api.routes.livestock import router as livestock_router
from app.api.routes.monitoring import router as monitoring_router
from app.api.routes.records import router as records_router

__all__ = [
    "activity_router",
    "alerts_router",
    "anomaly_router",
    "auth_router",
    "health_router",
    "health_risk_router",
    "livestock_router",
    "monitoring_router",
    "records_router",
]

