"""Pydantic schemas for deterministic monitoring API."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

MetricName = Literal[
    "body_temp_c",
    "heart_rate_bpm",
    "respiratory_rate",
    "weight_kg",
    "body_condition",
    "movement_score",
    "rest_time_h",
    "rumination_min",
    "feed_intake_kg",
    "water_intake_l",
    "stress_level",
    "activity_level",
]


class MetricPoint(BaseModel):
    date: date
    value: Any


class MetricTrend(BaseModel):
    metric: str
    observation_count: int
    first_date: date | None = None
    last_date: date | None = None
    first_value: Any | None = None
    last_value: Any | None = None
    mean: float | None = None
    slope_per_day: float | None = None
    direction: str
    points: list[MetricPoint] = []


class MissingDataResponse(BaseModel):
    start_date: date
    end_date: date
    expected_interval_days: int
    observed_dates: list[date]
    missing_dates: list[date]
    observation_count: int


class BaselineComparison(BaseModel):
    metric: str
    current_date: date | None = None
    current_value: Any | None = None
    historical_count: int
    historical_mean: float | None = None
    historical_stddev: float | None = None
    difference_from_mean: float | None = None
    z_score: float | None = None
    comparison: str
    method: str


class MonitoringObservationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    record_date: date
    body_temp_c: Decimal | None = Field(default=None, ge=25, le=45)
    heart_rate_bpm: int | None = Field(default=None, ge=1, le=300)
    respiratory_rate: int | None = Field(default=None, ge=1, le=150)
    weight_kg: Decimal | None = Field(default=None, ge=0)
    body_condition: int | None = Field(default=None, ge=1, le=5)
    feed_intake_kg: Decimal | None = Field(default=None, ge=0)
    water_intake_l: Decimal | None = Field(default=None, ge=0)
    rumination_min: int | None = Field(default=None, ge=0)
    movement_score: int | None = Field(default=None, ge=0)
    rest_time_h: Decimal | None = Field(default=None, ge=0)
    activity_level: str | None = None
    stress_level: str | None = None
    appetite: str | None = None
    symptoms: str | None = None
    diagnosis: str | None = None
    treatment_notes: str | None = None
    clinical_notes: str | None = None
    lab_results: str | None = None
    daily_health_score: int | None = Field(default=None, ge=0, le=100)
    growth_rate_kg: Decimal | None = None
    is_abnormal: bool = False


class MonitoringObservationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    livestock_id: int
    recorded_by: int
    record_date: date
    body_temp_c: Decimal | None = None
    heart_rate_bpm: int | None = None
    respiratory_rate: int | None = None
    weight_kg: Decimal | None = None
    body_condition: int | None = None
    feed_intake_kg: Decimal | None = None
    water_intake_l: Decimal | None = None
    rumination_min: int | None = None
    movement_score: int | None = None
    rest_time_h: Decimal | None = None
    activity_level: str | None = None
    stress_level: str | None = None
    appetite: str | None = None
    symptoms: str | None = None
    diagnosis: str | None = None
    treatment_notes: str | None = None
    clinical_notes: str | None = None
    lab_results: str | None = None
    daily_health_score: int | None = None
    growth_rate_kg: Decimal | None = None
    is_abnormal: bool
    created_at: datetime
