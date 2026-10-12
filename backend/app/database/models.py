"""SQLAlchemy mappings for the 29 tables in the MySQL schema.

The mappings preserve production table and column names, data types, and enum values.
Tables without foreign keys in the supplied schema are mapped without invented constraints.
"""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    Boolean,
    BigInteger,
    CheckConstraint,
    Enum as SAEnum,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


def enum(*values: str) -> SAEnum:
    return SAEnum(*values, native_enum=True)


def created_column() -> Mapped[datetime]:
    return mapped_column(DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP"))


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    farm_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    username: Mapped[str] = mapped_column(String(60), nullable=False, unique=True)
    email: Mapped[str] = mapped_column(String(160), nullable=False, unique=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(enum("super_admin", "farm_admin", "veterinarian", "farm_worker", "researcher"), nullable=False, server_default="farm_worker", index=True)
    phone: Mapped[str | None] = mapped_column(String(30))
    avatar: Mapped[str | None] = mapped_column(String(255))
    otp_code: Mapped[str | None] = mapped_column(String(10))
    otp_expires: Mapped[datetime | None] = mapped_column(DateTime)
    otp_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="0")
    reset_token: Mapped[str | None] = mapped_column(String(128))
    reset_expires: Mapped[datetime | None] = mapped_column(DateTime)
    login_attempts: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    locked_until: Mapped[datetime | None] = mapped_column(DateTime)
    remember_token: Mapped[str | None] = mapped_column(String(128))
    last_login: Mapped[datetime | None] = mapped_column(DateTime)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="1", index=True)
    is_approved: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="0", index=True)
    is_suspended: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="0")
    suspension_reason: Mapped[str | None] = mapped_column(String(255))
    suspended_at: Mapped[datetime | None] = mapped_column(DateTime)
    approved_by: Mapped[int | None] = mapped_column(Integer)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime)
    department: Mapped[str | None] = mapped_column(String(80))
    employee_id: Mapped[str | None] = mapped_column(String(30), unique=True)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_column()
    updated_at: Mapped[datetime] = created_column()
    owned_farms: Mapped[list["Farm"]] = relationship(back_populates="owner", foreign_keys="Farm.owner_id")
    livestock: Mapped[list["Livestock"]] = relationship(back_populates="owner", foreign_keys="Livestock.owner_id")
    health_records: Mapped[list["HealthRecord"]] = relationship(back_populates="recorder")


class Farm(Base):
    __tablename__ = "farms"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True)
    farm_name: Mapped[str] = mapped_column(String(120), nullable=False)
    farm_code: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    address: Mapped[str | None] = mapped_column(Text)
    gps_lat: Mapped[Decimal | None] = mapped_column(Numeric(10, 7))
    gps_lng: Mapped[Decimal | None] = mapped_column(Numeric(10, 7))
    farm_size_ha: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    farm_type: Mapped[str] = mapped_column(enum("cattle", "pig", "poultry", "goat", "sheep", "mixed", "dairy", "research"), nullable=False, server_default="mixed")
    capacity_head: Mapped[int | None] = mapped_column(Integer)
    contact_phone: Mapped[str | None] = mapped_column(String(30))
    contact_email: Mapped[str | None] = mapped_column(String(160))
    license_no: Mapped[str | None] = mapped_column(String(60))
    established: Mapped[date | None] = mapped_column(Date)
    description: Mapped[str | None] = mapped_column(Text)
    photo_main: Mapped[str | None] = mapped_column(String(255))
    photos_gallery: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="1")
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_column()
    updated_at: Mapped[datetime] = created_column()
    owner: Mapped["User"] = relationship(back_populates="owned_farms", foreign_keys=[owner_id])
    livestock: Mapped[list["Livestock"]] = relationship(back_populates="farm")
    alerts: Mapped[list["Alert"]] = relationship(back_populates="farm")
    weather_data: Mapped[list["WeatherData"]] = relationship(back_populates="farm")


