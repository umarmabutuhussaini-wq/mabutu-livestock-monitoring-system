#!/usr/bin/env python3
"""Deterministic Feature Extraction and Partition Generator for INRAE Dataset 4.

Generates the derived cow-day feature dataset (inrae_cow_day_features_v1.1.csv)
from the official raw observations (dataset4-1.csv) without retraining models.

Applies:
- 7-day retrospective rolling window with shift(1) (zero future leakage)
- Population standard deviation (ddof=0)
- Stratified 60/20/20 animal-level partition
- Censoring of post-event recovery windows (7 days post-event)
"""

from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.ml.inrae_training import (  # noqa: E402
    InraeTrainingConfig,
    build_cow_day_dataset,
    stratified_animal_split,
)

DEFAULT_SOURCE = REPO_ROOT / "datasets" / "inrae_52J8YS_v1.1" / "original" / "dataset4-1.csv"
DEFAULT_OUTPUT = REPO_ROOT / "datasets" / "inrae_52J8YS_v1.1" / "derived" / "inrae_cow_day_features_v1.1.csv"
EXPECTED_DERIVED_SHA256 = "76ebdbd5aebcb88c96e45d2a67bfe3ed68e6da51d4ad305c51bc579a2f6fd550"


def compute_file_sha256(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1024 * 1024):
            hasher.update(chunk)
    return hasher.hexdigest()


def generate_derived_dataset(
    source_path: Path,
    output_path: Path,
    *,
    force: bool = False,
) -> None:
    if not source_path.exists():
        print(
            f"ERROR: Source dataset not found at {source_path}.\n"
            f"Run `python scripts/download_inrae_dataset4.py` first.",
            file=sys.stderr,
            flush=True,
        )
        sys.exit(1)

    if output_path.exists() and not force:
        print(f"Checking existing derived dataset at {output_path} ...", flush=True)
        digest = compute_file_sha256(output_path)
        if digest == EXPECTED_DERIVED_SHA256:
            print(f"VERIFIED: Derived feature dataset already exists and matches expected SHA-256.", flush=True)
            print(f"  Path:    {output_path}")
            print(f"  SHA-256: {digest}", flush=True)
            return
        print(f"Existing derived file does not match expected checksum. Regenerating...", flush=True)

    print(f"Building derived cow-day feature table from {source_path} ...", flush=True)
    config = InraeTrainingConfig(model_version="health-risk-model-inrae-v1.1")
    daily, audit = build_cow_day_dataset(source_path, config=config)

    print("Applying stratified animal split (train/validation/test) ...", flush=True)
    splits = stratified_animal_split(daily, target_name=config.target_name, config=config)

    daily_with_split = daily.copy()
    daily_with_split["split"] = "censored"
    for sname, sframe in splits.items():
        cows_in_split = set(sframe["cow"].unique())
        mask = daily_with_split["cow"].isin(cows_in_split) & daily_with_split[config.target_name].notna()
        daily_with_split.loc[mask, "split"] = sname

    output_path.parent.mkdir(parents=True, exist_ok=True)
    daily_with_split.to_csv(output_path, index=False)

    digest = compute_file_sha256(output_path)
    print(f"SUCCESS: Derived feature dataset generated at {output_path}", flush=True)
    print(f"  Rows:    {len(daily_with_split):,}", flush=True)
    print(f"  Size:    {output_path.stat().st_size:,} bytes", flush=True)
    print(f"  SHA-256: {digest}", flush=True)

    if digest != EXPECTED_DERIVED_SHA256:
        print(
            f"WARNING: Computed SHA-256 ({digest}) differs from baseline ({EXPECTED_DERIVED_SHA256}).",
            file=sys.stderr,
            flush=True,
        )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate derived cow-day feature dataset from INRAE Dataset 4."
    )
    parser.add_argument(
        "--source",
        type=Path,
        default=DEFAULT_SOURCE,
        help=f"Path to raw dataset4-1.csv (default: {DEFAULT_SOURCE})",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"Path to output derived CSV (default: {DEFAULT_OUTPUT})",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Force regeneration even if file already exists with matching checksum.",
    )
    args = parser.parse_args()
    generate_derived_dataset(args.source, args.output, force=args.force)


if __name__ == "__main__":
    main()
