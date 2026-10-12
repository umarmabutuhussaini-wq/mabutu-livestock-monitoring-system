# Mabutu Livestock Monitoring System — Architecture & Technical Design

**System:** Mabutu Livestock Monitoring System  
**Target:** Production-Grade Agricultural Decision-Support System  
**Audience:** Technical Reviewers, Software Engineers, Agricultural Researchers, System Operators  

---

## 1. Executive Architecture Summary

The platform is an enterprise-ready, multi-tenant livestock health monitoring and decision-support system. It integrates longitudinal biometric sensor telemetry, animal registration, veterinary health records, automated alert lifecycle management, and a prospective machine learning inference pipeline.

### Architectural Tenets
1. **Separation of Concerns:** Strict isolation between persistence (PostgreSQL/SQLite via SQLAlchemy), domain/business logic (FastAPI services), telemetry ingestion pipelines, and ML inference bundles.
2. **Multi-Tenant Farm Isolation:** Farm boundary enforcement at the database and query layers preventing cross-tenant data contamination.
3. **Role-Based Access Control (RBAC):** Granular permission enforcement across 5 distinct system roles (`super_admin`, `farm_admin`, `veterinarian`, `farm_worker`, `researcher`).
4. **Deterministic ML Reproducibility:** Fixed-seed, leak-free, animal-level split models with immutable cryptographic hashes and non-diagnostic clinical decision-support guardrails.
5. **Fail-Closed Security Posture:** Sensitive endpoints require authenticated JWT bearers, and security configurations fail closed upon missing environment variables.

---

## 2. High-Level System Architecture Diagram

```
+-----------------------------------------------------------------------------------+
|                                Client Layer                                       |
|  +-------------------------------------+   +------------------------------------+ |
|  | Single Page Application (SPA)       |   | IoT Telemetry Gateway / Transponder| |
|  | (Vanilla HTML5 / Modern CSS / ES6)  |   | (Hourly Collar Accelerometer Sync) | |
|  +------------------+------------------+   +------------------+-----------------+ |
+---------------------|-----------------------------------------|-------------------+
                      | HTTPS / REST JSON                       | HTTPS / REST JSON
                      v                                         v
+-----------------------------------------------------------------------------------+
|                           FastAPI Application Layer                               |
|                                                                                   |
|  +-----------------------------------------------------------------------------+  |
|  | Middleware Pipeline: Security Headers, CORS, Audit Logging, Error Handler   |  |
|  +-----------------------------------------------------------------------------+  |
|                                                                                   |
|  +-----------------------------------------------------------------------------+  |
|  | Routers:                                                                    |  |
|  |  * /auth           (JWT tokens, login, remember-me rotation, RBAC)          |  |
|  |  * /livestock      (Animal registration, multi-farm queries, photo uploads) |  |
|  |  * /records        (Veterinary health, treatments, vaccines, observations)  |  |
|  |  * /activity       (Telemetry ingestion, hourly batch validation)           |  |
|  |  * /health-risk    (Prospective ML risk inference, feature vector check)    |  |
|  |  * /alerts         (Multi-tenant threshold evaluation, lifecycle state)     |  |
|  |  * /monitoring     (Herd telemetry aggregation, longitudinal trends)        |  |
|  +-----------------------------------------------------------------------------+  |
|                                                                                   |
|  +-----------------------------------------------------------------------------+  |
|  | Core & Security Services:                                                   |  |
|  |  * JWT Manager (HS256, expiration, tenant claims)                           |  |
|  |  * Tenant Guard (Automatic farm_id scoping, permission gate)                |  |
|  |  * Photo Storage Service (Magic byte validation, tenant folder isolation)   |  |
|  +-----------------------------------------------------------------------------+  |
+---------------------+-----------------------------------+-------------------------+
                      |                                   |
                      | Feature Ingestion                 | In-Memory Model Cache
                      v                                   v
+---------------------------------------+  +----------------------------------------+
|      Longitudinal ML Pipeline         |  |         ML Inference Engine            |
|                                       |  |                                        |
|  * Cow-Day Aggregator                 |  |  * Model: Logistic Regression          |
|    (Hourly -> 24h rolling summary)    |  |    (Balanced class weights, seed 42)   |
|  * Rolling 7-Day Window Calculator    |  |  * Preprocessor: ColumnTransformer     |
|    (Prior shift, ddof=0, no leakage)  |  |    (Imputer + StandardScaler)          |
|  * Canonical 24-Feature Vector        |  |  * Risk Output: Low / Moderate / High  |
|    (Zero clinical labels in features) |  |    + Calibrated continuous probability |
+---------------------------------------+  +----------------------------------------+
                      |                                   |
                      v                                   v
+-----------------------------------------------------------------------------------+
|                           Data Persistence Layer                                  |
|                                                                                   |
|  +-----------------------------------------------------------------------------+  |
|  | SQLAlchemy 2.0 ORM Engine & Declarative Schema Models                       |  |
|  | Tables: users, farms, livestock, health_records, activity_logs,             |  |
|  |         alerts, telemetry_batches, audit_logs                               |  |
|  +-----------------------------------------------------------------------------+  |
|  | PostgreSQL (Production) / SQLite with Foreign Key Hardening (Development)   |  |
|  +-----------------------------------------------------------------------------+  |
+-----------------------------------------------------------------------------------+
```

