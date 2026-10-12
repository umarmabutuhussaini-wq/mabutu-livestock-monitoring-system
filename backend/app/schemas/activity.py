"""Validation contracts for raw activity persistence payloads."""

from datetime import date, datetime, timezone
from decimal import Decimal
import hashlib
import json
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

NonEmptyText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
SourceCowId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
SourceSystem = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
DatasetVersion = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
SchemaVersion = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
QualityStatus = Literal["accepted", "rejected", "duplicate_identical", "duplicate_conflicting"]
BatchStatus = Literal["pending", "processing", "completed", "failed", "cancelled"]


class ActivityIngestionBatchCreate(BaseModel):
    """Validated batch metadata for a persistence operation."""

    model_config = ConfigDict(extra="forbid")

    source_system: SourceSystem
    source_dataset_version: DatasetVersion
    source_doi: str | None = Field(default=None, max_length=255)
    source_file_reference: str | None = Field(default=None, max_length=500)
    source_file_hash: str | None = Field(default=None, min_length=32, max_length=128)
    ingestion_schema_version: SchemaVersion
    status: BatchStatus = "pending"
    started_at: datetime | None = None
    completed_at: datetime | None = None
    created_by: int | None = Field(default=None, gt=0)
    total_source_rows: int = Field(default=0, ge=0)
    accepted_rows: int = Field(default=0, ge=0)
    rejected_rows: int = Field(default=0, ge=0)
    duplicate_rows: int = Field(default=0, ge=0)
    error_rows: int = Field(default=0, ge=0)
    validation_summary: dict[str, object] | None = None


class ActivityObservationItem(BaseModel):
    """Individual observation item within an ingestion request payload."""

    model_config = ConfigDict(extra="forbid")

    source_cow_id: SourceCowId
    observation_date: date
    observation_hour: int = Field(ge=1, le=24, description="INRAE convention: 1 to 24")
    in_alleys: Decimal | None = None
    rest: Decimal | None = None
    eat: Decimal | None = None
    activity_level: Decimal | None = None
    livestock_id: int | None = Field(default=None, gt=0)
    source_record_id: str | None = Field(default=None, max_length=255)
    source_timestamp: datetime | None = None

    @field_validator("observation_date")
    @classmethod
    def observation_date_cannot_be_in_future(cls, value: date) -> date:
        today_utc = datetime.now(timezone.utc).date()
        if value > today_utc:
            raise ValueError(f"Observation date {value} cannot be in the future (current date: {today_utc})")
        return value

    @field_validator("in_alleys", "rest", "eat", "activity_level")
    @classmethod
    def numeric_values_must_be_finite(cls, value: Decimal | None) -> Decimal | None:
        if value is not None and not value.is_finite():
            raise ValueError("Activity values must be finite decimals")
        return value

    @field_validator("in_alleys", "rest", "eat")
    @classmethod
    def duration_metrics_cannot_be_negative(cls, value: Decimal | None) -> Decimal | None:
        if value is not None and value < 0:
            raise ValueError("Observation duration metrics (in_alleys, rest, eat) cannot be negative")
        return value

    def compute_payload_hash(self, source_system: str, source_dataset_version: str) -> str:
        """Deterministic SHA-256 hash of the canonical observation payload."""
        canonical = {
            "source_system": source_system,
            "source_dataset_version": source_dataset_version,
            "source_cow_id": self.source_cow_id,
            "observation_date": str(self.observation_date),
            "observation_hour": self.observation_hour,
            "in_alleys": str(self.in_alleys) if self.in_alleys is not None else None,
            "rest": str(self.rest) if self.rest is not None else None,
            "eat": str(self.eat) if self.eat is not None else None,
            "activity_level": str(self.activity_level) if self.activity_level is not None else None,
        }
        encoded = json.dumps(canonical, sort_keys=True).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()


