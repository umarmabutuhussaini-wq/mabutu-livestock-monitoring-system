"""Authenticated alerts and decision support recommendations."""

from datetime import date, datetime, timezone
import logging
from math import ceil

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.api.dependencies import get_current_user, require_permission
from app.api.record_helpers import RESTRICTED_FARM_ROLES, get_visible_animal
from app.core.config import get_settings
from app.database.models import Alert, User
from app.database.session import get_db
from app.ml.health_risk import HealthRiskInputError, HealthRiskModelUnavailable, predict_health_risk
from app.ml.recommendations import DIAGNOSIS_DISCLAIMER, RECOMMENDATION_POLICY_VERSION, recommendation_for
from app.schemas.alerts import AlertGenerateRequest, AlertListResponse, AlertResponse, AlertStatusUpdate

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/alerts", tags=["alerts"])


def _get_visible_alert(db: Session, alert_id: int, current_user: User) -> Alert:
    """Load an alert visible to the current user, enforcing farm isolation for restricted roles."""
    alert = db.get(Alert, alert_id)
    if alert is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found")
    if current_user.role in RESTRICTED_FARM_ROLES and current_user.farm_id and alert.farm_id != current_user.farm_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Alert not found")
    return alert


@router.post("/evaluate", response_model=AlertResponse, status_code=status.HTTP_201_CREATED, summary="Evaluate and persist health risk alert")
def evaluate_alert(
    payload: AlertGenerateRequest,
    current_user: User = Depends(require_permission("alerts", "can_create")),
    db: Session = Depends(get_db),
) -> Alert:
    """Evaluate health risk for an animal and idempotently store the resulting alert."""
    animal = get_visible_animal(db, payload.animal_id, current_user)
    settings = get_settings()

    try:
        pred = predict_health_risk(
            payload.features,
            model_dir=settings.ml_model_dir,
            model_version=settings.health_risk_model_version,
            low_threshold=settings.health_risk_low_threshold,
            high_threshold=settings.health_risk_high_threshold,
        )
    except HealthRiskInputError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except HealthRiskModelUnavailable as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    title, severity, guidance = recommendation_for(pred.risk_level)

    # Check for existing alert with the same idempotency key (animal, model_version, reference_date, alert_type)
    existing_alert = db.scalar(
        select(Alert).where(
            Alert.livestock_id == animal.id,
            Alert.model_version == pred.model_version,
            Alert.reference_date == payload.reference_date,
            Alert.alert_type == "health_risk",
        )
    )

    now = datetime.now(timezone.utc).replace(tzinfo=None)

    if existing_alert is not None:
        existing_alert.severity = severity
        existing_alert.title = title
        existing_alert.message = f"Model estimated {pred.risk_level} risk of recorded lameness, mastitis, or other-disease event within 7 days."
        existing_alert.risk_probability = pred.risk_probability
        existing_alert.risk_level = pred.risk_level
        existing_alert.recommendation = guidance
        existing_alert.updated_at = now
        try:
            db.commit()
            db.refresh(existing_alert)
            logger.info("Updated existing alert %d for animal %d: severity=%s, risk=%s", existing_alert.id, animal.id, severity, pred.risk_level)
            return existing_alert
        except Exception:
            db.rollback()
            logger.exception("Failed to update alert %d for animal %d", existing_alert.id, animal.id)
            raise

    new_alert = Alert(
        livestock_id=animal.id,
        farm_id=animal.farm_id,
        created_by=current_user.id,
        alert_type="health_risk",
        severity=severity,
        title=title,
        message=f"Model estimated {pred.risk_level} risk of recorded lameness, mastitis, or other-disease event within 7 days.",
        status="active",
        is_read=False,
        is_resolved=False,
        model_version=pred.model_version,
        risk_probability=pred.risk_probability,
        risk_level=pred.risk_level,
        target_definition=pred.target_definition,
        recommendation=guidance,
        explanation="Predictive risk estimate derived from recent activity patterns",
        diagnosis_disclaimer=DIAGNOSIS_DISCLAIMER,
        reference_date=payload.reference_date,
        recommendation_policy_version=RECOMMENDATION_POLICY_VERSION,
        created_at=now,
    )
    db.add(new_alert)
    try:
        db.commit()
        db.refresh(new_alert)
        logger.info("Created new alert %d for animal %d: severity=%s, risk=%s", new_alert.id, animal.id, severity, pred.risk_level)
        return new_alert
    except Exception:
        db.rollback()
        logger.exception("Failed to create alert for animal %d", animal.id)
        raise


