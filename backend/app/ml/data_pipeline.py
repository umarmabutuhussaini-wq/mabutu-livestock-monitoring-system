"""Auditable data preparation for livestock ML models.

This module transforms exported records into validated, leakage-aware feature tables
and records rejected rows instead of silently deleting them.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Iterable, cast
import json

import numpy as np
import pandas as pd

REQUIRED_COLUMNS = ("livestock_id", "record_date")
IDENTITY_COLUMNS = ("livestock_id", "species", "breed", "sex", "date_of_birth", "farm_id")
RAW_FEATURE_COLUMNS = (
    "body_temp_c", "heart_rate_bpm", "respiratory_rate", "weight_kg",
    "height_cm", "body_condition", "water_intake_l", "feed_intake_kg",
    "movement_score", "rest_time_h", "rumination_min", "activity_level",
    "stress_level", "appetite", "daily_health_score", "growth_rate_kg",
)
LEAKAGE_COLUMNS = (
    "diagnosis", "symptoms", "clinical_notes", "lab_results", "is_abnormal",
    "disease_prediction", "risk_score", "risk_level", "alert_created_at",
    "treatment_status", "future_event",
)
CATEGORY_VALUES = {
    "species": {"cattle", "pig", "poultry", "goat", "sheep", "horse"},
    "sex": {"male", "female"},
    "activity_level": {"very_low", "low", "normal", "high", "very_high"},
    "stress_level": {"none", "low", "moderate", "high", "severe"},
    "appetite": {"excellent", "good", "fair", "poor", "none"},
}
NUMERIC_BOUNDS = {
    "body_temp_c": (25.0, 45.0),
    "heart_rate_bpm": (1.0, 300.0),
    "respiratory_rate": (1.0, 150.0),
    "weight_kg": (0.01, 2000.0),
    "height_cm": (0.01, 300.0),
    "body_condition": (1.0, 5.0),
    "water_intake_l": (0.0, 500.0),
    "feed_intake_kg": (0.0, 200.0),
    "movement_score": (0.0, 100.0),
    "rest_time_h": (0.0, 24.0),
    "rumination_min": (0.0, 1440.0),
    "daily_health_score": (0.0, 100.0),
    "growth_rate_kg": (-100.0, 100.0),
}


@dataclass(frozen=True)
class ValidationIssue:
    row_number: int
    code: str
    column: str | None
    message: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "row_number": self.row_number,
            "code": self.code,
            "column": self.column,
            "message": self.message,
        }


@dataclass
class ValidationResult:
    valid_rows: pd.DataFrame
    rejected_rows: pd.DataFrame
    issues: list[ValidationIssue]

    @property
    def summary(self) -> dict[str, int]:
        return {
            "input_rows": len(self.valid_rows) + len(self.rejected_rows),
            "valid_rows": len(self.valid_rows),
            "rejected_rows": len(self.rejected_rows),
            "issue_count": len(self.issues),
        }


def load_csv(path: str | Path) -> pd.DataFrame:
    """Load an exported real-data CSV without inventing missing records."""
    source = Path(path)
    if not source.exists():
        raise FileNotFoundError(f"Dataset source does not exist: {source}")
    if source.suffix.lower() != ".csv":
        raise ValueError("Data pipeline currently accepts CSV exports only")
    return pd.read_csv(source)


def validate_records(
    frame: pd.DataFrame,
    *,
    known_livestock_ids: Iterable[int] | None = None,
    today: date | None = None,
) -> ValidationResult:
    """Validate exported records and return explicit rejected rows/issues."""
    if not isinstance(frame, pd.DataFrame):
        raise TypeError("frame must be a pandas DataFrame")
    today = today or date.today()
    working = frame.copy().reset_index(drop=False).rename(columns={"index": "_source_index"})
    issues: list[ValidationIssue] = []
    rejected_indices: set[int] = set()

    for column in REQUIRED_COLUMNS:
        if column not in working.columns:
            raise ValueError(f"Missing required column: {column}")

    if working.empty:
        return ValidationResult(working.drop(columns=["_source_index"]), working.iloc[0:0], [])

    for idx, value in working["livestock_id"].items():
        idx_int = int(cast(Any, idx))
        try:
            animal_id = int(value)
            if animal_id <= 0:
                raise ValueError
        except (TypeError, ValueError):
            rejected_indices.add(idx_int)
            issues.append(ValidationIssue(int(working["_source_index"].iloc[idx_int]), "invalid_animal_id", "livestock_id", "livestock_id must be a positive integer"))

    dates = pd.to_datetime(working["record_date"], errors="coerce")
    for idx, value in dates.items():
        idx_int = int(cast(Any, idx))
        if pd.isna(value):
            rejected_indices.add(idx_int)
            issues.append(ValidationIssue(int(working["_source_index"].iloc[idx_int]), "invalid_date", "record_date", "record_date is missing or malformed"))
        elif value.date() > today:
            rejected_indices.add(idx_int)
            issues.append(ValidationIssue(int(working["_source_index"].iloc[idx_int]), "future_date", "record_date", "record_date cannot be in the future"))
    working["record_date"] = cast(Any, dates.dt).date

    known = set(known_livestock_ids) if known_livestock_ids is not None else None
    if known is not None:
        for idx, value in working["livestock_id"].items():
            idx_int = int(cast(Any, idx))
            try:
                is_unknown = int(value) not in known
            except (TypeError, ValueError):
                is_unknown = False
            if is_unknown:
                rejected_indices.add(idx_int)
                issues.append(ValidationIssue(int(working["_source_index"].iloc[idx_int]), "unknown_animal", "livestock_id", "livestock_id does not reference an existing animal"))

    for column, (minimum, maximum) in NUMERIC_BOUNDS.items():
        if column not in working.columns:
            continue
        numeric = pd.to_numeric(working[column], errors="coerce")
        malformed = working[column].notna() & numeric.isna()
        outside = numeric.notna() & ((numeric < minimum) | (numeric > maximum))
        for idx in working.index[malformed | outside]:
            idx_int = int(idx)
            rejected_indices.add(idx_int)
            code = "malformed_numeric" if malformed.loc[idx_int] else "impossible_numeric"
            message = f"{column} must be numeric" if code == "malformed_numeric" else f"{column} must be between {minimum} and {maximum}"
            issues.append(ValidationIssue(int(working["_source_index"].iloc[idx_int]), code, column, message))
        working[column] = numeric

    for column, allowed in CATEGORY_VALUES.items():
        if column not in working.columns:
            continue
        invalid = working[column].notna() & ~working[column].isin(allowed)
        for idx in working.index[invalid]:
            idx_int = int(idx)
            rejected_indices.add(idx_int)
            issues.append(ValidationIssue(int(working["_source_index"].iloc[idx_int]), "invalid_category", column, f"{column} is not in the supported category set"))

    duplicate_mask = working.duplicated(subset=["livestock_id", "record_date"], keep="first")
    for idx in working.index[duplicate_mask]:
        idx_int = int(idx)
        rejected_indices.add(idx_int)
        issues.append(ValidationIssue(int(working["_source_index"].iloc[idx_int]), "duplicate_observation", None, "duplicate livestock_id and record_date; first row retained"))

    rejected = working.loc[sorted(rejected_indices)].copy()
    valid = working.drop(index=sorted(rejected_indices)).copy()
    for output in (valid, rejected):
        if "_source_index" in output.columns:
            output.drop(columns=["_source_index"], inplace=True)
    return ValidationResult(valid.reset_index(drop=True), rejected.reset_index(drop=True), issues)


def clean_records(result: ValidationResult) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Apply only documented, deterministic cleaning rules.

    Required/invalid rows are already separated by validation. Missing optional
    measurements remain missing; they are not imputed at this stage.
    """
    cleaned = result.valid_rows.copy()
    rejected = result.rejected_rows.copy()
    if not cleaned.empty:
        cleaned["livestock_id"] = cleaned["livestock_id"].astype(int)
        cleaned["record_date"] = pd.to_datetime(cleaned["record_date"]).dt.date
        cleaned = cleaned.sort_values(["livestock_id", "record_date"], kind="stable").reset_index(drop=True)
    return cleaned, rejected


