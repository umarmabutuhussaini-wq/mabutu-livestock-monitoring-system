"""Inference engine for persisted health-risk models."""

from __future__ import annotations

from dataclasses import dataclass
import json
import logging
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.pipeline import Pipeline

logger = logging.getLogger(__name__)

_BUNDLE_CACHE: dict[tuple[str, str, int], tuple[Pipeline, Any, dict[str, Any]]] = {}


def clear_bundle_cache() -> None:
    """Clear all in-memory cached model bundles."""
    _BUNDLE_CACHE.clear()


class HealthRiskModelUnavailable(RuntimeError):
    """The requested health-risk artifact cannot be safely loaded."""


class HealthRiskInputError(ValueError):
    """The supplied feature input is not valid for the persisted model."""


@dataclass(frozen=True)
class HealthRiskPrediction:
    model_version: str
    prediction: int
    risk_probability: float
    risk_level: str
    target_definition: str
    feature_count: int
    missing_features: list[str]
    is_diagnosis: bool = False

    def as_dict(self) -> dict[str, Any]:
        return {
            "model_version": self.model_version,
            "prediction": self.prediction,
            "risk_probability": self.risk_probability,
            "risk_level": self.risk_level,
            "target_definition": self.target_definition,
            "feature_count": self.feature_count,
            "missing_features": self.missing_features,
            "is_diagnosis": self.is_diagnosis,
            "interpretation": "ML health-risk signal only; not a veterinary diagnosis",
        }


def _metadata_path(model_dir: Path, model_version: str) -> Path:
    return model_dir / f"metadata_{model_version}.json"


def load_health_risk_bundle(
    model_dir: str | Path,
    model_version: str,
) -> tuple[Pipeline, Any, dict[str, Any]]:
    """Load the persisted model pipeline, preprocessing artifact, and metadata."""
    directory = Path(model_dir)
    meta_path = _metadata_path(directory, model_version)
    if not meta_path.exists():
        raise HealthRiskModelUnavailable(f"Metadata is unavailable for model version {model_version}")

    mtime = meta_path.stat().st_mtime_ns
    cache_key = (str(directory.resolve()), model_version, mtime)
    if cache_key in _BUNDLE_CACHE:
        return _BUNDLE_CACHE[cache_key]

    try:
        metadata = json.loads(meta_path.read_text(encoding="utf-8"))
        if metadata.get("model_version") != model_version:
            raise HealthRiskModelUnavailable("Metadata version does not match requested model version")
        model_file = metadata.get("model_file")
        prep_file = metadata.get("preprocessing_file")
        if not model_file or not prep_file:
            raise HealthRiskModelUnavailable("Model or preprocessing artifact filename missing in metadata")
        model_path = directory / model_file
        prep_path = directory / prep_file
        if not model_path.exists() or not prep_path.exists():
            raise HealthRiskModelUnavailable(f"Model or preprocessing artifact is missing on disk")
        model = joblib.load(model_path)
        preprocessing = joblib.load(prep_path)
    except HealthRiskModelUnavailable:
        raise
    except Exception as exc:
        raise HealthRiskModelUnavailable("Model artifact could not be loaded safely") from exc

    if not hasattr(model, "predict") or not hasattr(model, "predict_proba"):
        raise HealthRiskModelUnavailable("Persisted model artifact lacks required inference methods")

    bundle = (model, preprocessing, metadata)
    _BUNDLE_CACHE[cache_key] = bundle
    logger.info("Loaded and cached health-risk bundle for version '%s' from %s", model_version, directory)
    return bundle


def validate_features(features: dict[str, Any], feature_columns: list[str]) -> tuple[pd.DataFrame, list[str]]:
    if not isinstance(features, dict) or not features:
        raise HealthRiskInputError("features must be a non-empty object")
    unknown = sorted(set(features) - set(feature_columns))
    if unknown:
        raise HealthRiskInputError(f"Unsupported feature(s): {', '.join(unknown)}")
    for name, value in features.items():
        if isinstance(value, (dict, list, tuple, set)):
            raise HealthRiskInputError(f"Feature '{name}' must be scalar or null")
        if value is not None and not isinstance(value, (int, float, np.number)):
            raise HealthRiskInputError(f"Feature '{name}' must be numeric")
        if value is not None and not np.isfinite(float(value)):
            raise HealthRiskInputError(f"Feature '{name}' must be finite")

    row = {name: (float(features[name]) if name in features and features[name] is not None else np.nan) for name in feature_columns}
    missing = [name for name in feature_columns if name not in features or features[name] is None or pd.isna(row[name])]
    return pd.DataFrame([row], columns=feature_columns), missing


def predict_health_risk(
    features: dict[str, Any],
    *,
    model_dir: str | Path,
    model_version: str,
    low_threshold: float = 0.33,
    high_threshold: float = 0.66,
) -> HealthRiskPrediction:
    """Predict health-risk probability for one validated feature row."""
    model, _preprocessing, metadata = load_health_risk_bundle(model_dir, model_version)
    feature_columns = metadata.get("feature_columns")
    if not isinstance(feature_columns, list) or not feature_columns:
        raise HealthRiskModelUnavailable("Metadata lacks approved feature_columns")

    frame, missing = validate_features(features, feature_columns)
    try:
        prediction = int(model.predict(frame)[0])
        probability = float(model.predict_proba(frame)[0, 1])
    except Exception as exc:
        raise HealthRiskModelUnavailable("Model rejected feature row during inference") from exc

    if not np.isfinite(probability):
        raise HealthRiskModelUnavailable("Model returned non-finite probability")
    if not (0.0 <= probability <= 1.0):
        raise HealthRiskModelUnavailable("Model returned out-of-bounds probability")

    if probability < low_threshold:
        risk_level = "low"
    elif probability < high_threshold:
        risk_level = "medium"
    else:
        risk_level = "high"

    target_def = "Recorded lameness, mastitis, or other-disease event within the next 7 days"

    return HealthRiskPrediction(
        model_version=model_version,
        prediction=prediction,
        risk_probability=probability,
        risk_level=risk_level,
        target_definition=target_def,
        feature_count=len(feature_columns),
        missing_features=missing,
    )
