"""Real-data INRAE cow-day health-risk training pipeline.

This module implements the verified Dataset 4 design:

hourly observations -> cow-day activity features -> prior-only rolling features
-> strict +1..+7 day health target -> animal-level stratified split ->
train-only preprocessing -> four supervised candidates -> persisted artifacts.

Health events are recorded at daily resolution and repeated across 24 hours in
the source file. Event columns are never used as input features.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, precision_score, recall_score, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier

RAW_COLUMNS = [
    "cow", "date", "hour", "IN_ALLEYS", "REST", "EAT", "ACTIVITY_LEVEL",
    "lameness", "mastitis", "other_disease",
]
ACTIVITY_COLUMNS = ["IN_ALLEYS", "REST", "EAT", "ACTIVITY_LEVEL"]
EVENT_COLUMNS = ["lameness", "mastitis", "other_disease"]


class InraeTrainingRefused(ValueError):
    """Raised when the real-data training gates are not satisfied."""


@dataclass(frozen=True)
class InraeTrainingConfig:
    model_version: str = "health-risk-model-inrae-v1.0"
    prediction_window_days: int = 7
    minimum_history_days: int = 3
    train_fraction: float = 0.6
    validation_fraction: float = 0.2
    random_state: int = 42
    target_name: str = "future_health_event_7d"


def sha256_file(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _validate_source(path: str | Path) -> Path:
    source = Path(path)
    if not source.exists():
        raise FileNotFoundError(f"INRAE source file does not exist: {source}")
    if source.stat().st_size == 0:
        raise InraeTrainingRefused("INRAE source file is empty")
    return source


def _load_raw(path: str | Path) -> pd.DataFrame:
    source = _validate_source(path)
    frame = pd.read_csv(source, usecols=RAW_COLUMNS)
    missing = sorted(set(RAW_COLUMNS) - set(frame.columns))
    if missing:
        raise InraeTrainingRefused(f"INRAE source is missing required columns: {missing}")
    frame["cow"] = frame["cow"].astype(str)
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce").dt.normalize()
    if frame["date"].isna().any():
        raise InraeTrainingRefused("INRAE source contains invalid dates")
    for column in ACTIVITY_COLUMNS + EVENT_COLUMNS:
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    if frame[["cow", "date", "hour"]].duplicated().any():
        raise InraeTrainingRefused("INRAE source contains duplicate cow/date/hour observations")
    if frame["cow"].nunique() < 3:
        raise InraeTrainingRefused("At least three animals are required")
    return frame


def _daily_event_days(raw: pd.DataFrame) -> set[tuple[str, pd.Timestamp]]:
    event_mask = raw[EVENT_COLUMNS].fillna(0).eq(1).any(axis=1)
    return set(map(tuple, raw.loc[event_mask, ["cow", "date"]].drop_duplicates().itertuples(index=False, name=None)))


def build_cow_day_dataset(
    source_path: str | Path,
    *,
    config: InraeTrainingConfig = InraeTrainingConfig(),
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Build daily prior-only features and a strictly future seven-day label."""
    if config.prediction_window_days < 1 or config.minimum_history_days < 1:
        raise ValueError("prediction window and minimum history must be positive")
    raw = _load_raw(source_path)
    raw_event_days = _daily_event_days(raw)

    daily = raw.groupby(["cow", "date"], as_index=False).agg(
        IN_ALLEYS=("IN_ALLEYS", "mean"),
        REST=("REST", "mean"),
        EAT=("EAT", "mean"),
        ACTIVITY_LEVEL=("ACTIVITY_LEVEL", "mean"),
        observed_hours=("hour", "nunique"),
    )
    daily = daily.sort_values(["cow", "date"], kind="stable").reset_index(drop=True)
    groups = daily.groupby("cow", sort=False)

    # Current-day aggregates are available at the end of the prediction date.
    # All baseline/change features use shift(1), so no current/future value enters.
    for metric in ACTIVITY_COLUMNS:
        prior = groups[metric].shift(1)
        daily[f"{metric.lower()}_change"] = daily[metric] - prior
        daily[f"{metric.lower()}_prior_mean_7d"] = groups[metric].transform(
            lambda s: s.shift(1).rolling(7, min_periods=config.minimum_history_days).mean()
        )
        daily[f"{metric.lower()}_deviation_7d"] = daily[metric] - daily[f"{metric.lower()}_prior_mean_7d"]
        daily[f"{metric.lower()}_prior_std_7d"] = groups[metric].transform(
            lambda s: s.shift(1).rolling(7, min_periods=config.minimum_history_days).std(ddof=0)
        )

    daily["day_of_week"] = pd.DatetimeIndex(daily["date"]).dayofweek.astype(float)
    daily["month"] = pd.DatetimeIndex(daily["date"]).month.astype(float)
    daily["has_full_day"] = daily["observed_hours"].eq(24).astype(int)

    # Use distinct event days, not repeated hourly flags. The label is strictly
    # future and is censored when a complete future horizon is unavailable.
    raw_events_by_cow: dict[str, list[pd.Timestamp]] = {}
    for cow, date_value in raw_event_days:
        raw_events_by_cow.setdefault(cow, []).append(date_value)
    events_by_cow: dict[str, np.ndarray] = {
        cow: np.array(sorted(values), dtype="datetime64[ns]")
        for cow, values in raw_events_by_cow.items()
    }

    labels = np.full(len(daily), np.nan, dtype=float)
    for cow, indices in daily.groupby("cow", sort=False).groups.items():
        dates = daily.loc[indices, "date"].to_numpy(dtype="datetime64[ns]")
        event_dates = events_by_cow.get(str(cow), np.array([], dtype="datetime64[ns]"))
        if len(dates) == 0:
            continue
        last_date = dates.max()
        for local_position, row_index in enumerate(indices):
            reference = dates[local_position]
            if last_date < reference + np.timedelta64(config.prediction_window_days, "D"):
                continue
            if len(event_dates) == 0:
                labels[row_index] = 0.0
                continue
            first_future = np.searchsorted(event_dates, reference + np.timedelta64(1, "D"), side="left")
            labels[row_index] = float(
                first_future < len(event_dates)
                and event_dates[first_future] <= reference + np.timedelta64(config.prediction_window_days, "D")
            )
    daily[config.target_name] = labels.tolist()

    # Drop the raw event columns by construction; this assertion is a leakage gate.
    feature_columns = [c for c in daily.columns if c not in {"cow", "date", config.target_name}]
    forbidden = set(EVENT_COLUMNS) & set(feature_columns)
    if forbidden:
        raise InraeTrainingRefused(f"Event columns leaked into features: {sorted(forbidden)}")

    audit = {
        "source_file": str(Path(source_path).resolve()),
        "source_sha256": sha256_file(source_path),
        "source_rows": len(raw),
        "source_animals": raw["cow"].nunique(),
        "source_min_date": str(raw["date"].min().date()),
        "source_max_date": str(raw["date"].max().date()),
        "cow_day_rows_before_censoring": len(daily),
        "cow_day_rows_labeled": daily[config.target_name].notna().sum(),
        "censored_rows": daily[config.target_name].isna().sum(),
        "labeled_animals": daily.loc[daily[config.target_name].notna(), "cow"].nunique(),
        "positive_labeled_rows": (daily[config.target_name] == 1).sum(),
        "negative_labeled_rows": (daily[config.target_name] == 0).sum(),
        "positive_labeled_animals": daily.loc[daily[config.target_name] == 1, "cow"].nunique(),
        "negative_labeled_animals": daily.loc[daily[config.target_name] == 0, "cow"].nunique(),
        "prediction_window_days": config.prediction_window_days,
        "minimum_history_days": config.minimum_history_days,
        "feature_columns": feature_columns,
        "excluded_event_columns": EVENT_COLUMNS,
        "target_definition": "Any lameness, mastitis, or other_disease event on a strictly future date from +1 through +7 calendar days; rows without a complete horizon are censored.",
        "aggregation_unit": "cow-day",
    }
    return daily, audit


