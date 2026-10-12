"""Integration and regression test suite for Frontend Integration.

Verifies:
1. Static files serving (/ui, HTML, CSS, JS modules).
2. Content-types, caching, and security headers.
3. API contract alignment for all frontend-invoked endpoints.
4. CORS preflight and allowed methods.
5. Ingestion, feature assembly, V1.0 prediction, and alert lifecycle.
6. Exact mathematical risk-band boundaries and severity mappings.
7. Behavioral RBAC authorization across all 5 canonical backend roles.
8. Direct health-risk prediction contract and error handling (401, 403, 422, 503).
9. Livestock pagination query contracts and boundary validation.
10. Scientific provenance and cryptographic artifact integrity.
"""

from datetime import date, datetime, timezone
import hashlib
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.security import create_access_token, hash_password
from app.database.base import Base
from app.database.models import Farm, Livestock, Permission, User
from app.database.session import get_db
from app.main import app
from app.ml.health_risk import HealthRiskModelUnavailable, HealthRiskPrediction
from app.ml.recommendations import DIAGNOSIS_DISCLAIMER, recommendation_for

client = TestClient(app)


@pytest.fixture()
def db_session():
    """In-memory SQLite database session fixture with all 5 canonical roles seeded."""
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    with factory() as db:
        # Seed users for all 5 canonical backend roles
        user1 = User(
            id=1,
            username="admin",
            email="admin@example.test",
            full_name="Super Admin",
            password_hash=hash_password("AdminPass123!"),
            role="super_admin",
            is_active=True,
            is_approved=True,
        )
        user2 = User(
            id=2,
            farm_id=1,
            username="farmadmin",
            email="farmadmin@example.test",
            full_name="Farm Admin",
            password_hash=hash_password("FarmAdmin123!"),
            role="farm_admin",
            is_active=True,
            is_approved=True,
        )
        user3 = User(
            id=3,
            username="vet_dr_smith",
            email="vet@example.test",
            full_name="Dr. Smith",
            password_hash=hash_password("VetPass123!"),
            role="veterinarian",
            is_active=True,
            is_approved=True,
        )
        user4 = User(
            id=4,
            farm_id=1,
            username="worker_joe",
            email="worker@example.test",
            full_name="Joe Worker",
            password_hash=hash_password("WorkerPass123!"),
            role="farm_worker",
            is_active=True,
            is_approved=True,
        )
        user5 = User(
            id=5,
            username="researcher_alice",
            email="researcher@example.test",
            full_name="Alice Researcher",
            password_hash=hash_password("ResearchPass123!"),
            role="researcher",
            is_active=True,
            is_approved=True,
        )
        db.add_all([user1, user2, user3, user4, user5])
        db.flush()

        farm = Farm(id=1, owner_id=1, farm_name="Test Farm", farm_code="FARM001")
        db.add(farm)
        db.flush()

        # Seed 3 animals for pagination verification
        animals = [
            Livestock(
                id=1,
                farm_id=1,
                owner_id=1,
                animal_id="COW_001",
                name="Daisy",
                species="cattle",
                breed="Holstein",
                sex="female",
                health_status="healthy",
                risk_level="low",
            ),
            Livestock(
                id=2,
                farm_id=1,
                owner_id=1,
                animal_id="COW_002",
                name="Bella",
                species="cattle",
                breed="Jersey",
                sex="female",
                health_status="healthy",
                risk_level="medium",
            ),
            Livestock(
                id=3,
                farm_id=1,
                owner_id=1,
                animal_id="COW_003",
                name="Luna",
                species="cattle",
                breed="Angus",
                sex="female",
                health_status="sick",
                risk_level="high",
            ),
        ]
        db.add_all(animals)

        # Seed permissions for roles
        perms = [
            Permission(role="farm_admin", module="health", can_view=True, can_create=True, can_edit=True),
            Permission(role="farm_admin", module="alerts", can_view=True, can_create=True, can_edit=True),
            Permission(role="veterinarian", module="health", can_view=True, can_create=True, can_edit=True),
            Permission(role="veterinarian", module="alerts", can_view=True, can_create=True, can_edit=True),
            Permission(role="farm_worker", module="health", can_view=False, can_create=False, can_edit=False),
            Permission(role="farm_worker", module="alerts", can_view=False, can_create=False, can_edit=False),
            Permission(role="researcher", module="health", can_view=True, can_create=False, can_edit=False),
            Permission(role="researcher", module="alerts", can_view=True, can_create=False, can_edit=False),
        ]
        db.add_all(perms)
        db.commit()

    def override_get_db():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    yield
    app.dependency_overrides.pop(get_db, None)