class Livestock(Base):
    __tablename__ = "livestock"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    farm_id: Mapped[int] = mapped_column(ForeignKey("farms.id", ondelete="RESTRICT"), nullable=False, index=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    animal_id: Mapped[str] = mapped_column(String(30), nullable=False, unique=True)
    rfid_number: Mapped[str | None] = mapped_column(String(60), unique=True)
    ear_tag: Mapped[str | None] = mapped_column(String(60))
    qr_code: Mapped[str | None] = mapped_column(String(120), unique=True)
    name: Mapped[str | None] = mapped_column(String(80))
    species: Mapped[str] = mapped_column(enum("cattle", "pig", "poultry", "goat", "sheep", "horse"), nullable=False, index=True)
    breed: Mapped[str] = mapped_column(String(80), nullable=False)
    sex: Mapped[str] = mapped_column(enum("male", "female"), nullable=False)
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    height_cm: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    body_color: Mapped[str | None] = mapped_column(String(60))
    health_status: Mapped[str] = mapped_column(enum("healthy", "sick", "recovering", "quarantine", "deceased"), nullable=False, server_default="healthy", index=True)
    risk_level: Mapped[str] = mapped_column(enum("low", "medium", "high", "critical"), nullable=False, server_default="low", index=True)
    risk_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2), server_default="0.00")
    pregnancy_status: Mapped[str] = mapped_column(enum("not_pregnant", "pregnant", "lactating", "unknown"), nullable=False, server_default="unknown")
    expected_delivery_date: Mapped[date | None] = mapped_column(Date)
    pregnancy_due: Mapped[date | None] = mapped_column(Date)
    dam_id: Mapped[int | None] = mapped_column(ForeignKey("livestock.id", ondelete="SET NULL"))
    sire_id: Mapped[int | None] = mapped_column(ForeignKey("livestock.id", ondelete="SET NULL"))
    purchase_date: Mapped[date | None] = mapped_column(Date)
    purchase_cost: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    purpose: Mapped[str | None] = mapped_column(String(60))
    source: Mapped[str | None] = mapped_column(String(120))
    photo: Mapped[str | None] = mapped_column(String(255))
    notes: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="1")
    created_at: Mapped[datetime] = created_column()
    updated_at: Mapped[datetime] = created_column()
    farm: Mapped["Farm"] = relationship(back_populates="livestock")
    owner: Mapped["User"] = relationship(back_populates="livestock", foreign_keys=[owner_id])
    dam: Mapped["Livestock | None"] = relationship(remote_side=[id], foreign_keys=[dam_id], back_populates="offspring_as_dam")
    sire: Mapped["Livestock | None"] = relationship(remote_side=[id], foreign_keys=[sire_id], back_populates="offspring_as_sire")
    offspring_as_dam: Mapped[list["Livestock"]] = relationship(back_populates="dam", foreign_keys=[dam_id])
    offspring_as_sire: Mapped[list["Livestock"]] = relationship(back_populates="sire", foreign_keys=[sire_id])
    health_records: Mapped[list["HealthRecord"]] = relationship(back_populates="livestock", cascade="all, delete-orphan")
    alerts: Mapped[list["Alert"]] = relationship(back_populates="livestock")
    activity_observations: Mapped[list["LivestockActivityObservation"]] = relationship(back_populates="livestock")


class HealthRecord(Base):
    __tablename__ = "health_records"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    livestock_id: Mapped[int] = mapped_column(ForeignKey("livestock.id", ondelete="CASCADE"), nullable=False, index=True)
    recorded_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    record_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    body_temp_c: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    heart_rate_bpm: Mapped[int | None] = mapped_column(SmallInteger)
    respiratory_rate: Mapped[int | None] = mapped_column(SmallInteger)
    weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    height_cm: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    body_condition: Mapped[int | None] = mapped_column(SmallInteger)
    appetite: Mapped[str | None] = mapped_column(enum("excellent", "good", "fair", "poor", "none"))
    water_intake_l: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    feed_intake_kg: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    milk_production_l: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    movement_score: Mapped[int | None] = mapped_column(SmallInteger)
    rest_time_h: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))
    rumination_min: Mapped[int | None] = mapped_column(SmallInteger)
    activity_level: Mapped[str | None] = mapped_column(enum("very_low", "low", "normal", "high", "very_high"))
    growth_rate_kg: Mapped[Decimal | None] = mapped_column(Numeric(6, 3))
    daily_health_score: Mapped[int | None] = mapped_column(SmallInteger)
    stress_level: Mapped[str | None] = mapped_column(enum("none", "low", "moderate", "high", "severe"), server_default="none")
    symptoms: Mapped[str | None] = mapped_column(Text)
    diagnosis: Mapped[str | None] = mapped_column(String(255))
    clinical_notes: Mapped[str | None] = mapped_column(Text)
    lab_results: Mapped[Any | None] = mapped_column(JSON)
    is_abnormal: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="0", index=True)
    created_at: Mapped[datetime] = created_column()
    livestock: Mapped["Livestock"] = relationship(back_populates="health_records")
    recorder: Mapped["User"] = relationship(back_populates="health_records")


