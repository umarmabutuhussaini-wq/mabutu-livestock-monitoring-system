"""Health and process-level status endpoints."""

import json
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import get_db
from app.schemas.health import HealthResponse, ReadinessResponse

router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthResponse, summary="Service health status")
def health_check() -> HealthResponse:
    """Return process liveness, environment, and version status."""
    settings = get_settings()
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
    )


@router.get("/health/ready", response_model=ReadinessResponse, summary="Service readiness status")
@router.get("/ready", response_model=ReadinessResponse, summary="Service readiness status alias")
def readiness_check(db: Session = Depends(get_db)) -> ReadinessResponse:
    """Check readiness of critical dependencies without expensive inference."""
    settings = get_settings()

    # 1. Database connectivity check
    db_status = "connected"
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        db_status = f"unavailable: {exc.__class__.__name__}"

    # 2. Production ML model and preprocessor artifact verification
    model_status = "available"
    model_details: dict[str, str] = {
        "model_version": settings.health_risk_model_version,
    }
    try:
        model_dir = Path(settings.ml_model_dir)
        if not model_dir.exists():
            model_dir = Path(__file__).resolve().parents[2] / "ml" / "models" / "inrae"

        meta_path = model_dir / f"metadata_{settings.health_risk_model_version}.json"
        if not meta_path.exists():
            model_status = "metadata_missing"
        else:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            model_file = meta.get("model_file")
            prep_file = meta.get("preprocessing_file")
            if not model_file or not prep_file:
                model_status = "metadata_incomplete"
            elif not (model_dir / model_file).exists():
                model_status = "model_artifact_missing"
            elif not (model_dir / prep_file).exists():
                model_status = "preprocessing_artifact_missing"
            else:
                model_details["model_file"] = model_file
                model_details["preprocessing_file"] = prep_file
    except Exception as exc:
        model_status = f"error: {exc.__class__.__name__}"

    # 3. Configuration check
    config_ok = (
        0 <= settings.health_risk_low_threshold < settings.health_risk_high_threshold <= 1
    )
    if not config_ok:
        model_details["config_error"] = "Invalid health-risk thresholds"

    is_ready = (db_status == "connected") and (model_status == "available") and config_ok

    if not is_ready:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "status": "not_ready",
                "database": db_status,
                "ml_model": model_status,
                "details": model_details,
            },
        )

    return ReadinessResponse(
        status="ready",
        database=db_status,
        ml_model=model_status,
        details=model_details,
    )