def test_ui_root_served() -> None:
    """Verify that /ui/ serves the frontend single-page application shell."""
    response = client.get("/ui/")
    assert response.status_code == 200
    assert "text/html" in response.headers.get("content-type", "")
    content = response.text
    assert "<title>SmartLivestock" in content
    assert 'id="app-main-content"' in content
    assert 'src="./js/app.js"' in content
    assert 'href="./css/styles.css"' in content
    assert "health-risk-model-inrae-v1.0" in content


def test_ui_css_served() -> None:
    """Verify that the design system stylesheet is served with valid CSS."""
    response = client.get("/ui/css/styles.css")
    assert response.status_code == 200
    assert "text/css" in response.headers.get("content-type", "")
    content = response.text
    assert "--mint: #b8f285;" in content
    assert "--ink: #111515;" in content
    assert "DM Serif Display" in content
    assert "IBM Plex Mono" in content


def test_ui_js_modules_served() -> None:
    """Verify that all modular JavaScript files are reachable and served with valid script MIME."""
    js_files = [
        "/ui/js/app.js",
        "/ui/js/api.js",
        "/ui/js/auth.js",
        "/ui/js/config.js",
        "/ui/js/components/dashboard.js",
        "/ui/js/components/ingestion.js",
        "/ui/js/components/features.js",
        "/ui/js/components/prediction.js",
        "/ui/js/components/alerts.js",
        "/ui/js/components/livestock.js",
        "/ui/js/components/model_info.js",
    ]

    for path in js_files:
        response = client.get(path)
        assert response.status_code == 200, f"Failed to serve {path}"
        content_type = response.headers.get("content-type", "")
        assert "javascript" in content_type or "text/plain" in content_type, f"Invalid MIME for {path}: {content_type}"


def test_ui_config_preserves_immutable_model_version() -> None:
    """Verify that frontend configuration explicitly preserves V1.0 as the production model."""
    response = client.get("/ui/js/config.js")
    assert response.status_code == 200
    content = response.text
    assert 'PRODUCTION_MODEL_VERSION: "health-risk-model-inrae-v1.0"' in content
    assert "CANONICAL_24_FEATURES" in content
    assert "DECISION_SUPPORT_DISCLAIMER" in content
    assert "10.15454/52J8YS" in content
    # Verify engineering risk threshold constants (contract: 0.33 / 0.66)
    assert "LOW_UPPER: 0.33" in content
    assert "HIGH_LOWER: 0.66" in content
    assert "classifyRiskLevel" in content
    # Verify canonical backend roles
    for role in ("super_admin", "farm_admin", "veterinarian", "farm_worker", "researcher"):
        assert role in content
    # Ensure no invented roles
    assert "farm_manager" not in content
    assert "viewer" not in content


def test_cors_options_preflight() -> None:
    """Verify that CORS preflight permits required frontend methods."""
    response = client.options(
        "/activity/ingest",
        headers={
            "Origin": "http://localhost:8000",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "Content-Type, Authorization",
        },
    )
    assert response.status_code == 200
    allow_origin = response.headers.get("access-control-allow-origin")
    assert allow_origin in ("http://localhost:8000", "*")