class MedicalAttachment(Base):
    __tablename__ = "medical_attachments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    livestock_id: Mapped[int] = mapped_column(ForeignKey("livestock.id", ondelete="CASCADE"), nullable=False, index=True)
    health_record_id: Mapped[int | None] = mapped_column(ForeignKey("health_records.id", ondelete="SET NULL"), index=True)
    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    file_type: Mapped[str] = mapped_column(enum("image", "pdf", "lab_report", "xray", "ultrasound", "document", "other"), nullable=False, server_default="document")
    file_size_kb: Mapped[int | None] = mapped_column(Integer)
    description: Mapped[str | None] = mapped_column(Text)
    upload_date: Mapped[date] = mapped_column(Date, nullable=False)
    created_at: Mapped[datetime] = created_column()


class Disease(Base):
    __tablename__ = "diseases"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    code: Mapped[str | None] = mapped_column(String(30), unique=True)
    species_affected: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(enum("viral", "bacterial", "parasitic", "fungal", "metabolic", "other"), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    symptoms: Mapped[str | None] = mapped_column(Text)
    treatment: Mapped[str | None] = mapped_column(Text)
    prevention: Mapped[str | None] = mapped_column(Text)
    is_zoonotic: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="0")
    is_notifiable: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="0")
    created_at: Mapped[datetime] = created_column()


class DiseasePrediction(Base):
    __tablename__ = "disease_predictions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    livestock_id: Mapped[int] = mapped_column(ForeignKey("livestock.id", ondelete="CASCADE"), nullable=False, index=True)
    health_record_id: Mapped[int | None] = mapped_column(ForeignKey("health_records.id", ondelete="SET NULL"))
    disease_id: Mapped[int] = mapped_column(ForeignKey("diseases.id", ondelete="RESTRICT"), nullable=False, index=True)
    model_name: Mapped[str] = mapped_column(String(80), nullable=False)
    probability: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)
    confidence: Mapped[Decimal] = mapped_column(Numeric(5, 4), nullable=False)
    risk_level: Mapped[str] = mapped_column(enum("low", "medium", "high", "critical"), nullable=False)
    features_used: Mapped[Any | None] = mapped_column(JSON)
    explanation: Mapped[str | None] = mapped_column(Text)
    is_confirmed: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="0")
    prediction_date: Mapped[datetime] = created_column()


class RiskAssessment(Base):
    __tablename__ = "risk_assessments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    livestock_id: Mapped[int] = mapped_column(ForeignKey("livestock.id", ondelete="CASCADE"), nullable=False, index=True)
    health_record_id: Mapped[int | None] = mapped_column(ForeignKey("health_records.id", ondelete="SET NULL"))
    assessed_by: Mapped[str | None] = mapped_column(String(80))
    risk_level: Mapped[str] = mapped_column(enum("low", "medium", "high", "critical"), nullable=False, server_default="low", index=True)
    risk_score: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, server_default="0.00")
    previous_risk_level: Mapped[str | None] = mapped_column(enum("low", "medium", "high", "critical"))
    previous_risk_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    trend: Mapped[str] = mapped_column(enum("improving", "stable", "worsening"), nullable=False, server_default="stable")
    risk_percentage: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    contributing_factors: Mapped[Any | None] = mapped_column(JSON)
    explanation: Mapped[str | None] = mapped_column(Text)
    recommended_action: Mapped[str | None] = mapped_column(Text)
    is_auto: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="1")
    assessed_at: Mapped[datetime] = created_column()


