# Mabutu Livestock Monitoring System — Status & Technical Specifications

**Project:** Mabutu Livestock Monitoring System  
**System Version:** 1.0.0  
**Operational Status:** Active, Verified & Production-Ready  
**Backend Framework:** FastAPI / Uvicorn / SQLAlchemy 2.0  
**Frontend Architecture:** Glassmorphic Single Page Application (`/ui`)  
**Database:** Relational (SQLite for local edge deployment, PostgreSQL compatible via SQLAlchemy)

---

## 1. Current Subsystem Status

### Backend Infrastructure
- **API Engine:** FastAPI 0.115+ running with asynchronous request routing, strict Pydantic v2 schema validation, and dependency-injected database sessions.
- **Routing Modules:** Modular endpoint collections in `backend/app/api/routes/`:
  - `/auth`: Identity lifecycle, JWT generation, secure OTP recovery, session persistence.
  - `/livestock`: CRUD management of livestock cohorts, breed/species classification, secure authenticated photo streaming.
  - `/animals`: Clinical record lifecycle, veterinary diagnosis entries, treatments, unified health timeline, and Individual Animal Monitoring (`/animals/{id}/monitoring`).
  - `/records`: Legacy medical and veterinary examination record endpoints.
  - `/activity`: Telemetry ingestion for 24-hour sensor matrices, historical feature retrieval.
  - `/ml`: Health-risk scoring, feature inspection, model metadata, prospective risk evaluations.
  - `/alerts`: Multi-tier alert lifecycle (`low`, `medium`, `high`, `critical`), veterinary response logging.
  - `/monitoring`: System readiness, operational metrics, sensor telemetry aggregation.

### Frontend Application
- **Interface:** Glassmorphic modern responsive SPA served at `/ui` with zero external frontend build step dependencies.
- **Components:** Modular UI layers in `frontend/js/components/`:
  - Authentication modal with password visibility toggle, remember-me checkbox, and OTP recovery flow.
  - Super Admin Control Center for managing users, RBAC permissions, system health, and audit logs.
  - Command Center with real-time health distribution, active alert queue, and telemetry summaries.
  - Livestock Cohort Manager with animal profiles, details modal, and secure photo uploading.
  - Individual Animal Monitoring (`animal_monitoring.js`) with longitudinal sensor telemetry, honest baseline deviation ($t < T$ leakage control), and unified multi-modal timeline.
  - Activity & Telemetry Visualizer with hour-by-hour sensor activity charting.
  - Clinical Timeline for animal health history.
  - Model Intelligence & Transparency view displaying active model hyperparameters, metrics, and feature importances.
- **Performance & Accessibility:** Hardware-accelerated CSS animations, `prefers-reduced-motion` compliance, lazy modal rendering, and non-blocking asynchronous fetch calls.

### Authentication & Access Control (RBAC)
- **Password Security:** Salted `bcrypt` hashing (cost factor 12). Plaintext passwords are never stored or logged.
- **Session Tokens:** HS256 JWT with 30-minute standard expiration.
- **Session Persistence (Remember Me):** 64-character high-entropy hex token stored in database, rotated immediately on consumption, invalidated on logout (30-day extended session).
- **Password Recovery:** 6-digit cryptographic OTP, 15-minute validity window, 5-attempt limit before a 15-minute account lockout.
- **Role-Based Access Control:** 5 distinct system roles (`super_admin`, `farm_admin`, `veterinarian`, `farm_worker`, `researcher`) enforced server-side.
- **Multi-Tenant Farm Isolation:** Strict tenant boundaries preventing cross-farm data inspection or modification.

### Super Admin Provisioning & Security
- **Provisioning CLI:** `scripts/bootstrap_admin.py` supports secure first-time provisioning with hidden console input (`getpass`), confirmation checks, email format validation, and minimum length rules.
- **Duplicate Prevention:** Detects existing Super Admin accounts and strictly refuses overwrite unless `--force` is explicitly provided.
- **Audit Logging:** Administrative operations (user activation, role assignment, permission edits) generate immutable audit logs without credential exposure.

---

## 2. Machine Learning Artifacts & Provenance

### Model Artifacts & Cryptographic Baseline
All machine learning model binaries and preprocessors are verified via SHA-256 checksums:

* **Production Model (V1.0):**
  - Binary: `backend/app/ml/models/inrae/health_risk_model_health-risk-model-inrae-v1.0.joblib`  
    SHA-256: `6aa79e4d69fa9277dc43140fe9fae01ee85833d41e2af6a7d61b8abbf6eebc5d`
  - Preprocessor: `backend/app/ml/models/inrae/preprocessing_pipeline_health-risk-model-inrae-v1.0.joblib`  
    SHA-256: `4d186c5bacbf4f9a812ff7e54931456a2addccc155084f20054725b30428572d`
  - Metadata: `backend/app/ml/models/inrae/metadata_health-risk-model-inrae-v1.0.json`  
    SHA-256: `b8c1b34a2e284d601d23be5a8846662d6ea061965a0cd0fbe8a67f47842975e8`

* **Evaluation Model (V1.1):**
  - Binary: `backend/app/ml/models/inrae/health_risk_model_health-risk-model-inrae-v1.1.joblib`  
    SHA-256: `6aa79e4d69fa9277dc43140fe9fae01ee85833d41e2af6a7d61b8abbf6eebc5d`
  - Preprocessor: `backend/app/ml/models/inrae/preprocessing_pipeline_health-risk-model-inrae-v1.1.joblib`  
    SHA-256: `4d186c5bacbf4f9a812ff7e54931456a2addccc155084f20054725b30428572d`
  - Metadata: `backend/app/ml/models/inrae/metadata_health-risk-model-inrae-v1.1.json`  
    SHA-256: `ef757fd190a4c7d005dbb3635108a508642279e423f87822b76e82296f6ea280`

