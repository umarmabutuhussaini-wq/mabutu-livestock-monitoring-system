"""Authenticated activity ingestion and observation query endpoints."""

from datetime import date, datetime, timezone
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import require_roles
from app.api.record_helpers import RESTRICTED_FARM_ROLES
from app.database.models import ActivityIngestionBatch, Livestock, LivestockActivityObservation, User
from app.database.session import get_db
from app.schemas.activity import (
    ActivityBatchResponse,
    ActivityFeatureAssembleRequest,
    ActivityFeaturePredictionResponse,
    ActivityFeaturesResponse,
    ActivityIngestRequest,
    ActivityIngestResponse,
    ActivityObservationResponse,
    ActivityStoredPredictionRequest,
)

router = APIRouter(prefix="/activity", tags=["activity"])
logger = logging.getLogger(__name__)


@router.post(
    "/ingest",
    response_model=ActivityIngestResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Ingest raw hourly activity observations",
)
def ingest_activity(
    payload: ActivityIngestRequest,
    current_user: User = Depends(require_roles("super_admin", "farm_admin", "farm_worker", "researcher")),
    db: Session = Depends(get_db),
) -> ActivityIngestResponse:
    """Ingest a batch of raw hourly activity observations with strict provenance preservation.

    - Enforces 1..24 hour convention without silent conversion.
    - Preserves source provenance: (source_system, source_dataset_version, source_cow_id, observation_date, observation_hour).
    - Idempotent: duplicate payloads are safely accounted for without crashing or duplicating.
    - Nullable livestock_id: never fabricated when local linkage is absent.
    """
    now = datetime.now(timezone.utc)
    batch = ActivityIngestionBatch(
        source_system=payload.source_system,
        source_dataset_version=payload.source_dataset_version,
        source_doi=payload.source_doi,
        source_file_reference=payload.source_file_reference,
        source_file_hash=payload.source_file_hash,
        ingestion_schema_version=payload.ingestion_schema_version,
        status="processing",
        started_at=now,
        created_by=current_user.id,
        total_source_rows=len(payload.observations),
        accepted_rows=0,
        rejected_rows=0,
        duplicate_rows=0,
        error_rows=0,
    )
    db.add(batch)
    db.flush()

    accepted_count = 0
    rejected_count = 0
    duplicate_count = 0
    error_count = 0
    errors: list[dict[str, object]] = []

    # Cache local livestock verification if supplied
    animal_cache: dict[int, bool] = {}

    for idx, item in enumerate(payload.observations):
        payload_hash = item.compute_payload_hash(payload.source_system, payload.source_dataset_version)

        # Check existing observation on logical provenance
        existing = db.scalar(
            select(LivestockActivityObservation).where(
                LivestockActivityObservation.source_system == payload.source_system,
                LivestockActivityObservation.source_dataset_version == payload.source_dataset_version,
                LivestockActivityObservation.source_cow_id == item.source_cow_id,
                LivestockActivityObservation.observation_date == item.observation_date,
                LivestockActivityObservation.observation_hour == item.observation_hour,
            )
        )

        if existing is not None:
            if existing.raw_payload_hash == payload_hash:
                # Idempotent identical duplicate
                duplicate_count += 1
            else:
                # Conflicting duplicate
                rejected_count += 1
                errors.append({
                    "index": idx,
                    "source_cow_id": item.source_cow_id,
                    "date": str(item.observation_date),
                    "hour": item.observation_hour,
                    "reason": "Conflicting duplicate for existing provenance key",
                })
            continue

        # Optional livestock_id validation
        livestock_fk: int | None = None
        if item.livestock_id is not None:
            if item.livestock_id not in animal_cache:
                animal = db.get(Livestock, item.livestock_id)
                if (
                    animal is not None
                    and current_user.role in RESTRICTED_FARM_ROLES
                    and current_user.farm_id
                    and animal.farm_id != current_user.farm_id
                ):
                    animal = None
                animal_cache[item.livestock_id] = animal is not None
            if animal_cache[item.livestock_id]:
                livestock_fk = item.livestock_id
            else:
                error_count += 1
                errors.append({
                    "index": idx,
                    "source_cow_id": item.source_cow_id,
                    "reason": f"Referenced livestock_id {item.livestock_id} does not exist or is not in assigned farm",
                })
                continue

        # Check metric completeness
        has_all_metrics = all(
            m is not None for m in (item.in_alleys, item.rest, item.eat, item.activity_level)
        )
        quality_status = "accepted" if has_all_metrics else "rejected"
        rejection_reason = None if has_all_metrics else "Missing required activity metrics"

        if has_all_metrics:
            accepted_count += 1
        else:
            rejected_count += 1

        observation = LivestockActivityObservation(
            ingestion_batch_id=batch.id,
            source_system=payload.source_system,
            source_dataset_version=payload.source_dataset_version,
            source_record_id=item.source_record_id,
            source_cow_id=item.source_cow_id,
            livestock_id=livestock_fk,
            observation_date=item.observation_date,
            observation_hour=item.observation_hour,
            in_alleys=item.in_alleys,
            rest=item.rest,
            eat=item.eat,
            activity_level=item.activity_level,
            quality_status=quality_status,
            rejection_reason=rejection_reason,
            received_at=now,
            source_timestamp=item.source_timestamp,
            schema_version=payload.ingestion_schema_version,
            raw_payload_hash=payload_hash,
        )
        db.add(observation)

    batch.accepted_rows = accepted_count
    batch.rejected_rows = rejected_count
    batch.duplicate_rows = duplicate_count
    batch.error_rows = error_count
    batch.status = "completed"
    batch.completed_at = datetime.now(timezone.utc)
    batch.validation_summary = {
        "total": len(payload.observations),
        "accepted": accepted_count,
        "rejected": rejected_count,
        "duplicate": duplicate_count,
        "error": error_count,
    }

    try:
        db.commit()
        db.refresh(batch)
        logger.info(
            "Activity batch %d completed: total=%d, accepted=%d, duplicate=%d, rejected=%d, error=%d",
            batch.id,
            len(payload.observations),
            accepted_count,
            duplicate_count,
            rejected_count,
            error_count,
        )
    except Exception:
        db.rollback()
        logger.exception("Failed to commit activity batch %d", batch.id)
        raise

    return ActivityIngestResponse(
        batch_id=batch.id,
        source_system=batch.source_system,
        source_dataset_version=batch.source_dataset_version,
        status=batch.status,
        total_submitted=len(payload.observations),
        accepted_count=accepted_count,
        rejected_count=rejected_count,
        duplicate_count=duplicate_count,
        error_count=error_count,
        errors=errors,
    )


