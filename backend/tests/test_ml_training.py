"""Training tests use controlled fixtures only, never project evidence."""

import json

import pandas as pd
import pytest

from app.ml.training import (
    TrainingConfig,
    TrainingRefused,
    load_model_bundle,
    train_health_risk_models,
)


def controlled_training_frame() -> pd.DataFrame:
    rows = []
    for animal_id in range(1, 9):
        for day in range(1, 11):
            rows.append({
                "livestock_id": animal_id,
                "record_date": f"2026-01-{day:02d}",
                "body_temp_c": 38.0 + animal_id * 0.03 + day * 0.01,
                "heart_rate_bpm": 60 + animal_id * 2 + day,
                "movement_score": 70 - day * 2 + animal_id,
                "feed_intake_kg": 5.0 + animal_id * 0.1,
                "activity_level": "normal" if day % 2 else "low",
                "stress_level": "none" if day < 6 else "moderate",
                "target_future_event": int(day >= 6),
            })
    return pd.DataFrame(rows)


def test_training_refuses_unverified_target(tmp_path):
    with pytest.raises(TrainingRefused, match="provenance"):
        train_health_risk_models(
            controlled_training_frame(),
            tmp_path,
            config=TrainingConfig(provenance_verified=False),
        )


def test_training_refuses_empty_data(tmp_path):
    with pytest.raises(TrainingRefused, match="empty"):
        train_health_risk_models(
            pd.DataFrame(),
            tmp_path,
            config=TrainingConfig(provenance_verified=True),
        )


def test_training_refuses_single_class_data(tmp_path):
    frame = controlled_training_frame()
    frame["target_future_event"] = 0
    with pytest.raises(TrainingRefused, match="both negative and positive"):
        train_health_risk_models(
            frame,
            tmp_path,
            config=TrainingConfig(provenance_verified=True),
        )


def test_training_compares_candidates_saves_artifacts_and_loads_without_retraining(tmp_path):
    metadata = train_health_risk_models(
        controlled_training_frame(),
        tmp_path,
        config=TrainingConfig(
            model_version="health-risk-model-test-v1.0",
            provenance_verified=True,
            min_training_rows=10,
            min_test_rows=3,
        ),
    )
    assert metadata["candidate_algorithms"] == [
        "logistic_regression",
        "decision_tree",
        "random_forest",
        "gradient_boosting",
    ]
    assert metadata["algorithm_selected"] in metadata["candidate_algorithms"]
    assert metadata["selection_criteria"].startswith("highest recall")
    assert metadata["synthetic_data_used"] is False
    assert metadata["external_ai_used"] is False
    assert (tmp_path / metadata["health_risk_model_file"]).exists()
    assert (tmp_path / metadata["preprocessing_pipeline_file"]).exists()
    assert (tmp_path / metadata["anomaly_model_file"]).exists()
    assert (tmp_path / "metadata_health-risk-model-test-v1.0.json").exists()

    model, anomaly, loaded_metadata = load_model_bundle(tmp_path, "health-risk-model-test-v1.0")
    assert model is not None
    assert anomaly is not None
    assert loaded_metadata["model_version"] == "health-risk-model-test-v1.0"


def test_metadata_contains_metrics_and_disjoint_animals(tmp_path):
    metadata = train_health_risk_models(
        controlled_training_frame(),
        tmp_path,
        config=TrainingConfig(model_version="v2", provenance_verified=True),
    )
    assert set(metadata["evaluation"]) == {
        "logistic_regression", "decision_tree", "random_forest", "gradient_boosting"
    }
    for metrics in metadata["evaluation"].values():
        assert {"accuracy", "precision", "recall", "f1_score", "confusion_matrix", "roc_auc"} <= set(metrics)
        assert len(metrics["confusion_matrix"]) == 2
    train = set(metadata["training_animals"])
    validation = set(metadata["validation_animals"])
    test = set(metadata["test_animals"])
    assert train.isdisjoint(validation)
    assert train.isdisjoint(test)
    assert validation.isdisjoint(test)


def test_invalid_version_and_insufficient_animals_fail_closed(tmp_path):
    with pytest.raises(TrainingRefused, match="version"):
        train_health_risk_models(
            controlled_training_frame(),
            tmp_path,
            config=TrainingConfig(model_version="bad version", provenance_verified=True),
        )
    frame = controlled_training_frame()
    frame["livestock_id"] = 1
    with pytest.raises(TrainingRefused, match="three animals"):
        train_health_risk_models(
            frame,
            tmp_path,
            config=TrainingConfig(provenance_verified=True),
        )
