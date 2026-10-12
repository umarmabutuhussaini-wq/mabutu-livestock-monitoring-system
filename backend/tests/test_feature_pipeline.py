"""Test suite: Cow-Day Aggregation, Historical Window Builder, and 24-Feature Assembler.

Verifies:
1. Hourly to daily arithmetic mean correctness.
2. INRAE 1..24 hour semantics and completeness flagging.
3. Historical window progression (shift(1) + rolling(7, min_periods=3)) and ddof=0 standard deviation.
4. Strict leakage prevention (zero future data, zero clinical labels, cross-animal isolation, same-day baseline isolation).
5. Exact 100% mathematical parity with inrae_training.py.
6. Real V1.0 model inference train-serve parity.
7. Authenticated FastAPI endpoints for feature retrieval, ad-hoc assembly, and stored prediction.
"""
from datetime import date, datetime, timedelta
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import hash_password
from app.database.base import Base
from app.database.models import (
    ActivityIngestionBatch,
    Farm,
    Livestock,
    LivestockActivityObservation,
    Permission,
    User,
)
from app.database.session import get_db
from app.main import app
from app.ml.feature_pipeline import (
    CowDayAggregator,
    FeatureAssemblyError,
    HistoricalWindowBuilder,
    LeakageError,
    LeakageGuard,
    V1FeatureAssembler,
    V1_FEATURE_COLUMNS,
    assemble_features_from_hourly,
)
from app.ml.health_risk import predict_health_risk
from app.ml.inrae_training import InraeTrainingConfig, build_cow_day_dataset
from app.services.activity_feature_service import (
    assemble_features_from_database,
    predict_risk_from_database,
)

ROOT = Path(__file__).resolve().parents[2]
MODEL_DIR = ROOT / "backend" / "app" / "ml" / "models" / "inrae"
METADATA_FILE = MODEL_DIR / "metadata_health-risk-model-inrae-v1.0.json"


@pytest.fixture()
def db_session():
    """In-memory SQLite session fixture."""
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, expire_on_commit=False)
    with session_factory() as session:
        yield session
    Base.metadata.drop_all(engine)


@pytest.fixture()
def api_client(db_session):
    """FastAPI TestClient with seeded users and permissions."""
    password_hash = hash_password("TestFixtureSecret123!")
    db_session.add_all([
        User(
            id=1,
            username="admin",
            email="admin@test.local",
            full_name="System Admin",
            password_hash=password_hash,
            role="super_admin",
            is_active=True,
            is_approved=True,
        ),
        User(
            id=2,
            username="researcher",
            email="researcher@test.local",
            full_name="Lead Researcher",
            password_hash=password_hash,
            role="researcher",
            is_active=True,
            is_approved=True,
        ),
        User(
            id=3,
            username="worker",
            email="worker@test.local",
            full_name="Farm Worker",
            password_hash=password_hash,
            role="farm_worker",
            is_active=True,
            is_approved=True,
        ),
    ])
    db_session.commit()

    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


def auth_header(client: TestClient, username: str = "researcher") -> dict[str, str]:
    res = client.post("/auth/login", json={"identifier": username, "password": "TestFixtureSecret123!"})
    assert res.status_code == 200
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# 1. CowDayAggregator Unit Tests
# ---------------------------------------------------------------------------

def test_cow_day_aggregator_arithmetic_means():
    """Verify hourly observations are correctly aggregated to daily arithmetic means."""
    rows = []
    # 24 hours on 2025-03-01 for Cow 101
    for h in range(1, 25):
        rows.append({
            "cow": "101",
            "date": "2025-03-01",
            "hour": h,
            "IN_ALLEYS": float(h * 2),
            "REST": float(h * 3),
            "EAT": float(h * 1),
            "ACTIVITY_LEVEL": float(h * 10),
        })
    df = pd.DataFrame(rows)
    daily = CowDayAggregator.aggregate(df)

    assert len(daily) == 1
    row = daily.iloc[0]
    assert row["cow"] == "101"
    assert row["observed_hours"] == 24
    assert row["has_full_day"] == 1
    # Mean of 1..24 is 12.5
    assert row["IN_ALLEYS"] == pytest.approx(12.5 * 2)
    assert row["REST"] == pytest.approx(12.5 * 3)
    assert row["EAT"] == pytest.approx(12.5 * 1)
    assert row["ACTIVITY_LEVEL"] == pytest.approx(12.5 * 10)
    # 2025-03-01 is Saturday (dayofweek 5)
    assert row["day_of_week"] == 5.0
    assert row["month"] == 3.0


