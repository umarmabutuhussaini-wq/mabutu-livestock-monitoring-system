"""Anomaly inference over a persisted Isolation Forest pipeline.

An anomaly score is an ML signal about distance from the training distribution.
It is not a veterinary diagnosis and must not be presented as proof of illness.
"""

from __future__ import annotations

from dataclasses import dataclass
import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.pipeline import Pipeline


class AnomalyModelUnavailable(RuntimeError):
    """The requested versioned anomaly artifact cannot be safely loaded."""


class AnomalyInputError(ValueError):
    """The supplied feature input is not valid for the persisted model."""


@dataclass(frozen=True)
class AnomalyScore:
    model_version: str
    score: float
    threshold: float
    status: str
    decision_function: float
    feature_count: int
    missing_features: list[str]
    is_diagnosis: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "model_version": self.model_version,
            "anomaly_score": self.score,
            "threshold": self.threshold,
            "status": self.status,
            "decision_function": self.decision_function,
            "feature_count": self.feature_count,
            "missing_features": self.missing_features,
            "is_diagnosis": self.is_diagnosis,
            "interpretation": "ML anomaly signal only; not a veterinary diagnosis",
        }


def _metadata_path(model_dir: Path, model_version: str) -> Path:
    return model_dir / f"metadata_{model_version}.json"


def load_anomaly_model(model_dir: str | Path, model_version: str) -> tuple[Pipeline, dict[str, Any]]:
    """Load the persisted anomaly artifact and metadata without fitting anything."""
    directory = Path(model_dir)
    metadata_path = _metadata_path(directory, model_version)
    if not metadata_path.exists():
        raise AnomalyModelUnavailable(f"Anomaly metadata is unavailable for model version {model_version}")
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        if metadata.get("model_version") != model_version:
            raise AnomalyModelUnavailable("Anomaly metadata version does not match the requested version")
        artifact_name = metadata.get("anomaly_model_file")
        if not artifact_name:
            raise AnomalyModelUnavailable("Anomaly artifact filename is missing from metadata")
        artifact_path = directory / artifact_name
        if not artifact_path.exists():
            raise AnomalyModelUnavailable(f"Anomaly model artifact is unavailable: {artifact_name}")
        model = joblib.load(artifact_path)
    except AnomalyModelUnavailable:
        raise
    except Exception as exc:
        raise AnomalyModelUnavailable("Anomaly model artifact could not be loaded safely") from exc
    if not hasattr(model, "decision_function") or not hasattr(model, "predict"):
        raise AnomalyModelUnavailable("Persisted artifact is not a compatible anomaly pipeline")
    return model, metadata


def _validate_threshold(threshold: float) -> float:
    try:
        value = float(threshold)
    except (TypeError, ValueError) as exc:
        raise AnomalyInputError("threshold must be numeric") from exc
    if not np.isfinite(value):
        raise AnomalyInputError("threshold must be finite")
    return value


def validate_features(features: dict[str, Any], approved_features: list[str]) -> tuple[pd.DataFrame, list[str]]:
    """Validate one scoring row against the feature list saved during training."""
    if not isinstance(features, dict) or not features:
        raise AnomalyInputError("features must be a non-empty object")
    unknown = sorted(set(features) - set(approved_features))
    if unknown:
        raise AnomalyInputError(f"Unsupported feature(s): {', '.join(unknown)}")
    for name, value in features.items():
        if isinstance(value, (dict, list, tuple, set)):
            raise AnomalyInputError(f"Feature '{name}' must be scalar or null")
        if isinstance(value, (int, float)) and not np.isfinite(value):
            raise AnomalyInputError(f"Feature '{name}' must be finite")
    row = {name: features.get(name, np.nan) for name in approved_features}
    if all(pd.isna(value) for value in row.values()):
        raise AnomalyInputError("At least one approved feature value is required")
    return pd.DataFrame([row], columns=approved_features), [name for name in approved_features if name not in features or pd.isna(row[name])]


def score_anomaly(
    features: dict[str, Any],
    *,
    model_dir: str | Path,
    model_version: str,
    threshold: float = 0.0,
) -> AnomalyScore:
    """Score one approved feature row using a persisted model; never retrain."""
    model, metadata = load_anomaly_model(model_dir, model_version)
    approved_features = metadata.get("features")
    if not isinstance(approved_features, list) or not approved_features:
        raise AnomalyModelUnavailable("Anomaly metadata does not contain an approved feature list")
    frame, missing = validate_features(features, approved_features)
    threshold_value = _validate_threshold(threshold)
    try:
        decision = float(model.decision_function(frame)[0])
        prediction = int(model.predict(frame)[0])
    except Exception as exc:
        raise AnomalyModelUnavailable("Anomaly artifact rejected the supplied feature row") from exc
    if not np.isfinite(decision):
        raise AnomalyModelUnavailable("Anomaly model returned a non-finite decision")
    score = -decision
    # Isolation Forest convention: -1 is an outlier and +1 is inlier. The
    # threshold is applied to the inverted decision score for readability.
    status = "anomalous" if score > threshold_value or prediction == -1 else "not_anomalous"
    return AnomalyScore(
        model_version=model_version,
        score=score,
        threshold=threshold_value,
        status=status,
        decision_function=decision,
        feature_count=len(approved_features),
        missing_features=missing,
    )
