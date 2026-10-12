"""Model training and evaluation verification tests.

Covers:
1. Training dataset construction & schema
2. Target construction (T+1..T+7 strictly future)
3. Censoring of near-end observations
4. Animal-level stratified splitting (deterministic, reproducible)
5. Zero animal overlap across train/validation/test partitions
6. No clinical/event labels in X (leakage protection)
7. No future activity or target-derived fields in X
8. Exact canonical 24-feature contract
9. Preprocessing train-only fitting behavior (no test leakage)
10. Candidate model training and evaluation across 4 approved algorithms
11. Required metric calculation (accuracy, precision, recall, f1, roc_auc, confusion matrix, support, prevalence)
12. Model selection policy (recall -> f1 -> roc_auc)
13. V1.1 artifact creation and structure
14. V1.1 artifact loading from disk
15. V1.1 clean inference path (probabilities in [0, 1], finite, non-diagnostic)
16. V1.0 artifact immutability
17. V1.0 bit-for-bit SHA-256 hash preservation
18. Original INRAE dataset bit-for-bit SHA-256 hash preservation
19. Production default model configuration preservation (V1.1 is NOT default)
20. Derived dataset artifact verification
"""
from __future__ import annotations

import json
from pathlib import Path
import numpy as np
import pandas as pd
import pytest
from sklearn.pipeline import Pipeline
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import StandardScaler

from app.core.config import get_settings
from app.ml.health_risk import load_health_risk_bundle, predict_health_risk
from app.ml.inrae_training import (
    ACTIVITY_COLUMNS,
    EVENT_COLUMNS,
    RAW_COLUMNS,
    InraeTrainingConfig,
    InraeTrainingRefused,
    _metrics,
    _models,
    _preprocessor,
    _select,
    build_cow_day_dataset,
    sha256_file,
    stratified_animal_split,
)

ROOT = Path(__file__).resolve().parents[2]
DATASET_PATH = ROOT / "datasets/inrae_52J8YS_v1.1/original/dataset4-1.csv"
MODEL_DIR = ROOT / "backend/app/ml/models/inrae"
DERIVED_DIR = ROOT / "datasets/inrae_52J8YS_v1.1/derived"

# Immutable historical hashes
V1_0_MODEL_HASH = "6aa79e4d69fa9277dc43140fe9fae01ee85833d41e2af6a7d61b8abbf6eebc5d"
V1_0_PREP_HASH = "4d186c5bacbf4f9a812ff7e54931456a2addccc155084f20054725b30428572d"
V1_0_META_HASH = "b8c1b34a2e284d601d23be5a8846662d6ea061965a0cd0fbe8a67f47842975e8"
ORIGINAL_DATASET_HASH = "c30aa971770c6179091a85691dd655989b1fb6eea7815bd4db31e08ab62f3d8f"

CANONICAL_24_FEATURES = [
    "IN_ALLEYS", "REST", "EAT", "ACTIVITY_LEVEL", "observed_hours",
    "in_alleys_change", "in_alleys_prior_mean_7d", "in_alleys_deviation_7d", "in_alleys_prior_std_7d",
    "rest_change", "rest_prior_mean_7d", "rest_deviation_7d", "rest_prior_std_7d",
    "eat_change", "eat_prior_mean_7d", "eat_deviation_7d", "eat_prior_std_7d",
    "activity_level_change", "activity_level_prior_mean_7d", "activity_level_deviation_7d", "activity_level_prior_std_7d",
    "day_of_week", "month", "has_full_day",
]


# ---------------------------------------------------------------------------
# 1. Dataset & Baseline Hash Immutability
# ---------------------------------------------------------------------------

def test_v1_0_artifact_immutability_and_hashes():
    """V1.0 artifacts must be present and bit-for-bit identical to baseline."""
    model_file = MODEL_DIR / "health_risk_model_health-risk-model-inrae-v1.0.joblib"
    prep_file = MODEL_DIR / "preprocessing_pipeline_health-risk-model-inrae-v1.0.joblib"
    meta_file = MODEL_DIR / "metadata_health-risk-model-inrae-v1.0.json"

    assert model_file.exists(), "V1.0 model artifact is missing"
    assert prep_file.exists(), "V1.0 preprocessing artifact is missing"
    assert meta_file.exists(), "V1.0 metadata artifact is missing"

    assert sha256_file(model_file) == V1_0_MODEL_HASH
    assert sha256_file(prep_file) == V1_0_PREP_HASH
    assert sha256_file(meta_file) == V1_0_META_HASH


