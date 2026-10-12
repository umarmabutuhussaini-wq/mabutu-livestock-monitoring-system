"""Authenticated health and livestock-record endpoints."""

from datetime import date, datetime, timezone
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_permission
from app.api.record_helpers import get_visible_animal, validate_related_user, validate_same_farm
from app.database.models import (
    Alert, BreedingRecord, Disease, DiseasePrediction, FeedConsumption, GrowthRecord,
    HealthRecord, Livestock, ProductionRecord, Treatment, User, Vaccination,
    VetExamination,
)
from app.database.session import get_db
from app.schemas.records import (
    BreedingRecordCreate, BreedingRecordResponse, DiseaseResponse, FeedConsumptionCreate,
    FeedConsumptionResponse, GrowthRecordCreate, GrowthRecordResponse, HealthRecordCreate,
    HealthRecordResponse, HealthRecordUpdate, ProductionRecordCreate, ProductionRecordResponse,
    TreatmentCreate, TreatmentResponse, VaccinationCreate, VaccinationResponse,
    VetExaminationCreate, VetExaminationResponse,
)

router = APIRouter(prefix="/animals", tags=["health-and-records"])


def _visible(db: Session, livestock_id: int | str, current_user: User) -> Livestock:
    return get_visible_animal(db, livestock_id, current_user)


def _records_for_animal(db: Session, model, livestock_id: int, current_user: User, order_column):
    _visible(db, livestock_id, current_user)
    return list(db.scalars(select(model).where(model.livestock_id == livestock_id).order_by(order_column.desc())))


def _commit(db: Session, record):
    try:
        db.add(record)
        db.commit()
        db.refresh(record)
        return record
    except Exception:
        db.rollback()
        raise


@router.get("/{livestock_id}/health-records", response_model=list[HealthRecordResponse], summary="List animal health records")
def list_health_records(
    livestock_id: int,
    current_user: User = Depends(require_permission("health", "can_view")),
    db: Session = Depends(get_db),
):
    return _records_for_animal(db, HealthRecord, livestock_id, current_user, HealthRecord.record_date)


@router.post("/{livestock_id}/health-records", response_model=HealthRecordResponse, status_code=201, summary="Create animal health record")
def create_health_record(
    livestock_id: int,
    payload: HealthRecordCreate,
    current_user: User = Depends(require_permission("health", "can_create")),
    db: Session = Depends(get_db),
):
    _visible(db, livestock_id, current_user)
    data = payload.model_dump()
    treatment_notes = data.pop("treatment_notes", None)
    if treatment_notes:
        data["clinical_notes"] = f"{data.get('clinical_notes') or ''}\nTreatment notes: {treatment_notes}".strip()
    record = HealthRecord(livestock_id=livestock_id, recorded_by=current_user.id, **data)
    return _commit(db, record)


@router.patch("/{livestock_id}/health-records/{record_id}", response_model=HealthRecordResponse, summary="Update animal health record")
def update_health_record(
    livestock_id: int,
    record_id: int,
    payload: HealthRecordUpdate,
    current_user: User = Depends(require_permission("health", "can_edit")),
    db: Session = Depends(get_db),
):
    _visible(db, livestock_id, current_user)
    record = db.scalar(select(HealthRecord).where(HealthRecord.id == record_id, HealthRecord.livestock_id == livestock_id))
    if record is None:
        raise HTTPException(status_code=404, detail="Health record not found")
    data = payload.model_dump(exclude_unset=True)
    treatment_notes = data.pop("treatment_notes", None)
    if treatment_notes:
        data["clinical_notes"] = f"{data.get('clinical_notes') or record.clinical_notes or ''}\nTreatment notes: {treatment_notes}".strip()
    for field, value in data.items():
        setattr(record, field, value)
    return _commit(db, record)


@router.get("/{livestock_id}/history", response_model=list[HealthRecordResponse], summary="Get physiological history")
def health_history(
    livestock_id: int,
    limit: int = Query(default=30, ge=1, le=365),
    current_user: User = Depends(require_permission("health", "can_view")),
    db: Session = Depends(get_db),
):
    _visible(db, livestock_id, current_user)
    return list(db.scalars(select(HealthRecord).where(HealthRecord.livestock_id == livestock_id).order_by(HealthRecord.record_date.asc()).limit(limit)))