class Vaccination(Base):
    __tablename__ = "vaccinations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    livestock_id: Mapped[int] = mapped_column(ForeignKey("livestock.id", ondelete="CASCADE"), nullable=False, index=True)
    administered_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    vaccine_name: Mapped[str] = mapped_column(String(120), nullable=False)
    vaccine_brand: Mapped[str | None] = mapped_column(String(120))
    disease_target: Mapped[str | None] = mapped_column(String(120))
    batch_number: Mapped[str | None] = mapped_column(String(60))
    dose_ml: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    route: Mapped[str | None] = mapped_column(enum("intramuscular", "subcutaneous", "intranasal", "oral", "intravenous"))
    date_given: Mapped[date] = mapped_column(Date, nullable=False)
    next_due_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(enum("scheduled", "completed", "missed", "overdue"), nullable=False, server_default="completed", index=True)
    site: Mapped[str | None] = mapped_column(String(80))
    reaction: Mapped[str | None] = mapped_column(Text)
    certificate_no: Mapped[str | None] = mapped_column(String(60))
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_column()


class Treatment(Base):
    __tablename__ = "treatments"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    livestock_id: Mapped[int] = mapped_column(ForeignKey("livestock.id", ondelete="CASCADE"), nullable=False, index=True)
    vet_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    diagnosis: Mapped[str] = mapped_column(Text, nullable=False)
    medication: Mapped[str] = mapped_column(String(200), nullable=False)
    dosage: Mapped[str] = mapped_column(String(120), nullable=False)
    route: Mapped[str | None] = mapped_column(String(60))
    frequency: Mapped[str | None] = mapped_column(String(80))
    duration_days: Mapped[int | None] = mapped_column(SmallInteger)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date | None] = mapped_column(Date)
    withdrawal_days: Mapped[int | None] = mapped_column(SmallInteger)
    status: Mapped[str] = mapped_column(enum("active", "completed", "discontinued"), nullable=False, server_default="active", index=True)
    recovery_score: Mapped[int | None] = mapped_column(SmallInteger)
    vet_notes: Mapped[str | None] = mapped_column(Text)
    follow_up_date: Mapped[date | None] = mapped_column(Date)
    cost: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    created_at: Mapped[datetime] = created_column()
    updated_at: Mapped[datetime] = created_column()


class Alert(Base):
    __tablename__ = "alerts"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    livestock_id: Mapped[int | None] = mapped_column(ForeignKey("livestock.id", ondelete="CASCADE"), index=True)
    farm_id: Mapped[int | None] = mapped_column(ForeignKey("farms.id", ondelete="CASCADE"), index=True)
    created_by: Mapped[int | None] = mapped_column(Integer)
    alert_type: Mapped[str] = mapped_column(enum("health", "disease", "health_risk", "high_risk", "vaccination_due", "treatment_reminder", "emergency", "system", "high_temperature", "missed_medication", "mortality"), nullable=False, server_default="health", index=True)
    severity: Mapped[str] = mapped_column(enum("info", "warning", "danger", "critical"), nullable=False, server_default="info", index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    action_url: Mapped[str | None] = mapped_column(String(255))
    is_read: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="0", index=True)
    read_by: Mapped[int | None] = mapped_column(Integer)
    read_at: Mapped[datetime | None] = mapped_column(DateTime)
    is_resolved: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="0")
    resolved_by: Mapped[int | None] = mapped_column(Integer)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = created_column()
    model_version: Mapped[str | None] = mapped_column(String(80), index=True)
    risk_probability: Mapped[Decimal | None] = mapped_column(Numeric(8, 7))
    risk_level: Mapped[str | None] = mapped_column(String(20), index=True)
    target_definition: Mapped[str | None] = mapped_column(Text)
    recommendation: Mapped[str | None] = mapped_column(Text)
    explanation: Mapped[str | None] = mapped_column(Text)
    diagnosis_disclaimer: Mapped[str | None] = mapped_column(Text)
    reference_date: Mapped[date | None] = mapped_column(Date, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, server_default="active", index=True)
    acknowledged_by: Mapped[int | None] = mapped_column(Integer)
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime)
    dismissed_by: Mapped[int | None] = mapped_column(Integer)
    dismissed_at: Mapped[datetime | None] = mapped_column(DateTime)
    recommendation_policy_version: Mapped[str | None] = mapped_column(String(40))
    livestock: Mapped["Livestock | None"] = relationship(back_populates="alerts")
    farm: Mapped["Farm | None"] = relationship(back_populates="alerts")


