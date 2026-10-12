"""Database-backed service for activity feature assembly and V1.0 health-risk inference.

Connects stored LivestockActivityObservation records with:
1. Leakage-guarded cow-day aggregation and rolling window calculation.
2. Exact 24-feature V1.0 vector assembly.
3. Auditable health-risk inference using the immutable V1.0 model artifact.
"""
from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.models import LivestockActivityObservation
from app.ml.feature_pipeline import (
    FeatureAssemblyError,
    FeatureAssemblyMetadata,
    LeakageGuard,
    assemble_features_from_hourly,
)
from app.ml.health_risk import (
    HealthRiskInputError,
    HealthRiskModelUnavailable,
    predict_health_risk,
)
from app.ml.recommendations import recommendation_for


def _resolve_model_dir(custom_dir: Path | str | None = None) -> Path:
    """Resolve directory holding V1.0 model artifacts reliably."""
    if custom_dir:
        p = Path(custom_dir)
        if p.exists():
            return p
    settings = get_settings()
    configured = Path(settings.ml_model_dir)
    if configured.exists() and (configured / f"metadata_{settings.health_risk_model_version}.json").exists():
        return configured
    # Fallback to app/ml/models/inrae package location
    package_dir = Path(__file__).resolve().parents[1] / "ml" / "models" / "inrae"
    if package_dir.exists():
        return package_dir
    return configured


def assemble_features_from_database(
    db: Session,
    source_cow_id: str,
    target_date: date,
    source_system: str = "INRAE",
    *,
    window_size: int = 7,
    min_periods: int = 3,
) -> tuple[dict[str, float | None], FeatureAssemblyMetadata]:
    """Retrieve stored hourly observations and assemble the 24-feature vector.
    
    Queries all observations for this cow up to target_date.
    Applies LeakageGuard to enforce that no future observations enter the calculation.
    """
    stmt = (
        select(LivestockActivityObservation)
        .where(
            and_(
                LivestockActivityObservation.source_cow_id == str(source_cow_id),
                LivestockActivityObservation.source_system == str(source_system),
                LivestockActivityObservation.observation_date <= target_date,
            )
        )
        .order_by(
            LivestockActivityObservation.observation_date.asc(),
            LivestockActivityObservation.observation_hour.asc(),
        )
    )
    observations = list(db.scalars(stmt).all())
    if not observations:
        raise FeatureAssemblyError(
            f"No observations found for cow '{source_cow_id}' in system '{source_system}' on or before {target_date}"
        )

    # Convert to dict records
    records: list[dict[str, Any]] = []
    for obs in observations:
        records.append({
            "cow": str(obs.source_cow_id),
            "date": obs.observation_date,
            "hour": int(obs.observation_hour),
            "in_alleys": float(obs.in_alleys) if obs.in_alleys is not None else 0.0,
            "rest": float(obs.rest) if obs.rest is not None else 0.0,
            "eat": float(obs.eat) if obs.eat is not None else 0.0,
            "activity_level": float(obs.activity_level) if obs.activity_level is not None else 0.0,
        })

    return assemble_features_from_hourly(
        records,
        target_cow_id=str(source_cow_id),
        target_date=target_date,
        window_size=window_size,
        min_periods=min_periods,
    )


def predict_risk_from_database(
    db: Session,
    source_cow_id: str,
    target_date: date,
    source_system: str = "INRAE",
    *,
    model_dir: Path | str | None = None,
    model_version: str | None = None,
) -> dict[str, Any]:
    """Assemble features from database and perform V1.0 health-risk prediction."""
    settings = get_settings()
    v_model = model_version or settings.health_risk_model_version
    resolved_dir = _resolve_model_dir(model_dir)

    features, metadata = assemble_features_from_database(
        db=db,
        source_cow_id=source_cow_id,
        target_date=target_date,
        source_system=source_system,
    )

    prediction = predict_health_risk(
        features=features,
        model_dir=resolved_dir,
        model_version=v_model,
        low_threshold=settings.health_risk_low_threshold,
        high_threshold=settings.health_risk_high_threshold,
    )

    from app.ml.recommendations import DIAGNOSIS_DISCLAIMER, RECOMMENDATION_POLICY_VERSION
    rec = recommendation_for(prediction.risk_level)
    if isinstance(rec, tuple) and len(rec) == 3:
        rec_dict = {
            "title": rec[0],
            "severity": rec[1],
            "guidance": rec[2],
            "disclaimer": DIAGNOSIS_DISCLAIMER,
            "policy_version": RECOMMENDATION_POLICY_VERSION,
        }
    elif hasattr(rec, "as_dict"):
        rec_dict = rec.as_dict()
    elif isinstance(rec, dict):
        rec_dict = rec
    else:
        rec_dict = {"guidance": str(rec)}

    return {
        "source_cow_id": metadata.cow_id,
        "observation_date": target_date,
        "features": features,
        "observed_hours": metadata.observed_hours,
        "has_full_day": metadata.has_full_day,
        "history_days_available": metadata.history_days_available,
        "has_sufficient_history": metadata.has_sufficient_history,
        "model_version": prediction.model_version,
        "prediction": prediction.prediction,
        "risk_probability": prediction.risk_probability,
        "risk_level": prediction.risk_level,
        "target_definition": prediction.target_definition,
        "is_diagnosis": False,
        "interpretation": "ML health-risk decision-support signal; not a veterinary diagnosis",
        "recommendation": rec_dict,
    }
