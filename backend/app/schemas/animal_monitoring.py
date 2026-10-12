"""Schemas for Individual Animal Monitoring API (Part B)."""

import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


class AnimalProfile(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    animal_id: str
    name: Optional[str] = None
    species: str
    breed: str
    sex: str
    date_of_birth: Optional[datetime.date] = None
    health_status: str
    farm_id: int
    photo_url: Optional[str] = None
    photo_disclaimer: str = (
        "The animal photograph supports animal registration and identification only. "
        "It is NOT an input to the machine learning health-risk model."
    )


class DeviationDetail(BaseModel):
    variable: str
    label: str = "Deviation from individual historical baseline"
    current_value: Optional[float] = None
    historical_mean: Optional[float] = None
    historical_std: Optional[float] = None
    deviation: Optional[float] = None
    standardized_deviation: Optional[float] = None
    unit: str
    status: str
    message: Optional[str] = None


class AnimalBaseline(BaseModel):
    status: str  # "computed" | "insufficient_history" | "no_observations"
    has_sufficient_history: bool
    available_history_days: int
    required_history_days: int = 7
    reference_date: Optional[datetime.date] = None
    baseline_window_start: Optional[datetime.date] = None
    baseline_window_end: Optional[datetime.date] = None
    message: str
    variables_sufficient: List[str] = Field(default_factory=list)
    variables_insufficient: List[str] = Field(default_factory=list)
    deviations: Dict[str, DeviationDetail] = Field(default_factory=dict)


class DailyActivityPoint(BaseModel):
    date: datetime.date
    in_alleys: Optional[float] = None
    rest: Optional[float] = None
    eat: Optional[float] = None
    activity_level: Optional[float] = None
    observed_hours: int = 0
    has_full_day: bool = False


class StoredRiskPrediction(BaseModel):
    id: int
    model_version: str
    risk_probability: float
    confidence: Optional[float] = None
    risk_level: str
    prediction_date: datetime.date
    target_definition: str = (
        "Strictly future health event (T+1 through T+7 calendar days: "
        "lameness, mastitis, or other disease). Current-day events are excluded."
    )
    feature_count: int = 24
    missing_features: List[str] = Field(default_factory=list)
    interpretation: str
    disclaimer: str = (
        "Non-diagnostic engineering decision support. Does not constitute a veterinary diagnosis "
        "or treatment recommendation."
    )


class StoredAnomalyRecord(BaseModel):
    id: str
    reference_date: datetime.date
    source: str
    model_version: str = "IsolationForest-v1.0"
    anomaly_score: Optional[float] = None
    threshold: Optional[float] = None
    status: str
    explanation: str
    disclaimer: str = "ML anomaly signal only; not a veterinary diagnosis."


class StoredAlertRecord(BaseModel):
    id: int
    alert_type: str
    severity: str
    title: str
    message: str
    status: str
    model_version: Optional[str] = None
    risk_probability: Optional[float] = None
    risk_level: Optional[str] = None
    recommendation: Optional[str] = None
    created_at: datetime.datetime
    acknowledged_at: Optional[datetime.datetime] = None
    resolved_at: Optional[datetime.datetime] = None
    disclaimer: str = (
        "Veterinary notice: Alerts are decision-support notifications based on sensor thresholds, "
        "not clinical diagnoses."
    )


class StoredHealthRecord(BaseModel):
    id: int
    record_date: datetime.date
    body_temp_c: Optional[float] = None
    heart_rate_bpm: Optional[int] = None
    respiratory_rate: Optional[int] = None
    weight_kg: Optional[float] = None
    body_condition: Optional[int] = None
    appetite: Optional[str] = None
    daily_health_score: Optional[int] = None
    symptoms: Optional[str] = None
    diagnosis: Optional[str] = None
    clinical_notes: Optional[str] = None
    is_abnormal: bool = False


class TimelineEvent(BaseModel):
    id: str
    date: Optional[datetime.date] = None
    event_category: str  # "DATA EVENT", "MODEL PREDICTION", "ANOMALY", "ALERT", "HEALTH RECORD"
    event_type: str
    title: str
    source: str
    details: str
    recorded_values: Dict[str, Any] = Field(default_factory=dict)
    disclaimer: Optional[str] = None


class DataQualityAudit(BaseModel):
    has_sufficient_history: bool
    history_days_count: int
    missing_activity_days_count: int
    partial_days_count: int
    has_predictions: bool
    predictions_count: int
    has_anomalies: bool
    anomalies_count: int
    has_alerts: bool
    alerts_count: int
    has_health_records: bool
    health_records_count: int
    status_messages: List[str] = Field(default_factory=list)


class AnimalMonitoringResponse(BaseModel):
    animal: AnimalProfile
    baseline: AnimalBaseline
    activity: List[DailyActivityPoint] = Field(default_factory=list)
    risk_predictions: List[StoredRiskPrediction] = Field(default_factory=list)
    anomalies: List[StoredAnomalyRecord] = Field(default_factory=list)
    alerts: List[StoredAlertRecord] = Field(default_factory=list)
    health_records: List[StoredHealthRecord] = Field(default_factory=list)
    timeline: List[TimelineEvent] = Field(default_factory=list)
    data_quality: DataQualityAudit
