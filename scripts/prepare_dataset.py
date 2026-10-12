"""CLI for dataset preparation and feature pipeline; never trains a model."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from app.ml.data_pipeline import (
    clean_records,
    create_future_event_target,
    dataset_summary,
    engineer_features,
    load_csv,
    split_by_animal,
    validate_records,
    write_artifacts,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare a validated livestock ML dataset without training models")
    parser.add_argument("--input", required=True, help="Path to an explicitly supplied real-data CSV export")
    parser.add_argument("--output-dir", required=True, help="Directory for controlled local artifacts")
    parser.add_argument("--animals", help="Optional animal metadata CSV with livestock_id and date_of_birth")
    parser.add_argument("--known-animal-id", action="append", type=int, default=None, help="Optional known animal id; repeat for each id")
    parser.add_argument("--prediction-window-days", type=int, default=7)
    args = parser.parse_args()

    raw = load_csv(args.input)
    animals = load_csv(args.animals) if args.animals else None
    validation = validate_records(raw, known_livestock_ids=args.known_animal_id)
    cleaned, rejected = clean_records(validation)
    engineered = engineer_features(cleaned, animals=animals)
    if "is_abnormal" in engineered.columns:
        engineered["target_future_event"] = create_future_event_target(engineered, prediction_window_days=args.prediction_window_days)
    else:
        engineered["target_future_event"] = None
    splits = None
    split_note = "not created: fewer than three distinct animals or no labeled examples"
    if engineered["target_future_event"].notna().any() and engineered["livestock_id"].nunique() >= 3:
        splits = split_by_animal(engineered)
        split_note = "animal-level deterministic split"
    metadata = {
        "pipeline_version": "data-pipeline-v1",
        "source_file": str(Path(args.input).resolve()),
        "source_type": "explicit CSV export; provenance must be supplied by operator",
        "validation": validation.summary,
        "rejected_issue_counts": {code: sum(issue.code == code for issue in validation.issues) for code in sorted({issue.code for issue in validation.issues})},
        "cleaning": "invalid and duplicate rows rejected with issue records; optional missing measurements retained",
        "dataset_summary": dataset_summary(engineered),
        "split_strategy": split_note,
        "model_training_performed": False,
        "predictions_created": False,
        "synthetic_data_created": False,
    }
    write_artifacts(output_dir=args.output_dir, validated=validation.valid_rows, cleaned=cleaned, engineered=engineered, splits=splits, metadata=metadata)
    Path(args.output_dir, "rejected_rows.json").write_text(json.dumps([issue.as_dict() for issue in validation.issues], indent=2), encoding="utf-8")
    print(json.dumps(metadata, indent=2, default=str))


if __name__ == "__main__":
    main()