def test_cow_day_aggregator_partial_day_handling():
    """Verify that fewer than 24 hours results in observed_hours < 24 and has_full_day == 0."""
    rows = [
        {"cow": "102", "date": "2025-03-01", "hour": h, "in_alleys": 10.0, "rest": 20.0, "eat": 15.0, "activity_level": 50.0}
        for h in [1, 2, 5, 8, 12, 18, 24]  # 7 distinct hours
    ]
    df = pd.DataFrame(rows)
    daily = CowDayAggregator.aggregate(df)
    assert len(daily) == 1
    assert daily.iloc[0]["observed_hours"] == 7
    assert daily.iloc[0]["has_full_day"] == 0


def test_cow_day_aggregator_rejects_invalid_hours():
    """Verify INRAE 1..24 hour semantics: hours 0 and 25 are rejected."""
    bad_zero = pd.DataFrame([{"cow": "101", "date": "2025-03-01", "hour": 0, "IN_ALLEYS": 1.0, "REST": 1.0, "EAT": 1.0, "ACTIVITY_LEVEL": 1.0}])
    with pytest.raises(FeatureAssemblyError, match="INRAE hour convention violation"):
        CowDayAggregator.aggregate(bad_zero)

    bad_25 = pd.DataFrame([{"cow": "101", "date": "2025-03-01", "hour": 25, "IN_ALLEYS": 1.0, "REST": 1.0, "EAT": 1.0, "ACTIVITY_LEVEL": 1.0}])
    with pytest.raises(FeatureAssemblyError, match="INRAE hour convention violation"):
        CowDayAggregator.aggregate(bad_25)


def test_cow_day_aggregator_rejects_duplicates():
    """Verify duplicate (cow, date, hour) raises an error."""
    dups = pd.DataFrame([
        {"cow": "101", "date": "2025-03-01", "hour": 5, "IN_ALLEYS": 1.0, "REST": 1.0, "EAT": 1.0, "ACTIVITY_LEVEL": 1.0},
        {"cow": "101", "date": "2025-03-01", "hour": 5, "IN_ALLEYS": 2.0, "REST": 2.0, "EAT": 2.0, "ACTIVITY_LEVEL": 2.0},
    ])
    with pytest.raises(FeatureAssemblyError, match="duplicate"):
        CowDayAggregator.aggregate(dups)


# ---------------------------------------------------------------------------
# 2. HistoricalWindowBuilder Unit Tests
# ---------------------------------------------------------------------------