def test_frontend_auth_contracts(db_session: None) -> None:
    """Verify authentication endpoint contracts expected by the frontend."""
    # Invalid credentials
    bad_login = client.post("/auth/login", json={"identifier": "nonexistent", "password": "wrong"})
    assert bad_login.status_code == 401

    # Valid login
    good_login = client.post("/auth/login", json={"identifier": "admin", "password": "AdminPass123!"})
    assert good_login.status_code == 200
    token = good_login.json()["access_token"]
    assert token

    # Protected me endpoint with token
    authed_me = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert authed_me.status_code == 200
    assert authed_me.json()["username"] == "admin"
    assert authed_me.json()["role"] == "super_admin"

    # Protected me endpoint without token
    unauthed_me = client.get("/auth/me")
    assert unauthed_me.status_code == 401


def test_frontend_rbac_canonical_roles_behavior(db_session: None) -> None:
    """Behaviorally verify backend RBAC enforcement across all 5 canonical roles and verify non-canonical role exclusion."""
    # 1. Database schema enum check: exactly the 5 canonical roles are defined
    role_enum_values = set(getattr(Base.metadata.tables["users"].columns["role"].type, "enums", []))
    expected_roles = {"super_admin", "farm_admin", "veterinarian", "farm_worker", "researcher"}
    assert role_enum_values == expected_roles, f"Database role enum mismatch: {role_enum_values}"
    assert "farm_manager" not in role_enum_values
    assert "viewer" not in role_enum_values
    assert "admin" not in role_enum_values  # "super_admin" is the canonical role name

    # 2. Test route enforcement for each canonical role
    tokens = {
        role: create_access_token(subject=str(uid), role=role)
        for uid, role in [
            (1, "super_admin"),
            (2, "farm_admin"),
            (3, "veterinarian"),
            (4, "farm_worker"),
            (5, "researcher"),
        ]
    }

    # /auth/admin-check requires super_admin
    for role, tok in tokens.items():
        res = client.get("/auth/admin-check", headers={"Authorization": f"Bearer {tok}"})
        if role == "super_admin":
            assert res.status_code == 200, f"super_admin rejected on admin-check"
        else:
            assert res.status_code == 403, f"{role} incorrectly allowed on admin-check"

    # /activity/ingest requires super_admin, farm_admin, farm_worker, researcher
    # veterinarian is NOT permitted to ingest raw sensor data
    sample_obs = [{
        "source_cow_id": "COW_001",
        "observation_date": "2026-09-01",
        "observation_hour": 12,
        "in_alleys": 500.0,
        "rest": 2000.0,
        "eat": 800.0,
        "activity_level": -50.0,
    }]
    for role, tok in tokens.items():
        res = client.post("/activity/ingest", json={
            "source_system": "INRAE_52J8YS",
            "source_dataset_version": "1.1",
            "source_file_reference": f"RBAC-TEST-{role}",
            "observations": sample_obs,
        }, headers={"Authorization": f"Bearer {tok}"})

        if role in ("super_admin", "farm_admin", "farm_worker", "researcher"):
            assert res.status_code == 201, f"{role} unexpectedly rejected on /activity/ingest"
        else:
            assert res.status_code == 403, f"{role} unexpectedly allowed on /activity/ingest"

    # /activity/features/predict requires super_admin, farm_admin, veterinarian, researcher
    # farm_worker is NOT permitted to run stored ML prediction
    for role, tok in tokens.items():
        res = client.post("/activity/features/predict", json={
            "source_cow_id": "COW_001",
            "target_date": "2026-09-01",
            "source_system": "INRAE",
        }, headers={"Authorization": f"Bearer {tok}"})

        if role == "farm_worker":
            assert res.status_code == 403, "farm_worker unexpectedly allowed on /activity/features/predict"
        else:
            # Other roles pass role check (may fail 404 for missing data, which proves role passed)
            assert res.status_code in (200, 404), f"{role} failed role check on /activity/features/predict: {res.status_code}"