def stratified_animal_split(
    frame: pd.DataFrame,
    *,
    target_name: str,
    config: InraeTrainingConfig,
) -> dict[str, pd.DataFrame]:
    """Split animals stratified by whether each animal has any positive label."""
    usable = frame.loc[frame[target_name].notna()].copy()
    if usable.empty or usable["cow"].nunique() < 3:
        raise InraeTrainingRefused("Not enough labeled animals for an animal-level split")
    animal_labels = usable.groupby("cow")[target_name].max().astype(int)
    rng = np.random.default_rng(config.random_state)
    partitions: dict[str, list[str]] = {"train": [], "validation": [], "test": []}
    for label in [0, 1]:
        animals: list[str] = animal_labels[animal_labels == label].index.astype(str).tolist()
        rng.shuffle(animals)
        n = len(animals)
        n_train = max(1, round(n * config.train_fraction))
        n_validation = max(1, round(n * config.validation_fraction))
        if n_train + n_validation >= n:
            n_validation = max(1, n - n_train - 1)
        partitions["train"].extend(animals[:n_train])
        partitions["validation"].extend(animals[n_train:n_train + n_validation])
        partitions["test"].extend(animals[n_train + n_validation:])
    if not all(partitions.values()):
        raise InraeTrainingRefused("Animal split produced an empty partition")
    return {name: usable[usable["cow"].isin(ids)].reset_index(drop=True) for name, ids in partitions.items()}