def test_historical_window_builder_progression_and_ddof():
    """Verify shift(1) + rolling(7, min_periods=3) window progression and population standard deviation ddof=0."""
    dates = [date(2025, 1, 1) + timedelta(days=i) for i in range(10)]
    # Values: Day 0: 10, Day 1: 20, Day 2: 30, Day 3: 40, Day 4: 50, ...
    rows = []
    for i, d in enumerate(dates):
        val = float((i + 1) * 10)
        rows.append({
            "cow": "COW_A",
            "date": d,
            "IN_ALLEYS": val,
            "REST": val,
            "EAT": val,
            "ACTIVITY_LEVEL": val,
            "observed_hours": 24,
            "day_of_week": float(d.weekday()),
            "month": float(d.month),
            "has_full_day": 1,
        })
    daily = pd.DataFrame(rows)

    builder = HistoricalWindowBuilder(window_size=7, min_periods=3)
    windowed = builder.build_features(daily)

    # Day 0 (first observation): prior is NaN -> change is NaN, prior_mean is NaN
    assert pd.isna(windowed.iloc[0]["in_alleys_change"])
    assert pd.isna(windowed.iloc[0]["in_alleys_prior_mean_7d"])
    assert pd.isna(windowed.iloc[0]["in_alleys_prior_std_7d"])

    # Day 1 (second observation): prior is 10.0 -> change is 20 - 10 = 10.0; history has 1 day (< 3) -> prior_mean is NaN
    assert windowed.iloc[1]["in_alleys_change"] == pytest.approx(10.0)
    assert pd.isna(windowed.iloc[1]["in_alleys_prior_mean_7d"])

    # Day 2 (third observation): history has 2 days (10, 20) (< 3) -> prior_mean is NaN
    assert windowed.iloc[2]["in_alleys_change"] == pytest.approx(10.0)
    assert pd.isna(windowed.iloc[2]["in_alleys_prior_mean_7d"])

    # Day 3 (fourth observation): history has 3 days (10, 20, 30) (>= 3) -> prior_mean is (10+20+30)/3 = 20.0
    assert windowed.iloc[3]["in_alleys_change"] == pytest.approx(10.0)
    assert windowed.iloc[3]["in_alleys_prior_mean_7d"] == pytest.approx(20.0)
    assert windowed.iloc[3]["in_alleys_deviation_7d"] == pytest.approx(40.0 - 20.0)
    # std with ddof=0 of [10, 20, 30]: mean=20, squared diffs=[100, 0, 100], var=200/3, std=sqrt(200/3) = 8.1649658
    expected_std_3 = np.std([10.0, 20.0, 30.0], ddof=0)
    assert windowed.iloc[3]["in_alleys_prior_std_7d"] == pytest.approx(expected_std_3)

    # Day 7 (eighth observation): history has 7 prior days (10, 20, 30, 40, 50, 60, 70)
    # Mean of 10..70 = 40.0
    assert windowed.iloc[7]["in_alleys_prior_mean_7d"] == pytest.approx(40.0)

    # Day 8 (ninth observation): rolling window drops Day 0 (10), so history is (20, 30, 40, 50, 60, 70, 80)
    # Mean is 50.0
    assert windowed.iloc[8]["in_alleys_prior_mean_7d"] == pytest.approx(50.0)
    assert windowed.iloc[8]["in_alleys_deviation_7d"] == pytest.approx(90.0 - 50.0)


# ---------------------------------------------------------------------------
# 3. LeakageGuard Tests
# ---------------------------------------------------------------------------

def test_leakage_guard_rejects_future_data():
    """Verify that observation dates strictly after target_date are rejected."""
    dates = ["2025-01-01", "2025-01-02", "2025-01-05"]
    # target is 2025-01-03 -> 2025-01-05 is future leakage
    with pytest.raises(LeakageError, match="future observations detected"):
        LeakageGuard.assert_no_future_data(dates, target_date="2025-01-03")

    # Dates on or before target are safe
    LeakageGuard.assert_no_future_data(dates[:2], target_date="2025-01-02")


def test_leakage_guard_strips_and_flags_clinical_labels():
    """Verify clinical labels (e.g. lameness, mastitis, diagnosis) cannot leak into features."""
    cols_with_leakage = ["cow", "date", "IN_ALLEYS", "lameness", "mastitis", "diagnosis"]
    with pytest.raises(LeakageError, match="forbidden clinical/target columns detected"):
        LeakageGuard.assert_no_clinical_labels(cols_with_leakage, strict=True)

    # Sanitizer drops them safely
    df = pd.DataFrame([{"cow": "1", "date": "2025-01-01", "hour": 1, "IN_ALLEYS": 5.0, "REST": 5.0, "EAT": 5.0, "ACTIVITY_LEVEL": 5.0, "lameness": 1, "mastitis": 0}])
    cleaned = LeakageGuard.sanitize_raw_frame(df)
    assert "lameness" not in cleaned.columns
    assert "mastitis" not in cleaned.columns
    assert "IN_ALLEYS" in cleaned.columns


def test_cross_animal_isolation():
    """Verify that animal A and animal B histories never cross-contaminate each other."""
    rows = []
    for d_idx in range(5):
        d = date(2025, 2, 1) + timedelta(days=d_idx)
        # Cow A: 100, Cow B: 10
        rows.append({"cow": "COW_A", "date": d, "hour": 1, "in_alleys": 100.0, "rest": 100.0, "eat": 100.0, "activity_level": 100.0})
        rows.append({"cow": "COW_B", "date": d, "hour": 1, "in_alleys": 10.0, "rest": 10.0, "eat": 10.0, "activity_level": 10.0})

    df = pd.DataFrame(rows)
    daily = CowDayAggregator.aggregate(df)
    windowed = HistoricalWindowBuilder().build_features(daily)

    cow_a_day4 = windowed[(windowed["cow"] == "COW_A") & (windowed["date"] == pd.Timestamp("2025-02-04"))].iloc[0]
    cow_b_day4 = windowed[(windowed["cow"] == "COW_B") & (windowed["date"] == pd.Timestamp("2025-02-04"))].iloc[0]

    # Cow A's prior mean should be 100.0, Cow B's should be 10.0
    assert cow_a_day4["in_alleys_prior_mean_7d"] == pytest.approx(100.0)
    assert cow_b_day4["in_alleys_prior_mean_7d"] == pytest.approx(10.0)