class ActivityObservationCreate(BaseModel):
    """Validated raw Dataset 4-compatible hourly observation payload with batch id."""

    model_config = ConfigDict(extra="forbid")

    ingestion_batch_id: int = Field(gt=0)
    source_system: SourceSystem
    source_dataset_version: DatasetVersion
    source_record_id: str | None = Field(default=None, max_length=255)
    source_cow_id: SourceCowId
    livestock_id: int | None = Field(default=None, gt=0)
    observation_date: date
    observation_hour: int = Field(ge=1, le=24)
    in_alleys: Decimal | None = None
    rest: Decimal | None = None
    eat: Decimal | None = None
    activity_level: Decimal | None = None
    quality_status: QualityStatus = "accepted"
    rejection_reason: str | None = Field(default=None, max_length=500)
    received_at: datetime | None = None
    source_timestamp: datetime | None = None
    schema_version: SchemaVersion
    raw_payload_hash: Annotated[str, StringConstraints(strip_whitespace=True, min_length=32, max_length=128)]

    @field_validator("observation_date")
    @classmethod
    def observation_date_cannot_be_in_future(cls, value: date) -> date:
        today_utc = datetime.now(timezone.utc).date()
        if value > today_utc:
            raise ValueError(f"Observation date {value} cannot be in the future (current date: {today_utc})")
        return value

    @field_validator("in_alleys", "rest", "eat", "activity_level")
    @classmethod
    def numeric_values_must_be_finite(cls, value: Decimal | None) -> Decimal | None:
        if value is not None and not value.is_finite():
            raise ValueError("Activity values must be finite decimals")
        return value

    @field_validator("in_alleys", "rest", "eat")
    @classmethod
    def duration_metrics_cannot_be_negative(cls, value: Decimal | None) -> Decimal | None:
        if value is not None and value < 0:
            raise ValueError("Observation duration metrics (in_alleys, rest, eat) cannot be negative")
        return value

    @model_validator(mode="after")
    def accepted_rows_require_all_activity_values(self) -> "ActivityObservationCreate":
        values = (self.in_alleys, self.rest, self.eat, self.activity_level)
        if self.quality_status == "accepted" and any(value is None for value in values):
            raise ValueError("Accepted observations require all four activity values")
        if self.quality_status != "accepted" and not self.rejection_reason:
            raise ValueError("Rejected or duplicate observations require a rejection reason")
        return self


class ActivityIngestRequest(BaseModel):
    """Batch ingestion request containing one or more hourly observations."""

    model_config = ConfigDict(extra="forbid")

    source_system: SourceSystem
    source_dataset_version: DatasetVersion
    source_doi: str | None = Field(default=None, max_length=255)
    source_file_reference: str | None = Field(default=None, max_length=500)
    source_file_hash: str | None = Field(default=None, min_length=32, max_length=128)
    ingestion_schema_version: SchemaVersion = "v1.0"
    observations: list[ActivityObservationItem] = Field(min_length=1, max_length=10000)


class ActivityIngestResponse(BaseModel):
    """Response returned upon completion of a batch ingestion operation."""

    model_config = ConfigDict(from_attributes=True)

    batch_id: int
    source_system: str
    source_dataset_version: str
    status: BatchStatus
    total_submitted: int
    accepted_count: int
    rejected_count: int
    duplicate_count: int
    error_count: int
    errors: list[dict[str, Any]] = []


class ActivityObservationResponse(BaseModel):
    """Response representing a stored hourly activity observation."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    ingestion_batch_id: int
    source_system: str
    source_dataset_version: str
    source_record_id: str | None
    source_cow_id: str
    livestock_id: int | None
    observation_date: date
    observation_hour: int
    in_alleys: Decimal | None
    rest: Decimal | None
    eat: Decimal | None
    activity_level: Decimal | None
    quality_status: str
    created_at: datetime


class ActivityBatchResponse(BaseModel):
    """Detailed summary of an activity ingestion batch."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    source_system: str
    source_dataset_version: str
    source_doi: str | None
    source_file_reference: str | None
    source_file_hash: str | None
    ingestion_schema_version: str
    status: str
    total_source_rows: int
    accepted_rows: int
    rejected_rows: int
    duplicate_rows: int
    error_rows: int
    validation_summary: dict[str, Any] | None
    created_at: datetime


class ActivityFeaturesResponse(BaseModel):
    """Assembled 24-feature vector and history metadata for a cow-day."""

    model_config = ConfigDict(extra="forbid")

    source_cow_id: str
    observation_date: date
    features: dict[str, float | None]
    observed_hours: int
    has_full_day: bool
    history_days_available: int
    has_sufficient_history: bool
    feature_count: int
    pipeline_version: str
    model_contract_version: str


class ActivityFeatureAssembleRequest(BaseModel):
    """Ad-hoc batch of hourly observations to assemble features without persistence."""

    model_config = ConfigDict(extra="forbid")

    target_cow_id: str | None = None
    target_date: date | None = None
    observations: list[ActivityObservationItem]


class ActivityFeaturePredictionResponse(BaseModel):
    """Health-risk prediction computed directly from assembled 24 activity features."""

    model_config = ConfigDict(extra="forbid")

    source_cow_id: str
    observation_date: date
    features: dict[str, float | None]
    observed_hours: int
    has_full_day: bool
    history_days_available: int
    has_sufficient_history: bool
    model_version: str
    prediction: int
    risk_probability: float
    risk_level: str
    target_definition: str
    is_diagnosis: bool = False
    interpretation: str
    recommendation: dict[str, Any] | None = None


class ActivityStoredPredictionRequest(BaseModel):
    """Request to assemble features from stored observations and run V1.0 prediction."""

    model_config = ConfigDict(extra="forbid")

    source_cow_id: SourceCowId
    target_date: date
    source_system: SourceSystem = "INRAE"
