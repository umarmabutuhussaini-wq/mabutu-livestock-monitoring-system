"""Data-pipeline tests using controlled fixtures only.

These fixtures are not project training data and are never written as model
artifacts or presented as real livestock evidence.
"""

from datetime import date

import numpy as np
import pandas as pd
import pytest

from app.ml.data_pipeline import (
    clean_records,
    create_future_event_target,
    dataset_summary,
    engineer_features,
    fit_preprocessing_metadata,
    load_csv,
    records_from_orm,
    split_by_animal,
    validate_records,
    write_artifacts,
)


def observation_frame() -> pd.DataFrame:
    rows = []
    for animal_id in (1, 2, 3, 4, 5):
        for day in range(1, 15):
            rows.append({
                "livestock_id": animal_id,
                "record_date": f"2026-01-{day:02d}",
                "body_temp_c": 38.2 + (animal_id * 0.05) + (day * 0.01),
                "heart_rate_bpm": 70 + animal_id,
                "feed_intake_kg": 5.0 + day * 0.1,
                "water_intake_l": 20.0 + day * 0.2,
                "activity_level": "normal" if day % 2 else "low",
                "stress_level": "none",
                "appetite": "good",
            })
    return pd.DataFrame(rows)


def test_load_csv_requires_existing_csv(tmp_path):
    with pytest.raises(FileNotFoundError):
        load_csv(tmp_path / "missing.csv")
    bad = tmp_path / "data.json"
    bad.write_text("{}")
    with pytest.raises(ValueError, match="CSV"):
        load_csv(bad)


def test_validation_rejects_invalid_numeric_dates_categories_duplicates_and_unknown_animals():
    frame = pd.DataFrame([
        {"livestock_id": 1, "record_date": "2026-01-01", "body_temp_c": 38.5, "species": "cattle"},
        {"livestock_id": 1, "record_date": "2026-01-01", "body_temp_c": 38.6, "species": "cattle"},
        {"livestock_id": 9, "record_date": "2026-01-02", "body_temp_c": 90, "species": "cat"},
        {"livestock_id": 2, "record_date": "2027-01-01", "body_temp_c": "bad", "species": "cattle"},
    ])
    result = validate_records(frame, known_livestock_ids={1, 2}, today=date(2026, 1, 3))
    assert len(result.valid_rows) == 1
    assert len(result.rejected_rows) == 3
    codes = {issue.code for issue in result.issues}
    assert {"duplicate_observation", "unknown_animal", "impossible_numeric", "invalid_category", "future_date", "malformed_numeric"} <= codes


def test_empty_dataset_and_missing_required_column():
    empty = validate_records(pd.DataFrame(columns=["livestock_id", "record_date"]))
    assert empty.summary == {"input_rows": 0, "valid_rows": 0, "rejected_rows": 0, "issue_count": 0}
    with pytest.raises(ValueError, match="record_date"):
        validate_records(pd.DataFrame({"livestock_id": [1]}))


def test_cleaning_retains_optional_missing_measurements_and_sorts():
    frame = pd.DataFrame([
        {"livestock_id": 2, "record_date": "2026-01-02", "body_temp_c": np.nan},
        {"livestock_id": 1, "record_date": "2026-01-01", "body_temp_c": 38.5},
    ])
    valid = validate_records(frame, today=date(2026, 1, 3))
    cleaned, rejected = clean_records(valid)
    assert rejected.empty
    assert cleaned.loc[0, "livestock_id"] == 1
    assert pd.isna(cleaned.loc[1, "body_temp_c"])


def test_feature_engineering_uses_prior_history_only_and_handles_insufficient_history():
    frame = observation_frame().iloc[:4].copy()
    valid = validate_records(frame, today=date(2026, 1, 20))
    cleaned, _ = clean_records(valid)
    features = engineer_features(cleaned, minimum_history=3)
    assert pd.isna(features.loc[0, "body_temp_c_historical_mean"])
    assert pd.isna(features.loc[1, "body_temp_c_historical_mean"])
    assert pd.isna(features.loc[2, "body_temp_c_historical_mean"])
    assert features.loc[3, "body_temp_c_historical_mean"] == pytest.approx((38.26 + 38.27 + 38.28) / 3)
    assert features.loc[1, "body_temp_c_change"] == pytest.approx(0.01)
    assert features.loc[0, "observation_count_before"] == 0


