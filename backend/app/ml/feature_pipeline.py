"""Production feature extraction, historical window building, and leakage prevention pipeline.

Implements the verified INRAE Dataset 4 cow-day health-risk contract:
- CowDayAggregator: hourly observations -> cow-day arithmetic means & calendar metrics
- HistoricalWindowBuilder: prior-only rolling statistics (shift(1) + rolling(7, min_periods=3))
- LeakageGuard: strictly prevents future data, same-day baseline contamination, and clinical labels
- V1FeatureAssembler: emits the exact 24-feature contract matching V1.0 persisted model

Guarantees 100% mathematical parity with inrae_training.py and zero train-serve skew.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from typing import Any, Iterable, Sequence

import numpy as np
import pandas as pd

# The exact 24-feature contract from V1.0 model metadata
V1_FEATURE_COLUMNS: list[str] = [
    "IN_ALLEYS",
    "REST",
    "EAT",
    "ACTIVITY_LEVEL",
    "observed_hours",
    "in_alleys_change",
    "in_alleys_prior_mean_7d",
    "in_alleys_deviation_7d",
    "in_alleys_prior_std_7d",
    "rest_change",
    "rest_prior_mean_7d",
    "rest_deviation_7d",
    "rest_prior_std_7d",
    "eat_change",
    "eat_prior_mean_7d",
    "eat_deviation_7d",
    "eat_prior_std_7d",
    "activity_level_change",
    "activity_level_prior_mean_7d",
    "activity_level_deviation_7d",
    "activity_level_prior_std_7d",
    "day_of_week",
    "month",
    "has_full_day",
]

RAW_ACTIVITY_METRICS: list[str] = ["in_alleys", "rest", "eat", "activity_level"]
UPPER_ACTIVITY_METRICS: list[str] = ["IN_ALLEYS", "REST", "EAT", "ACTIVITY_LEVEL"]

FORBIDDEN_CLINICAL_COLUMNS: set[str] = {
    "lameness",
    "mastitis",
    "other_disease",
    "ok",
    "oestrus",
    "calving",
    "lps",
    "acidosis",
    "accidents",
    "disturbance",
    "mixing",
    "management_changes",
    "diagnosis",
    "treatment",
    "treatment_notes",
    "future_health_event_7d",
}


class LeakageError(ValueError):
    """Raised when data leakage or forbidden clinical labels are detected."""


class FeatureAssemblyError(ValueError):
    """Raised when feature aggregation or assembly requirements cannot be satisfied."""


@dataclass(frozen=True)
class FeatureAssemblyMetadata:
    """Metadata describing the feature assembly provenance and history coverage."""
    cow_id: str
    target_date: str
    observed_hours: int
    has_full_day: bool
    history_days_available: int
    has_sufficient_history: bool
    feature_count: int
    pipeline_version: str = "inrae-cow-day-feature-assembler-v1.0"
    model_contract_version: str = "health-risk-model-inrae-v1.0"

    def as_dict(self) -> dict[str, Any]:
        return {
            "cow_id": self.cow_id,
            "target_date": self.target_date,
            "observed_hours": self.observed_hours,
            "has_full_day": self.has_full_day,
            "history_days_available": self.history_days_available,
            "has_sufficient_history": self.has_sufficient_history,
            "feature_count": self.feature_count,
            "pipeline_version": self.pipeline_version,
            "model_contract_version": self.model_contract_version,
        }


class LeakageGuard:
    """Rigorous gate preventing temporal, target, and clinical leakage."""

    @staticmethod
    def assert_no_clinical_labels(columns: Iterable[str], *, strict: bool = True) -> list[str]:
        """Verify that no clinical, diagnostic, or target event labels enter features."""
        detected = [c for c in columns if c.lower() in FORBIDDEN_CLINICAL_COLUMNS]
        if detected and strict:
            raise LeakageError(
                f"Data leakage gate violation: forbidden clinical/target columns detected: {detected}"
            )
        return detected

    @staticmethod
    def assert_no_future_data(
        dates: pd.Series | Sequence[date | datetime | str],
        target_date: date | datetime | pd.Timestamp | str,
    ) -> None:
        """Verify that no observations from dates strictly after target_date exist."""
        target_ts = pd.to_datetime(target_date).normalize()
        date_series = pd.to_datetime(pd.Series(dates)).dt.normalize()
        future_mask = date_series > target_ts
        if future_mask.any():
            future_dates = date_series[future_mask].dt.strftime("%Y-%m-%d").unique().tolist()
            raise LeakageError(
                f"Data leakage gate violation: future observations detected beyond target date {target_ts.date()}: {future_dates}"
            )

    @staticmethod
    def assert_prior_only_window(
        window_dates: Sequence[date | datetime | pd.Timestamp | str],
        target_date: date | datetime | pd.Timestamp | str,
    ) -> None:
        """Verify that historical rolling window dates are strictly strictly prior (< target_date)."""
        target_ts = pd.to_datetime(target_date).normalize()
        for d in window_dates:
            d_ts = pd.to_datetime(d).normalize()
            if d_ts >= target_ts:
                raise LeakageError(
                    f"Data leakage gate violation: historical window contains current or future date {d_ts.date()} (target is {target_ts.date()})"
                )

    @classmethod
    def sanitize_raw_frame(cls, frame: pd.DataFrame) -> pd.DataFrame:
        """Remove any forbidden columns from raw DataFrame and return a safe copy."""
        leakage = [c for c in frame.columns if c.lower() in FORBIDDEN_CLINICAL_COLUMNS]
        if leakage:
            return frame.drop(columns=leakage).copy()
        return frame.copy()


class CowDayAggregator:
    """Aggregates raw hourly activity observations into daily cow-day summaries."""

    @staticmethod
    def normalize_input_frame(frame: pd.DataFrame) -> pd.DataFrame:
        """Normalize column names and data types from various sources."""
        df = frame.copy()
        # Case-insensitive column resolution
        col_map: dict[str, str] = {}
        for col in df.columns:
            lower = col.lower()
            if lower in ("cow", "source_cow_id", "animal_id"):
                col_map[col] = "cow"
            elif lower in ("date", "observation_date"):
                col_map[col] = "date"
            elif lower in ("hour", "observation_hour"):
                col_map[col] = "hour"
            elif lower == "in_alleys":
                col_map[col] = "IN_ALLEYS"
            elif lower == "rest":
                col_map[col] = "REST"
            elif lower == "eat":
                col_map[col] = "EAT"
            elif lower == "activity_level":
                col_map[col] = "ACTIVITY_LEVEL"

        df = df.rename(columns=col_map)
        required = {"cow", "date", "hour", "IN_ALLEYS", "REST", "EAT", "ACTIVITY_LEVEL"}
        missing = required - set(df.columns)
        if missing:
            raise FeatureAssemblyError(f"Raw observations missing required fields: {sorted(missing)}")

        # Strict clinical leakage gate: forbidden clinical/target columns are rejected
        LeakageGuard.assert_no_clinical_labels(df.columns, strict=True)

        df["cow"] = df["cow"].astype(str)
        df["date"] = pd.to_datetime(df["date"], errors="coerce").dt.normalize()
        if df["date"].isna().any():
            raise FeatureAssemblyError("Raw observations contain invalid or unparseable dates")

        df["hour"] = pd.to_numeric(df["hour"], errors="coerce")
        if df["hour"].isna().any():
            raise FeatureAssemblyError("Raw observations contain invalid hour values")
        df["hour"] = df["hour"].astype(int)

        # Enforce INRAE 1..24 hour semantics
        invalid_hours = df.loc[~df["hour"].between(1, 24), "hour"].tolist()
        if invalid_hours:
            raise FeatureAssemblyError(
                f"INRAE hour convention violation: hours must be in 1..24, found: {invalid_hours[:5]}"
            )

        duration_metrics = ["IN_ALLEYS", "REST", "EAT"]
        for metric in UPPER_ACTIVITY_METRICS:
            df[metric] = pd.to_numeric(df[metric], errors="coerce")
            if df[metric].isna().any():
                raise FeatureAssemblyError(f"Metric '{metric}' contains missing or non-numeric values")
            if not np.isfinite(df[metric]).all():
                raise FeatureAssemblyError(f"Metric '{metric}' contains non-finite values")

        for metric in duration_metrics:
            if (df[metric] < 0).any():
                raise FeatureAssemblyError(f"Duration metric '{metric}' cannot be negative")

        # Disallow conflicting duplicate (cow, date, hour)
        if df.duplicated(subset=["cow", "date", "hour"]).any():
            raise FeatureAssemblyError("Raw observations contain duplicate (cow, date, hour) entries")

        return df

    @classmethod
    def aggregate(cls, raw: pd.DataFrame) -> pd.DataFrame:
        """Aggregate hourly observations to cow-day arithmetic means and metadata.
        
        Matches exactly the aggregation step in inrae_training.build_cow_day_dataset:
        - IN_ALLEYS: mean
        - REST: mean
        - EAT: mean
        - ACTIVITY_LEVEL: mean
        - observed_hours: unique hour count (1..24)
        - day_of_week: date.dt.dayofweek (float)
        - month: date.dt.month (float)
        - has_full_day: observed_hours == 24 (int)
        """
        df = cls.normalize_input_frame(raw)

        daily = df.groupby(["cow", "date"], as_index=False).agg(
            IN_ALLEYS=("IN_ALLEYS", "mean"),
            REST=("REST", "mean"),
            EAT=("EAT", "mean"),
            ACTIVITY_LEVEL=("ACTIVITY_LEVEL", "mean"),
            observed_hours=("hour", "nunique"),
        )
        daily = daily.sort_values(["cow", "date"], kind="stable").reset_index(drop=True)
        daily["day_of_week"] = pd.DatetimeIndex(daily["date"]).dayofweek.astype(float)
        daily["month"] = pd.DatetimeIndex(daily["date"]).month.astype(float)
        daily["has_full_day"] = daily["observed_hours"].eq(24).astype(int)
        return daily


class HistoricalWindowBuilder:
    """Constructs prior-only rolling windows over chronological cow-day observation rows."""

    def __init__(self, window_size: int = 7, min_periods: int = 3):
        if window_size < 1:
            raise ValueError("window_size must be >= 1")
        if min_periods < 1:
            raise ValueError("min_periods must be >= 1")
        self.window_size = window_size
        self.min_periods = min_periods

    def build_features(self, daily: pd.DataFrame) -> pd.DataFrame:
        """Compute change and prior-only rolling mean/std/deviation for each animal.
        
        Matches exactly the mathematical logic in inrae_training.build_cow_day_dataset:
        - groups = daily.groupby('cow', sort=False)
        - prior = groups[metric].shift(1)
        - change = metric - prior
        - prior_mean_7d = groups[metric].transform(lambda s: s.shift(1).rolling(7, min_periods=3).mean())
        - deviation_7d = metric - prior_mean_7d
        - prior_std_7d = groups[metric].transform(lambda s: s.shift(1).rolling(7, min_periods=3).std(ddof=0))
        """
        df = daily.sort_values(["cow", "date"], kind="stable").reset_index(drop=True)
        groups = df.groupby("cow", sort=False)

        for metric in UPPER_ACTIVITY_METRICS:
            prefix = metric.lower()
            prior = groups[metric].shift(1)
            df[f"{prefix}_change"] = df[metric] - prior
            df[f"{prefix}_prior_mean_7d"] = groups[metric].transform(
                lambda s: s.shift(1).rolling(self.window_size, min_periods=self.min_periods).mean()
            )
            df[f"{prefix}_deviation_7d"] = df[metric] - df[f"{prefix}_prior_mean_7d"]
            df[f"{prefix}_prior_std_7d"] = groups[metric].transform(
                lambda s: s.shift(1).rolling(self.window_size, min_periods=self.min_periods).std(ddof=0)
            )

        return df


class V1FeatureAssembler:
    """Assembles and validates the exact 24-feature vector for V1.0 health-risk model inference."""

    @staticmethod
    def extract_feature_vector(row: pd.Series | dict[str, Any]) -> dict[str, float | None]:
        """Extract all 24 features in exact contract order with safe float conversion."""
        features: dict[str, float | None] = {}
        for col in V1_FEATURE_COLUMNS:
            val = row.get(col) if isinstance(row, dict) else row[col]
            if val is None or pd.isna(val):
                features[col] = None
            else:
                features[col] = float(val)
        return features

    @classmethod
    def assemble_for_date(
        cls,
        windowed_df: pd.DataFrame,
        cow_id: str,
        target_date: date | datetime | pd.Timestamp | str,
    ) -> tuple[dict[str, float | None], FeatureAssemblyMetadata]:
        """Assemble features for a specific cow on target_date from windowed DataFrame."""
        target_ts = pd.to_datetime(target_date).normalize()
        cow_str = cow_id

        cow_mask = windowed_df["cow"].astype(str) == cow_str
        date_mask = windowed_df["date"] == target_ts
        target_row = windowed_df.loc[cow_mask & date_mask]

        if target_row.empty:
            raise FeatureAssemblyError(
                f"No aggregated activity observation found for cow '{cow_str}' on date {target_ts.date()}"
            )

        row = target_row.iloc[0]
        # Count available prior days for this animal strictly before target_date
        prior_days_count = int((cow_mask & (windowed_df["date"] < target_ts)).to_numpy().sum())
        has_sufficient = prior_days_count >= 3

        features = cls.extract_feature_vector(row)
        metadata = FeatureAssemblyMetadata(
            cow_id=cow_str,
            target_date=str(target_ts.date()),
            observed_hours=int(row["observed_hours"]),
            has_full_day=bool(row["has_full_day"] == 1),
            history_days_available=prior_days_count,
            has_sufficient_history=has_sufficient,
            feature_count=len(V1_FEATURE_COLUMNS),
        )
        return features, metadata


def assemble_features_from_hourly(
    raw_hourly: pd.DataFrame | Sequence[dict[str, Any]],
    target_cow_id: str | None = None,
    target_date: date | datetime | str | None = None,
    *,
    window_size: int = 7,
    min_periods: int = 3,
) -> tuple[dict[str, float | None], FeatureAssemblyMetadata]:
    """End-to-end orchestration: raw hourly observations -> 24-feature vector + metadata.
    
    Parameters:
        raw_hourly: DataFrame or records of hourly observations.
        target_cow_id: Target cow to assemble features for (inferred if single cow in data).
        target_date: Target date to assemble features for (inferred as max date if not given).
        window_size: Rolling window history length in cow-days (default: 7).
        min_periods: Minimum history days needed to compute rolling mean/std (default: 3).
    """
    if isinstance(raw_hourly, pd.DataFrame):
        df = raw_hourly.copy()
    else:
        df = pd.DataFrame(list(raw_hourly))

    if df.empty:
        raise FeatureAssemblyError("Cannot assemble features from empty observation input")

    # Normalize and sanitize
    normalized = CowDayAggregator.normalize_input_frame(df)

    # Determine target cow
    unique_cows = normalized["cow"].unique()
    if target_cow_id is None:
        if len(unique_cows) != 1:
            raise FeatureAssemblyError(
                f"Multiple animals found in data {unique_cows.tolist()}; target_cow_id must be specified"
            )
        target_cow_id = str(unique_cows[0])
    else:
        if target_cow_id not in unique_cows:
            raise FeatureAssemblyError(
                f"Target cow '{target_cow_id}' not found in observation data. Available: {unique_cows.tolist()}"
            )

    # Filter to this cow for aggregation & window building
    cow_data = normalized.loc[normalized["cow"] == target_cow_id].copy()

    # Determine target date
    if target_date is None:
        target_ts = cow_data["date"].max()
    else:
        target_ts = pd.to_datetime(target_date).normalize()

    # Leakage check: no future observations beyond target date allowed
    LeakageGuard.assert_no_future_data(cow_data["date"], target_ts)

    # Filter out any future data beyond target_ts just in case, and verify
    cow_data = cow_data.loc[cow_data["date"] <= target_ts].copy()

    # Aggregate hourly -> cow-day
    daily = CowDayAggregator.aggregate(cow_data)

    # Build rolling window features
    window_builder = HistoricalWindowBuilder(window_size=window_size, min_periods=min_periods)
    windowed = window_builder.build_features(daily)

    # Assemble 24 features
    return V1FeatureAssembler.assemble_for_date(windowed, target_cow_id, target_ts)