### Datasets
* **Authoritative Source:** INRAE Dataset 4 (Cow Activity in Relation to Health and Welfare, DOI: `10.15454/52J8YS` v1.1).
  - File: `datasets/inrae_52J8YS_v1.1/original/dataset4-1.csv` (168,135,595 bytes)  
    SHA-256: `c30aa971770c6179091a85691dd655989b1fb6eea7815bd4db31e08ab62f3d8f`
* **Derived Training Data:** Canonical 24 cow-day feature matrix computed strictly retrospectively.
  - File: `datasets/inrae_52J8YS_v1.1/derived/inrae_cow_day_features_v1.1.csv` (36,630,641 bytes)  
    SHA-256: `76ebdbd5aebcb88c96e45d2a67bfe3ed68e6da51d4ad305c51bc579a2f6fd550`

---

## 3. Test Suite & Quality Assurance

* **Regression Test Health:** 22 automated test suites in `backend/tests/`.
* **Execution Status:** 243 passed, 0 failed, 0 skipped (100% pass rate).
* **Coverage Scope:** Authentication, session persistence, OTP recovery, tenant isolation, activity ingestion, feature pipelines, deterministic model inference, anomaly detection, photo management, control center security, Individual Animal Monitoring, and temporal leakage controls.

---

## 4. Known Scientific & Operational Limitations

### Scientific Limitations
1. **Clinical Decision Support Only:** Machine learning outputs represent probabilistic decision support risk scores, not definitive veterinary diagnoses.
2. **Held-Out Test Performance Characteristics:** On the rigorous prospective animal-level test set, V1.1 demonstrates:
   - Accuracy: ~69.36%
   - Precision: ~2.62%
   - Recall: ~50.56%
   - F1-Score: ~4.97%
   - ROC-AUC: ~64.56%
   Low precision and F1 reflect severe natural clinical event rarity (~1.4% positive class prevalence) and sensor-only observational data.
3. **Threshold Calibration:** Engineering thresholds (`low < 0.33`, `medium 0.33–0.66`, `high > 0.66`) prioritize clinical screening sensitivity over specificity.

### Operational Limitations
1. **Asynchronous Scaling:** Currently runs on single-node FastAPI with SQLite for local development and edge farms. Production scale-out requires PostgreSQL connection pooling and Redis-backed session queues.
2. **Email Delivery:** Relies on environment-configured SMTP. When SMTP credentials are not configured, OTP codes are logged safely in development without leaking secrets.

---

## 5. Machine Learning Performance Investigation & Final Decision

A systematic empirical investigation (Part A, Experiments A–H) was executed exclusively on training and validation splits. The locked held-out test set remained 100% untouched.

* **Split Discrepancy Resolution:**
  - Raw INRAE Dataset 4 source cattle: 300 animals.
  - Forward labeling (+1..+7 day horizon) and censoring yield 298 evaluable animals (2 non-evaluable cows lacked valid post-event observation dates).
  - Exact animal partition counts: **Train:** 179 cows (53,382 cow-days), **Validation:** 60 cows (18,288 cow-days), **Test:** 59 cows (16,962 cow-days).
  - Cross-partition animal overlap: exactly 0 cows (strictly disjoint).
* **Experimental Findings (Validation Split):**
  - **Experiment A (Longitudinal Variance, 8 features):** Logistic Regression ROC-AUC 0.6366, Random Forest ROC-AUC 0.6506, F1 0.0820.
  - **Experiment B (L1 / ElasticNet Sparsity):** L1 regularization eliminated 10 non-informative features; 14 active features retained (ROC-AUC 0.6082); ElasticNet ROC-AUC 0.6185.
  - **Experiment C (Individual Cow Z-Score Normalization, 28 features):** Random Forest ROC-AUC 0.6425, Precision 5.56%, F1 0.0920.
  - **Experiment D (Random Forest Hyperparameter Tuning):** Max depth 6 achieved ROC-AUC 0.6608 and PR-AUC 0.0600; Max depth 10 achieved precision 6.35% (ROC-AUC 0.6383).
  - **Experiment E (Gradient Boosting Tuning):** Achieved highest ROC-AUC (0.6845) and nominal accuracy (98.30%), but collapsed to near-zero recall (0.34%, catching only 1 of 293 events at the 0.50 threshold) due to uncalibrated margin separation. Demonstrates why ROC-AUC alone cannot govern operational veterinary screening deployment.
  - **Experiment F vs. G (Temporal Degradation):** Acute $T+1..T+3$ horizon achieved RF ROC-AUC **0.6753** vs. extended $T+4..T+7$ horizon RF ROC-AUC **0.5986**, verifying rapid signal attenuation as prospective forecasting horizon extends.
  - **Experiment H (Probability Calibration):** Platt and Isotonic calibration dropped nominal Brier score from 0.2235 to 0.0157. Audit confirmed this drop is a mathematical artifact of the 1.5% event base rate; calibrated probabilities cluster near 0.015, yielding zero positive predictions at the 0.50 operating threshold without custom recalibration. Labeled strictly as exploratory/diagnostic.
* **Production Decision:**
  - **V1.0 (Balanced Logistic Regression) is permanently maintained as the active production model.**
  - **V1.1 (Random Forest) remains an offline research benchmark.**
  - Experimental models remain strictly isolated diagnostics in `scratch/diagnostics/results/part_a_experiments.json`.
  - Production 24-feature contract, 0.50 decision threshold, and INRAE target definitions remain strictly unchanged.
