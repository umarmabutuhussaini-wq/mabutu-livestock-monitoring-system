from decimal import Decimal
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import and_, select
from sqlalchemy.orm import Session

from app.api.dependencies import require_permission
from app.core.config import get_settings
from app.database.models import Disease, DiseasePrediction, Livestock, User
from app.database.session import get_db
from app.ml.health_risk import HealthRiskInputError, HealthRiskModelUnavailable, predict_health_risk
from app.schemas.health_risk import (
    DiseasePredictionListItem,
    HealthRiskPredictionRequest,
    HealthRiskPredictionResponse,
)

router = APIRouter(prefix="/ml", tags=["machine-learning"])


@router.post(
    "/health-risk-predict",
    response_model=HealthRiskPredictionResponse,
    summary="Predict health risk from activity features",
)
@router.post(
    "/health-risk/predict",
    response_model=HealthRiskPredictionResponse,
    include_in_schema=False,
)
def predict_risk(
    payload: HealthRiskPredictionRequest,
    current_user: User = Depends(require_permission("health", "can_view")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Predict 7-day health risk probability using the persisted model, with optional audit persistence."""
    settings = get_settings()
    try:
        prediction = predict_health_risk(
            payload.features,
            model_dir=settings.ml_model_dir,
            model_version=settings.health_risk_model_version,
            low_threshold=settings.health_risk_low_threshold,
            high_threshold=settings.health_risk_high_threshold,
        )
        res = prediction.as_dict()

        if payload.livestock_id and payload.persist_prediction:
            animal = db.get(Livestock, payload.livestock_id)
            if animal is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Livestock record not found")
            if (
                current_user.role in {"farm_admin", "farm_worker"}
                and current_user.farm_id
                and animal.farm_id != current_user.farm_id
            ):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="You do not have permission to log predictions for animals outside your farm",
                )

            target_disease_id = payload.disease_id
            if target_disease_id:
                disease = db.get(Disease, target_disease_id)
                if disease is None:
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                        detail=f"Target disease ID {target_disease_id} does not exist",
                    )
            else:
                first_disease = db.scalar(select(Disease).order_by(Disease.id))
                target_disease_id = first_disease.id if first_disease else 1

            prob_val = Decimal(str(round(prediction.risk_probability, 4)))
            conf_val = Decimal(
                str(round(prediction.risk_probability if prediction.prediction == 1 else (1.0 - prediction.risk_probability), 4))
            )
            pred_record = DiseasePrediction(
                livestock_id=animal.id,
                disease_id=target_disease_id,
                model_name=prediction.model_version,
                probability=prob_val,
                confidence=conf_val,
                risk_level=prediction.risk_level,
                features_used=payload.features,
                explanation=res.get("interpretation", "ML health-risk signal only; not a veterinary diagnosis"),
            )
            db.add(pred_record)
            db.commit()
            db.refresh(pred_record)

            res["livestock_id"] = animal.id
            res["disease_id"] = target_disease_id
            res["disease_prediction_id"] = pred_record.id

        return res
    except HealthRiskInputError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except HealthRiskModelUnavailable as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc


@router.get(
    "/disease-predictions",
    response_model=list[DiseasePredictionListItem],
    summary="List historical disease predictions",
)
def list_disease_predictions(
    livestock_id: int | None = Query(default=None, gt=0),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    current_user: User = Depends(require_permission("health", "can_view")),
    db: Session = Depends(get_db),
) -> list[DiseasePrediction]:
    """Retrieve historical disease predictions with farm-tenant isolation."""
    query = select(DiseasePrediction).join(Livestock, DiseasePrediction.livestock_id == Livestock.id)
    if current_user.role in {"farm_admin", "farm_worker"} and current_user.farm_id:
        query = query.where(Livestock.farm_id == current_user.farm_id)
    if livestock_id:
        query = query.where(DiseasePrediction.livestock_id == livestock_id)

    query = query.order_by(DiseasePrediction.prediction_date.desc()).offset(offset).limit(limit)
    return list(db.scalars(query))