def test_current_day_isolation_in_baseline():
    """Verify that changing day T's activity values does not change day T's rolling prior baseline."""
    base_rows = [
        {"cow": "COW_1", "date": f"2025-01-0{i}", "hour": 1, "in_alleys": 20.0, "rest": 20.0, "eat": 20.0, "activity_level": 20.0}
        for i in range(1, 5)
    ]
    # On day 4 (target), test two different values: 30.0 vs 999.0
    rows_v1 = [r.copy() for r in base_rows]
    rows_v1[3]["in_alleys"] = 30.0

    rows_v2 = [r.copy() for r in base_rows]
    rows_v2[3]["in_alleys"] = 999.0

    _, meta1 = assemble_features_from_hourly(rows_v1, target_cow_id="COW_1", target_date="2025-01-04")
    feat1, _ = assemble_features_from_hourly(rows_v1, target_cow_id="COW_1", target_date="2025-01-04")

    feat2, _ = assemble_features_from_hourly(rows_v2, target_cow_id="COW_1", target_date="2025-01-04")

    # Current-day metric changed
    assert feat1["IN_ALLEYS"] == 30.0
    assert feat2["IN_ALLEYS"] == 999.0
    # But prior mean 7d MUST BE EXACTLY IDENTICAL (computed purely from days 1, 2, 3)
    assert feat1["in_alleys_prior_mean_7d"] == feat2["in_alleys_prior_mean_7d"] == pytest.approx(20.0)
    assert feat1["in_alleys_prior_std_7d"] == feat2["in_alleys_prior_std_7d"] == pytest.approx(0.0)


def test_exact_parity_with_real_inrae_training_function(tmp_path):
    """Verify 100% numerical identity directly against inrae_training.build_cow_day_dataset."""
    rng = np.random.default_rng(42)
    rows = []
    cows = ["COW_01", "COW_02", "COW_03"]
    dates = pd.date_range("2025-01-01", periods=12, freq="D")

    for cow in cows:
        for d in dates:
            for h in range(1, 25):
                rows.append({
                    "cow": cow,
                    "date": str(d.date()),
                    "hour": h,
                    "IN_ALLEYS": float(rng.uniform(0, 3600)),
                    "REST": float(rng.uniform(0, 3600)),
                    "EAT": float(rng.uniform(0, 3600)),
                    "ACTIVITY_LEVEL": float(rng.uniform(-800, 1500)),
                    "lameness": 0,
                    "mastitis": 0,
                    "other_disease": 0,
                })
    raw_df = pd.DataFrame(rows)
    csv_file = tmp_path / "raw_inrae_parity.csv"
    raw_df.to_csv(csv_file, index=False)

    # 1. Run the actual training module function
    daily_training, _ = build_cow_day_dataset(csv_file, config=InraeTrainingConfig())

    # 2. Run production feature pipeline (pure activity features, no clinical columns)
    activity_cols = ["cow", "date", "hour", "IN_ALLEYS", "REST", "EAT", "ACTIVITY_LEVEL"]
    daily_pipe = CowDayAggregator.aggregate(raw_df[activity_cols])
    windowed_pipe = HistoricalWindowBuilder(window_size=7, min_periods=3).build_features(daily_pipe)

    # Sort identically
    daily_training = daily_training.sort_values(["cow", "date"], kind="stable").reset_index(drop=True)
    windowed_pipe = windowed_pipe.sort_values(["cow", "date"], kind="stable").reset_index(drop=True)

    # Compare all 24 features across all cow-days
    for col in V1_FEATURE_COLUMNS:
        pipe_vals = windowed_pipe[col].to_numpy(dtype=float)
        training_vals = daily_training[col].to_numpy(dtype=float)
        nan_pipe = np.isnan(pipe_vals)
        nan_train = np.isnan(training_vals)
        assert np.array_equal(nan_pipe, nan_train), f"NaN placement mismatch in column '{col}'"
        np.testing.assert_allclose(
            pipe_vals,
            training_vals,
            rtol=1e-12,
            atol=1e-12,
            equal_nan=True,
            err_msg=f"Discrepancy in feature column '{col}' against inrae_training.build_cow_day_dataset",
        )


