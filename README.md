# Mabutu Livestock Monitoring System

**An enterprise-grade, open-science artificial intelligence decision-support platform for prospective bovine health-risk forecasting, physiological anomaly detection, and longitudinal herd activity intelligence.**

---

## 1. System Overview & Scientific Motivation

Subtle behavioral and physiological deviations frequently precede clinical manifestations of acute bovine disease (e.g., lameness, subclinical/clinical mastitis, digestive and metabolic disorders) by 24 to 72 hours. Traditional manual observation methods fail to detect early onset in large commercial herds, resulting in delayed interventions, decreased animal welfare, elevated antimicrobial usage, and substantial economic losses.

The **Mabutu Livestock Monitoring System** addresses this challenge through a multi-tier, end-to-end intelligent architecture:

1. **Unsupervised Anomaly Detection Subsystem:** Utilizes Isolation Forest modeling over multidimensional sensor streams to detect acute deviations from individual- and herd-level physiological baselines without requiring ground-truth labels.
2. **Supervised Health-Risk Forecasting Engine:** Evaluates a strict 7-day prospective window to forecast whether an animal will experience a significant clinical health event, driven by 24 rigorously engineered cow-day activity features.
3. **Continuous Activity Ingestion & Aggregation Pipeline:** Ingests high-frequency accelerometer observations (respecting the canonical 1–24 hourly convention), persists raw data with provenance-based natural keys, and deterministically computes non-leaking retrospective statistics with population variance (`ddof=0`).
4. **Automated Clinical Alerting & Decision Support Engine:** Idempotently generates auditable, severity-graded alerts (`low`, `medium`, `high`, `critical`) coupled with prescriptive veterinary recommendations, preventing notification fatigue and supporting triage workflows.
5. **Modern Presentation Architecture:** Features a responsive, multi-theme operations dashboard with live telemetry visualization, Command Center, Animal Timeline, and Super Admin Control Center (`/ui`).

---

## 2. Core Architecture

The system follows clean, layered architectural principles with strict separation of concerns, multi-tenant farm isolation, and role-based access control (RBAC).

```
┌──────────────────────────────────────────────────────────────────────────────┐
│                            PRESENTATION LAYER                                │
│   • Modern Glassmorphic SPA Dashboard (/ui, HTML5, CSS3, ES Modules)        │
│   • Interactive Swagger / OpenAPI Documentation (/docs, /redoc)              │
│   • Real-Time Behavioral Telemetry Layer & Visual Operations Console         │
└──────────────────────────────────────┬───────────────────────────────────────┘
                                       │ HTTP / REST / JSON
┌──────────────────────────────────────▼───────────────────────────────────────┐
│                       FASTAPI API GATEWAY & SECURITY                         │
│   • Security Headers Middleware (X-Content-Type, X-Frame-Options: DENY)     │
│   • JWT HS256 Token Authentication with Bcrypt & Legacy $2y$ Re-Hashing     │
│   • 5-Role RBAC: super_admin, farm_admin, veterinarian, farm_worker,         │
│     researcher                                                               │
│   • Multi-Tenant Farm Isolation & Scoped Access Policies                    │
│   • Rate Limiting & Tamper Protection on Sensitive Endpoints                 │
└──────────────────────────────────────┬───────────────────────────────────────┘
                                       │
┌──────────────────────────────────────▼───────────────────────────────────────┐
│                             APPLICATION CORE                                 │
│   ├── Livestock Domain Service (/livestock)                                  │
│   ├── Clinical & Veterinary Records Service (/records)                       │
│   ├── Longitudinal Monitoring & OLS Trajectory Engine (/monitoring)          │
│   ├── Authenticated Activity Ingestion & Provenance Storage (/activity)      │
│   ├── Cow-Day Feature Assembler & 7-Day Window Aggregator                    │
│   └── Decision Support & Clinical Alert Lifecycle Manager (/alerts)          │
└──────────────────┬───────────────────────────────────────┬───────────────────┘
                   │                                       │
┌──────────────────▼───────────────────┐ ┌─────────────────▼───────────────────┐
│     MACHINE LEARNING SUBSYSTEM       │ │       PERSISTENCE & STORAGE         │
│  • V1.0 Model (Production Baseline): │ │  • SQLAlchemy 2.0 Modern ORM        │
│    Immutable Logistic Regression     │ │    (29 legacy tables, 419 columns)  │
│    SHA-256: 6aa79e4d... (Verified)   │ │  • Alembic Managed Migrations:      │
│  • V1.1 Model (Candidate Evaluated): │ │    - 0001: Schema Baseline          │
│    Random Forest / Gradient Boosted  │ │    - 0002: Alert Audit Fields       │
│  • Anomaly Detector: Isolation Forest│ │    - 0003: Activity Ingestion Tables│
│  • Zero Train-Serving Leakage Window │ │  • Multi-Engine Compatibility:      │
│    shift(1), rolling(7, min_per=3)   │ │    MySQL / MariaDB & SQLite In-Mem  │
└──────────────────────────────────────┘ └─────────────────────────────────────┘
```