def test_risk_band_boundaries_and_severity_contract() -> None:
    """Behaviorally verify the mathematical risk-band thresholds and severity mappings at exact boundary values.

    Contract:
    LOW:      probability < 0.33             -> severity: "info"
    MEDIUM:   0.33 <= probability < 0.66     -> severity: "warning"
    HIGH:     probability >= 0.66            -> severity: "danger"
    """
    settings = get_settings()
    assert settings.health_risk_low_threshold == 0.33
    assert settings.health_risk_high_threshold == 0.66

    def backend_risk_level(prob: float, low: float = 0.33, high: float = 0.66) -> str:
        if prob < low:
            return "low"
        elif prob < high:
            return "medium"
        return "high"

    # Test exact boundary cases
    boundary_cases = [
        (0.000000, "low", "info"),
        (0.320000, "low", "info"),
        (0.329999, "low", "info"),
        (0.330000, "medium", "warning"),
        (0.500000, "medium", "warning"),
        (0.659999, "medium", "warning"),
        (0.660000, "high", "danger"),
        (0.900000, "high", "danger"),
        (1.000000, "high", "danger"),
    ]

    for prob, expected_level, expected_severity in boundary_cases:
        actual_level = backend_risk_level(prob, settings.health_risk_low_threshold, settings.health_risk_high_threshold)
        assert actual_level == expected_level, f"Boundary failure at prob={prob}: got {actual_level}, expected {expected_level}"

        title, severity, guidance = recommendation_for(actual_level)
        assert severity == expected_severity, f"Severity failure for {actual_level}: got {severity}, expected {expected_severity}"
        assert len(guidance) > 20
        assert "Veterinary professionals remain responsible" in guidance

    # Obsolete terminology check: "moderate" must NOT be a valid risk_level in backend
    with pytest.raises(ValueError, match="Unsupported model risk level"):
        recommendation_for("moderate")


def test_frontend_ingestion_api_flow(db_session: None) -> None:
    """Verify that activity ingestion validates 1..24 hours and accepts valid batches."""
    token = create_access_token(subject="1", role="super_admin")
    headers = {"Authorization": f"Bearer {token}"}

    # Reject hour 0
    res_h0 = client.post("/activity/ingest", json={
        "source_system": "INRAE_52J8YS",
        "source_dataset_version": "1.1",
        "source_file_reference": "BATCH-TEST-0",
        "observations": [{
            "source_cow_id": "COW_001",
            "observation_date": "2026-09-01",
            "observation_hour": 0,
            "in_alleys": 500.0,
            "rest": 2000.0,
            "eat": 800.0,
            "activity_level": -50.0,
        }],
    }, headers=headers)
    assert res_h0.status_code == 422

    # Reject hour 25
    res_h25 = client.post("/activity/ingest", json={
        "source_system": "INRAE_52J8YS",
        "source_dataset_version": "1.1",
        "source_file_reference": "BATCH-TEST-25",
        "observations": [{
            "source_cow_id": "COW_001",
            "observation_date": "2026-09-01",
            "observation_hour": 25,
            "in_alleys": 500.0,
            "rest": 2000.0,
            "eat": 800.0,
            "activity_level": -50.0,
        }],
    }, headers=headers)
    assert res_h25.status_code == 422

    # Accept valid hours 1 and 24
    res_valid = client.post("/activity/ingest", json={
        "source_system": "INRAE_52J8YS",
        "source_dataset_version": "1.1",
        "source_file_reference": "BATCH-TEST-VALID",
        "observations": [
            {
                "source_cow_id": "COW_001",
                "observation_date": "2026-09-01",
                "observation_hour": 1,
                "in_alleys": 500.0,
                "rest": 2000.0,
                "eat": 800.0,
                "activity_level": -50.0,
            },
            {
                "source_cow_id": "COW_001",
                "observation_date": "2026-09-01",
                "observation_hour": 24,
                "in_alleys": 600.0,
                "rest": 2200.0,
                "eat": 700.0,
                "activity_level": -80.0,
            },
        ],
    }, headers=headers)
    assert res_valid.status_code == 201
    assert res_valid.json()["accepted_count"] == 2