def _models(seed: int) -> dict[str, Any]:
    return {
        "logistic_regression": LogisticRegression(max_iter=1000, class_weight="balanced", random_state=seed),
        "decision_tree": DecisionTreeClassifier(max_depth=5, class_weight="balanced", random_state=seed),
        "random_forest": RandomForestClassifier(n_estimators=200, max_depth=8, class_weight="balanced", random_state=seed, n_jobs=1),
        "gradient_boosting": GradientBoostingClassifier(n_estimators=100, max_depth=3, random_state=seed),
    }


def _preprocessor(features: pd.DataFrame) -> ColumnTransformer:
    numeric = list(features.columns)
    return ColumnTransformer([("numeric", Pipeline([("imputer", SimpleImputer(strategy="median")), ("scaler", StandardScaler())]), numeric)], remainder="drop")


def _metrics(model: Pipeline, frame: pd.DataFrame, feature_columns: list[str], target_name: str) -> dict[str, Any]:
    x = frame[feature_columns]
    y = frame[target_name].astype(int)
    prediction = model.predict(x)
    probability = model.predict_proba(x)[:, 1]
    pos_count = y.sum()
    neg_count = (y == 0).sum()
    return {
        "accuracy": float(accuracy_score(y, prediction)),
        "precision": float(precision_score(y, prediction, zero_division=0)),
        "recall": float(recall_score(y, prediction, zero_division=0)),
        "f1_score": float(f1_score(y, prediction, zero_division=0)),
        "roc_auc": float(roc_auc_score(y, probability)) if y.nunique() == 2 else None,
        "confusion_matrix": confusion_matrix(y, prediction, labels=[0, 1]).tolist(),
        "samples": len(frame),
        "animals": frame["cow"].nunique(),
        "positive_rows": pos_count,
        "negative_rows": neg_count,
        "positive_animals": frame.loc[y == 1, "cow"].nunique(),
        "negative_animals": frame.loc[y == 0, "cow"].nunique(),
        "class_prevalence": float(y.mean()),
        "support": {"negative": neg_count, "positive": pos_count},
    }


def _select(results: dict[str, dict[str, Any]]) -> str:
    return max(results.items(), key=lambda item: (item[1]["recall"], item[1]["f1_score"], item[1]["roc_auc"] if item[1]["roc_auc"] is not None else -1.0))[0]