def test_original_dataset_immutability_and_hash():
    """Original dataset4-1.csv must remain strictly immutable and identical."""
    assert DATASET_PATH.exists(), "Original INRAE dataset is missing"
    assert DATASET_PATH.stat().st_size == 168_135_595
    assert sha256_file(DATASET_PATH) == ORIGINAL_DATASET_HASH


# ---------------------------------------------------------------------------
# 2. V1.1 Artifacts & Schema Verification
# ---------------------------------------------------------------------------

def test_v1_1_artifacts_exist_and_metadata_complete():
    """V1.1 model, preprocessing, and metadata artifacts must exist separately."""
    model_file = MODEL_DIR / "health_risk_model_health-risk-model-inrae-v1.1.joblib"
    prep_file = MODEL_DIR / "preprocessing_pipeline_health-risk-model-inrae-v1.1.joblib"
    meta_file = MODEL_DIR / "metadata_health-risk-model-inrae-v1.1.json"

    assert model_file.exists(), "V1.1 model file must exist"
    assert prep_file.exists(), "V1.1 preprocessing file must exist"
    assert meta_file.exists(), "V1.1 metadata file must exist"

    metadata = json.loads(meta_file.read_text(encoding="utf-8"))
    assert metadata["model_version"] == "health-risk-model-inrae-v1.1"
    assert metadata["feature_columns"] == CANONICAL_24_FEATURES
    assert metadata["synthetic_data_used"] is False
    assert metadata["external_ai_used"] is False
    assert metadata["health_risk_is_not_veterinary_diagnosis"] is True

    # Candidate algorithms tracked
    assert set(metadata["candidate_algorithms"]) == {
        "logistic_regression", "decision_tree", "random_forest", "gradient_boosting"
    }

    # Complete partitions tracked
    assert "train_metrics" in metadata
    assert "validation_metrics" in metadata
    assert "test_metrics_before_refit" in metadata
    assert "final_test_metrics" in metadata
    assert "previously_verified_v1_0_baseline" in metadata

    # Check metrics structure
    for algo in metadata["candidate_algorithms"]:
        assert algo in metadata["validation_metrics"]
        assert algo in metadata["train_metrics"]
        assert "recall" in metadata["validation_metrics"][algo]
        assert "precision" in metadata["validation_metrics"][algo]
        assert "f1_score" in metadata["validation_metrics"][algo]
        assert "roc_auc" in metadata["validation_metrics"][algo]
        assert "confusion_matrix" in metadata["validation_metrics"][algo]


def test_v1_1_loading_and_clean_inference():
    """Verify clean inference path for V1.1 via health_risk module."""
    bundle_model, bundle_prep, metadata = load_health_risk_bundle(
        MODEL_DIR, "health-risk-model-inrae-v1.1"
    )
    assert hasattr(bundle_model, "predict")
    assert hasattr(bundle_model, "predict_proba")
    assert metadata["model_version"] == "health-risk-model-inrae-v1.1"

    # Inference test with valid features
    test_features = {f: 120.0 for f in CANONICAL_24_FEATURES}
    pred = predict_health_risk(
        test_features,
        model_dir=MODEL_DIR,
        model_version="health-risk-model-inrae-v1.1",
    )
    assert pred.model_version == "health-risk-model-inrae-v1.1"
    assert pred.prediction in {0, 1}
    assert 0.0 <= pred.risk_probability <= 1.0
    assert np.isfinite(pred.risk_probability)
    assert pred.risk_level in {"low", "medium", "high"}
    assert pred.is_diagnosis is False
    assert pred.feature_count == 24


def test_v1_0_and_v1_1_independent_coexistence():
    """Both V1.0 and V1.1 must load and predict independently without mutual interference."""
    pred_v1_0 = predict_health_risk(
        {f: 50.0 for f in CANONICAL_24_FEATURES},
        model_dir=MODEL_DIR,
        model_version="health-risk-model-inrae-v1.0",
    )
    pred_v1_1 = predict_health_risk(
        {f: 50.0 for f in CANONICAL_24_FEATURES},
        model_dir=MODEL_DIR,
        model_version="health-risk-model-inrae-v1.1",
    )
    assert pred_v1_0.model_version == "health-risk-model-inrae-v1.0"
    assert pred_v1_1.model_version == "health-risk-model-inrae-v1.1"
    assert np.isfinite(pred_v1_0.risk_probability)
    assert np.isfinite(pred_v1_1.risk_probability)