@router.get("", response_model=AlertListResponse, summary="List alerts")
def list_alerts(
    animal_id: int | None = Query(default=None, gt=0),
    status: str | None = Query(default=None),
    model_version: str | None = Query(default=None),
    date: date | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=15, ge=1, le=100),
    current_user: User = Depends(require_permission("alerts", "can_view")),
    db: Session = Depends(get_db),
) -> AlertListResponse:
    """List filtered alerts."""
    conditions = []
    if current_user.role in RESTRICTED_FARM_ROLES and current_user.farm_id:
        conditions.append(Alert.farm_id == current_user.farm_id)
    if animal_id is not None:
        conditions.append(Alert.livestock_id == animal_id)
    if status is not None:
        conditions.append(Alert.status == status)
    if model_version is not None:
        conditions.append(Alert.model_version == model_version)
    if date is not None:
        conditions.append(Alert.reference_date == date)

    query = select(Alert).where(and_(*conditions)) if conditions else select(Alert)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    items = list(
        db.scalars(
            query.order_by(Alert.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return AlertListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        pages=ceil(total / page_size) if total else 0,
    )


@router.get("/{alert_id}", response_model=AlertResponse, summary="Get alert details")
def get_alert(
    alert_id: int,
    current_user: User = Depends(require_permission("alerts", "can_view")),
    db: Session = Depends(get_db),
) -> Alert:
    """Retrieve details for a single visible alert."""
    return _get_visible_alert(db, alert_id, current_user)


@router.post("/{alert_id}/acknowledge", response_model=AlertResponse, summary="Acknowledge alert")
def acknowledge_alert(
    alert_id: int,
    current_user: User = Depends(require_permission("alerts", "can_edit")),
    db: Session = Depends(get_db),
) -> Alert:
    """Acknowledge an active alert."""
    alert = _get_visible_alert(db, alert_id, current_user)
    if alert.status in {"resolved", "dismissed"}:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Cannot acknowledge alert with status '{alert.status}'")
    alert.status = "acknowledged"
    alert.acknowledged_by = current_user.id
    alert.acknowledged_at = datetime.now(timezone.utc).replace(tzinfo=None)
    try:
        db.commit()
        db.refresh(alert)
        logger.info("Alert %d acknowledged by user %d", alert.id, current_user.id)
        return alert
    except Exception:
        db.rollback()
        logger.exception("Failed to acknowledge alert %d", alert.id)
        raise


@router.post("/{alert_id}/resolve", response_model=AlertResponse, summary="Resolve alert")
def resolve_alert(
    alert_id: int,
    current_user: User = Depends(require_permission("alerts", "can_edit")),
    db: Session = Depends(get_db),
) -> Alert:
    """Mark an alert as resolved."""
    alert = _get_visible_alert(db, alert_id, current_user)
    if alert.status == "dismissed":
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Cannot resolve a dismissed alert")
    alert.status = "resolved"
    alert.is_resolved = True
    alert.resolved_by = current_user.id
    alert.resolved_at = datetime.now(timezone.utc).replace(tzinfo=None)
    try:
        db.commit()
        db.refresh(alert)
        logger.info("Alert %d resolved by user %d", alert.id, current_user.id)
        return alert
    except Exception:
        db.rollback()
        logger.exception("Failed to resolve alert %d", alert.id)
        raise


@router.post("/{alert_id}/dismiss", response_model=AlertResponse, summary="Dismiss alert")
def dismiss_alert(
    alert_id: int,
    current_user: User = Depends(require_permission("alerts", "can_edit")),
    db: Session = Depends(get_db),
) -> Alert:
    """Dismiss an active or acknowledged alert."""
    alert = _get_visible_alert(db, alert_id, current_user)
    if alert.status in {"resolved", "dismissed"}:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Cannot dismiss alert with status '{alert.status}'")
    alert.status = "dismissed"
    alert.dismissed_by = current_user.id
    alert.dismissed_at = datetime.now(timezone.utc).replace(tzinfo=None)
    try:
        db.commit()
        db.refresh(alert)
        logger.info("Alert %d dismissed by user %d", alert.id, current_user.id)
        return alert
    except Exception:
        db.rollback()
        logger.exception("Failed to dismiss alert %d", alert.id)
        raise
