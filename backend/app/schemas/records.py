"""Pydantic schemas for health records and animal historical data."""

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class HealthRecordCreate(BaseModel):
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


class HealthRecordUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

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
    is_abnormal: bool | None = None


class HealthRecordResponse(BaseModel):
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


class DiseaseResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    code: str
    species_affected: str
    category: str
    description: str | None = None
    symptoms: str | None = None
    treatment_protocol: str | None = None
    vaccine_available: bool = False
    is_zoonotic: bool = False
    is_notifiable: bool = False


class TreatmentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    vet_id: int | None = Field(default=None, gt=0)
    diagnosis: str = Field(min_length=1)
    treatment_plan: str | None = None
    medication: str | None = None
    dosage: str | None = None
    route: str | None = None
    frequency: str | None = None
    duration_days: int | None = Field(default=None, ge=1)
    start_date: date
    end_date: date | None = None
    withdrawal_period_milk_days: int | None = Field(default=0, ge=0)
    withdrawal_period_meat_days: int | None = Field(default=0, ge=0)
    status: str = "ongoing"
    cost: Decimal | None = None
    notes: str | None = None


class TreatmentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    livestock_id: int
    vet_id: int
    diagnosis: str
    treatment_plan: str | None = None
    medication: str | None = None
    dosage: str | None = None
    route: str | None = None
    frequency: str | None = None
    duration_days: int | None = None
    start_date: date
    end_date: date | None = None
    withdrawal_period_milk_days: int | None = 0
    withdrawal_period_meat_days: int | None = 0
    status: str
    cost: Decimal | None = None
    notes: str | None = None
    created_at: datetime


class VaccinationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    administered_by: int | None = Field(default=None, gt=0)
    vaccine_name: str = Field(min_length=1)
    batch_number: str | None = None
    dosage: str | None = None
    route: str | None = None
    date_given: date
    next_due_date: date | None = None
    status: str = "completed"
    adverse_reaction: bool = False
    reaction_details: str | None = None
    cost: Decimal | None = None


class VaccinationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    livestock_id: int
    administered_by: int
    vaccine_name: str
    batch_number: str | None = None
    dosage: str | None = None
    route: str | None = None
    date_given: date
    next_due_date: date | None = None
    status: str
    adverse_reaction: bool = False
    reaction_details: str | None = None
    cost: Decimal | None = None
    created_at: datetime


class VetExaminationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    vet_id: int | None = Field(default=None, gt=0)
    exam_date: date
    exam_type: str = "routine"
    body_temp_c: Decimal | None = None
    heart_rate_bpm: int | None = None
    respiratory_rate: int | None = None
    body_condition_score: Decimal | None = None
    primary_diagnosis: str | None = None
    differential_diagnosis: str | None = None
    treatment_plan: str | None = None
    recommendations: str | None = None
    lab_samples_taken: bool = False
    follow_up_required: bool = False
    follow_up_date: date | None = None
    fee: Decimal | None = None


class VetExaminationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    livestock_id: int
    vet_id: int
    exam_date: date
    exam_type: str = "routine"
    body_temp_c: Decimal | None = None
    heart_rate_bpm: int | None = None
    respiratory_rate: int | None = None
    body_condition_score: Decimal | None = None
    primary_diagnosis: str | None = None
    differential_diagnosis: str | None = None
    treatment_plan: str | None = None
    recommendations: str | None = None
    lab_samples_taken: bool = False
    follow_up_required: bool = False
    follow_up_date: date | None = None
    fee: Decimal | None = None
    created_at: datetime


class GrowthRecordCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recorded_by: int | None = Field(default=None, gt=0)
    record_date: date
    weight_kg: Decimal = Field(ge=0)
    height_cm: Decimal | None = Field(default=None, ge=0)
    chest_girth_cm: Decimal | None = Field(default=None, ge=0)
    body_length_cm: Decimal | None = Field(default=None, ge=0)
    body_condition: int | None = Field(default=None, ge=1, le=5)
    average_daily_gain_kg: Decimal | None = None
    notes: str | None = None


class GrowthRecordResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    livestock_id: int
    recorded_by: int
    record_date: date
    weight_kg: Decimal
    height_cm: Decimal | None = None
    chest_girth_cm: Decimal | None = None
    body_length_cm: Decimal | None = None
    body_condition: int | None = None
    average_daily_gain_kg: Decimal | None = None
    notes: str | None = None
    created_at: datetime


class FeedConsumptionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recorded_by: int | None = Field(default=None, gt=0)
    record_date: date
    feed_type_id: int | None = Field(default=None, gt=0)
    quantity_kg: Decimal = Field(ge=0)
    cost: Decimal | None = None
    feeding_time: datetime | None = None
    refusal_kg: Decimal | None = Field(default=None, ge=0)
    notes: str | None = None


class FeedConsumptionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    livestock_id: int
    recorded_by: int
    record_date: date
    feed_type_id: int | None = None
    quantity_kg: Decimal
    cost: Decimal | None = None
    feeding_time: datetime | None = None
    refusal_kg: Decimal | None = None
    notes: str | None = None
    created_at: datetime


class BreedingRecordCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    sire_id: int | None = Field(default=None, gt=0)
    breeding_method: str = "natural"
    mating_date: date
    expected_delivery_date: date | None = None
    actual_delivery_date: date | None = None
    outcome: str = "pending"
    offspring_count: int = Field(default=0, ge=0)
    veterinarian_notes: str | None = None


class BreedingRecordResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    farm_id: int
    dam_id: int
    sire_id: int | None = None
    breeding_method: str = "natural"
    mating_date: date
    expected_delivery_date: date | None = None
    actual_delivery_date: date | None = None
    outcome: str = "pending"
    offspring_count: int = 0
    veterinarian_notes: str | None = None
    created_at: datetime


class ProductionRecordCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recorded_by: int | None = Field(default=None, gt=0)
    record_date: date
    production_type: str = "milk"
    quantity: Decimal | None = Field(default=None, ge=0)
    milk_yield_l: Decimal | None = Field(default=None, ge=0)
    egg_count: int | None = Field(default=None, ge=0)
    wool_kg: Decimal | None = Field(default=None, ge=0)
    weight_gain_kg: Decimal | None = None
    feed_consumed_kg: Decimal | None = None
    unit: str = "liters"
    quality_grade: str | None = None
    revenue: Decimal | None = None
    notes: str | None = None


class ProductionRecordResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    livestock_id: int
    recorded_by: int
    record_date: date
    production_type: str = "milk"
    quantity: Decimal | None = None
    milk_yield_l: Decimal | None = None
    egg_count: int | None = None
    wool_kg: Decimal | None = None
    weight_gain_kg: Decimal | None = None
    feed_consumed_kg: Decimal | None = None
    unit: str = "liters"
    quality_grade: str | None = None
    revenue: Decimal | None = None
    notes: str | None = None
    created_at: datetime