def _age_years(record_date: pd.Series, dob: pd.Series) -> pd.Series:
    parsed_dob = pd.to_datetime(dob, errors="coerce")
    parsed_date = pd.to_datetime(record_date, errors="coerce")
    return (parsed_date - parsed_dob).dt.days / 365.25


def engineer_features(
    records: pd.DataFrame,
    *,
    animals: pd.DataFrame | None = None,
    minimum_history: int = 3,
) -> pd.DataFrame:
    """Create meaningful point-in-time features using prior rows only."""
    if minimum_history < 1:
        raise ValueError("minimum_history must be positive")
    if records.empty:
        return records.copy()
    data = records.copy().sort_values(["livestock_id", "record_date"], kind="stable").reset_index(drop=True)
    data["record_date"] = pd.to_datetime(data["record_date"])
    grouped = data.groupby("livestock_id", sort=False)
    data["observation_count_before"] = grouped.cumcount()
    data["days_since_previous_observation"] = cast(Any, grouped["record_date"].diff().dt).days

    if animals is not None and not animals.empty:
        animal_cols = [c for c in ["livestock_id", "species", "breed", "sex", "date_of_birth", "farm_id"] if c in animals.columns]
        data = data.drop(columns=[c for c in animal_cols if c != "livestock_id" and c in data.columns], errors="ignore")
        data = data.merge(animals[animal_cols].drop_duplicates("livestock_id"), on="livestock_id", how="left", validate="many_to_one")
        if "date_of_birth" in data.columns:
            data["age_years"] = _age_years(data["record_date"], data["date_of_birth"])

    for metric in [c for c in RAW_FEATURE_COLUMNS if c in data.columns and c not in CATEGORY_VALUES]:
        prior = grouped[metric].shift(1)
        data[f"{metric}_change"] = data[metric] - prior
        # shift first so current/future observations never enter the baseline.
        data[f"{metric}_historical_mean"] = grouped[metric].transform(lambda values: values.shift(1).expanding(min_periods=minimum_history).mean())
        data[f"{metric}_deviation_from_baseline"] = data[metric] - data[f"{metric}_historical_mean"]

    for metric in ["activity_level", "stress_level", "appetite"]:
        if metric in data.columns:
            data[f"{metric}_changed_from_previous"] = grouped[metric].transform(lambda values: values.ne(values.shift(1)).where(values.notna() & values.shift(1).notna(), np.nan))

    data["record_date"] = cast(Any, data["record_date"].dt).date
    return data


