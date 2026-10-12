"""Authenticated monitoring APIs over real HealthRecord observations."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import require_permission
from app.api.record_helpers import get_visible_animal
from app.database.models import Alert, DiseasePrediction, HealthRecord, Livestock, User
from app.database.session import get_db
from app.schemas.monitoring import (
    BaselineComparison, MetricName, MetricTrend, MissingDataResponse,
    MonitoringObservationCreate, MonitoringObservationResponse,
)
from app.services_monitoring import baseline, missing_data, trend, visible_records

router = APIRouter(prefix="/monitoring", tags=["monitoring"])


def _validate_range(start_date: date | None, end_date: date | None) -> tuple[date | None, date | None]:
    if start_date and end_date and end_date < start_date:
        raise HTTPException(status_code=422, detail="end_date cannot precede start_date")
    if end_date and end_date > date.today():
        raise HTTPException(status_code=422, detail="end_date cannot be in the future")
    if start_date and start_date > date.today():
        raise HTTPException(status_code=422, detail="start_date cannot be in the future")
    return start_date, end_date


@router.post("/{livestock_id}/observations", response_model=MonitoringObservationResponse, status_code=201, summary="Record a monitoring observation")
def create_observation(
    livestock_id: int,
    payload: MonitoringObservationCreate,
    current_user: User = Depends(require_permission("health", "can_create")),
    db: Session = Depends(get_db),
):
    """Record a real observation in the existing HealthRecord table."""
    get_visible_animal(db, livestock_id, current_user)
    data = payload.model_dump()
    treatment_notes = data.pop("treatment_notes", None)
    if treatment_notes:
        data["clinical_notes"] = f"{data.get('clinical_notes') or ''}\nTreatment notes: {treatment_notes}".strip()
    record = HealthRecord(livestock_id=livestock_id, recorded_by=current_user.id, **data)
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@router.get("/{livestock_id}/observations", response_model=list[MonitoringObservationResponse], summary="Retrieve monitoring observations")
def get_observations(
    livestock_id: int,
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    current_user: User = Depends(require_permission("health", "can_view")),
    db: Session = Depends(get_db),
):
    start_date, end_date = _validate_range(start_date, end_date)
    return visible_records(db, livestock_id, current_user, start_date, end_date)


@router.get("/{livestock_id}/latest", response_model=dict, summary="Retrieve latest available measurements")
def latest_measurements(
    livestock_id: int,
    current_user: User = Depends(require_permission("health", "can_view")),
    db: Session = Depends(get_db),
):
    records = visible_records(db, livestock_id, current_user)
    if not records:
        raise HTTPException(status_code=404, detail="No monitoring observations found")
    latest = records[-1]
    fields = (
        "body_temp_c", "heart_rate_bpm", "respiratory_rate", "weight_kg", "body_condition",
        "movement_score", "activity_level", "rest_time_h", "rumination_min", "feed_intake_kg",
        "water_intake_l", "stress_level", "symptoms", "daily_health_score",
    )
    return {"livestock_id": livestock_id, "record_id": latest.id, "record_date": latest.record_date, "measurements": {field: getattr(latest, field) for field in fields if getattr(latest, field) is not None}}


@router.get("/{livestock_id}/trends", response_model=MetricTrend, summary="Calculate a descriptive measurement trend")
def measurement_trend(
    livestock_id: int,
    metric: MetricName,
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    current_user: User = Depends(require_permission("health", "can_view")),
    db: Session = Depends(get_db),
):
    start_date, end_date = _validate_range(start_date, end_date)
    return trend(visible_records(db, livestock_id, current_user, start_date, end_date), metric)


@router.get("/{livestock_id}/gaps", response_model=MissingDataResponse, summary="Identify missing observation dates")
def observation_gaps(
    livestock_id: int,
    start_date: date,
    end_date: date,
    expected_interval_days: int = Query(default=1, ge=1, le=365),
    current_user: User = Depends(require_permission("health", "can_view")),
    db: Session = Depends(get_db),
):
    _validate_range(start_date, end_date)
    return missing_data(visible_records(db, livestock_id, current_user, start_date, end_date), start_date, end_date, expected_interval_days)


@router.get("/{livestock_id}/baseline", response_model=BaselineComparison, summary="Compare latest value with prior observations")
def measurement_baseline(
    livestock_id: int,
    metric: MetricName,
    current_user: User = Depends(require_permission("health", "can_view")),
    db: Session = Depends(get_db),
):
    return baseline(visible_records(db, livestock_id, current_user), metric)


@router.get("/command-center", summary="High-level herd health command center summary")
def get_command_center(
    farm_id: int | None = Query(default=None),
    current_user: User = Depends(require_permission("health", "can_view")),
    db: Session = Depends(get_db),
):
    """Retrieve high-level real herd status, alerts, anomalies, and prediction distribution (Feature #1)."""
    target_farm_id = farm_id
    if current_user.role in {"farm_admin", "farm_worker"} and current_user.farm_id:
        target_farm_id = current_user.farm_id

    animal_q = select(Livestock)
    if target_farm_id:
        animal_q = animal_q.where(Livestock.farm_id == target_farm_id)
    animals = db.scalars(animal_q).all()
    total_animals = len(animals)
    animal_ids = [a.id for a in animals]

    if not animal_ids:
        return {
            "total_animals": 0,
            "active_alerts_count": 0,
            "anomalies_count": 0,
            "prediction_distribution": {"low": 0, "moderate": 0, "high": 0},
            "recent_alerts": [],
            "animals_requiring_review": [],
            "recent_health_events": [],
        }

    alert_q = select(Alert).where(Alert.livestock_id.in_(animal_ids)).order_by(Alert.created_at.desc())
    alerts = db.scalars(alert_q).all()
    active_alerts = [a for a in alerts if a.status in ("new", "acknowledged")]

    pred_q = select(DiseasePrediction).where(DiseasePrediction.livestock_id.in_(animal_ids)).order_by(DiseasePrediction.prediction_date.desc())
    preds = db.scalars(pred_q).all()
    dist = {"low": 0, "moderate": 0, "high": 0}
    for p in preds:
        lvl = (p.risk_level or "low").lower()
        if lvl in dist:
            dist[lvl] += 1

    review_ids = set()
    for a in active_alerts:
        review_ids.add(a.livestock_id)
    for p in preds:
        if (p.risk_level or "").lower() == "high":
            review_ids.add(p.livestock_id)

    review_animals = [
        {
            "id": a.id,
            "animal_id": a.animal_id,
            "name": a.name,
            "breed": a.breed,
            "health_status": a.health_status,
            "farm_id": a.farm_id,
        }
        for a in animals if a.id in review_ids
    ][:15]

    hr_q = select(HealthRecord).where(
        HealthRecord.livestock_id.in_(animal_ids),
        HealthRecord.is_abnormal.is_(True)
    ).order_by(HealthRecord.record_date.desc()).limit(10)
    abnormal_hrs = db.scalars(hr_q).all()

    return {
        "total_animals": total_animals,
        "active_alerts_count": len(active_alerts),
        "anomalies_count": len(abnormal_hrs),
        "prediction_distribution": dist,
        "recent_alerts": [
            {
                "id": a.id,
                "animal_id": a.livestock_id,
                "alert_type": a.alert_type,
                "severity": a.severity,
                "status": a.status,
                "message": a.message,
                "created_at": a.created_at.isoformat() if a.created_at else None,
            }
            for a in active_alerts[:10]
        ],
        "animals_requiring_review": review_animals,
        "recent_health_events": [
            {
                "id": h.id,
                "animal_id": h.livestock_id,
                "record_date": h.record_date.isoformat() if h.record_date else None,
                "diagnosis": h.diagnosis or "Clinical Anomaly",
                "symptoms": h.symptoms,
            }
            for h in abnormal_hrs
        ],
    }