@router.get("/{livestock_id}/diseases", response_model=list[dict], summary="List animal disease history")
def animal_disease_history(
    livestock_id: int,
    current_user: User = Depends(require_permission("disease", "can_view")),
    db: Session = Depends(get_db),
):
    _visible(db, livestock_id, current_user)
    rows = db.execute(
        select(DiseasePrediction, Disease)
        .join(Disease, Disease.id == DiseasePrediction.disease_id)
        .where(DiseasePrediction.livestock_id == livestock_id)
        .order_by(DiseasePrediction.prediction_date.desc())
    ).all()
    return [
        {
            "prediction_id": prediction.id,
            "disease": DiseaseResponse.model_validate(disease).model_dump(mode="json"),
            "model_name": prediction.model_name,
            "probability": prediction.probability,
            "confidence": prediction.confidence,
            "risk_level": prediction.risk_level,
            "explanation": prediction.explanation,
            "prediction_date": prediction.prediction_date,
        }
        for prediction, disease in rows
    ]


@router.get("/disease-catalog", response_model=list[DiseaseResponse], summary="List disease catalog")
def disease_catalog(
    current_user: User = Depends(require_permission("disease", "can_view")),
    db: Session = Depends(get_db),
):
    return list(db.scalars(select(Disease).order_by(Disease.name)))


@router.get("/{livestock_id}/treatments", response_model=list[TreatmentResponse], summary="List animal treatments")
def list_treatments(
    livestock_id: int,
    current_user: User = Depends(require_permission("treatment", "can_view")),
    db: Session = Depends(get_db),
):
    return _records_for_animal(db, Treatment, livestock_id, current_user, Treatment.start_date)


@router.post("/{livestock_id}/treatments", response_model=TreatmentResponse, status_code=201, summary="Create animal treatment")
def create_treatment(
    livestock_id: int,
    payload: TreatmentCreate,
    current_user: User = Depends(require_permission("treatment", "can_create")),
    db: Session = Depends(get_db),
):
    animal = _visible(db, livestock_id, current_user)
    vet_id = validate_related_user(db, payload.vet_id, current_user.id)
    data = payload.model_dump(exclude={"vet_id"})
    treatment_plan = data.pop("treatment_plan", None)
    notes = data.pop("notes", None)
    milk_w = data.pop("withdrawal_period_milk_days", 0) or 0
    meat_w = data.pop("withdrawal_period_meat_days", 0) or 0
    data["withdrawal_days"] = max(milk_w, meat_w)
    if data.get("status") == "ongoing":
        data["status"] = "active"
    note_parts = [p for p in [treatment_plan, notes] if p]
    if note_parts:
        data["vet_notes"] = f"{data.get('vet_notes') or ''}\n{' ; '.join(note_parts)}".strip()
    record = Treatment(livestock_id=animal.id, vet_id=vet_id, **data)
    return _commit(db, record)


@router.get("/{livestock_id}/vaccinations", response_model=list[VaccinationResponse], summary="List animal vaccinations")
def list_vaccinations(
    livestock_id: int,
    current_user: User = Depends(require_permission("vaccination", "can_view")),
    db: Session = Depends(get_db),
):
    return _records_for_animal(db, Vaccination, livestock_id, current_user, Vaccination.date_given)


@router.post("/{livestock_id}/vaccinations", response_model=VaccinationResponse, status_code=201, summary="Create animal vaccination")
def create_vaccination(
    livestock_id: int,
    payload: VaccinationCreate,
    current_user: User = Depends(require_permission("vaccination", "can_create")),
    db: Session = Depends(get_db),
):
    animal = _visible(db, livestock_id, current_user)
    administered_by = validate_related_user(db, payload.administered_by, current_user.id)
    data = payload.model_dump(exclude={"administered_by"})
    dosage = data.pop("dosage", None)
    if dosage is not None and "dose_ml" not in data:
        import re
        match = re.search(r"(\d+(\.\d+)?)", str(dosage))
        if match:
            data["dose_ml"] = float(match.group(1))
        else:
            data["notes"] = f"{data.get('notes') or ''}\nDosage: {dosage}".strip()
    adverse = data.pop("adverse_reaction", None)
    reaction_details = data.pop("reaction_details", None)
    if reaction_details or adverse:
        data["reaction"] = reaction_details or ("Adverse reaction observed" if adverse else None)
    cost = data.pop("cost", None)
    if cost is not None:
        data["notes"] = f"{data.get('notes') or ''}\nCost: {cost}".strip()
    record = Vaccination(livestock_id=animal.id, administered_by=administered_by, **data)
    return _commit(db, record)


@router.get("/{livestock_id}/veterinary-examinations", response_model=list[VetExaminationResponse], summary="List veterinary examinations")
def list_veterinary_examinations(
    livestock_id: int,
    current_user: User = Depends(require_permission("health", "can_view")),
    db: Session = Depends(get_db),
):
    return _records_for_animal(db, VetExamination, livestock_id, current_user, VetExamination.exam_date)