---

## 3. Machine Learning Subsystem & Scientific Rigor

### Primary Dataset Provenance
- **Dataset:** Data on cow activity in relation to health and welfare (INRAE Dataset 4)
- **DOI / Persistent Identifier:** [`10.15454/52J8YS`](https://doi.org/10.15454/52J8YS) (Version 1.1)
- **File:** `datasets/inrae_52J8YS_v1.1/original/dataset4-1.csv`
- **Integrity Checksums:**
  - **MD5:** `e103f487afed8703ce1926912b46951c` (Official INRAE release checksum)
  - **SHA-256:** `c30aa971770c6179091a85691dd655989b1fb6eea7815bd4db31e08ab62f3d8f`
- **Volume:** 300 commercial dairy cows across 3 experimental farms with collar-mounted 3D accelerometers capturing hourly activity patterns (alleys, resting, eating, activity level).
- **GitHub Storage Policy:** In compliance with GitHub's 100 MB hard limit per file and open-science repository standards, raw CSV telemetry (`dataset4-1.csv`, 168.1 MB) and derived feature tables (`inrae_cow_day_features_v1.1.csv`, 34.9 MB) are excluded from version control via `.gitignore`. The directory hierarchy is preserved via `.gitkeep`. Both datasets can be verified or fetched on demand via `python scripts/download_inrae_dataset4.py`.

### Mathematical Feature Engineering & Leakage Prevention
To ensure zero data leakage between training and inference:
1. **Hourly-to-Daily Aggregation:** Raw observations across hours $h \in \{1, \dots, 24\}$ are averaged for each cow-day.
2. **Strict Retrospective Windows:** Rolling historical metrics are computed using only *past* completed days:
   $$\text{feature}_t = \text{rolling}_{7d}(\text{daily\_metric}_{t-1})$$
   Formally implemented via `.shift(1).rolling(window=7, min_periods=3)`.
3. **Population Standard Deviation:** Variance features utilize population degrees of freedom (`ddof=0`) to ensure exact alignment between scikit-learn preprocessing pipelines and online SQL/streaming feature extractors.
4. **Future Target Isolation:** The binary target flag $\text{future\_health\_event\_7d}$ identifies any clinical incident occurring in $t \in [d+1, d+7]$. Days within 7 days *after* an event are strictly censored from training to eliminate post-treatment physiological noise.

### Model Governance & Baseline Immutability
- **Production Baseline (V1.0):** Standardized Logistic Regression model trained under balanced class weights. Cryptographically locked and permanently active.
  - Model SHA-256: `6aa79e4d69fa9277dc43140fe9fae01ee85833d41e2af6a7d61b8abbf6eebc5d`
  - Preprocessor SHA-256: `4d186c5bacbf4f9a812ff7e54931456a2addccc155084f20054725b30428572d`
  - Metadata SHA-256: `b8c1b34a2e284d601d23be5a8846662d6ea061965a0cd0fbe8a67f47842975e8`
- **Candidate Model (V1.1):** Evaluated Random Forest classifier selected under a recall-first engineering policy (`recall -> f1 -> roc_auc`). Held offline as an evaluated candidate pending formal deployment governance.

---

## 4. Key Capabilities & Verification Metrics

| Capability Domain | Implementation Highlights | Verification Coverage |
|---|---|---|
| **Authentication & RBAC** | JWT HS256, bcrypt + legacy `$2y$` password upgrade, 5 distinct roles | 13 Dedicated Tests |
| **Multi-Tenant Isolation** | Strict farm boundary enforcement across all query filters and mutations | 10 Dedicated Tests |
| **Livestock Management** | Full CRUD, breed/tag indexing, status management, farm tenancy | 9 Dedicated Tests |
| **Clinical Records** | Medical history, treatments, exams, vaccinations, veterinary notes | 18 Dedicated Tests |
| **Physiological Monitoring**| Temperature, heart rate, rumination, OLS trajectory slope, anomaly scoring | 8 Dedicated Tests |
| **Activity Ingestion** | Natural key provenance, 1..24h format, idempotent duplicates | 12 Dedicated Tests |
| **Feature Assembler** | 24-feature contract, 7-day retrospective shifts, `ddof=0` std dev | 12 Dedicated Tests |
| **Health-Risk ML** | V1.0 calibrated probability scoring, low/high threshold categorization | 10 Dedicated Tests |
| **Decision Support** | Automated rule engine, alert deduplication, severity grading, resolutions | 10 Dedicated Tests |
| **Operational Hardening**| Security headers, rate limiting, production secret enforcement, sanitization | 15 Dedicated Tests |
| **Individual Animal Monitoring** | Longitudinal baseline, $t < T$ leakage control, deviations, multi-modal timeline, data audit | 8 Dedicated Tests |
| **Control Center & UI** | Super Admin Control Center, Command Center, Animal Timeline, production auth | 8 Dedicated Tests |
| **Total Test Suite** | Comprehensive automated regression test suite across 22 test suites | **243 / 243 Passed (100%)** |

---

## 5. Quickstart & Installation

### Prerequisites
- **Python:** 3.10, 3.11, 3.12, 3.13, or 3.14
- **Database (Optional for testing):** MySQL 8.0+ / MariaDB 10.5+ (SQLite in-memory engine is configured automatically for testing and local evaluation)
- **Node.js:** Not required for runtime; frontend is delivered as a zero-dependency modern ES Module application.

### Step 1: Clone and Set Up Python Virtual Environment
```bash
# Clone the repository
git clone https://github.com/your-username/livestock_project.git
cd livestock_project

# Create and activate virtual environment
python -m venv .venv

# Windows
.venv\Scripts\activate

# Linux / macOS
source .venv/bin/activate

# Install all locked dependencies
pip install -r requirements.txt
```

### Step 2: Obtain Official Research Dataset (Required for ML Training & Full Suite Verification)
The official empirical dataset is hosted on Recherche Data Gouv (DOI: `10.15454/52J8YS`) and excluded from GitHub version control due to file size limits.

```bash
# Download official INRAE Dataset 4 (dataset4-1.csv) and verify SHA-256 automatically:
python scripts/download_inrae_dataset4.py

# Verify existing local dataset without downloading:
python scripts/download_inrae_dataset4.py --check-only

# (Optional) Generate the derived 24-feature cow-day table (inrae_cow_day_features_v1.1.csv):
python scripts/prepare_inrae_dataset.py
```

### Step 3: Environment Configuration
Create a `.env` file in the project root:
```ini
APP_ENV=development
APP_NAME="AI-Driven Livestock Health Monitoring API"
APP_VERSION="0.1.0"
API_HOST=127.0.0.1
API_PORT=8000

# Database Connection (MySQL / MariaDB or SQLite)
DATABASE_URL=sqlite:///./livestock_local.db
DATABASE_ECHO=false

# Security & Tokens
JWT_SECRET=super-secret-development-key-minimum-32-chars-long
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60

# Model Configuration
HEALTH_RISK_MODEL_VERSION=health-risk-model-inrae-v1.0
HEALTH_RISK_LOW_THRESHOLD=0.33
HEALTH_RISK_HIGH_THRESHOLD=0.66
ANOMALY_THRESHOLD=0.0
```

### Step 4: Run Database Migrations
```bash
# Apply Alembic schema migrations
alembic upgrade head
```

### Step 5: Launch the API & Web Dashboard
```bash
# Start Uvicorn development server
uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 --reload
```

Once running:
- **Interactive API Documentation (Swagger):** [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)
- **Alternative API Documentation (ReDoc):** [http://127.0.0.1:8000/redoc](http://127.0.0.1:8000/redoc)
- **Single Page Application Dashboard:** [http://127.0.0.1:8000/ui](http://127.0.0.1:8000/ui)
- **Liveness & Readiness Probes:** [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health) and [http://127.0.0.1:8000/health/ready](http://127.0.0.1:8000/health/ready)

---

## 6. Running the Automated Regression Test Suite

The test suite validates 235 distinct behaviors across all 21 test modules:

```bash
# Run the complete test suite
pytest -v backend/tests

# Run in quiet mode with summary timing
pytest -q backend/tests

# Run a specific domain suite (e.g., quality hardening)
pytest -v backend/tests/test_quality_hardening.py
```

*Expected result:* **`235 passed, 6 warnings in ~180–320s`** (100% pass rate).

---

## 7. Repository Layout

```
livestock_project/
├── backend/                          # Modular Python/FastAPI Application
│   ├── alembic/                      # Database migration scripts (0001, 0002, 0003)
│   ├── app/                          # Core FastAPI service
│   │   ├── api/routes/               # 10 modular REST route handlers
│   │   ├── core/                     # Settings, security, error handlers
│   │   ├── database/                 # SQLAlchemy 2.0 ORM models (29 tables)
│   │   ├── ml/                       # ML inference pipelines & V1.0/V1.1 model binaries
│   │   ├── schemas/                  # Typed Pydantic request/response schemas
│   │   └── services/                 # Domain logic (auth, email, alerts, monitoring)
│   ├── tests/                        # 21 automated test suites (235 tests passing)
│   ├── alembic.ini                   # Alembic runtime config
│   └── pytest.ini                    # Test execution config
├── datasets/                         # Research Datasets
│   └── inrae_52J8YS_v1.1/            # INRAE Dataset 4 (Original CSV & Derived)
├── docs/                             # Technical Documentation & Final Reports
├── frontend/                         # Modern Responsive Glassmorphic SPA Dashboard
│   ├── css/styles.css                # Custom styling, design tokens & glassmorphism
│   ├── js/                           # ES Modules (API client, auth, UI views, components)
│   └── index.html                    # Single page application entry (served at /ui)
├── scripts/                          # Utility & Verification Scripts
│   ├── download_inrae_dataset4.py    # INRAE research data downloader
│   ├── prepare_dataset.py            # Feature assembler pipeline script
│   ├── train_model.py                # Standalone training script
│   └── bootstrap_admin.py            # Super Admin account provisioning CLI
├── .gitignore                        # Git ignore rules
├── API_REFERENCE.md                  # Complete endpoint-by-endpoint API reference
├── DATA_PROVENANCE.md                # Data collection methodology, ethics & DOI
├── REPRODUCIBILITY.md                # Step-by-step experiment replication guide
├── SYSTEM_ARCHITECTURE.md            # Visual architecture, data flows & topologies
├── PROJECT_STATUS.md                 # System status and technical specifications
├── schema.sql                        # Raw MySQL DDL schema reference
├── seed_data.sql                     # Sanitized development seed data fixtures
└── requirements.txt                  # Locked dependencies
```

---

## 8. Detailed Documentation Index

For deep scientific, architectural, and operational documentation, refer to:

- [**SYSTEM_ARCHITECTURE.md**](file:///c:/Users/mabutu/livestock_project/SYSTEM_ARCHITECTURE.md): Complete architectural specifications, Mermaid visual topologies, temporal leakage timelines, and RBAC isolation boundaries.
- [**REPRODUCIBILITY.md**](file:///c:/Users/mabutu/livestock_project/REPRODUCIBILITY.md): Exact step-by-step reproduction instructions for all data processing, ML model training, artifact verification, and regression tests.
- [**DATA_PROVENANCE.md**](file:///c:/Users/mabutu/livestock_project/DATA_PROVENANCE.md): INRAE Dataset 4 experimental design, sensor modalities, 24-hour convention, ethical compliance, and BibTeX citations.
- [**API_REFERENCE.md**](file:///c:/Users/mabutu/livestock_project/API_REFERENCE.md): Exhaustive HTTP API reference documenting authentication, query parameters, schemas, and example JSON payloads.
- [**PROJECT_STATUS.md**](file:///c:/Users/mabutu/livestock_project/PROJECT_STATUS.md): Current verified operational status, model versions, and regression metrics.

---

## 9. Citations & Attribution

If you utilize this software, pipeline, or derived dataset features in academic research, please cite the underlying dataset and software:

```bibtex
@dataset{inrae_cow_activity_2024,
  author       = {INRAE},
  title        = {Data on cow activity in relation to health and welfare (Version 1.1)},
  year         = {2024},
  publisher    = {Recherche Data Gouv},
  doi          = {10.15454/52J8YS},
  url          = {https://doi.org/10.15454/52J8YS}
}

@software{livestock_health_monitoring_2026,
  author       = {Livestock AI Research & Engineering Team},
  title        = {Mabutu Livestock Monitoring System},
  year         = {2026},
  version      = {1.0.0},
  url          = {https://github.com/your-username/livestock_project}
}
```

---

## 10. License & Disclaimers

This project is licensed under the MIT License. 

**Scientific & Clinical Disclaimer:**
This system is an artificial intelligence decision-support platform designed to assist veterinarians and herd managers. The animal photograph supports identification and record association, while the current health-risk ML pipeline analyzes structured longitudinal activity data and historical records to produce a prospective risk signal. Risk scores and model predictions are statistical estimates and **do not constitute automated veterinary medical diagnoses**. Any therapeutic intervention, pharmaceutical administration, or surgical treatment must be confirmed and supervised by a licensed veterinary professional.