class ActivityIngestionBatch(Base):
    """Source-batch accounting for the future activity ingestion workflow."""

    __tablename__ = "activity_ingestion_batches"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
    source_system: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    source_dataset_version: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    source_doi: Mapped[str | None] = mapped_column(String(255))
    source_file_reference: Mapped[str | None] = mapped_column(String(500))
    source_file_hash: Mapped[str | None] = mapped_column(String(128))
    ingestion_schema_version: Mapped[str] = mapped_column(String(40), nullable=False)
    status: Mapped[str] = mapped_column(
        enum("pending", "processing", "completed", "failed", "cancelled"),
        nullable=False,
        server_default="pending",
        index=True,
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    total_source_rows: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    accepted_rows: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    rejected_rows: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    duplicate_rows: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    error_rows: Mapped[int] = mapped_column(Integer, nullable=False, server_default="0")
    validation_summary: Mapped[Any | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = created_column()
    observations: Mapped[list["LivestockActivityObservation"]] = relationship(back_populates="batch")
    __table_args__ = (
        CheckConstraint("total_source_rows >= 0", name="ck_activity_batch_total_rows_nonnegative"),
        CheckConstraint("accepted_rows >= 0", name="ck_activity_batch_accepted_rows_nonnegative"),
        CheckConstraint("rejected_rows >= 0", name="ck_activity_batch_rejected_rows_nonnegative"),
        CheckConstraint("duplicate_rows >= 0", name="ck_activity_batch_duplicate_rows_nonnegative"),
        CheckConstraint("error_rows >= 0", name="ck_activity_batch_error_rows_nonnegative"),
    )


class LivestockActivityObservation(Base):
    """Provenance-preserving raw hourly activity observation."""

    __tablename__ = "livestock_activity_observations"

    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
    ingestion_batch_id: Mapped[int] = mapped_column(
        ForeignKey("activity_ingestion_batches.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    source_system: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    source_dataset_version: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    source_record_id: Mapped[str | None] = mapped_column(String(255))
    source_cow_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    livestock_id: Mapped[int | None] = mapped_column(ForeignKey("livestock.id", ondelete="SET NULL"), index=True)
    observation_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    observation_hour: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    in_alleys: Mapped[Decimal | None] = mapped_column(Numeric(24, 12))
    rest: Mapped[Decimal | None] = mapped_column(Numeric(24, 12))
    eat: Mapped[Decimal | None] = mapped_column(Numeric(24, 12))
    activity_level: Mapped[Decimal | None] = mapped_column(Numeric(24, 12))
    quality_status: Mapped[str] = mapped_column(
        enum("accepted", "rejected", "duplicate_identical", "duplicate_conflicting"),
        nullable=False,
        server_default="accepted",
        index=True,
    )
    rejection_reason: Mapped[str | None] = mapped_column(String(500))
    received_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, server_default=text("CURRENT_TIMESTAMP"))
    source_timestamp: Mapped[datetime | None] = mapped_column(DateTime)
    schema_version: Mapped[str] = mapped_column(String(40), nullable=False, server_default="1.0")
    raw_payload_hash: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    created_at: Mapped[datetime] = created_column()
    updated_at: Mapped[datetime] = created_column()
    batch: Mapped["ActivityIngestionBatch"] = relationship(back_populates="observations")
    livestock: Mapped["Livestock | None"] = relationship()
    __table_args__ = (
        CheckConstraint("observation_hour BETWEEN 1 AND 24", name="ck_activity_observation_hour_1_24"),
        UniqueConstraint(
            "source_system",
            "source_dataset_version",
            "source_cow_id",
            "observation_date",
            "observation_hour",
            "raw_payload_hash",
            name="uq_activity_logical_observation_payload",
        ),
        Index(
            "ix_activity_observation_animal_date",
            "source_system",
            "source_dataset_version",
            "source_cow_id",
            "observation_date",
        ),
        Index("ix_activity_observation_batch_hash", "ingestion_batch_id", "raw_payload_hash"),
    )


class MlModel(Base):
    __tablename__ = "ml_models"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    model_name: Mapped[str] = mapped_column(String(120), nullable=False)
    algorithm: Mapped[str] = mapped_column(enum("random_forest", "decision_tree", "svm", "logistic_regression", "gradient_boosting", "xgboost", "neural_network"), nullable=False, index=True)
    target: Mapped[str] = mapped_column(enum("risk_level", "disease", "health_status"), nullable=False)
    species_scope: Mapped[str | None] = mapped_column(String(60))
    accuracy: Mapped[Decimal | None] = mapped_column(Numeric(7, 4))
    precision_score: Mapped[Decimal | None] = mapped_column(Numeric(7, 4))
    recall_score: Mapped[Decimal | None] = mapped_column(Numeric(7, 4))
    f1_score: Mapped[Decimal | None] = mapped_column(Numeric(7, 4))
    auc_roc: Mapped[Decimal | None] = mapped_column(Numeric(7, 4))
    training_samples: Mapped[int | None] = mapped_column(Integer)
    test_samples: Mapped[int | None] = mapped_column(Integer)
    features: Mapped[Any | None] = mapped_column(JSON)
    hyperparameters: Mapped[Any | None] = mapped_column(JSON)
    confusion_matrix: Mapped[Any | None] = mapped_column(JSON)
    model_file: Mapped[str | None] = mapped_column(String(255))
    version: Mapped[str] = mapped_column(String(20), nullable=False, server_default="1.0.0")
    status: Mapped[str] = mapped_column(enum("training", "ready", "deployed", "archived"), nullable=False, server_default="ready", index=True)
    trained_by: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    trained_at: Mapped[datetime | None] = mapped_column(DateTime)
    deployed_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = created_column()


class ActivityLog(Base):
    __tablename__ = "activity_logs"
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
    user_id: Mapped[int | None] = mapped_column(Integer, index=True)
    action: Mapped[str] = mapped_column(String(200), nullable=False)
    entity_type: Mapped[str | None] = mapped_column(String(80))
    entity_id: Mapped[int | None] = mapped_column(Integer)
    old_values: Mapped[Any | None] = mapped_column(JSON)
    new_values: Mapped[Any | None] = mapped_column(JSON)
    ip_address: Mapped[str | None] = mapped_column(String(45))
    user_agent: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = created_column()
    __table_args__ = (Index("idx_activity_entity", "entity_type", "entity_id"),)


class LoginHistory(Base):
    __tablename__ = "login_history"
    id: Mapped[int] = mapped_column(BigInteger().with_variant(Integer, "sqlite"), primary_key=True)
    user_id: Mapped[int | None] = mapped_column(Integer, index=True)
    username: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(enum("success", "failed", "locked"), nullable=False, server_default="success", index=True)
    ip_address: Mapped[str | None] = mapped_column(String(45), index=True)
    user_agent: Mapped[str | None] = mapped_column(String(255))
    browser: Mapped[str | None] = mapped_column(String(80))
    os: Mapped[str | None] = mapped_column(String(80))
    device: Mapped[str] = mapped_column(enum("desktop", "mobile", "tablet", "bot", "unknown"), server_default="unknown")
    failure_reason: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = created_column()


class Permission(Base):
    __tablename__ = "permissions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    role: Mapped[str] = mapped_column(enum("super_admin", "farm_admin", "veterinarian", "farm_worker", "researcher"), nullable=False)
    module: Mapped[str] = mapped_column(String(60), nullable=False)
    can_view: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="0")
    can_create: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="0")
    can_edit: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="0")
    can_delete: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="0")
    __table_args__ = (Index("uq_role_module", "role", "module", unique=True),)


