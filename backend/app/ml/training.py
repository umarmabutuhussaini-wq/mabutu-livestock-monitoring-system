"""Local model training and evaluation pipeline.

Training is intentionally guarded. It requires explicit target provenance and
usable data; an empty or unverified project dataset fails closed. Test callers
may use controlled fixtures, which are never represented as project evidence.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import GradientBoostingClassifier, IsolationForest, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeClassifier

from app.ml.data_pipeline import LEAKAGE_COLUMNS, fit_preprocessing_metadata, split_by_animal


class TrainingRefused(ValueError):
    """Raised when training cannot safely proceed from the supplied dataset."""


@dataclass(frozen=True)
class TrainingConfig:
    model_version: str = "health-risk-model-v1.0"
    target_column: str = "target_future_event"
    provenance_verified: bool = False
    random_state: int = 42
    min_training_rows: int = 10
    min_test_rows: int = 3


def _validate_version(version: str) -> None:
    if not version or any(character.isspace() for character in version):
        raise TrainingRefused("model_version must be a non-empty identifier without whitespace")


def _usable_frame(frame: pd.DataFrame, config: TrainingConfig) -> pd.DataFrame:
    _validate_version(config.model_version)
    if not config.provenance_verified:
        raise TrainingRefused("Training requires explicit independent target provenance verification")
    if frame.empty:
        raise TrainingRefused("Training refused: dataset is empty")
    if config.target_column not in frame.columns:
        raise TrainingRefused(f"Training refused: missing target column {config.target_column}")
    usable = frame.loc[frame[config.target_column].notna()].copy()
    if usable.empty:
        raise TrainingRefused("Training refused: no labeled examples are available")
    usable[config.target_column] = pd.to_numeric(usable[config.target_column], errors="coerce")
    usable = usable.loc[usable[config.target_column].isin([0, 1])].copy()
    if usable[config.target_column].nunique() != 2:
        raise TrainingRefused("Training requires both negative and positive target classes")
    if "livestock_id" not in usable.columns:
        raise TrainingRefused("Training requires livestock_id for group-aware splitting")
    if usable["livestock_id"].nunique() < 3:
        raise TrainingRefused("Training requires at least three animals for group-aware splitting")
    return usable


def _feature_columns(frame: pd.DataFrame, target_column: str) -> list[str]:
    excluded = set(LEAKAGE_COLUMNS) | {target_column, "livestock_id", "record_date", "date_of_birth"}
    columns = [column for column in frame.columns if column not in excluded]
    if not columns:
        raise TrainingRefused("No non-leakage feature columns are available")
    return columns


def _make_preprocessor(frame: pd.DataFrame, feature_columns: list[str]) -> ColumnTransformer:
    numeric = [column for column in feature_columns if pd.api.types.is_numeric_dtype(frame[column])]
    categorical = [column for column in feature_columns if column not in numeric]
    transformers = []
    if numeric:
        transformers.append(("numeric", Pipeline([
            ("imputer", SimpleImputer(strategy="median")),
            ("scaler", StandardScaler()),
        ]), numeric))
    if categorical:
        transformers.append(("categorical", Pipeline([
            ("imputer", SimpleImputer(strategy="most_frequent", add_indicator=True)),
            ("onehot", OneHotEncoder(handle_unknown="ignore")),
        ]), categorical))
    if not transformers:
        raise TrainingRefused("No usable numeric or categorical features are available")
    return ColumnTransformer(transformers=transformers, remainder="drop")


def _candidate_models(random_state: int) -> dict[str, Any]:
    return {
        "logistic_regression": LogisticRegression(max_iter=1000, class_weight="balanced", random_state=random_state),
        "decision_tree": DecisionTreeClassifier(max_depth=5, class_weight="balanced", random_state=random_state),
        "random_forest": RandomForestClassifier(n_estimators=200, max_depth=8, class_weight="balanced", random_state=random_state, n_jobs=1),
        "gradient_boosting": GradientBoostingClassifier(n_estimators=100, max_depth=3, random_state=random_state),
    }


def _metrics(model: Pipeline, x_test: pd.DataFrame, y_test: pd.Series) -> dict[str, Any]:
    predictions = model.predict(x_test)
    probabilities = model.predict_proba(x_test)[:, 1] if hasattr(model, "predict_proba") else None
    matrix = confusion_matrix(y_test, predictions, labels=[0, 1]).tolist()
    result: dict[str, Any] = {
        "accuracy": float(accuracy_score(y_test, predictions)),
        "precision": float(precision_score(y_test, predictions, zero_division=0)),
        "recall": float(recall_score(y_test, predictions, zero_division=0)),
        "f1_score": float(f1_score(y_test, predictions, zero_division=0)),
        "confusion_matrix": matrix,
        "test_samples": len(y_test),
    }
    if probabilities is not None and y_test.nunique() == 2:
        result["roc_auc"] = float(roc_auc_score(y_test, probabilities))
    else:
        result["roc_auc"] = None
    return result


def _select_model(results: dict[str, dict[str, Any]]) -> str:
    """Select by recall first, then F1, then ROC-AUC; never assume an algorithm."""
    def key(item: tuple[str, dict[str, Any]]) -> tuple[float, float, float]:
        _, metrics = item
        return (
            metrics["recall"],
            metrics["f1_score"],
            metrics["roc_auc"] if metrics["roc_auc"] is not None else -1.0,
        )
    return max(results.items(), key=key)[0]


def train_health_risk_models(
    frame: pd.DataFrame,
    output_dir: str | Path,
    *,
    config: TrainingConfig,
) -> dict[str, Any]:
    """Train/evaluate candidates and persist the selected model and metadata."""
    usable = _usable_frame(frame, config)
    splits = split_by_animal(usable)
    if len(splits["train"]) < config.min_training_rows:
        raise TrainingRefused(f"Training requires at least {config.min_training_rows} training rows")
    if len(splits["test"]) < config.min_test_rows:
        raise TrainingRefused(f"Evaluation requires at least {config.min_test_rows} test rows")
    feature_columns = _feature_columns(usable, config.target_column)
    x_train = splits["train"][feature_columns]
    x_test = splits["test"][feature_columns]
    y_train = splits["train"][config.target_column].astype(int)
    y_test = splits["test"][config.target_column].astype(int)
    if y_train.nunique() != 2 or y_test.nunique() != 2:
        raise TrainingRefused("Train and test splits must each contain both target classes")

    results: dict[str, dict[str, Any]] = {}
    fitted: dict[str, Pipeline] = {}
    for algorithm, estimator in _candidate_models(config.random_state).items():
        model = Pipeline([
            ("preprocessing", _make_preprocessor(splits["train"], feature_columns)),
            ("model", estimator),
        ])
        model.fit(x_train, y_train)
        results[algorithm] = _metrics(model, x_test, y_test)
        fitted[algorithm] = model
    selected_algorithm = _select_model(results)

    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    selected_path = destination / f"health_risk_model_{config.model_version}.joblib"
    preprocessing_path = destination / f"preprocessing_pipeline_{config.model_version}.joblib"
    joblib.dump(fitted[selected_algorithm], selected_path)
    joblib.dump(fitted[selected_algorithm].named_steps["preprocessing"], preprocessing_path)

    anomaly_features = splits["train"][feature_columns]
    anomaly_pipeline = Pipeline([
        ("preprocessing", _make_preprocessor(splits["train"], feature_columns)),
        ("model", IsolationForest(n_estimators=200, contamination="auto", random_state=config.random_state)),
    ])
    anomaly_pipeline.fit(anomaly_features)
    anomaly_path = destination / f"anomaly_model_{config.model_version}.joblib"
    joblib.dump(anomaly_pipeline, anomaly_path)

    metadata = {
        "model_version": config.model_version,
        "pipeline_version": "training-v1",
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "algorithm_selected": selected_algorithm,
        "selection_criteria": "highest recall, then F1-score, then ROC-AUC; recall prioritized because missed high-risk animals are costly",
        "candidate_algorithms": list(results),
        "evaluation": results,
        "target_column": config.target_column,
        "target_provenance_verified": config.provenance_verified,
        "features": feature_columns,
        "training_samples": len(splits["train"]),
        "validation_samples": len(splits["validation"]),
        "test_samples": len(splits["test"]),
        "training_animals": sorted(map(int, splits["train"]["livestock_id"].unique())),
        "validation_animals": sorted(map(int, splits["validation"]["livestock_id"].unique())),
        "test_animals": sorted(map(int, splits["test"]["livestock_id"].unique())),
        "health_risk_model_file": selected_path.name,
        "preprocessing_pipeline_file": preprocessing_path.name,
        "anomaly_model_file": anomaly_path.name,
        "anomaly_algorithm": "isolation_forest",
        "synthetic_data_used": False,
        "external_ai_used": False,
    }
    (destination / f"metadata_{config.model_version}.json").write_text(json.dumps(metadata, indent=2, default=str), encoding="utf-8")
    return metadata


def load_model_bundle(model_dir: str | Path, model_version: str) -> tuple[Pipeline, Pipeline, dict[str, Any]]:
    """Load persisted model artifacts without retraining."""
    directory = Path(model_dir)
    metadata_path = directory / f"metadata_{model_version}.json"
    if not metadata_path.exists():
        raise FileNotFoundError(f"Model metadata not found for version {model_version}")
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    model = joblib.load(directory / metadata["health_risk_model_file"])
    anomaly = joblib.load(directory / metadata["anomaly_model_file"])
    return model, anomaly, metadata