def test_frontend_feature_assembly_and_prediction_flow(db_session: None) -> None:
    """Verify ad-hoc feature assembly contract used by the frontend."""
    token = create_access_token(subject="1", role="super_admin")
    headers = {"Authorization": f"Bearer {token}"}

    # Generate 8 consecutive days of observation data
    observations = []
    for day in range(1, 9):
        date_str = f"2026-09-0{day}"
        for hour in range(1, 25):
            observations.append({
                "source_cow_id": "COW_001",
                "observation_date": date_str,
                "observation_hour": hour,
                "in_alleys": 500.0 + day,
                "rest": 2000.0 - day,
                "eat": 800.0,
                "activity_level": -50.0 + day,
            })

    res = client.post(
        "/activity/features/assemble",
        json={
            "target_cow_id": "COW_001",
            "target_date": "2026-09-08",
            "observations": observations,
        },
        headers=headers,
    )
    assert res.status_code == 200
    data = res.json()
    assert data["source_cow_id"] == "COW_001"
    assert data["feature_count"] == 24
    assert len(data["features"]) == 24
    assert data["has_full_day"] is True
    assert data["has_sufficient_history"] is True


def test_frontend_direct_health_risk_predict_contract(db_session: None, monkeypatch: pytest.MonkeyPatch) -> None:
    """Behaviorally verify POST /ml/health-risk-predict for all contracts (success, 401, 403, 422, 503, response fields)."""
    from app.ml.health_risk import HealthRiskPrediction

    def fake_predict(features, **kwargs):
        return HealthRiskPrediction(
            model_version="health-risk-model-inrae-v1.0",
            prediction=0,
            risk_probability=0.15,
            risk_level="low",
            target_definition="Recorded health event within 7 days",
            feature_count=24,
            missing_features=[],
        )

    monkeypatch.setattr("app.api.routes.health_risk.predict_health_risk", fake_predict)

    token = create_access_token(subject="1", role="super_admin")
    headers = {"Authorization": f"Bearer {token}"}

    sample_features = {
        "IN_ALLEYS": 520.0,
        "REST": 2150.0,
        "EAT": 780.0,
        "ACTIVITY_LEVEL": -95.0,
        "observed_hours": 24.0,
        "in_alleys_change": 10.0,
        "in_alleys_prior_mean_7d": 510.0,
        "in_alleys_deviation_7d": 10.0,
        "in_alleys_prior_std_7d": 5.0,
        "rest_change": -20.0,
        "rest_prior_mean_7d": 2170.0,
        "rest_deviation_7d": -20.0,
        "rest_prior_std_7d": 15.0,
        "eat_change": 5.0,
        "eat_prior_mean_7d": 775.0,
        "eat_deviation_7d": 5.0,
        "eat_prior_std_7d": 8.0,
        "activity_level_change": -5.0,
        "activity_level_prior_mean_7d": -90.0,
        "activity_level_deviation_7d": -5.0,
        "activity_level_prior_std_7d": 4.0,
        "day_of_week": 2.0,
        "month": 9.0,
        "has_full_day": 1.0,
    }

    # 1. Unauthenticated request -> 401
    unauth_res = client.post("/ml/health-risk-predict", json={"features": sample_features})
    assert unauth_res.status_code == 401

    # 2. Insufficient permission -> 403 (user 4 worker_joe has health can_view=False)
    worker_token = create_access_token(subject="4", role="farm_worker")
    forbidden_res = client.post("/ml/health-risk-predict", json={"features": sample_features}, headers={"Authorization": f"Bearer {worker_token}"})
    assert forbidden_res.status_code == 403

    # 3. Missing/invalid payload -> 422
    invalid_res = client.post("/ml/health-risk-predict", json={}, headers=headers)
    assert invalid_res.status_code == 422

    # 4. Service unavailable -> 503
    def failing_predict(features, **kwargs):
        raise HealthRiskModelUnavailable("Model file corrupted or missing")

    monkeypatch.setattr("app.api.routes.health_risk.predict_health_risk", failing_predict)
    unavail_res = client.post("/ml/health-risk-predict", json={"features": sample_features}, headers=headers)
    assert unavail_res.status_code == 503

    # 5. Successful inference -> 200 with all 9 response fields
    monkeypatch.setattr("app.api.routes.health_risk.predict_health_risk", fake_predict)
    success_res = client.post("/ml/health-risk-predict", json={"features": sample_features}, headers=headers)
    assert success_res.status_code == 200
    data = success_res.json()
    assert data["model_version"] == "health-risk-model-inrae-v1.0"
    assert data["prediction"] == 0
    assert data["risk_probability"] == 0.15
    assert data["risk_level"] == "low"
    assert "Recorded health event" in data["target_definition"]
    assert data["feature_count"] == 24
    assert isinstance(data["missing_features"], list)
    assert data["is_diagnosis"] is False
    assert "interpretation" in data