class ProductionRecord(Base):
    __tablename__ = "production_records"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    livestock_id: Mapped[int] = mapped_column(ForeignKey("livestock.id", ondelete="CASCADE"), nullable=False, index=True)
    recorded_by: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"), nullable=False)
    record_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    milk_yield_l: Mapped[Decimal | None] = mapped_column(Numeric(8, 3))
    egg_count: Mapped[int | None] = mapped_column(SmallInteger)
    wool_kg: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    weight_gain_kg: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    feed_consumed_kg: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_column()


class WeatherData(Base):
    __tablename__ = "weather_data"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    farm_id: Mapped[int] = mapped_column(ForeignKey("farms.id", ondelete="CASCADE"), nullable=False, index=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    temp_c: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    humidity_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    rainfall_mm: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    wind_speed_kmh: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    heat_index: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    weather_condition: Mapped[str | None] = mapped_column(String(60))
    farm: Mapped["Farm"] = relationship(back_populates="weather_data")


class ApiKey(Base):
    __tablename__ = "api_keys"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    api_key: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    permissions: Mapped[str] = mapped_column(String(255), server_default="read_only")
    rate_limit: Mapped[int] = mapped_column(Integer, server_default="1000")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="1")
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = created_column()


class SystemSetting(Base):
    __tablename__ = "system_settings"
    setting_key: Mapped[str] = mapped_column(String(100), primary_key=True)
    setting_value: Mapped[str | None] = mapped_column(Text)
    setting_group: Mapped[str] = mapped_column(String(50), nullable=False, server_default="system")
    updated_at: Mapped[datetime] = created_column()


