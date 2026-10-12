# Mabutu Livestock Monitoring System — Reproducibility & Replication Guide

**Project:** Mabutu Livestock Monitoring System  
**Target:** Independent Academic Evaluation & Scientific Peer-Review Verification  
**Standard:** 100% Deterministic, Leakage-Free, Cryptographically Verified Reproducibility  

---

## 1. Scientific Reproducibility Guarantee

This project is built under strict open-science and computational reproducibility principles. Every component of the system—from raw sensor ingestion to feature calculation, train-test splitting, cross-validation, model serialization, and regression testing—is designed to be independently reproducible on any POSIX or Windows environment running Python 3.10+.

Key guarantees:
1. **Zero Data Leakage:** All historical rolling windows apply `.shift(1)` to omit the current day's measurements, preventing future lookahead bias.
2. **Animal-Level Stratified Splits:** Animals in the test split are never observed during training or validation, ensuring true generalized performance evaluation.
3. **Cryptographically Frozen Production Baseline:** V1.0 model weights and preprocessors are permanently immutable and verified via SHA-256 checksums.
4. **Deterministic Feature Construction:** Population standard deviation (`ddof=0`) and strict `min_periods=3` window rules guarantee bit-for-bit numerical reproducibility across pipeline runs.

---

## 2. Hardware & Software Requirements

### Minimum Hardware
- **CPU:** Dual-core x86_64 or ARM64 processor (Quad-core recommended for full regression test speed).
- **RAM:** 8 GB RAM minimum (16 GB recommended for in-memory dataframe manipulations of the 168 MB raw dataset).
- **Storage:** 2 GB free disk space (to store raw CSV, derived feature table, and serialized joblib models).

### Software Environment
- **Operating System:** Windows 10/11, Ubuntu 20.04+, macOS Monterey+
- **Python:** 3.10, 3.11, 3.12, 3.13, or 3.14 (Verified on Python 3.14.0rc2)
- **Virtual Environment:** `venv` or `conda`

---

## 3. Environment Setup & Dependency Locking

### Step 1: Clone and Create Clean Environment
```bash
git clone https://github.com/your-username/livestock_project.git
cd livestock_project

python -m venv .venv

# On Windows (PowerShell):
.venv\Scripts\Activate.ps1

# On Linux / macOS:
source .venv/bin/activate
```

### Step 2: Install Locked Dependencies
```bash
pip install --upgrade pip
pip install -r requirements.txt
```

Verify installed package versions:
```bash
python -c "import fastapi, sqlalchemy, pydantic, sklearn, pandas, numpy; print('All core libraries successfully imported!')"
```

---

## 4. Dataset Verification & Provenance Checks

The primary empirical dataset is the INRAE Dataset 4 from the French National Research Institute for Agriculture, Food and Environment.

### Repository Storage & Git Exclusion Policy
In accordance with GitHub's 100 MB per-file hard limit and open-science data distribution standards, the raw empirical telemetry dataset (`dataset4-1.csv`, 168.1 MB) and derived feature table (`inrae_cow_day_features_v1.1.csv`, 36.6 MB) are **not stored directly in the Git repository**. Directory hierarchies are preserved in version control via `.gitkeep` files (`datasets/**/original/.gitkeep` and `datasets/**/derived/.gitkeep`).

The official research dataset can be fetched and cryptographically verified on demand:
```bash
# Automated download and SHA-256 verification directly from Recherche Data Gouv:
python scripts/download_inrae_dataset4.py

# Cryptographic verification check of existing local copy:
python scripts/download_inrae_dataset4.py --check-only
```

### Official Dataset Specifications
- **Identifier:** INRAE Dataverse DOI: `10.15454/52J8YS` (Dataset 4-1)
- **File Name:** `dataset4-1.csv`
- **Location:** `datasets/inrae_52J8YS_v1.1/original/dataset4-1.csv`
- **Exact File Size:** 168,135,595 bytes
- **Official MD5:** `e103f487afed8703ce1926912b46951c`
- **Official SHA-256:** `c30aa971770c6179091a85691dd655989b1fb6eea7815bd4db31e08ab62f3d8f`
- **License:** Open Database License (ODbL) / Creative Commons Attribution 4.0 International (CC BY 4.0)

### Verify Checksums
Run the following command to verify the raw dataset has not been modified:

**PowerShell (Windows):**
```powershell
Get-FileHash datasets/inrae_52J8YS_v1.1/original/dataset4-1.csv -Algorithm SHA256 | Format-List
(Get-Item datasets/inrae_52J8YS_v1.1/original/dataset4-1.csv).Length
```