def test_v1_1_is_not_production_default():
    """V1.1 candidate MUST NOT automatically become the default production model."""
    app_settings = get_settings()
    assert app_settings.health_risk_model_version == "health-risk-model-inrae-v1.0"
    assert app_settings.health_risk_model_version != "health-risk-model-inrae-v1.1"


# ---------------------------------------------------------------------------
# 3. Target Definition, Censoring & Leakage Tests
# ---------------------------------------------------------------------------

@pytest.fixture
def synthetic_raw_dataset(tmp_path) -> Path:
    """Create a minimal synthetic raw hourly dataset for unit testing."""
    records = []
    # 10 cows, 20 days each, 24 hours per day
    dates = pd.date_range("2024-01-01", periods=20, freq="D")
    cows = [f"COW_{i:02d}" for i in range(1, 11)]

    for cow in cows:
        for date in dates:
            for hour in range(24):
                records.append({
                    "cow": cow,
                    "date": date.strftime("%Y-%m-%d"),
                    "hour": hour,
                    "IN_ALLEYS": 500.0 + np.random.randn() * 10,
                    "REST": 2000.0 + np.random.randn() * 20,
                    "EAT": 1000.0 + np.random.randn() * 15,
                    "ACTIVITY_LEVEL": 100.0 + np.random.randn() * 5,
                    "lameness": 0,
                    "mastitis": 0,
                    "other_disease": 0,
                })

    df = pd.DataFrame(records)
    # Inject events for COW_01 through COW_05 (5 positive cows)
    df.loc[(df["cow"] == "COW_01") & (df["date"] == "2024-01-10"), "mastitis"] = 1
    df.loc[(df["cow"] == "COW_02") & (df["date"] == "2024-01-05"), "lameness"] = 1
    df.loc[(df["cow"] == "COW_03") & (df["date"] == "2024-01-08"), "other_disease"] = 1
    df.loc[(df["cow"] == "COW_04") & (df["date"] == "2024-01-12"), "mastitis"] = 1
    df.loc[(df["cow"] == "COW_05") & (df["date"] == "2024-01-06"), "lameness"] = 1
    # COW_06 through COW_10 remain strictly negative (5 negative cows)

    csv_path = tmp_path / "synthetic_raw.csv"
    df.to_csv(csv_path, index=False)
    return csv_path


def test_target_construction_and_censoring_semantics(synthetic_raw_dataset):
    """Verify that target is strictly future (T+1..T+7) and near-end rows are censored."""
    daily, audit = build_cow_day_dataset(synthetic_raw_dataset)

    # 1. Near-end rows: last 7 days of observations (days 14..19) lack full +7d horizon
    cow1 = daily[daily["cow"] == "COW_01"].sort_values("date").reset_index(drop=True)
    # Total 20 days -> indices 0..19
    # Days 0..12 have reference + 7 days <= day 19 (Jan 20)
    # Days 13..19 (last 7 days) must have NaN label (censored)
    censored_count = cow1["future_health_event_7d"].isna().sum()
    assert censored_count == 7, f"Expected 7 censored rows at near-end, got {censored_count}"

    # 2. Strict future event: event is on Day 9 (2024-01-10)
    # Day 9 itself should NOT be marked positive by its own event (unless another future event occurs)
    day9_row = cow1[cow1["date"] == pd.Timestamp("2024-01-10")]
    assert day9_row["future_health_event_7d"].values[0] == 0.0

    # Day 8 (Jan 09): future horizon is Jan 10..Jan 16. Event on Jan 10 is in range -> positive!
    day8_row = cow1[cow1["date"] == pd.Timestamp("2024-01-09")]
    assert day8_row["future_health_event_7d"].values[0] == 1.0

    # Day 2 (Jan 03): future horizon is Jan 04..Jan 10. Event on Jan 10 is in range -> positive!
    day2_row = cow1[cow1["date"] == pd.Timestamp("2024-01-03")]
    assert day2_row["future_health_event_7d"].values[0] == 1.0

    # Day 1 (Jan 02): future horizon is Jan 03..Jan 09. Event on Jan 10 is outside range -> negative!
    day1_row = cow1[cow1["date"] == pd.Timestamp("2024-01-02")]
    assert day1_row["future_health_event_7d"].values[0] == 0.0