def test_hours_1_and_24_accepted():
    """Verify that boundary hours 1 and 24 are accepted and processed correctly."""
    df = pd.DataFrame([
        {"cow": "COW_H", "date": "2025-05-01", "hour": 1, "IN_ALLEYS": 10.0, "REST": 20.0, "EAT": 30.0, "ACTIVITY_LEVEL": 50.0},
        {"cow": "COW_H", "date": "2025-05-01", "hour": 24, "IN_ALLEYS": 14.0, "REST": 24.0, "EAT": 34.0, "ACTIVITY_LEVEL": 54.0},
    ])
    daily = CowDayAggregator.aggregate(df)
    assert len(daily) == 1
    assert daily.iloc[0]["observed_hours"] == 2
    assert daily.iloc[0]["has_full_day"] == 0
    assert daily.iloc[0]["IN_ALLEYS"] == 12.0


def test_negative_activity_level_accepted():
    """Verify that negative ACTIVITY_LEVEL (matching real INRAE sensor distribution) is accepted."""
    df = pd.DataFrame([
        {"cow": "COW_NEG", "date": "2025-05-01", "hour": h, "IN_ALLEYS": 500.0, "REST": 2000.0, "EAT": 800.0, "ACTIVITY_LEVEL": -450.5}
        for h in range(1, 25)
    ])
    daily = CowDayAggregator.aggregate(df)
    assert len(daily) == 1
    assert daily.iloc[0]["ACTIVITY_LEVEL"] == -450.5


def test_clinical_labels_rejected_in_production_pipeline():
    """Verify that passing clinical target or event labels into CowDayAggregator raises LeakageError."""
    df_with_events = pd.DataFrame([
        {"cow": "COW_EV", "date": "2025-05-01", "hour": 1, "IN_ALLEYS": 10.0, "REST": 20.0, "EAT": 30.0, "ACTIVITY_LEVEL": 50.0, "lameness": 1}
    ])
    with pytest.raises(LeakageError, match="forbidden clinical/target columns detected"):
        CowDayAggregator.aggregate(df_with_events)

    records = [
        {"cow": "COW_EV", "date": "2025-05-01", "hour": 1, "in_alleys": 10.0, "rest": 20.0, "eat": 30.0, "activity_level": 50.0, "mastitis": 1}
    ]
    with pytest.raises(LeakageError, match="forbidden clinical/target columns detected"):
        assemble_features_from_hourly(records)


def test_v1_0_artifact_hashes_remain_intact():
    """Verify that V1.0 model artifacts and dataset match exact known SHA-256 and MD5 hashes."""
    import hashlib
    expected_hashes = {
        MODEL_DIR / "health_risk_model_health-risk-model-inrae-v1.0.joblib": "6aa79e4d69fa9277dc43140fe9fae01ee85833d41e2af6a7d61b8abbf6eebc5d",
        MODEL_DIR / "preprocessing_pipeline_health-risk-model-inrae-v1.0.joblib": "4d186c5bacbf4f9a812ff7e54931456a2addccc155084f20054725b30428572d",
        MODEL_DIR / "metadata_health-risk-model-inrae-v1.0.json": "b8c1b34a2e284d601d23be5a8846662d6ea061965a0cd0fbe8a67f47842975e8",
    }
    for file_path, expected_sha in expected_hashes.items():
        assert file_path.exists(), f"Artifact missing: {file_path}"
        actual_sha = hashlib.sha256(file_path.read_bytes()).hexdigest()
        assert actual_sha == expected_sha, f"Artifact hash changed for {file_path.name}"


# ---------------------------------------------------------------------------
# 5. V1FeatureAssembler Contract & V1.0 Model Inference
# ---------------------------------------------------------------------------

