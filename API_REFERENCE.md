# REST API Reference & Integration Manual

**Platform:** Mabutu Livestock Monitoring System API  
**Specification:** OpenAPI 3.1 / RESTful JSON  
**Base URL:** `http://127.0.0.1:8000`  
**Interactive Docs:** `http://127.0.0.1:8000/docs` (Swagger UI) / `http://127.0.0.1:8000/redoc` (ReDoc)  

---

## 1. Global Security, Headers & Multi-Tenancy

### Security Headers
All responses automatically include hardened HTTP headers:
```http
X-Content-Type-Options: nosniff
X-Frame-Options: DENY
X-XSS-Protection: 1; mode=block
```

### Authentication Scheme
Authentication is delivered via JSON Web Tokens (JWT) signed with the HS256 algorithm.
Include the bearer token in the `Authorization` header for protected endpoints:
```http
Authorization: Bearer <jwt-token-string>
```

### Role-Based Access Control (RBAC) Matrix
The system enforces 5 distinct roles:

| Role Name | Scope & Permissions |
|---|---|
| `super_admin` | Unrestricted global access across all farms, system settings, model configurations, and diagnostic endpoints. |
| `farm_admin` | Administrative authority within the caller's assigned `farm_id`. Manages livestock, workers, alerts, and farm settings. |
| `veterinarian` | Full clinical access. Creates medical records, conducts examinations, prescribes treatments, evaluates ML risk models. |
| `farm_worker` | Operational access. Ingests raw activity and physiological metrics, views herd status, acknowledges operational alerts. |
| `researcher` | Read-only analytic access across anonymized records, model evaluation metrics, and feature tables. Cannot mutate records. |

### Multi-Tenant Farm Isolation
All database queries automatically enforce isolation based on the user's `farm_id`. Attempts to access or mutate resources belonging to another farm return an immediate `403 Forbidden` or `404 Not Found`.

---

## 2. System & Health Diagnostics

### `GET /` — API Discoverability
Returns base service identity and documentation entry points.
- **Auth:** None (Public)
- **Response `200 OK`:**
  ```json
  {
    "service": "AI-Driven Livestock Health Monitoring API",
    "version": "0.1.0",
    "docs": "/docs",
    "health": "/health"
  }
  ```

### `GET /health` — Liveness Check
Determines process liveness for orchestrators and container health probes.
- **Auth:** None (Public)
- **Response `200 OK`:**
  ```json
  {
    "status": "ok",
    "service": "AI-Driven Livestock Health Monitoring API",
    "version": "0.1.0",
    "environment": "development"
  }
  ```

### `GET /health/ready` (or `/ready`) — Readiness Check
Validates database connectivity and ML model file availability.
- **Auth:** None (Public)
- **Response `200 OK`:**
  ```json
  {
    "status": "ready",
    "database": "connected",
    "model_status": "available",
    "details": {
      "model_version": "health-risk-model-inrae-v1.0"
    }
  }
  ```

---

## 3. Authentication & Session Management

### `POST /auth/login` — Authenticate & Obtain Token
Authenticates via username or email with password verification (supports bcrypt and legacy `$2y$` hashes with automatic re-hashing). Protected by sliding-window rate limiting.
- **Auth:** None
- **Request Body:**
  ```json
  {
    "username": "farm_admin_user",
    "password": "StrongPassword123!"
  }
  ```
- **Response `200 OK`:**
  ```json
  {
    "access_token": "eyJhbGciOiJIUzI1NiIsIn...",
    "token_type": "bearer",
    "expires_in": 1800,
    "user": {
      "id": 12,
      "username": "farm_admin_user",
      "email": "admin@dairyfarm.com",
      "role": "farm_admin",
      "farm_id": 3
    }
  }
  ```
- **Error `401 Unauthorized`:** Invalid credentials.
- **Error `429 Too Many Requests`:** Account locked after 5 consecutive failed attempts (15-minute cooldown).

