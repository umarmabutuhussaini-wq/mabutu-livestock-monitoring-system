"""Pydantic contracts for model-estimated health-risk alerts."""

from datetime import date, datetime
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field

RiskLevel = Literal["low", "medium", "high"]
AlertSeverity = Literal["info", "warning", "danger"]
AlertStatus = Literal["active", "acknowledged", "resolved", "dismissed"]


class AlertGenerateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    animal_id: int = Field(gt=0, description="Existing livestock primary key")
    reference_date: date
    features: dict[str, Any] = Field(min_length=1)


class AlertStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Literal["acknowledged", "resolved", "dismissed"]


class AlertResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    livestock_id: int | None
    farm_id: int | None
    created_by: int | None
    alert_type: str
    severity: str
    title: str
    message: str
    action_url: str | None
    is_read: bool
    read_by: int | None
    read_at: datetime | None
    is_resolved: bool
    resolved_by: int | None
    resolved_at: datetime | None
    expires_at: datetime | None
    created_at: datetime
    model_version: str | None
    risk_probability: float | None
    risk_level: str | None
    target_definition: str | None
    recommendation: str | None
    explanation: str | None
    diagnosis_disclaimer: str | None
    reference_date: date | None
    status: str
    acknowledged_by: int | None
    acknowledged_at: datetime | None
    dismissed_by: int | None
    dismissed_at: datetime | None
    recommendation_policy_version: str | None


class AlertListResponse(BaseModel):
    items: list[AlertResponse]
    total: int
    page: int
    page_size: int
    pages: int