@router.post("/{livestock_id}/veterinary-examinations", response_model=VetExaminationResponse, status_code=201, summary="Create veterinary examination")
def create_veterinary_examination(
    livestock_id: int,
    payload: VetExaminationCreate,
    current_user: User = Depends(require_permission("health", "can_create")),
    db: Session = Depends(get_db),
):
    animal = _visible(db, livestock_id, current_user)
    vet_id = validate_related_user(db, payload.vet_id, current_user.id)
    data = payload.model_dump(exclude={"vet_id"})
    recommendation = data.pop("recommendations", None)
    if recommendation and "recommendation" not in data:
        data["recommendation"] = recommendation
    extras = []
    for k in ["exam_type", "body_condition_score", "differential_diagnosis", "treatment_plan", "fee", "lab_samples_taken", "follow_up_required", "follow_up_date"]:
        v = data.pop(k, None)
        if v not in (None, False, ""):
            extras.append(f"{k}: {v}")
    if extras:
        data["clinical_findings"] = f"{data.get('clinical_findings') or ''}\n{'; '.join(extras)}".strip()
    record = VetExamination(livestock_id=animal.id, vet_id=vet_id, **data)
    return _commit(db, record)


@router.get("/{livestock_id}/growth-records", response_model=list[GrowthRecordResponse], summary="List growth records")
def list_growth_records(
    livestock_id: int,
    current_user: User = Depends(require_permission("health", "can_view")),
    db: Session = Depends(get_db),
):
    return _records_for_animal(db, GrowthRecord, livestock_id, current_user, GrowthRecord.record_date)


@router.post("/{livestock_id}/growth-records", response_model=GrowthRecordResponse, status_code=201, summary="Create growth record")
def create_growth_record(
    livestock_id: int,
    payload: GrowthRecordCreate,
    current_user: User = Depends(require_permission("health", "can_create")),
    db: Session = Depends(get_db),
):
    animal = _visible(db, livestock_id, current_user)
    recorded_by = validate_related_user(db, payload.recorded_by, current_user.id)
    data = payload.model_dump(exclude={"recorded_by"})
    extra_parts = []
    for k in ["chest_girth_cm", "body_length_cm", "average_daily_gain_kg"]:
        v = data.pop(k, None)
        if v is not None:
            extra_parts.append(f"{k}: {v}")
    if extra_parts:
        data["notes"] = f"{data.get('notes') or ''}\nMeasurements: {', '.join(extra_parts)}".strip()
    record = GrowthRecord(livestock_id=animal.id, recorded_by=recorded_by, **data)
    return _commit(db, record)


@router.get("/{livestock_id}/feed-consumption", response_model=list[FeedConsumptionResponse], summary="List feed consumption records")
def list_feed_consumption(
    livestock_id: int,
    current_user: User = Depends(require_permission("health", "can_view")),
    db: Session = Depends(get_db),
):
    return _records_for_animal(db, FeedConsumption, livestock_id, current_user, FeedConsumption.record_date)


@router.post("/{livestock_id}/feed-consumption", response_model=FeedConsumptionResponse, status_code=201, summary="Create feed consumption record")
def create_feed_consumption(
    livestock_id: int,
    payload: FeedConsumptionCreate,
    current_user: User = Depends(require_permission("health", "can_create")),
    db: Session = Depends(get_db),
):
    animal = _visible(db, livestock_id, current_user)
    recorded_by = validate_related_user(db, payload.recorded_by, current_user.id)
    data = payload.model_dump(exclude={"recorded_by"})
    cost = data.pop("cost", None)
    feeding_time = data.pop("feeding_time", None)
    refusal_kg = data.pop("refusal_kg", None)
    if feeding_time and "meal_time" not in data:
        data["meal_time"] = feeding_time
    if refusal_kg is not None and "refused_kg" not in data:
        data["refused_kg"] = refusal_kg
    if cost is not None:
        data["notes"] = f"{data.get('notes') or ''}\nCost: {cost}".strip()
    record = FeedConsumption(livestock_id=animal.id, recorded_by=recorded_by, **data)
    return _commit(db, record)


@router.get("/{livestock_id}/breeding-records", response_model=list[BreedingRecordResponse], summary="List breeding records")
def list_breeding_records(
    livestock_id: int,
    current_user: User = Depends(require_permission("livestock", "can_view")),
    db: Session = Depends(get_db),
):
    animal = _visible(db, livestock_id, current_user)
    return list(db.scalars(select(BreedingRecord).where(BreedingRecord.dam_id == animal.id).order_by(BreedingRecord.mating_date.desc())))