**Bash (Linux / macOS):**
```bash
sha256sum datasets/inrae_52J8YS_v1.1/original/dataset4-1.csv
# Output must be: c30aa971770c6179091a85691dd655989b1fb6eea7815bd4db31e08ab62f3d8f

wc -c datasets/inrae_52J8YS_v1.1/original/dataset4-1.csv
# Output must be: 168135595
```

---

## 5. End-to-End Pipeline Execution

### Step 1: Raw Sensor Aggregation to Cow-Day Features
The ingestion engine reads raw hourly observations ($h \in [1, 24]$), groups observations by `(cow, date)`, and applies rolling 7-day retrospective calculations.

To execute feature derivation independently:
```bash
# Generates the derived cow-day table from dataset4-1.csv without retraining models:
python scripts/prepare_inrae_dataset.py
```

**Expected Derived Dataset Attributes:**
- **File:** `datasets/inrae_52J8YS_v1.1/derived/inrae_cow_day_features_v1.1.csv`
- **Rows:** 90,717 cow-days
- **Labeled Examples:** 88,632 cow-days
- **Censored Observations:** 2,085 cow-days (censored to prevent forward label leakage)
- **Animals:** 300 source cattle; 298 evaluable cattle with complete forward observation horizons (2 cows non-evaluable).
- **Animal Partitioning:** Disjoint 60/20/20 stratified split:
  - **Train:** 179 animals (53,382 cow-days, 799 positive events)
  - **Validation:** 60 animals (18,288 cow-days, 293 positive events)
  - **Test (Locked):** 59 animals (16,962 cow-days, 269 positive events)
  - **Animal Overlap:** Exactly 0 animals between splits
- **Features:** 24 continuous activity features + partition indicators (`partition_group`, `future_health_event_7d`)
- **File Size:** ~36.6 MB
- **SHA-256 Digest:** `76ebdbd5aebcb88c96e45d2a67bfe3ed68e6da51d4ad305c51bc579a2f6fd550`

---

## 6. Machine Learning Model Replication

### Supervised Candidate Evaluation Policy
The model evaluation pipeline assesses four candidate algorithms:
1. `logistic_regression` (with `class_weight='balanced'`)
2. `random_forest` (100 estimators, balanced subsample)
3. `gradient_boosting`
4. `decision_tree`

**Selection Criteria:** In precision dairy veterinary surveillance, missed positives (false negatives) lead to severe animal suffering and expensive clinical interventions. Consequently, candidates are evaluated under an explicit **recall-first engineering priority**:
$$\text{Recall} \longrightarrow \text{F1-Score} \longrightarrow \text{ROC-AUC}$$

### Reproducing V1.1 Candidate Training
To run the automated training, validation threshold sweep, and model comparison:
```bash
python -c "
from backend.app.ml.inrae_training import InraeTrainingConfig, train_inrae_pipeline
config = InraeTrainingConfig(
    model_version='health-risk-model-inrae-v1.1',
    train_fraction=0.6,
    validation_fraction=0.2,
    random_state=42
)
metadata = train_inrae_pipeline(
    source_csv='datasets/inrae_52J8YS_v1.1/original/dataset4-1.csv',
    destination_dir='backend/app/ml/models/inrae',
    config=config
)
print('Training completed. Selected Algorithm:', metadata['selected_algorithm'])
print('Test Recall:', metadata['final_test_metrics']['recall'])
print('Test ROC-AUC:', metadata['final_test_metrics']['roc_auc'])
"
```

---

## 7. Model Artifact Integrity Verification

The production baseline (`health-risk-model-inrae-v1.0`) is cryptographically frozen. Confirm its bit-for-bit integrity:

### Baseline Checksums

| Artifact | File Path | Verified SHA-256 |
|---|---|---|
| **V1.0 Classifier** | `backend/app/ml/models/inrae/health_risk_model_health-risk-model-inrae-v1.0.joblib` | `6aa79e4d69fa9277dc43140fe9fae01ee85833d41e2af6a7d61b8abbf6eebc5d` |
| **V1.0 Preprocessor** | `backend/app/ml/models/inrae/preprocessing_pipeline_health-risk-model-inrae-v1.0.joblib` | `4d186c5bacbf4f9a812ff7e54931456a2addccc155084f20054725b30428572d` |
| **V1.0 Metadata** | `backend/app/ml/models/inrae/metadata_health-risk-model-inrae-v1.0.json` | `b8c1b34a2e284d601d23be5a8846662d6ea061965a0cd0fbe8a67f47842975e8` |