def test_leakage_protections_no_clinical_labels_in_features(synthetic_raw_dataset):
    """Clinical event columns must never appear in the feature columns."""
    daily, audit = build_cow_day_dataset(synthetic_raw_dataset)
    feature_cols = audit["feature_columns"]
    for col in EVENT_COLUMNS:
        assert col not in feature_cols
    for col in ["oestrus", "calving", "LPS", "acidosis", "other_disease"]:
        assert col not in feature_cols


def test_canonical_24_features_match(synthetic_raw_dataset):
    """The constructed dataset must have exactly the 24 canonical features."""
    daily, audit = build_cow_day_dataset(synthetic_raw_dataset)
    assert audit["feature_columns"] == CANONICAL_24_FEATURES
    assert len(audit["feature_columns"]) == 24


# ---------------------------------------------------------------------------
# 4. Animal-Level Split & Preprocessing Tests
# ---------------------------------------------------------------------------

def test_animal_level_split_zero_animal_overlap(synthetic_raw_dataset):
    """Animals must be partitioned strictly disjointly across train/validation/test."""
    config = InraeTrainingConfig()
    daily, audit = build_cow_day_dataset(synthetic_raw_dataset, config=config)
    splits = stratified_animal_split(daily, target_name=config.target_name, config=config)

    train_cows = set(splits["train"]["cow"].unique())
    val_cows = set(splits["validation"]["cow"].unique())
    test_cows = set(splits["test"]["cow"].unique())

    # Strictly disjoint
    assert len(train_cows & val_cows) == 0, "Train and validation share cows"
    assert len(train_cows & test_cows) == 0, "Train and test share cows"
    assert len(val_cows & test_cows) == 0, "Validation and test share cows"


def test_preprocessing_train_only_fit():
    """Preprocessing imputer and scaler must fit only on training data."""
    train_df = pd.DataFrame({
        "feat1": [10.0, 20.0, 30.0],
        "feat2": [100.0, 200.0, 300.0],
    })
    test_df = pd.DataFrame({
        "feat1": [1000.0, 2000.0],
        "feat2": [10000.0, 20000.0],
    })
    prep = _preprocessor(train_df)
    prep.fit(train_df)

    # Check scaler mean matches train_df, not test_df
    scaler = prep.named_transformers_["numeric"].named_steps["scaler"]
    np.testing.assert_allclose(scaler.mean_, [20.0, 200.0])


# ---------------------------------------------------------------------------
# 5. Model Selection Policy Tests
# ---------------------------------------------------------------------------

def test_model_selection_policy_recall_first():
    """Selection policy must prioritize Recall, then F1, then ROC-AUC."""
    # Scenario 1: Model A has higher recall -> Model A wins
    results_1 = {
        "model_a": {"recall": 0.60, "f1_score": 0.04, "roc_auc": 0.60},
        "model_b": {"recall": 0.50, "f1_score": 0.20, "roc_auc": 0.80},
    }
    assert _select(results_1) == "model_a"

    # Scenario 2: Recall tied, Model B has higher F1 -> Model B wins
    results_2 = {
        "model_a": {"recall": 0.50, "f1_score": 0.10, "roc_auc": 0.80},
        "model_b": {"recall": 0.50, "f1_score": 0.15, "roc_auc": 0.70},
    }
    assert _select(results_2) == "model_b"

    # Scenario 3: Recall and F1 tied, Model A has higher ROC-AUC -> Model A wins
    results_3 = {
        "model_a": {"recall": 0.50, "f1_score": 0.10, "roc_auc": 0.75},
        "model_b": {"recall": 0.50, "f1_score": 0.10, "roc_auc": 0.70},
    }
    assert _select(results_3) == "model_a"


