"""Authenticated anomaly scoring endpoints."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from app.api.dependencies import get_current_user
from app.core.config import get_settings
from app.database.models import User
from app.ml.anomaly import AnomalyInputError, AnomalyModelUnavailable, score_anomaly

router = APIRouter(prefix="/ml", tags=["machine-learning"])


class AnomalyScoreRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    features: dict[str, Any] = Field(min_length=1)


class AnomalyScoreResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    model_version: str
    anomaly_score: float
    threshold: float
    status: str
    decision_function: float
    feature_count: int
    missing_features: list[str]
    is_diagnosis: bool = False
    interpretation: str


@router.post("/anomaly-score", response_model=AnomalyScoreResponse, summary="Score feature vector for anomalies")
def get_anomaly_score(
    payload: AnomalyScoreRequest,
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """Score a feature dictionary against the persisted Isolation Forest model."""
    settings = get_settings()
    try:
        score = score_anomaly(
            payload.features,
            model_dir=settings.ml_model_dir,
            model_version=settings.anomaly_model_version,
            threshold=settings.anomaly_threshold,
        )
        return score.as_dict()
    except AnomalyInputError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except AnomalyModelUnavailable as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