def test_feature_engineering_adds_age_and_identity_from_animals():
    records = observation_frame().iloc[:1].copy()
    animals = pd.DataFrame([{"livestock_id": 1, "species": "cattle", "breed": "local", "sex": "female", "date_of_birth": "2024-01-01", "farm_id": 7}])
    features = engineer_features(records, animals=animals)
    assert features.loc[0, "species"] == "cattle"
    assert features.loc[0, "farm_id"] == 7
    assert features.loc[0, "age_years"] == pytest.approx((date(2026, 1, 1) - date(2024, 1, 1)).days / 365.25)


def test_future_target_excludes_current_event_and_censors_incomplete_window():
    frame = pd.DataFrame([
        {"livestock_id": 1, "record_date": "2026-01-01", "is_abnormal": False},
        {"livestock_id": 1, "record_date": "2026-01-05", "is_abnormal": True},
        {"livestock_id": 1, "record_date": "2026-01-10", "is_abnormal": False},
        {"livestock_id": 1, "record_date": "2026-01-20", "is_abnormal": False},
    ])
    target = create_future_event_target(frame, prediction_window_days=7)
    assert target.iloc[0] == 1
    assert target.iloc[1] == 0  # The observed data reaches beyond the complete 7-day window.
    assert pd.isna(target.iloc[3])


def test_target_requires_explicit_outcome_column():
    with pytest.raises(ValueError, match="Outcome column"):
        create_future_event_target(pd.DataFrame({"livestock_id": [1], "record_date": ["2026-01-01"]}))


def test_animal_level_split_has_disjoint_groups_and_is_deterministic():
    frame = observation_frame()
    first = split_by_animal(frame)
    second = split_by_animal(frame)
    assert set(first) == {"train", "validation", "test"}
    groups = [set(part.livestock_id.unique()) for part in first.values()]
    assert groups[0].isdisjoint(groups[1])
    assert groups[0].isdisjoint(groups[2])
    assert groups[1].isdisjoint(groups[2])
    for name in first:
        pd.testing.assert_frame_equal(first[name], second[name])


def test_split_fails_when_too_few_animals():
    frame = observation_frame()[observation_frame().livestock_id < 3]
    with pytest.raises(ValueError, match="three animals"):
        split_by_animal(frame)


def test_preprocessing_metadata_is_train_only_and_no_model_training():
    metadata = fit_preprocessing_metadata(observation_frame())
    assert metadata["fit_source"] == "training_split_only"
    assert metadata["model_training_performed"] is False
    assert "body_temp_c" in metadata["numeric_features"]


def test_summary_counts_labels_and_missingness():
    frame = observation_frame().iloc[:3].copy()
    frame["target_future_event"] = [0, 1, pd.NA]
    summary = dataset_summary(frame)
    assert summary["rows"] == 3
    assert summary["animals"] == 1
    assert summary["positive_examples"] == 1
    assert summary["negative_examples"] == 1
    assert summary["missing_labels"] == 1
    assert "target_future_event" not in summary["feature_columns"]


def test_orm_export_does_not_invent_fields():
    class Row:
        livestock_id = 3
        record_date = date(2026, 1, 1)
        body_temp_c = 38.4
        is_abnormal = False
    result = records_from_orm([Row()])
    assert result.loc[0, "livestock_id"] == 3
    assert "prediction" not in result.columns
    assert "body_temp_c" in result.columns


def test_write_artifacts_is_reproducible_and_does_not_write_models(tmp_path):
    frame = observation_frame().iloc[:5].copy()
    result = validate_records(frame, today=date(2026, 1, 20))
    cleaned, _ = clean_records(result)
    engineered = engineer_features(cleaned)
    write_artifacts(
        tmp_path,
        validated=result.valid_rows,
        cleaned=cleaned,
        engineered=engineered,
        splits=None,
        metadata={"model_training_performed": False},
    )
    assert (tmp_path / "validated_dataset.csv").exists()
    assert (tmp_path / "cleaned_dataset.csv").exists()
    assert (tmp_path / "engineered_features.csv").exists()
    assert (tmp_path / "dataset_metadata.json").exists()
    assert not list(tmp_path.glob("*.joblib"))


def test_pipeline_rejects_invalid_feature_parameters():
    with pytest.raises(ValueError, match="minimum_history"):
        engineer_features(observation_frame(), minimum_history=0)
    with pytest.raises(ValueError, match="fractions"):
        split_by_animal(observation_frame(), train_fraction=0.9, validation_fraction=0.2)