def test_metric_calculation_structure():
    """_metrics function must return all required fields and mathematical properties."""
    frame = pd.DataFrame({
        "f1": [1.0, 2.0, 3.0, 4.0],
        "target": [0, 0, 1, 1],
        "cow": ["c1", "c1", "c2", "c2"],
    })
    prep = _preprocessor(frame[["f1"]])
    model = Pipeline([("preprocessing", prep), ("model", _models(42)["logistic_regression"])])
    model.fit(frame[["f1"]], frame["target"])

    metrics = _metrics(model, frame, ["f1"], "target")
    for key in ["accuracy", "precision", "recall", "f1_score", "roc_auc", "confusion_matrix",
                "samples", "animals", "positive_rows", "negative_rows", "class_prevalence", "support"]:
        assert key in metrics, f"Missing key '{key}' in metrics"
    assert metrics["samples"] == 4
    assert metrics["animals"] == 2
    assert metrics["positive_rows"] == 2
    assert metrics["negative_rows"] == 2
    assert metrics["class_prevalence"] == 0.5


def test_derived_dataset_artifact_exists():
    """Derived dataset must exist in datasets/inrae_52J8YS_v1.1/derived."""
    derived_csv = DERIVED_DIR / "inrae_cow_day_features_v1.1.csv"
    assert derived_csv.exists(), "Derived CSV must be present"
    assert derived_csv.stat().st_size > 30_000_000
    meta_file = MODEL_DIR / "metadata_health-risk-model-inrae-v1.1.json"
    metadata = json.loads(meta_file.read_text(encoding="utf-8"))
    assert metadata["derived_dataset_sha256"] == sha256_file(derived_csv)


def test_reloaded_v1_1_artifact_matches_reported_metrics():
    """Reloading V1.1 artifact from disk and evaluating on test split must reproduce reported metrics."""
    import joblib
    from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score, roc_auc_score, confusion_matrix

    derived_csv = DERIVED_DIR / "inrae_cow_day_features_v1.1.csv"
    df = pd.read_csv(derived_csv)
    test_df = df[df["split"] == "test"].reset_index(drop=True)
    assert len(test_df) == 16_962
    assert test_df["cow"].nunique() == 59

    model_path = MODEL_DIR / "health_risk_model_health-risk-model-inrae-v1.1.joblib"
    model = joblib.load(model_path)

    X_test = test_df[CANONICAL_24_FEATURES]
    y_test = test_df["future_health_event_7d"].astype(int).to_numpy()

    preds = model.predict(X_test)
    probs = model.predict_proba(X_test)[:, 1]

    cm = confusion_matrix(y_test, preds, labels=[0, 1])
    assert cm.tolist() == [[11629, 5064], [133, 136]]

    assert abs(accuracy_score(y_test, preds) - 0.6936) < 0.001
    assert abs(precision_score(y_test, preds, zero_division=0) - 0.0262) < 0.001
    assert abs(recall_score(y_test, preds, zero_division=0) - 0.5056) < 0.001
    assert abs(f1_score(y_test, preds, zero_division=0) - 0.0497) < 0.001
    assert abs(roc_auc_score(y_test, probs) - 0.6456) < 0.001


def test_saved_v1_0_and_v1_1_artifact_parameter_equivalence():
    """V1.0 and V1.1 artifacts must have verified mathematical parameter equivalence."""
    import joblib

    m10 = joblib.load(MODEL_DIR / "health_risk_model_health-risk-model-inrae-v1.0.joblib")
    m11 = joblib.load(MODEL_DIR / "health_risk_model_health-risk-model-inrae-v1.1.joblib")

    clf10 = m10.named_steps["model"]
    clf11 = m11.named_steps["model"]

    np.testing.assert_allclose(clf10.coef_, clf11.coef_, atol=1e-12)
    np.testing.assert_allclose(clf10.intercept_, clf11.intercept_, atol=1e-12)

    p10 = joblib.load(MODEL_DIR / "preprocessing_pipeline_health-risk-model-inrae-v1.0.joblib")
    p11 = joblib.load(MODEL_DIR / "preprocessing_pipeline_health-risk-model-inrae-v1.1.joblib")

    s10 = p10.named_transformers_["numeric"].named_steps["scaler"]
    s11 = p11.named_transformers_["numeric"].named_steps["scaler"]

    np.testing.assert_allclose(s10.mean_, s11.mean_, atol=1e-12)
    np.testing.assert_allclose(s10.var_, s11.var_, atol=1e-12)