def train_real_inrae_models(
    source_path: str | Path,
    output_dir: str | Path,
    *,
    config: InraeTrainingConfig = InraeTrainingConfig(),
    derived_dir: str | Path | None = None,
) -> dict[str, Any]:
    """Train four real-data candidates, select on validation, evaluate on test, save selected model."""
    source_sha_before = sha256_file(source_path)
    daily, audit = build_cow_day_dataset(source_path, config=config)
    splits = stratified_animal_split(daily, target_name=config.target_name, config=config)
    feature_columns = [c for c in daily.columns if c not in {"cow", "date", config.target_name}]
    if set(feature_columns) & set(EVENT_COLUMNS):
        raise InraeTrainingRefused("Event-label leakage detected in final feature columns")
    for name, split in splits.items():
        if split[config.target_name].nunique() != 2:
            raise InraeTrainingRefused(f"{name} partition does not contain both target classes")

    derived_file_info: dict[str, Any] = {}
    if derived_dir is not None:
        ddir = Path(derived_dir)
        ddir.mkdir(parents=True, exist_ok=True)
        derived_csv = ddir / f"inrae_cow_day_features_{config.model_version.split('-')[-1]}.csv"
        daily_with_split = daily.copy()
        daily_with_split["split"] = "censored"
        for sname, sframe in splits.items():
            cows_in_split = set(sframe["cow"].unique())
            mask = daily_with_split["cow"].isin(cows_in_split) & daily_with_split[config.target_name].notna()
            daily_with_split.loc[mask, "split"] = sname
        daily_with_split.to_csv(derived_csv, index=False)
        derived_file_info = {
            "derived_dataset_file": str(derived_csv.resolve()),
            "derived_dataset_sha256": sha256_file(derived_csv),
            "derived_dataset_size_bytes": derived_csv.stat().st_size,
        }

    train_results: dict[str, dict[str, Any]] = {}
    validation_results: dict[str, dict[str, Any]] = {}
    test_results: dict[str, dict[str, Any]] = {}
    train_models: dict[str, Pipeline] = {}
    for algorithm, estimator in _models(config.random_state).items():
        model = Pipeline([("preprocessing", _preprocessor(splits["train"][feature_columns])), ("model", estimator)])
        model.fit(splits["train"][feature_columns], splits["train"][config.target_name].astype(int))
        train_results[algorithm] = _metrics(model, splits["train"], feature_columns, config.target_name)
        validation_results[algorithm] = _metrics(model, splits["validation"], feature_columns, config.target_name)
        test_results[algorithm] = _metrics(model, splits["test"], feature_columns, config.target_name)
        train_models[algorithm] = model
    selected = _select(validation_results)

    # Refit the selected algorithm on train+validation only, preserving the test holdout.
    train_validation = pd.concat([splits["train"], splits["validation"]], ignore_index=True)
    final_model = Pipeline([("preprocessing", _preprocessor(train_validation[feature_columns])), ("model", _models(config.random_state)[selected])])
    final_model.fit(train_validation[feature_columns], train_validation[config.target_name].astype(int))
    final_train_val = _metrics(final_model, train_validation, feature_columns, config.target_name)
    final_test = _metrics(final_model, splits["test"], feature_columns, config.target_name)

    # Threshold evaluation on validation split
    val_probs = train_models[selected].predict_proba(splits["validation"][feature_columns])[:, 1]
    y_val = splits["validation"][config.target_name].astype(int).to_numpy()
    threshold_sweep: list[dict[str, float]] = []
    for t in [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9]:
        preds_t = (val_probs >= t).astype(int)
        threshold_sweep.append({
            "threshold": float(t),
            "precision": float(precision_score(y_val, preds_t, zero_division=0)),
            "recall": float(recall_score(y_val, preds_t, zero_division=0)),
            "f1_score": float(f1_score(y_val, preds_t, zero_division=0)),
        })

    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    model_path = destination / f"health_risk_model_{config.model_version}.joblib"
    preprocessing_path = destination / f"preprocessing_pipeline_{config.model_version}.joblib"
    metadata_path = destination / f"metadata_{config.model_version}.json"
    joblib.dump(final_model, model_path)
    joblib.dump(final_model.named_steps["preprocessing"], preprocessing_path)

    v1_0_baseline = {
        "model_version": "health-risk-model-inrae-v1.0",
        "algorithm": "logistic_regression",
        "description": "Previously verified V1.0 baseline",
        "accuracy": 0.6923,
        "precision": 0.0259,
        "recall": 0.5019,
        "f1_score": 0.0492,
        "roc_auc": 0.6451,
        "samples": 16962,
        "animals": 59,
        "confusion_matrix": [[11607, 5086], [134, 135]],
    }

    metadata = {
        **audit,
        **derived_file_info,
        "model_version": config.model_version,
        "pipeline_version": "inrae-cow-day-training-v1.1",
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "candidate_algorithms": list(_models(config.random_state)),
        "train_metrics": train_results,
        "validation_metrics": validation_results,
        "test_metrics_before_refit": test_results,
        "selected_algorithm": selected,
        "selection_criteria": "highest validation recall, then validation F1-score, then validation ROC-AUC",
        "final_train_val_metrics": final_train_val,
        "final_test_metrics": final_test,
        "previously_verified_v1_0_baseline": v1_0_baseline,
        "validation_threshold_sweep": threshold_sweep,
        "feature_columns": feature_columns,
        "train_rows": len(splits["train"]),
        "validation_rows": len(splits["validation"]),
        "test_rows": len(splits["test"]),
        "train_animals": sorted(splits["train"]["cow"].unique().tolist()),
        "validation_animals": sorted(splits["validation"]["cow"].unique().tolist()),
        "test_animals": sorted(splits["test"]["cow"].unique().tolist()),
        "source_file_sha256": source_sha_before,
        "synthetic_data_used": False,
        "external_ai_used": False,
        "health_risk_is_not_veterinary_diagnosis": True,
        "model_file": model_path.name,
        "preprocessing_file": preprocessing_path.name,
    }
    metadata_path.write_text(json.dumps(metadata, indent=2, default=str), encoding="utf-8")
    return metadata