### `GET /auth/me` — Current User Profile
Returns claims and details of the actively authenticated user.
- **Auth:** Bearer Token

---

## 4. Livestock Management (`/livestock`)

### `GET /livestock` — List Cattle
Returns paginated cattle records scoped to the caller's `farm_id`.
- **Auth:** Any authenticated role
- **Query Parameters:**
  - `skip` (int, default `0`)
  - `limit` (int, default `100`, max `500`)
  - `status` (string, optional: `healthy`, `sick`, `quarantined`, `dry`)
  - `search` (string, optional: searches tag number or name)
- **Response `200 OK`:**
  ```json
  [
    {
      "id": 101,
      "tag_number": "FR-35-10492",
      "name": "Bella",
      "species": "cattle",
      "breed": "Holstein",
      "date_of_birth": "2021-04-12",
      "gender": "female",
      "farm_id": 3,
      "status": "healthy"
    }
  ]
  ```

### `POST /livestock` — Register Animal
Creates a new cattle record within the caller's assigned farm.
- **Auth:** `super_admin`, `farm_admin`

---

## 5. Clinical & Veterinary Records (`/records`)

### `GET /records/medical` — Medical History
Lists veterinary clinical events and diagnoses.
- **Auth:** `super_admin`, `farm_admin`, `veterinarian`, `researcher`

### `POST /records/medical` — Create Medical Record
Records an observed clinical condition (e.g., lameness, mastitis).
- **Auth:** `super_admin`, `farm_admin`, `veterinarian`
- **Request Body:**
  ```json
  {
    "livestock_id": 101,
    "record_date": "2026-09-30",
    "diagnosis": "Clinical Lameness (Right Hind Leg Pododermatitis)",
    "severity": "moderate",
    "treatment_plan": "Therapeutic hoof trimming and topical oxytetracycline spray",
    "veterinarian_notes": "Locomotion score 3/5 observed during morning milking."
  }
  ```

### `GET /animals/{livestock_id}/monitoring` — Individual Animal Monitoring & Baseline Telemetry
Retrieves comprehensive individual animal telemetry, longitudinal prior baseline, deviations, model predictions, alerts, anomalies, unified chronological timeline, and honest data-quality audit flags.
- **Auth:** Requires `health:can_view` permission (`super_admin`, `farm_admin`, `veterinarian`, `farm_worker`, `researcher`)
- **Query Parameters:**
  - `reference_date` (date string `YYYY-MM-DD`, optional): Evaluation reference date $T$. Baseline calculation strictly and exclusively utilizes observations prior to $T$ ($t < T$) to guarantee zero temporal leakage.
  - `minimum_history_days` (int, default `7`, min `1`, max `365`): Minimum number of valid prior observation days required to compute baseline statistics.
- **Leakage & Statistical Controls:**
  - Enforces strict prior-only historical window ($t < T$). Same-day and future observations are barred from baseline.
  - Zero-variance handling: When standard deviation is negligible ($\le 10^{-4}$), standardized deviation is omitted to prevent division-by-zero artifacts.
  - Non-diagnostic disclosure: Baseline deviations are explicitly reported as descriptive sensor shifts and are never converted into artificial "health scores" or veterinary diagnoses.
- **Response `200 OK`:** Returns `AnimalMonitoringResponse` schema (profile, baseline, activity, risk_predictions, anomalies, alerts, health_records, timeline, data_quality).

### `GET /animals/{livestock_id}/timeline` — Unified Clinical & Telemetry Timeline
Retrieves a consolidated, chronologically descending stream of all events associated with the animal (health exams, vaccinations, treatments, ML predictions, sensor summaries).
- **Auth:** Requires `health:can_view` permission
- **Response `200 OK`:** Returns list of `TimelineEvent` records with event category, timestamp, details, and non-diagnostic disclaimers.

