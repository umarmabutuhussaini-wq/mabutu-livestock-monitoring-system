from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class HealthRiskPredictionRequest(BaseModel):
    """One feature row using only the exact V1.0 metadata schema."""

    model_config = ConfigDict(extra="forbid")

    features: dict[str, Any] = Field(
        min_length=1,
        description="Exact V1.0 numeric feature names; omitted values use trained imputation.",
    )
    livestock_id: int | None = Field(
        default=None,
        gt=0,
        description="Optional livestock identifier for database audit logging",
    )
    disease_id: int | None = Field(
        default=None,
        gt=0,
        description="Optional target disease identifier; defaults to first available disease record",
    )
    persist_prediction: bool = Field(
        default=False,
        description="If True and livestock_id is provided, logs prediction into disease_predictions table",
    )


class HealthRiskPredictionResponse(BaseModel):
    """Auditable prediction response with explicit non-diagnosis semantics."""

    model_config = ConfigDict(extra="forbid")

    model_version: str
    prediction: int = Field(ge=0, le=1)
    risk_probability: float = Field(ge=0, le=1)
    risk_level: str
    target_definition: str
    feature_count: int = Field(ge=1)
    missing_features: list[str]
    is_diagnosis: bool = False
    interpretation: str
    livestock_id: int | None = None
    disease_id: int | None = None
    disease_prediction_id: int | None = None


class DiseasePredictionListItem(BaseModel):
    """Audit entry from disease_predictions table."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    livestock_id: int
    disease_id: int
    model_name: str
    probability: float
    confidence: float
    risk_level: str
    features_used: Any | None = None
    explanation: str | None = None
    prediction_date: datetime