---

## 3. Core Subsystems

### 3.1 Authentication & Multi-Tenancy Subsystem
- **JWT Authentication:** Stateful user authentication with cryptographically signed tokens (HS256) enforcing user expiration, account approval flags, and tenant assignments.
- **Tenant Isolation:** Every operational query filters on `farm_id`. `farm_admin`, `farm_worker`, and `researcher` are confined to their home farm. `super_admin` and `veterinarian` can operate cross-farm where authorized.
- **Remember-Me Cookie Support:** Secure, HttpOnly, SameSite token handling supporting rotation and instant revocation.

### 3.2 Telemetry Ingestion & Aggregation Subsystem
- **Ingestion Validation:** Ingests hourly accelerometer batches (`IN_ALLEYS`, `REST`, `EAT`, `ACTIVITY_LEVEL`). Enforces numeric non-negativity, hour limits ($0 \le \text{hour} \le 23$), and idempotency.
- **Cow-Day Aggregator:** Aggregates hourly observations into canonical cow-day units.
- **Rolling Window Feature Transformer:** Calculates 7-day retrospective rolling metrics ($\mu_{7d}, \sigma_{7d}, \Delta$) strictly shifted backwards ($t-7$ to $t-1$) to guarantee **zero leakage** of present or future target status.

### 3.3 Prospective ML Health-Risk Prediction Engine
- **Inference Bundle:** Packaged scikit-learn pipeline composed of SimpleImputer (median), StandardScaler, and balanced Logistic Regression.
- **Canonical 24-Feature Contract:** Strictly validated feature vector representing behavioral telemetry and temporal indicators.
- **Deterministic Evaluation:** Artifact loading is cached in memory with SHA-256 integrity verification upon service startup.
- **Non-Diagnostic Decision Support:** Outputs prospective risk tiers (Low $\le 0.40$, Moderate $0.40 - 0.70$, High $> 0.70$) accompanied by non-diagnostic veterinary disclaimers.

### 3.4 Alerts & Notification Subsystem
- **State Machine:** Automated lifecycle progression (`NEW` $\to$ `ACKNOWLEDGED` $\to$ `RESOLVED` $\to$ `DISMISSED`).
- **Idempotency:** Re-evaluations do not duplicate active unresolved alerts for the same animal on the same day.

### 3.5 Single Page Application (SPA) Frontend
- **Design Philosophy:** Clean, responsive, responsive modern Vanilla CSS and modular ES6 JavaScript.
- **Route Architecture:** Served via FastAPI static mount at `/ui` with seamless SPA history routing and API fallback.
- **Zero Mock Fallback:** Real-time data binding to FastAPI REST endpoints with explicit loading and error states.

---

## 4. Security & Compliance Controls

| Security Dimension | Technical Implementation |
|---|---|
| **Secret Management** | All credentials loaded via Pydantic `BaseSettings` from environment variables; fails closed if omitted. |
| **Password Hashing** | Bcrypt with work factor 12. |
| **Data Protection** | Sanitized seed personas (`Admin User`, `Farm Admin`, `@farm.test`); zero real PII in repository. |
| **HTTP Hardening** | Injected HTTP headers: `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `X-XSS-Protection: 1; mode=block`. |
| **File Upload Safety** | Magic-byte signature checking for images (`image/jpeg`, `image/png`), strict file size caps (5MB), and isolated storage paths. |

---

## 5. Non-Diagnostic Scientific Disclaimer

> **IMPORTANT SCIENTIFIC NOTICE:**  
> This platform is an engineering research and clinical decision-support platform. It analyzes longitudinal telemetry and historical operational records to emit an early warning risk signal. It does **not** perform autonomous medical diagnosis, does **not** prescribe treatments without licensed veterinary oversight, and does **not** utilize animal photographs as ML diagnostic inputs.