### Additional Endpoints in Domain:
- `GET|POST /animals/{livestock_id}/health-records` — Veterinary clinical records and daily observations.
- `GET|POST /animals/{livestock_id}/treatments` — Medication, antibiotic, and therapy administration logs.
- `GET|POST /animals/{livestock_id}/vaccinations` — Immunization records and scheduled boosters.
- `GET|POST /animals/{livestock_id}/examinations` — Routine and emergency clinical examination findings.

---

## 6. Physiological & Behavioral Monitoring (`/monitoring`)

### `GET /monitoring/trends` — Trajectory & Trend Analysis
Computes Ordinary Least Squares (OLS) longitudinal trend slopes over recent sensor windows.
- **Auth:** Any authenticated role
- **Query Parameters:**
  - `livestock_id` (int, required)
  - `metric_type` (string: `temperature`, `heart_rate`, `rumination_minutes`)
  - `days` (int, default `7`)
- **Response `200 OK`:**
  ```json
  {
    "livestock_id": 101,
    "metric_type": "temperature",
    "observation_count": 28,
    "baseline_mean": 38.6,
    "current_value": 39.4,
    "ols_slope": 0.128,
    "trajectory": "steeply_increasing",
    "is_anomalous": true
  }
  ```

---

## 7. Raw Activity Ingestion & Aggregation (`/activity`)

### `POST /activity/ingest/hourly` — Ingest Hourly Telemetry
Ingests collar accelerometer observations adhering to the canonical **1..24 hourly format** and natural provenance keys. Deduplication is strictly idempotent.
- **Auth:** `super_admin`, `farm_admin`, `farm_worker`
- **Request Body:**
  ```json
  {
    "source_system": "smart_collar_lora_gw",
    "source_dataset": "commercial_herd_alpha",
    "records": [
      {
        "source_cow_id": "COW-8041",
        "observation_date": "2026-09-30",
        "observation_hour": 14,
        "in_alleys": 18.5,
        "rest": 32.0,
        "eat": 9.5,
        "activity_level": 4.8,
        "livestock_id": 101
      }
    ]
  }
  ```
- **Response `200 OK`:**
  ```json
  {
    "ingested_count": 1,
    "updated_count": 0,
    "rejected_count": 0,
    "status": "success"
  }
  ```

### `POST /activity/assemble-features` — Compute 24-Feature Vector
Assembles non-leaking retrospective cow-day features (`shift(1)` and 7-day rolling window) ready for model inference.

---

## 8. Machine Learning Prediction (`/ml`)

### `POST /ml/health-risk-predict` — Supervised 7-Day Risk Forecasting
Applies the verified production baseline (V1.0 Logistic Regression) or candidate V1.1 model to calculate prospective health risk.
- **Auth:** `super_admin`, `farm_admin`, `veterinarian`, `researcher`
- **Request Body:**
  ```json
  {
    "livestock_id": 101,
    "model_version": "health-risk-model-inrae-v1.0",
    "features": {
      "in_alleys_daily_mean": 14.2,
      "rest_daily_mean": 45.8,
      "eat_daily_mean": 12.1,
      "activity_level_daily_mean": 3.4,
      "in_alleys_rolling_mean_7d": 12.0,
      "rest_rolling_mean_7d": 48.0,
      "eat_rolling_mean_7d": 15.0,
      "activity_level_rolling_mean_7d": 4.1,
      "in_alleys_rolling_std_7d": 1.2,
      "rest_rolling_std_7d": 2.1,
      "eat_rolling_std_7d": 1.8,
      "activity_level_rolling_std_7d": 0.5,
      "in_alleys_rolling_min_7d": 10.1,
      "rest_rolling_min_7d": 44.0,
      "eat_rolling_min_7d": 12.5,
      "activity_level_rolling_min_7d": 3.2,
      "in_alleys_rolling_max_7d": 15.0,
      "rest_rolling_max_7d": 52.0,
      "eat_rolling_max_7d": 18.0,
      "activity_level_rolling_max_7d": 5.0,
      "in_alleys_diff_from_rolling": 2.2,
      "rest_diff_from_rolling": -2.2,
      "eat_diff_from_rolling": -2.9,
      "activity_level_diff_from_rolling": -0.7
    }
  }
  ```