@router.get(
    "/batches/{batch_id}",
    response_model=ActivityBatchResponse,
    summary="Retrieve activity ingestion batch status",
)
def get_batch(
    batch_id: int,
    current_user: User = Depends(require_roles("super_admin", "farm_admin", "farm_worker", "researcher")),
    db: Session = Depends(get_db),
) -> ActivityBatchResponse:
    """Retrieve metadata, status, and summary counts for a specific ingestion batch."""
    batch = db.get(ActivityIngestionBatch, batch_id)
    if batch is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Activity batch not found")
    if current_user.role in RESTRICTED_FARM_ROLES and current_user.farm_id and batch.created_by:
        creator = db.get(User, batch.created_by)
        if creator and creator.farm_id and creator.farm_id != current_user.farm_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Activity batch not found")
    return batch


@router.get(
    "/observations",
    response_model=list[ActivityObservationResponse],
    summary="Query hourly activity observations",
)
def list_observations(
    source_cow_id: Annotated[str | None, Query(description="Filter by source animal identifier")] = None,
    observation_date: Annotated[date | None, Query(description="Filter by exact date")] = None,
    start_date: Annotated[date | None, Query(description="Filter by start of date range")] = None,
    end_date: Annotated[date | None, Query(description="Filter by end of date range")] = None,
    livestock_id: Annotated[int | None, Query(description="Filter by local animal ID")] = None,
    quality_status: Annotated[str | None, Query(description="Filter by quality status")] = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
    current_user: User = Depends(require_roles("super_admin", "farm_admin", "farm_worker", "researcher")),
    db: Session = Depends(get_db),
) -> list[ActivityObservationResponse]:
    """Query ingested raw activity observations with flexible filtering."""
    query = select(LivestockActivityObservation)

    if source_cow_id is not None:
        query = query.where(LivestockActivityObservation.source_cow_id == source_cow_id)
    if observation_date is not None:
        query = query.where(LivestockActivityObservation.observation_date == observation_date)
    if start_date is not None:
        query = query.where(LivestockActivityObservation.observation_date >= start_date)
    if end_date is not None:
        query = query.where(LivestockActivityObservation.observation_date <= end_date)
    if livestock_id is not None:
        if current_user.role in RESTRICTED_FARM_ROLES and current_user.farm_id:
            animal = db.get(Livestock, livestock_id)
            if animal is None or animal.farm_id != current_user.farm_id:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Livestock record not found")
        query = query.where(LivestockActivityObservation.livestock_id == livestock_id)
    if quality_status is not None:
        query = query.where(LivestockActivityObservation.quality_status == quality_status)

    query = query.order_by(
        LivestockActivityObservation.observation_date.asc(),
        LivestockActivityObservation.observation_hour.asc(),
    ).offset(offset).limit(limit)

    return list(db.scalars(query).all())