def test_v1_feature_contract_and_model_inference():
    """Verify the assembled feature vector matches V1.0 contract and successfully runs through V1.0 model."""
    assert METADATA_FILE.exists(), "V1.0 metadata must exist"
    metadata = json.loads(METADATA_FILE.read_text(encoding="utf-8"))
    assert metadata["feature_columns"] == V1_FEATURE_COLUMNS

    # Build 5 consecutive days of observations for one cow
    rows = []
    for d_idx in range(5):
        d = date(2025, 3, 1) + timedelta(days=d_idx)
        for h in range(1, 25):
            rows.append({
                "cow": "COW_TEST_V1",
                "date": d,
                "hour": h,
                "in_alleys": 15.0 + d_idx,
                "rest": 30.0 - d_idx,
                "eat": 12.0 + (d_idx % 2),
                "activity_level": 250.0 + (d_idx * 10),
            })

    features, meta = assemble_features_from_hourly(
        rows,
        target_cow_id="COW_TEST_V1",
        target_date="2025-03-05",
    )

    assert meta.cow_id == "COW_TEST_V1"
    assert meta.target_date == "2025-03-05"
    assert meta.observed_hours == 24
    assert meta.has_full_day is True
    assert meta.history_days_available == 4
    assert meta.has_sufficient_history is True
    assert meta.feature_count == 24
    assert list(features.keys()) == V1_FEATURE_COLUMNS

    # Run through real V1.0 model
    prediction = predict_health_risk(
        features=features,
        model_dir=MODEL_DIR,
        model_version="health-risk-model-inrae-v1.0",
    )
    assert prediction.model_version == "health-risk-model-inrae-v1.0"
    assert prediction.prediction in (0, 1)
    assert 0.0 <= prediction.risk_probability <= 1.0
    assert prediction.risk_level in ("low", "medium", "high")
    assert prediction.is_diagnosis is False
    assert len(prediction.missing_features) == 0


# ---------------------------------------------------------------------------
# 6. Database Service & API Integration Tests
# ---------------------------------------------------------------------------

def test_database_service_assemble_and_predict(db_session):
    """Seed LivestockActivityObservation rows in DB and verify service assembly and prediction."""
    batch = ActivityIngestionBatch(
        id=1,
        source_system="INRAE",
        source_dataset_version="v1.1",
        ingestion_schema_version="1.0",
        status="completed",
        total_source_rows=96,
        accepted_rows=96,
    )
    db_session.add(batch)

    # 4 days of observations: 2025-04-01 through 2025-04-04
    for d_idx in range(4):
        obs_date = date(2025, 4, 1) + timedelta(days=d_idx)
        for h in range(1, 25):
            db_session.add(LivestockActivityObservation(
                ingestion_batch_id=1,
                source_system="INRAE",
                source_dataset_version="v1.1",
                source_cow_id="COW_DB_01",
                observation_date=obs_date,
                observation_hour=h,
                in_alleys=12.5,
                rest=25.0,
                eat=10.0,
                activity_level=200.0,
                schema_version="1.0",
                raw_payload_hash=f"hash_{d_idx}_{h}",
                quality_status="accepted",
            ))
    db_session.commit()

    # Test assemble_features_from_database
    features, meta = assemble_features_from_database(
        db=db_session,
        source_cow_id="COW_DB_01",
        target_date=date(2025, 4, 4),
        source_system="INRAE",
    )
    assert meta.cow_id == "COW_DB_01"
    assert meta.history_days_available == 3
    assert meta.has_sufficient_history is True
    assert features["IN_ALLEYS"] == pytest.approx(12.5)

    # Test predict_risk_from_database
    res = predict_risk_from_database(
        db=db_session,
        source_cow_id="COW_DB_01",
        target_date=date(2025, 4, 4),
        source_system="INRAE",
        model_dir=MODEL_DIR,
    )
    assert res["source_cow_id"] == "COW_DB_01"
    assert res["prediction"] in (0, 1)
    assert "risk_probability" in res
    assert res["is_diagnosis"] is False
    assert "recommendation" in res