- **Response `200 OK`:**
  ```json
  {
    "livestock_id": 101,
    "model_version": "health-risk-model-inrae-v1.0",
    "risk_score": 0.7412,
    "risk_category": "high",
    "low_threshold": 0.33,
    "high_threshold": 0.66,
    "alert_triggered": true,
    "top_contributing_features": [
      { "feature": "eat_diff_from_rolling", "value": -2.9, "impact": "elevated_risk" },
      { "feature": "activity_level_diff_from_rolling", "value": -0.7, "impact": "elevated_risk" }
    ],
    "disclaimer": "Statistical risk estimate only. Does not replace veterinary diagnosis."
  }
  ```

### `POST /ml/anomaly-score` — Unsupervised Anomaly Detection
Calculates multidimensional Isolation Forest anomaly scores over recent sensor telemetry.
- **Response `200 OK`:**
  ```json
  {
    "livestock_id": 101,
    "anomaly_score": -0.184,
    "is_anomalous": true,
    "threshold": 0.0
  }
  ```

---

## 9. Decision Support & Alert Lifecycle (`/alerts`)

### `GET /alerts` — List Alerts
- **Query Parameters:** `status` (`active`, `acknowledged`, `resolved`), `severity` (`low`, `medium`, `high`, `critical`), `livestock_id`.

### `POST /alerts/evaluate` — Evaluate Rules & Trigger Alerts
Executes idempotent evaluation across recent ML risk predictions and anomaly triggers.
- **Auth:** `super_admin`, `farm_admin`, `veterinarian`
- **Response `200 OK`:**
  ```json
  {
    "evaluated_animals": 45,
    "new_alerts_created": 2,
    "existing_alerts_updated": 1,
    "alerts": [
      {
        "id": 34,
        "livestock_id": 101,
        "alert_type": "high_health_risk",
        "severity": "high",
        "status": "active",
        "trigger_score": 0.7412,
        "recommendation": "Perform immediate locomotion inspection and California Mastitis Test (CMT). Inspect feed bunk intake.",
        "created_at": "2026-09-30T14:35:10Z"
      }
    ]
  }
  ```

### `PATCH /alerts/{id}` — Acknowledge or Resolve Alert
Updates alert status and appends clinical triage notes.
- **Request Body:**
  ```json
  {
    "status": "resolved",
    "resolution_notes": "Examined by Dr. Smith. Early foot rot confirmed and treated with topical antiseptic. Cow returned to pen."
  }
  ```

---

## 10. Standard HTTP Error Responses

All API errors return consistent JSON payloads:

```json
{
  "detail": {
    "error_code": "RESOURCE_NOT_FOUND",
    "message": "Animal ID 999 not found in farm tenancy scope.",
    "context": { "requested_id": 999, "farm_id": 3 }
  }
}
```

| HTTP Status | Condition |
|---|---|
| `400 Bad Request` | Malformed parameters, invalid feature dimensions, or unparseable JSON. |
| `401 Unauthorized` | Missing, malformed, or expired JWT bearer token. |
| `403 Forbidden` | Authenticated role lacks sufficient privileges, or cross-farm access attempted. |
| `404 Not Found` | Requested livestock, record, or alert does not exist within the caller's tenancy. |
| `422 Unprocessable Content` | Pydantic schema validation failure (e.g., hour outside 1..24, score outside 0..1). |
| `429 Too Many Requests` | Rate limiter triggered (e.g., login brute-force throttling). |
| `500 Internal Server Error` | Unexpected backend error handled cleanly by `unhandled_exception_handler`. |