@router.post("/{livestock_id}/breeding-records", response_model=BreedingRecordResponse, status_code=201, summary="Create breeding record")
def create_breeding_record(
    livestock_id: int,
    payload: BreedingRecordCreate,
    current_user: User = Depends(require_permission("livestock", "can_create")),
    db: Session = Depends(get_db),
):
    animal = _visible(db, livestock_id, current_user)
    validate_same_farm(db, current_user, animal.farm_id)
    if animal.sex != "female":
        raise HTTPException(status_code=422, detail="Breeding dam must be female")
    if payload.sire_id is not None:
        sire = _visible(db, payload.sire_id, current_user)
        if sire.sex != "male":
            raise HTTPException(status_code=422, detail="Breeding sire must be male")
    data = payload.model_dump()
    breeding_method = data.pop("breeding_method", None)
    outcome = data.pop("outcome", None)
    offspring_count = data.pop("offspring_count", None)
    vet_notes = data.pop("veterinarian_notes", None)
    if breeding_method and "mating_type" not in data:
        data["mating_type"] = breeding_method
    if outcome and "status" not in data:
        data["status"] = outcome
    extras = []
    if offspring_count:
        extras.append(f"Offspring: {offspring_count}")
    if vet_notes:
        extras.append(f"Vet notes: {vet_notes}")
    if extras:
        data["notes"] = f"{data.get('notes') or ''}\n{'; '.join(extras)}".strip()
    record = BreedingRecord(farm_id=animal.farm_id, dam_id=animal.id, **data)
    return _commit(db, record)


@router.get("/{livestock_id}/production-records", response_model=list[ProductionRecordResponse], summary="List production records")
def list_production_records(
    livestock_id: int,
    current_user: User = Depends(require_permission("livestock", "can_view")),
    db: Session = Depends(get_db),
):
    return _records_for_animal(db, ProductionRecord, livestock_id, current_user, ProductionRecord.record_date)


@router.post("/{livestock_id}/production-records", response_model=ProductionRecordResponse, status_code=201, summary="Create production record")
def create_production_record(
    livestock_id: int,
    payload: ProductionRecordCreate,
    current_user: User = Depends(require_permission("livestock", "can_create")),
    db: Session = Depends(get_db),
):
    animal = _visible(db, livestock_id, current_user)
    recorded_by = validate_related_user(db, payload.recorded_by, current_user.id)
    data = payload.model_dump(exclude={"recorded_by"})
    if data.get("milk_yield_l") is None and data.get("production_type") == "milk":
        data["milk_yield_l"] = data.pop("quantity", None)
    else:
        data.pop("quantity", None)
    for k in ["production_type", "unit", "quality_grade", "revenue"]:
        v = data.pop(k, None)
        if v not in (None, "", "milk", "liters"):
            data["notes"] = f"{data.get('notes') or ''}\n{k}: {v}".strip()
    record = ProductionRecord(livestock_id=animal.id, recorded_by=recorded_by, **data)
    return _commit(db, record)