class BreedingRecord(Base):
    __tablename__ = "breeding_records"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    farm_id: Mapped[int] = mapped_column(Integer, nullable=False)
    dam_id: Mapped[int] = mapped_column(Integer, nullable=False)
    sire_id: Mapped[int | None] = mapped_column(Integer)
    mating_type: Mapped[str] = mapped_column(enum("natural", "artificial_insemination"), server_default="natural")
    mating_date: Mapped[date] = mapped_column(Date, nullable=False)
    gestation_days: Mapped[int] = mapped_column(SmallInteger, server_default="283")
    expected_delivery_date: Mapped[date] = mapped_column(Date, nullable=False)
    actual_delivery_date: Mapped[date | None] = mapped_column(Date)
    pregnancy_check_date: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(enum("pending", "confirmed_pregnant", "delivered", "failed", "aborted"), server_default="pending")
    notes: Mapped[str | None] = mapped_column(Text)
    vet_id: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = created_column()


class BirthRecord(Base):
    __tablename__ = "birth_records"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    breeding_record_id: Mapped[int | None] = mapped_column(Integer)
    dam_id: Mapped[int] = mapped_column(Integer, nullable=False)
    birth_date: Mapped[date] = mapped_column(Date, nullable=False)
    total_born: Mapped[int] = mapped_column(SmallInteger, server_default="1")
    born_alive: Mapped[int] = mapped_column(SmallInteger, server_default="1")
    stillborn: Mapped[int] = mapped_column(SmallInteger, server_default="0")
    birth_type: Mapped[str] = mapped_column(enum("single", "twin", "triplet", "litter"), server_default="single")
    delivery_ease: Mapped[str] = mapped_column(enum("easy", "assisted", "dystocia", "c_section"), server_default="easy")
    vet_id: Mapped[int | None] = mapped_column(Integer)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_column()


class FeedType(Base):
    __tablename__ = "feed_types"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    farm_id: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(enum("roughage", "concentrate", "supplement", "mineral", "silage", "hay", "grain", "mixed"), nullable=False, server_default="concentrate")
    species: Mapped[str | None] = mapped_column(String(120))
    protein_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    energy_mj: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    unit: Mapped[str] = mapped_column(enum("kg", "g", "L", "bag"), nullable=False, server_default="kg")
    cost_per_unit: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, server_default="0.00")
    notes: Mapped[str | None] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="1")
    created_at: Mapped[datetime] = created_column()


class FeedSchedule(Base):
    __tablename__ = "feed_schedules"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    farm_id: Mapped[int] = mapped_column(Integer, nullable=False)
    livestock_id: Mapped[int | None] = mapped_column(Integer)
    feed_type_id: Mapped[int] = mapped_column(Integer, nullable=False)
    species_target: Mapped[str | None] = mapped_column(String(60))
    morning_kg: Mapped[Decimal | None] = mapped_column(Numeric(8, 3))
    midday_kg: Mapped[Decimal | None] = mapped_column(Numeric(8, 3))
    evening_kg: Mapped[Decimal | None] = mapped_column(Numeric(8, 3))
    daily_total_kg: Mapped[Decimal | None] = mapped_column(Numeric(8, 3))
    frequency: Mapped[str | None] = mapped_column(String(80))
    valid_from: Mapped[date] = mapped_column(Date, nullable=False)
    valid_to: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = created_column()