### Validation Script
Run the automated verification script:
```bash
python -c "
import hashlib
from pathlib import Path

expected = {
    'backend/app/ml/models/inrae/health_risk_model_health-risk-model-inrae-v1.0.joblib': '6aa79e4d69fa9277dc43140fe9fae01ee85833d41e2af6a7d61b8abbf6eebc5d',
    'backend/app/ml/models/inrae/preprocessing_pipeline_health-risk-model-inrae-v1.0.joblib': '4d186c5bacbf4f9a812ff7e54931456a2addccc155084f20054725b30428572d',
    'backend/app/ml/models/inrae/metadata_health-risk-model-inrae-v1.0.json': 'b8c1b34a2e284d601d23be5a8846662d6ea061965a0cd0fbe8a67f47842975e8'
}

for path, expected_hash in expected.items():
    digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    assert digest == expected_hash, f'Mismatch in {path}! Expected {expected_hash}, got {digest}'
    print(f'PASS: {path} matches bit-for-bit!')
"
```

---

## 8. Full Automated Regression Test Suite

The test suite validates 243 distinct test cases across 22 suites:

```bash
# Run complete test suite in verbose mode
pytest -v backend/tests

# Run complete test suite in quiet mode
pytest -q backend/tests
```

### Module Breakdown (All 22 Suites)
1. `backend/tests/test_auth.py` (7 tests) — Authentication, tokens, password hashing
2. `backend/tests/test_database.py` (3 tests) — SQLAlchemy 2.0 connection & mappings
3. `backend/tests/test_health.py` (1 test) — Liveness & readiness probes
4. `backend/tests/test_livestock.py` (7 tests) — Livestock CRUD & multi-tenancy
5. `backend/tests/test_records.py` (18 tests) — Veterinary medical, exam, and treatment records
6. `backend/tests/test_monitoring.py` (8 tests) — Physiological telemetry & OLS slope
7. `backend/tests/test_ml_pipeline.py` (8 tests) — Data splitting, censoring, and feature extraction
8. `backend/tests/test_ml_training.py` (8 tests) — Supervised training routines
9. `backend/tests/test_anomaly.py` (6 tests) — Isolation Forest anomaly scoring
10. `backend/tests/test_inrae_training.py` (3 tests) — INRAE Dataset 4 training routines
11. `backend/tests/test_health_risk.py` (8 tests) — Model inference endpoint & thresholds
12. `backend/tests/test_alerts.py` (8 tests) — Alert generation, acknowledgment, and resolution
13. `backend/tests/test_activity_models.py` (8 tests) — Raw activity & aggregated cow-day ORM models
14. `backend/tests/test_activity_ingestion.py` (8 tests) — Ingestion API, 1..24h format, deduplication
15. `backend/tests/test_feature_pipeline.py` (20 tests) — 24-feature aggregator & mathematical accuracy
16. `backend/tests/test_v1_1_training.py` (16 tests) — Candidate model training & comparison
17. `backend/tests/test_frontend_integration.py` (14 tests) — Modern web UI static serving & contract
18. `backend/tests/test_operational_hardening.py` (15 tests) — Rate limiting, security headers, RBAC
19. `backend/tests/test_quality_hardening.py` (44 tests) — Comprehensive regression hardening across 23 domains
20. `backend/tests/test_security_features.py` (17 tests) — Email OTP transport, remember-me lifecycle, permissions audit, tenant photo streaming
21. `backend/tests/test_control_center.py` (8 tests) — Control Center endpoints, UI delivery, and Super Admin bootstrap
22. `backend/tests/test_individual_animal_monitoring.py` (8 tests) — Individual Animal Monitoring API, longitudinal baselines, leakage prevention, and data quality audits

**Target Pass Rate:** **243 / 243 (100% Passed across 22 suites)**  
**Expected Duration:** 180 – 320 seconds depending on hardware.

---

## 9. Replication Troubleshooting

| Issue | Root Cause | Solution |
|---|---|---|
| `ModuleNotFoundError: No module named 'app'` | Python path not pointing to `backend/` | Ensure `PYTHONPATH=.` or execute commands from within the workspace root. |
| `HTTP 429 Too Many Requests` | Rate limiter triggered on auth or prediction endpoints | Wait 60 seconds for sliding window reset, or configure higher limits in `.env`. |
| `StarletteDeprecationWarning` | Upstream deprecation notice in Starlette/FastAPI | Non-fatal warning; tests still pass cleanly with exit code 0. |
| `SQLAlchemy OperationalError: database locked` | Concurrent SQLite write attempts in parallel test runs | Run `pytest` with single-process default (do not use `-n auto` without isolated DB fixtures). |
