"""Machine learning models, pipelines, and inference package."""

from app.ml.anomaly import score_anomaly
from app.ml.feature_pipeline import (
    CowDayAggregator,
    HistoricalWindowBuilder,
    LeakageGuard,
    V1FeatureAssembler,
    V1_FEATURE_COLUMNS,
    assemble_features_from_hourly,
)
from app.ml.health_risk import predict_health_risk
from app.ml.recommendations import recommendation_for

__all__ = [
    "score_anomaly",
    "predict_health_risk",
    "recommendation_for",
    "CowDayAggregator",
    "HistoricalWindowBuilder",
    "LeakageGuard",
    "V1FeatureAssembler",
    "V1_FEATURE_COLUMNS",
    "assemble_features_from_hourly",
]