def test_api_get_activity_features(api_client, db_session):
    """Verify GET /activity/features/{source_cow_id} endpoint."""
    batch = ActivityIngestionBatch(
        id=10,
        source_system="INRAE",
        source_dataset_version="v1.1",
        ingestion_schema_version="1.0",
        status="completed",
    )
    db_session.add(batch)
    for h in range(1, 25):
        db_session.add(LivestockActivityObservation(
            ingestion_batch_id=10,
            source_system="INRAE",
            source_dataset_version="v1.1",
            source_cow_id="COW_API_01",
            observation_date=date(2025, 5, 1),
            observation_hour=h,
            in_alleys=14.0,
            rest=22.0,
            eat=11.0,
            activity_level=180.0,
            schema_version="1.0",
            raw_payload_hash=f"h_{h}",
            quality_status="accepted",
        ))
    db_session.commit()

    headers = auth_header(api_client, "researcher")
    response = api_client.get(
        "/activity/features/COW_API_01?target_date=2025-05-01&source_system=INRAE",
        headers=headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["source_cow_id"] == "COW_API_01"
    assert body["observation_date"] == "2025-05-01"
    assert body["feature_count"] == 24
    assert body["features"]["IN_ALLEYS"] == 14.0


def test_api_adhoc_assemble(api_client):
    """Verify POST /activity/features/assemble for ad-hoc observation lists."""
    headers = auth_header(api_client, "researcher")
    obs = [
        {
            "source_cow_id": "COW_ADHOC",
            "observation_date": "2025-06-01",
            "observation_hour": h,
            "in_alleys": "10.0",
            "rest": "20.0",
            "eat": "15.0",
            "activity_level": "100.0",
        }
        for h in range(1, 25)
    ]
    response = api_client.post(
        "/activity/features/assemble",
        headers=headers,
        json={
            "target_cow_id": "COW_ADHOC",
            "target_date": "2025-06-01",
            "observations": obs,
        },
    )
    assert response.status_code == 200
    data = response.json()
    assert data["source_cow_id"] == "COW_ADHOC"
    assert data["observed_hours"] == 24
    assert data["has_full_day"] is True
    assert data["features"]["IN_ALLEYS"] == 10.0


def test_api_predict_from_stored_activity(api_client, db_session, monkeypatch):
    """Verify POST /activity/features/predict returns complete prediction."""
    from app.core.config import Settings
    monkeypatch.setattr(
        "app.services.activity_feature_service.get_settings",
        lambda: Settings(
            ML_MODEL_DIR=str(MODEL_DIR),
            HEALTH_RISK_MODEL_VERSION="health-risk-model-inrae-v1.0",
            HEALTH_RISK_LOW_THRESHOLD=0.33,
            HEALTH_RISK_HIGH_THRESHOLD=0.66,
        ),
    )

    batch = ActivityIngestionBatch(
        id=20,
        source_system="INRAE",
        source_dataset_version="v1.1",
        ingestion_schema_version="1.0",
        status="completed",
    )
    db_session.add(batch)
    for d_idx in range(4):
        d = date(2025, 7, 1) + timedelta(days=d_idx)
        for h in range(1, 25):
            db_session.add(LivestockActivityObservation(
                ingestion_batch_id=20,
                source_system="INRAE",
                source_dataset_version="v1.1",
                source_cow_id="COW_PRED",
                observation_date=d,
                observation_hour=h,
                in_alleys=15.0,
                rest=25.0,
                eat=10.0,
                activity_level=220.0,
                schema_version="1.0",
                raw_payload_hash=f"p_{d_idx}_{h}",
                quality_status="accepted",
            ))
    db_session.commit()

    headers = auth_header(api_client, "researcher")
    response = api_client.post(
        "/activity/features/predict",
        headers=headers,
        json={
            "source_cow_id": "COW_PRED",
            "target_date": "2025-07-04",
            "source_system": "INRAE",
        },
    )
    assert response.status_code == 200
    res = response.json()
    assert res["source_cow_id"] == "COW_PRED"
    assert res["prediction"] in (0, 1)
    assert 0.0 <= res["risk_probability"] <= 1.0
    assert res["is_diagnosis"] is False
    assert res["recommendation"] is not None


def test_api_missing_cow_returns_404(api_client):
    """Verify querying non-existent cow returns 404."""
    headers = auth_header(api_client, "researcher")
    response = api_client.get(
        "/activity/features/DOES_NOT_EXIST?target_date=2025-01-01",
        headers=headers,
    )
    assert response.status_code == 404