def create_future_event_target(
    records: pd.DataFrame,
    *,
    outcome_column: str = "is_abnormal",
    prediction_window_days: int = 7,
) -> pd.Series:
    """Create a target from a later recorded outcome, never the current row.

    This target is only defensible when ``outcome_column`` is independently
    recorded as a future event. The default legacy ``is_abnormal`` field must
    be reviewed for provenance before training.
    """
    if prediction_window_days < 1:
        raise ValueError("prediction_window_days must be positive")
    if outcome_column not in records.columns:
        raise ValueError(f"Outcome column is required: {outcome_column}")
    if records.empty:
        return pd.Series(dtype="Int64", index=records.index, name="target_future_event")
    data = records.copy()
    data["record_date"] = pd.to_datetime(data["record_date"])
    data["_outcome"] = data[outcome_column].fillna(False).astype(bool)
    target = pd.Series(pd.NA, index=data.index, dtype="Int64", name="target_future_event")
    for animal_id, group in data.groupby("livestock_id", sort=False):
        indices = list(group.sort_values("record_date").index)
        last_observed_date = data.loc[indices, "record_date"].max()
        window = pd.Timedelta(prediction_window_days, unit="D")
        for position, index in enumerate(indices):
            reference_date = pd.Timestamp(cast(Any, data.at[index, "record_date"]))
            if last_observed_date < reference_date + window:
                continue
            future_dates = data.loc[indices, "record_date"]
            mask = (future_dates > reference_date) & (future_dates <= reference_date + window)
            target.at[index] = int(bool(data.loc[future_dates.index[mask], "_outcome"].any()))
    return target