class FeedConsumption(Base):
    __tablename__ = "feed_consumption"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    livestock_id: Mapped[int] = mapped_column(Integer, nullable=False)
    feed_type_id: Mapped[int] = mapped_column(Integer, nullable=False)
    recorded_by: Mapped[int] = mapped_column(Integer, nullable=False)
    record_date: Mapped[date] = mapped_column(Date, nullable=False)
    quantity_kg: Mapped[Decimal] = mapped_column(Numeric(8, 3), nullable=False)
    refused_kg: Mapped[Decimal] = mapped_column(Numeric(8, 3), server_default="0.000")
    consumed_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    meal_time: Mapped[str] = mapped_column(enum("morning", "midday", "evening", "ad_libitum"), nullable=False, server_default="morning")
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_column()


class WaterIntake(Base):
    __tablename__ = "water_intake"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    livestock_id: Mapped[int] = mapped_column(Integer, nullable=False)
    recorded_by: Mapped[int] = mapped_column(Integer, nullable=False)
    record_date: Mapped[date] = mapped_column(Date, nullable=False)
    volume_l: Mapped[Decimal] = mapped_column(Numeric(6, 2), nullable=False)
    source: Mapped[str | None] = mapped_column(String(80))
    quality: Mapped[str] = mapped_column(enum("excellent", "good", "fair", "poor"), server_default="good")
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_column()


class GrowthRecord(Base):
    __tablename__ = "growth_records"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    livestock_id: Mapped[int] = mapped_column(Integer, nullable=False)
    recorded_by: Mapped[int] = mapped_column(Integer, nullable=False)
    record_date: Mapped[date] = mapped_column(Date, nullable=False)
    weight_kg: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    height_cm: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
    body_condition: Mapped[int | None] = mapped_column(SmallInteger)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_column()


class VetExamination(Base):
    __tablename__ = "vet_examinations"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    livestock_id: Mapped[int] = mapped_column(Integer, nullable=False)
    vet_id: Mapped[int] = mapped_column(Integer, nullable=False)
    exam_date: Mapped[date] = mapped_column(Date, nullable=False)
    body_temp_c: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    heart_rate_bpm: Mapped[int | None] = mapped_column(SmallInteger)
    respiratory_rate: Mapped[int | None] = mapped_column(SmallInteger)
    mucous_membranes: Mapped[str | None] = mapped_column(String(60))
    lymph_nodes: Mapped[str | None] = mapped_column(String(60))
    rumen_motility: Mapped[str | None] = mapped_column(String(60))
    hydration_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    body_systems_notes: Mapped[str | None] = mapped_column(Text)
    primary_diagnosis: Mapped[str | None] = mapped_column(String(255))
    clinical_findings: Mapped[str | None] = mapped_column(Text)
    recommendation: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_column()


class VetReferral(Base):
    __tablename__ = "vet_referrals"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    livestock_id: Mapped[int] = mapped_column(Integer, nullable=False)
    referring_vet_id: Mapped[int] = mapped_column(Integer, nullable=False)
    referral_facility: Mapped[str] = mapped_column(String(120), nullable=False)
    specialist_name: Mapped[str | None] = mapped_column(String(100))
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    priority: Mapped[str] = mapped_column(enum("routine", "urgent", "emergency"), server_default="routine")
    status: Mapped[str] = mapped_column(enum("pending", "accepted", "completed", "cancelled"), server_default="pending")
    notes: Mapped[str | None] = mapped_column(Text)
    outcome: Mapped[str | None] = mapped_column(Text)
    referral_date: Mapped[date] = mapped_column(Date, nullable=False)
    created_at: Mapped[datetime] = created_column()


class LabResult(Base):
    __tablename__ = "lab_results"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    livestock_id: Mapped[int] = mapped_column(Integer, nullable=False)
    vet_id: Mapped[int] = mapped_column(Integer, nullable=False)
    test_type: Mapped[str] = mapped_column(String(80), nullable=False)
    test_name: Mapped[str] = mapped_column(String(120), nullable=False)
    sample_type: Mapped[str | None] = mapped_column(String(60))
    sample_date: Mapped[date] = mapped_column(Date, nullable=False)
    result_date: Mapped[date | None] = mapped_column(Date)
    results_data: Mapped[Any | None] = mapped_column(JSON)
    interpretation: Mapped[str | None] = mapped_column(Text)
    lab_name: Mapped[str | None] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(enum("pending", "in_progress", "completed", "cancelled"), server_default="completed")
    created_at: Mapped[datetime] = created_column()