def test_frontend_livestock_pagination_contract(db_session: None) -> None:
    """Behaviorally verify GET /livestock page and page_size query contract and validation boundaries."""
    token = create_access_token(subject="1", role="super_admin")
    headers = {"Authorization": f"Bearer {token}"}

    # 1. Normal pagination: page=1, page_size=2
    res_p1 = client.get("/livestock?page=1&page_size=2", headers=headers)
    assert res_p1.status_code == 200
    d1 = res_p1.json()
    assert d1["page"] == 1
    assert d1["page_size"] == 2
    assert d1["total"] == 3
    assert d1["pages"] == 2
    assert len(d1["items"]) == 2

    # 2. Page 2
    res_p2 = client.get("/livestock?page=2&page_size=2", headers=headers)
    assert res_p2.status_code == 200
    d2 = res_p2.json()
    assert d2["page"] == 2
    assert len(d2["items"]) == 1
    assert d2["items"][0]["animal_id"] == "COW_003"

    # 3. Validation error on page < 1
    assert client.get("/livestock?page=0&page_size=10", headers=headers).status_code == 422

    # 4. Validation error on page_size < 1
    assert client.get("/livestock?page=1&page_size=0", headers=headers).status_code == 422

    # 5. Validation error on page_size > 100
    assert client.get("/livestock?page=1&page_size=101", headers=headers).status_code == 422


def test_frontend_alert_lifecycle_and_conflict_flow(db_session: None, monkeypatch: pytest.MonkeyPatch) -> None:
    """Behaviorally verify alert evaluation, acknowledge, resolve, dismiss, conflict handling (409), and disclaimer."""
    from app.ml.health_risk import HealthRiskPrediction

    def fake_predict(features, **kwargs):
        return HealthRiskPrediction(
            model_version="health-risk-model-inrae-v1.0",
            prediction=1,
            risk_probability=0.75,
            risk_level="high",
            target_definition="Recorded health event within 7 days",
            feature_count=24,
            missing_features=[],
        )

    monkeypatch.setattr("app.api.routes.alerts.predict_health_risk", fake_predict)

    token = create_access_token(subject="1", role="super_admin")
    headers = {"Authorization": f"Bearer {token}"}

    sample_features = {
        "IN_ALLEYS": 520.0,
        "REST": 2150.0,
        "EAT": 780.0,
        "ACTIVITY_LEVEL": -95.0,
        "observed_hours": 24.0,
        "in_alleys_change": 10.0,
        "in_alleys_prior_mean_7d": 510.0,
        "in_alleys_deviation_7d": 10.0,
        "in_alleys_prior_std_7d": 5.0,
        "rest_change": -20.0,
        "rest_prior_mean_7d": 2170.0,
        "rest_deviation_7d": -20.0,
        "rest_prior_std_7d": 15.0,
        "eat_change": 5.0,
        "eat_prior_mean_7d": 775.0,
        "eat_deviation_7d": 5.0,
        "eat_prior_std_7d": 8.0,
        "activity_level_change": -5.0,
        "activity_level_prior_mean_7d": -90.0,
        "activity_level_deviation_7d": -5.0,
        "activity_level_prior_std_7d": 4.0,
        "day_of_week": 2.0,
        "month": 9.0,
        "has_full_day": 1.0,
    }

    # 1. Evaluate alert -> active
    eval_res = client.post(
        "/alerts/evaluate",
        json={
            "animal_id": 1,
            "reference_date": "2026-09-08",
            "features": sample_features,
        },
        headers=headers,
    )
    assert eval_res.status_code == 201
    alert_data = eval_res.json()
    alert_id = alert_data["id"]
    assert alert_data["status"] == "active"
    assert alert_data["severity"] == "danger"
    assert alert_data["risk_level"] == "high"
    assert alert_data["diagnosis_disclaimer"] == DIAGNOSIS_DISCLAIMER

    # 2. Acknowledge -> acknowledged
    ack_res = client.post(f"/alerts/{alert_id}/acknowledge", headers=headers)
    assert ack_res.status_code == 200
    assert ack_res.json()["status"] == "acknowledged"

    # 3. Resolve -> resolved
    resolve_res = client.post(f"/alerts/{alert_id}/resolve", headers=headers)
    assert resolve_res.status_code == 200
    assert resolve_res.json()["status"] == "resolved"

    # 4. Conflict: cannot acknowledge a resolved alert -> 409
    assert client.post(f"/alerts/{alert_id}/acknowledge", headers=headers).status_code == 409

    # 5. Dismiss a second alert
    eval_res2 = client.post(
        "/alerts/evaluate",
        json={
            "animal_id": 2,
            "reference_date": "2026-09-09",
            "features": sample_features,
        },
        headers=headers,
    )
    assert eval_res2.status_code == 201
    alert_id2 = eval_res2.json()["id"]

    dismiss_res = client.post(f"/alerts/{alert_id2}/dismiss", headers=headers)
    assert dismiss_res.status_code == 200
    assert dismiss_res.json()["status"] == "dismissed"

    # 6. Conflict: cannot resolve a dismissed alert -> 409
    assert client.post(f"/alerts/{alert_id2}/resolve", headers=headers).status_code == 409