def split_by_animal(
    frame: pd.DataFrame,
    *,
    group_column: str = "livestock_id",
    train_fraction: float = 0.6,
    validation_fraction: float = 0.2,
) -> dict[str, pd.DataFrame]:
    """Deterministically split whole animals, preventing animal leakage."""
    if not 0 < train_fraction < 1 or not 0 <= validation_fraction < 1 or train_fraction + validation_fraction >= 1:
        raise ValueError("fractions must satisfy 0 < train < 1 and train + validation < 1")
    if group_column not in frame.columns:
        raise ValueError(f"Missing group column: {group_column}")
    groups = sorted(frame[group_column].dropna().unique().tolist())
    if len(groups) < 3:
        raise ValueError("At least three animals are required for train/validation/test splitting")
    train_count = max(1, int(len(groups) * train_fraction))
    validation_count = max(1, int(len(groups) * validation_fraction))
    if train_count + validation_count >= len(groups):
        validation_count = max(1, len(groups) - train_count - 1)
    train_groups = set(groups[:train_count])
    validation_groups = set(groups[train_count:train_count + validation_count])
    test_groups = set(groups[train_count + validation_count:])
    return {
        "train": frame[frame[group_column].isin(train_groups)].reset_index(drop=True),
        "validation": frame[frame[group_column].isin(validation_groups)].reset_index(drop=True),
        "test": frame[frame[group_column].isin(test_groups)].reset_index(drop=True),
    }


def fit_preprocessing_metadata(train_frame: pd.DataFrame) -> dict[str, Any]:
    """Record train-only preprocessing choices for model reproducibility."""
    numeric = [c for c in train_frame.columns if pd.api.types.is_numeric_dtype(train_frame[c]) and c not in {"livestock_id", "target_future_event"}]
    categorical = [c for c in train_frame.columns if c in CATEGORY_VALUES]
    return {
        "version": "preprocessing-v1",
        "numeric_features": numeric,
        "categorical_features": categorical,
        "missing_numeric_strategy": "retain_missing_for_training_pipeline; model training must fit imputation on train only",
        "missing_categorical_strategy": "retain_missing category for explicit preprocessing",
        "fit_source": "training_split_only",
        "model_training_performed": False,
    }


def dataset_summary(frame: pd.DataFrame, *, target_column: str = "target_future_event") -> dict[str, Any]:
    """Return auditable counts without claiming model performance."""
    target = frame[target_column] if target_column in frame.columns else pd.Series(dtype="Int64")
    counts = target.dropna().astype(int).value_counts().to_dict()
    return {
        "rows": len(frame),
        "animals": frame["livestock_id"].nunique() if "livestock_id" in frame.columns else 0,
        "observations": len(frame),
        "positive_examples": counts.get(1, 0),
        "negative_examples": counts.get(0, 0),
        "missing_labels": target.isna().sum(),
        "feature_columns": [c for c in frame.columns if c not in LEAKAGE_COLUMNS and c != target_column],
    }


def write_artifacts(
    output_dir: str | Path,
    *,
    validated: pd.DataFrame,
    cleaned: pd.DataFrame,
    engineered: pd.DataFrame,
    splits: dict[str, pd.DataFrame] | None,
    metadata: dict[str, Any],
) -> None:
    """Write controlled local artifacts; no model or prediction is written."""
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    validated.to_csv(destination / "validated_dataset.csv", index=False)
    cleaned.to_csv(destination / "cleaned_dataset.csv", index=False)
    engineered.to_csv(destination / "engineered_features.csv", index=False)
    if splits:
        for name, split in splits.items():
            split.to_csv(destination / f"{name}_split.csv", index=False)
    (destination / "dataset_metadata.json").write_text(json.dumps(metadata, indent=2, default=str), encoding="utf-8")


def records_from_orm(rows: Iterable[Any]) -> pd.DataFrame:
    """Convert HealthRecord ORM rows to a raw export without adding fields."""
    output = []
    for row in rows:
        output.append({
            column: getattr(row, column, None)
            for column in ("livestock_id", "record_date", *RAW_FEATURE_COLUMNS, "diagnosis", "symptoms", "clinical_notes", "lab_results", "is_abnormal")
        })
    return pd.DataFrame(output)
