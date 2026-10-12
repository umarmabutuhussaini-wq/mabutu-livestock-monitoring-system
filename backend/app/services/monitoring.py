"""Deterministic monitoring calculations over real HealthRecord observations.

No prediction or clinical abnormality decision is made here. Trends use the
ordinary least-squares slope of numeric values against elapsed calendar days.
Baseline comparison uses the historical mean and population standard deviation
of prior observations for the selected animal and metric.
"""

from datetime import date, timedelta
from math import sqrt
from statistics import mean, pstdev

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.record_helpers import get_visible_animal
from app.database.models import HealthRecord, User
from app.schemas.monitoring import BaselineComparison, MetricPoint, MetricTrend, MissingDataResponse

METRIC_FIELDS = {
    "body_temp_c": HealthRecord.body_temp_c,
    "heart_rate_bpm": HealthRecord.heart_rate_bpm,
    "respiratory_rate": HealthRecord.respiratory_rate,
    "weight_kg": HealthRecord.weight_kg,
    "body_condition": HealthRecord.body_condition,
    "movement_score": HealthRecord.movement_score,
    "rest_time_h": HealthRecord.rest_time_h,
    "rumination_min": HealthRecord.rumination_min,
    "feed_intake_kg": HealthRecord.feed_intake_kg,
    "water_intake_l": HealthRecord.water_intake_l,
    "stress_level": HealthRecord.stress_level,
    "activity_level": HealthRecord.activity_level,
}


def visible_records(db: Session, livestock_id: int, current_user: User, start_date: date | None = None, end_date: date | None = None) -> list[HealthRecord]:
    """Load real observations after enforcing animal and farm visibility."""
    get_visible_animal(db, livestock_id, current_user)
    conditions = [HealthRecord.livestock_id == livestock_id]
    if start_date is not None:
        conditions.append(HealthRecord.record_date >= start_date)
    if end_date is not None:
        conditions.append(HealthRecord.record_date <= end_date)
    return list(db.scalars(select(HealthRecord).where(*conditions).order_by(HealthRecord.record_date.asc(), HealthRecord.id.asc())))


def metric_points(records: list[HealthRecord], metric: str) -> list[MetricPoint]:
    if metric not in METRIC_FIELDS:
        raise HTTPException(status_code=422, detail=f"Unsupported monitoring metric: {metric}")
    points = []
    for record in records:
        value = getattr(record, metric)
        if value is not None:
            points.append(MetricPoint(date=record.record_date, value=value))
    return points


def trend(records: list[HealthRecord], metric: str) -> MetricTrend:
    points = metric_points(records, metric)
    if not points:
        return MetricTrend(metric=metric, observation_count=0, first_date=None, last_date=None, first_value=None, last_value=None, mean=None, slope_per_day=None, direction="insufficient_data", points=[])
    numeric = all(isinstance(point.value, (int, float)) or hasattr(point.value, "__float__") for point in points)
    if not numeric:
        return MetricTrend(metric=metric, observation_count=len(points), first_date=points[0].date, last_date=points[-1].date, first_value=points[0].value, last_value=points[-1].value, mean=None, slope_per_day=None, direction="insufficient_data", points=points)
    xs = [(point.date - points[0].date).days for point in points]
    ys = [float(point.value) for point in points]
    x_mean = mean(xs)
    y_mean = mean(ys)
    denominator = sum((x - x_mean) ** 2 for x in xs)
    slope = sum((x - x_mean) * (y - y_mean) for x, y in zip(xs, ys)) / denominator if denominator else 0.0
    scale = max(abs(y_mean), 1.0)
    tolerance = 0.001 * scale
    direction = "stable" if abs(slope) <= tolerance else ("increasing" if slope > 0 else "decreasing")
    return MetricTrend(metric=metric, observation_count=len(points), first_date=points[0].date, last_date=points[-1].date, first_value=points[0].value, last_value=points[-1].value, mean=y_mean, slope_per_day=slope, direction=direction, points=points)


def missing_data(records: list[HealthRecord], start_date: date, end_date: date, expected_interval_days: int) -> MissingDataResponse:
    if expected_interval_days < 1:
        raise HTTPException(status_code=422, detail="expected_interval_days must be at least 1")
    observed = sorted({record.record_date for record in records})
    observed_set = set(observed)
    expected = []
    cursor = start_date
    while cursor <= end_date:
        expected.append(cursor)
        cursor += timedelta(days=expected_interval_days)
    return MissingDataResponse(start_date=start_date, end_date=end_date, expected_interval_days=expected_interval_days, observed_dates=observed, missing_dates=[day for day in expected if day not in observed_set], observation_count=len(records))


def baseline(records: list[HealthRecord], metric: str) -> BaselineComparison:
    points = metric_points(records, metric)
    if not points:
        return BaselineComparison(metric=metric, current_date=None, current_value=None, historical_count=0, historical_mean=None, historical_stddev=None, difference_from_mean=None, z_score=None, comparison="not_available", method="Historical observations before the latest available observation; no usable values were present.")
    current = points[-1]
    history = points[:-1]
    if not history or not all(isinstance(point.value, (int, float)) or hasattr(point.value, "__float__") for point in history + [current]):
        return BaselineComparison(metric=metric, current_date=current.date, current_value=current.value, historical_count=len(history), historical_mean=None, historical_stddev=None, difference_from_mean=None, z_score=None, comparison="insufficient_history", method="At least one prior numeric observation is required; no abnormality is inferred.")
    values = [float(point.value) for point in history]
    historical_mean = mean(values)
    stddev = pstdev(values)
    current_value = float(current.value)
    difference = current_value - historical_mean
    z_score = difference / stddev if stddev else None
    if stddev == 0:
        comparison = "within" if difference == 0 else ("above" if difference > 0 else "below")
    else:
        comparison = "above" if current_value > historical_mean + stddev else ("below" if current_value < historical_mean - stddev else "within")
    return BaselineComparison(metric=metric, current_date=current.date, current_value=current.value, historical_count=len(history), historical_mean=historical_mean, historical_stddev=stddev, difference_from_mean=difference, z_score=z_score, comparison=comparison, method="Current value compared with the prior-observation mean and population standard deviation; this is descriptive and is not a clinical abnormality judgment.")