@router.get("/{livestock_id}/timeline", summary="Comprehensive longitudinal animal health timeline")
def get_animal_timeline(
    livestock_id: int,
    current_user: User = Depends(require_permission("health", "can_view")),
    db: Session = Depends(get_db),
):
    """Retrieve chronological unified event timeline for a single animal (Feature #2)."""
    animal = _visible(db, livestock_id, current_user)

    events = []

    # 1. Health records
    health_records = db.scalars(
        select(HealthRecord).where(HealthRecord.livestock_id == animal.id)
    ).all()
    for hr in health_records:
        events.append({
            "type": "health_record",
            "date": hr.record_date.isoformat() if hr.record_date else None,
            "title": f"Health Record: {hr.diagnosis or 'Clinical Observation'}",
            "details": hr.symptoms or hr.clinical_notes or "Observation parameters logged",
            "metrics": {
                "body_temp_c": float(hr.body_temp_c) if hr.body_temp_c else None,
                "heart_rate_bpm": hr.heart_rate_bpm,
                "respiratory_rate": hr.respiratory_rate,
                "daily_health_score": hr.daily_health_score,
            },
            "is_abnormal": hr.is_abnormal,
        })

    # 2. Vaccinations
    vaccinations = db.scalars(
        select(Vaccination).where(Vaccination.livestock_id == animal.id)
    ).all()
    for v in vaccinations:
        events.append({
            "type": "vaccination",
            "date": v.date_given.isoformat() if v.date_given else None,
            "title": f"Vaccination: {v.vaccine_name}",
            "details": f"Batch: {v.batch_number or 'N/A'}" + (f", Next Due: {v.next_due_date.isoformat()}" if v.next_due_date else ""),
            "dosage": f"{v.dose_ml} ml" if v.dose_ml is not None else None,
            "veterinarian": v.administered_by,
        })

    # 3. Treatments
    treatments = db.scalars(
        select(Treatment).where(Treatment.livestock_id == animal.id)
    ).all()
    for t in treatments:
        events.append({
            "type": "treatment",
            "date": t.start_date.isoformat() if t.start_date else None,
            "title": f"Treatment: {t.diagnosis or 'Medical Intervention'}",
            "details": f"Medication: {t.medication or 'Prescribed protocol'}, Status: {t.status}",
            "outcome": f"Score: {t.recovery_score}" if t.recovery_score is not None else t.status,
        })

    # 4. Vet Examinations
    vet_exams = db.scalars(
        select(VetExamination).where(VetExamination.livestock_id == animal.id)
    ).all()
    for ve in vet_exams:
        events.append({
            "type": "veterinary_review",
            "date": ve.exam_date.isoformat() if ve.exam_date else None,
            "title": "Veterinary Review",
            "details": ve.clinical_findings or ve.primary_diagnosis or "Clinical examination performed",
            "action_plan": ve.recommendation,
        })

    # 5. Disease Predictions (ML prospective risk signals)
    predictions = db.scalars(
        select(DiseasePrediction).where(DiseasePrediction.livestock_id == animal.id)
    ).all()
    for p in predictions:
        events.append({
            "type": "prediction",
            "date": p.prediction_date.isoformat() if p.prediction_date else None,
            "title": f"Prospective ML Risk Signal ({p.model_name})",
            "details": f"Risk Category: {p.risk_level.upper()}, Probability: {float(p.probability):.1%}",
            "risk_level": p.risk_level,
            "probability": float(p.probability),
            "disclaimer": "Non-diagnostic engineering risk estimation derived from longitudinal telemetry.",
        })

    # 6. Alerts
    alerts = db.scalars(select(Alert).where(Alert.livestock_id == animal.id)).all()
    for a in alerts:
        events.append({
            "type": "alert",
            "date": a.created_at.date().isoformat() if a.created_at else None,
            "title": f"Telemetry Alert: {a.alert_type} ({a.severity})",
            "details": a.message or "Prospective anomaly detected",
            "severity": a.severity,
            "status": a.status,
            "acknowledged_at": a.acknowledged_at.isoformat() if a.acknowledged_at else None,
            "resolved_at": a.resolved_at.isoformat() if a.resolved_at else None,
        })

    # Sort all events chronologically (newest first)
    events.sort(key=lambda x: x.get("date") or "", reverse=True)

    return {
        "animal": {
            "id": animal.id,
            "animal_id": animal.animal_id,
            "name": animal.name,
            "species": animal.species,
            "breed": animal.breed,
            "sex": animal.sex,
            "date_of_birth": animal.date_of_birth.isoformat() if animal.date_of_birth else None,
            "health_status": animal.health_status,
            "photo_url": f"/livestock/{animal.id}/photo" if animal.photo else None,
            "photo_disclaimer": "The animal photograph supports animal registration and identification only. It is NOT an input to the machine learning health-risk model.",
        },
        "total_events": len(events),
        "timeline": events,
    }


@router.get(
    "/{livestock_id}/monitoring",
    summary="Individual animal monitoring, longitudinal baseline, and data quality audit",
)
def get_individual_animal_monitoring(
    livestock_id: str,
    reference_date: Optional[date] = Query(default=None, description="Optional evaluation date T (baseline strictly uses dates < T)"),
    minimum_history_days: int = Query(default=7, ge=1, le=365, description="Minimum valid historical days required"),
    current_user: User = Depends(require_permission("health", "can_view")),
    db: Session = Depends(get_db),
):
    """Retrieve comprehensive individual animal telemetry, longitudinal baseline, deviations, and audit data."""
    from app.schemas.animal_monitoring import AnimalMonitoringResponse
    from app.services.animal_monitoring import get_animal_monitoring

    resolved_animal = _visible(db, livestock_id, current_user)
    return get_animal_monitoring(
        db,
        resolved_animal.id,
        current_user,
        reference_date=reference_date,
        minimum_history_days=minimum_history_days,
    )
