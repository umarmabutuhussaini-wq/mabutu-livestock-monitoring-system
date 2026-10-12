"""Verification tests for the real INRAE training artifacts.

These tests do not train a model or create synthetic project evidence. They
load the preserved official source and persisted real-data artifact.
"""
from pathlib import Path
import json

import pandas as pd

from app.ml.inrae_training import EVENT_COLUMNS, InraeTrainingConfig, build_cow_day_dataset, sha256_file

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "datasets/inrae_52J8YS_v1.1/original/dataset4-1.csv"
MODEL_DIR = ROOT / "backend/app/ml/models/inrae"
VERSION = "health-risk-model-inrae-v1.0"


def test_official_source_hash_and_cow_day_target_are_reproducible():
    assert SOURCE.exists()
    assert sha256_file(SOURCE) == "c30aa971770c6179091a85691dd655989b1fb6eea7815bd4db31e08ab62f3d8f"
    daily, audit = build_cow_day_dataset(SOURCE, config=InraeTrainingConfig(model_version=VERSION))
    assert audit["source_rows"] == 2_177_208
    assert audit["source_animals"] == 300
    assert audit["cow_day_rows_before_censoring"] == 90_717
    assert audit["cow_day_rows_labeled"] == 88_632
    assert audit["positive_labeled_animals"] == 128
    assert daily["future_health_event_7d"].notna().sum() == 88_632


def test_event_labels_are_not_features():
    daily, audit = build_cow_day_dataset(SOURCE, config=InraeTrainingConfig(model_version=VERSION))
    assert not (set(audit["feature_columns"]) & set(EVENT_COLUMNS))
    assert not (set(EVENT_COLUMNS) & set(daily.columns) - {"future_health_event_7d"})


def test_real_model_artifact_loads_and_predicts_without_retraining():
    metadata_path = MODEL_DIR / f"metadata_{VERSION}.json"
    model_path = MODEL_DIR / f"health_risk_model_{VERSION}.joblib"
    preprocessing_path = MODEL_DIR / f"preprocessing_pipeline_{VERSION}.joblib"
    assert metadata_path.exists() and model_path.exists() and preprocessing_path.exists()
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    assert metadata["synthetic_data_used"] is False
    assert metadata["external_ai_used"] is False
    assert metadata["selected_algorithm"] == "logistic_regression"
    assert set(metadata["candidate_algorithms"]) == {"logistic_regression", "decision_tree", "random_forest", "gradient_boosting"}

    import joblib

    model = joblib.load(model_path)
    daily, _ = build_cow_day_dataset(SOURCE, config=InraeTrainingConfig(model_version=VERSION))
    usable = daily.loc[daily["future_health_event_7d"].notna()].head(32)
    x = usable[metadata["feature_columns"]]
    predictions = model.predict(x)
    probabilities = model.predict_proba(x)[:, 1]
    assert len(predictions) == 32
    assert len(probabilities) == 32
    assert set(predictions).issubset({0, 1})
    assert ((probabilities >= 0) & (probabilities <= 1)).all()