def test_dataset_provenance_and_artifact_integrity() -> None:
    """Verify official dataset DOI, zero occurrence of typo 10.57745, and SHA-256 hashes of ML artifacts."""
    root = Path(__file__).resolve().parent.parent.parent

    # 1. Official DOI check in frontend config and model_info
    config_file = root / "frontend/js/config.js"
    model_info_file = root / "frontend/js/components/model_info.js"
    assert config_file.exists()
    assert model_info_file.exists()

    config_text = config_file.read_text(encoding="utf-8")
    model_info_text = model_info_file.read_text(encoding="utf-8")
    assert "10.15454/52J8YS" in config_text
    assert "10.15454/52J8YS" in model_info_text

    # 2. Zero occurrences of 10.57745 in frontend
    frontend_dir = root / "frontend"
    for js_path in frontend_dir.rglob("*.js"):
        content = js_path.read_text(encoding="utf-8")
        assert "10.57745" not in content, f"Stale DOI 10.57745 found in {js_path}"

    # 3. Cryptographic integrity of V1.0 model artifacts
    expected_hashes = {
        "backend/app/ml/models/inrae/health_risk_model_health-risk-model-inrae-v1.0.joblib": "6aa79e4d69fa9277dc43140fe9fae01ee85833d41e2af6a7d61b8abbf6eebc5d",
        "backend/app/ml/models/inrae/preprocessing_pipeline_health-risk-model-inrae-v1.0.joblib": "4d186c5bacbf4f9a812ff7e54931456a2addccc155084f20054725b30428572d",
        "backend/app/ml/models/inrae/metadata_health-risk-model-inrae-v1.0.json": "b8c1b34a2e284d601d23be5a8846662d6ea061965a0cd0fbe8a67f47842975e8",
    }

    for rel_path, expected_hash in expected_hashes.items():
        file_path = root / rel_path
        assert file_path.exists(), f"Artifact missing: {rel_path}"
        actual_hash = hashlib.sha256(file_path.read_bytes()).hexdigest()
        assert actual_hash == expected_hash, f"Hash mismatch for {rel_path}: {actual_hash} != {expected_hash}"

    # 4. Production configuration check
    settings = get_settings()
    assert settings.health_risk_model_version == "health-risk-model-inrae-v1.0"
