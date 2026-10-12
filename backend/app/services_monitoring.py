"""Compatibility wrapper re-exporting canonical monitoring service."""

from app.services.monitoring import (
    METRIC_FIELDS,
    baseline,
    metric_points,
    missing_data,
    trend,
    visible_records,
)

__all__ = [
    "METRIC_FIELDS",
    "baseline",
    "metric_points",
    "missing_data",
    "trend",
    "visible_records",
]