@router.get(
    "/features/{source_cow_id}",
    response_model=ActivityFeaturesResponse,
    summary="Assemble 24 activity features from stored observations",
)
def get_activity_features(
    source_cow_id: str,
    target_date: Annotated[date, Query(description="Target date for feature assembly")],
    source_system: Annotated[str, Query(description="Originating source system")] = "INRAE",
    current_user: User = Depends(require_roles("super_admin", "farm_admin", "veterinarian", "farm_worker", "researcher")),
    db: Session = Depends(get_db),
) -> ActivityFeaturesResponse:
    """Assemble 24 V1.0 activity features from stored observation rows.
    
    Guarantees strict leakage prevention: no future observations enter the window.
    """
    if current_user.role in RESTRICTED_FARM_ROLES and current_user.farm_id:
        animal = db.scalar(select(Livestock).where(Livestock.animal_id == str(source_cow_id)))
        if animal is not None and animal.farm_id != current_user.farm_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Livestock record not found")

    from app.services.activity_feature_service import assemble_features_from_database
    from app.ml.feature_pipeline import FeatureAssemblyError, LeakageError

    try:
        features, metadata = assemble_features_from_database(
            db=db,
            source_cow_id=source_cow_id,
            target_date=target_date,
            source_system=source_system,
        )
        return ActivityFeaturesResponse(
            source_cow_id=metadata.cow_id,
            observation_date=target_date,
            features=features,
            observed_hours=metadata.observed_hours,
            has_full_day=metadata.has_full_day,
            history_days_available=metadata.history_days_available,
            has_sufficient_history=metadata.has_sufficient_history,
            feature_count=metadata.feature_count,
            pipeline_version=metadata.pipeline_version,
            model_contract_version=metadata.model_contract_version,
        )
    except FeatureAssemblyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except LeakageError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.post(
    "/features/assemble",
    response_model=ActivityFeaturesResponse,
    summary="Assemble 24 activity features on-the-fly from hourly observations",
)
def assemble_adhoc_features(
    payload: ActivityFeatureAssembleRequest,
    current_user: User = Depends(require_roles("super_admin", "farm_admin", "veterinarian", "farm_worker", "researcher")),
) -> ActivityFeaturesResponse:
    """Assemble 24 activity features from an ad-hoc batch of hourly records without database persistence."""
    from app.ml.feature_pipeline import FeatureAssemblyError, LeakageError, assemble_features_from_hourly

    if not payload.observations:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="No observations provided")

    records = [
        {
            "cow": item.source_cow_id,
            "date": item.observation_date,
            "hour": item.observation_hour,
            "in_alleys": float(item.in_alleys) if item.in_alleys is not None else 0.0,
            "rest": float(item.rest) if item.rest is not None else 0.0,
            "eat": float(item.eat) if item.eat is not None else 0.0,
            "activity_level": float(item.activity_level) if item.activity_level is not None else 0.0,
        }
        for item in payload.observations
    ]

    try:
        features, metadata = assemble_features_from_hourly(
            records,
            target_cow_id=payload.target_cow_id,
            target_date=payload.target_date,
        )
        return ActivityFeaturesResponse(
            source_cow_id=metadata.cow_id,
            observation_date=datetime.strptime(metadata.target_date, "%Y-%m-%d").date(),
            features=features,
            observed_hours=metadata.observed_hours,
            has_full_day=metadata.has_full_day,
            history_days_available=metadata.history_days_available,
            has_sufficient_history=metadata.has_sufficient_history,
            feature_count=metadata.feature_count,
            pipeline_version=metadata.pipeline_version,
            model_contract_version=metadata.model_contract_version,
        )
    except FeatureAssemblyError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except LeakageError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc


@router.post(
    "/features/predict",
    response_model=ActivityFeaturePredictionResponse,
    summary="Assemble features from stored observations and predict health risk",
)
def predict_from_stored_activity(
    payload: ActivityStoredPredictionRequest,
    current_user: User = Depends(require_roles("super_admin", "farm_admin", "veterinarian", "researcher")),
    db: Session = Depends(get_db),
) -> ActivityFeaturePredictionResponse:
    """Assemble features from stored observations and run V1.0 health-risk model inference."""
    if current_user.role in RESTRICTED_FARM_ROLES and current_user.farm_id:
        animal = db.scalar(select(Livestock).where(Livestock.animal_id == str(payload.source_cow_id)))
        if animal is not None and animal.farm_id != current_user.farm_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Livestock record not found")

    from app.services.activity_feature_service import predict_risk_from_database
    from app.ml.feature_pipeline import FeatureAssemblyError, LeakageError
    from app.ml.health_risk import HealthRiskInputError, HealthRiskModelUnavailable

    try:
        result = predict_risk_from_database(
            db=db,
            source_cow_id=payload.source_cow_id,
            target_date=payload.target_date,
            source_system=payload.source_system,
        )
        return ActivityFeaturePredictionResponse(**result)
    except FeatureAssemblyError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except LeakageError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except HealthRiskInputError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except HealthRiskModelUnavailable as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

