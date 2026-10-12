"""Operational Hardening Test Suite.

Verifies:
1. Operational readiness probe (/health/ready and /ready) with dependency checks.
2. HTTP security headers (nosniff, frame options, XSS protection).
3. Multi-farm data isolation for alerts (GET, acknowledge, resolve, dismiss).
4. Multi-farm data isolation for activity ingestion, batches, observations, and features.
5. Model loading in-memory bundle caching, mtime invalidation, and probability bounds validation.
6. Database transaction rollback protections under failure conditions.
7. Production configuration validation (mandatory JWT_SECRET under production).
"""

from datetime import date, datetime, timezone
import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.core.security import hash_password
from app.database.base import Base
from app.database.models import (
    ActivityIngestionBatch,
    Alert,
    Farm,
    Livestock,
    LivestockActivityObservation,
    Permission,
    User,
)
from app.database.session import get_db
from app.main import app
from app.ml.health_risk import (
    HealthRiskModelUnavailable,
    clear_bundle_cache,
    load_health_risk_bundle,
    predict_health_risk,
)

MODEL_DIR = Path(__file__).resolve().parents[1] / "app" / "ml" / "models" / "inrae"


@pytest.fixture()
def hardening_db():
    """Create an isolated in-memory SQLite database populated with multi-farm actors."""
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    with factory() as db:
        # Farms
        farm1 = Farm(id=1, owner_id=1, farm_name="Green Pastures", farm_code="GP-01", farm_type="dairy", is_active=True)
        farm2 = Farm(id=2, owner_id=2, farm_name="Highland Ranch", farm_code="HR-02", farm_type="beef", is_active=True)
        db.add_all([farm1, farm2])
        db.flush()

        # Users
        superadmin = User(
            id=1,
            username="superadmin",
            email="superadmin@example.test",
            full_name="Super Admin",
            password_hash=hash_password("SuperSecret123!"),
            role="super_admin",
            is_active=True,
            is_approved=True,
        )
        farm1_worker = User(
            id=2,
            username="worker_farm1",
            email="worker1@example.test",
            full_name="Farm 1 Worker",
            password_hash=hash_password("WorkerPass123!"),
            role="farm_worker",
            farm_id=1,
            is_active=True,
            is_approved=True,
        )
        farm2_worker = User(
            id=3,
            username="worker_farm2",
            email="worker2@example.test",
            full_name="Farm 2 Worker",
            password_hash=hash_password("WorkerPass123!"),
            role="farm_worker",
            farm_id=2,
            is_active=True,
            is_approved=True,
        )
        farm1_admin = User(
            id=4,
            username="admin_farm1",
            email="admin1@example.test",
            full_name="Farm 1 Admin",
            password_hash=hash_password("AdminPass123!"),
            role="farm_admin",
            farm_id=1,
            is_active=True,
            is_approved=True,
        )
        vet = User(
            id=5,
            username="vet_dr",
            email="vet@example.test",
            full_name="Veterinarian Dr",
            password_hash=hash_password("VetPass123!"),
            role="veterinarian",
            farm_id=1,
            is_active=True,
            is_approved=True,
        )
        db.add_all([superadmin, farm1_worker, farm2_worker, farm1_admin, vet])
        db.flush()

        # Animals
        cow_farm1 = Livestock(
            id=10,
            farm_id=1,
            owner_id=1,
            animal_id="COW-FARM1-01",
            species="cattle",
            breed="Holstein",
            sex="female",
            is_active=True,
        )
        cow_farm2 = Livestock(
            id=20,
            farm_id=2,
            owner_id=2,
            animal_id="COW-FARM2-02",
            species="cattle",
            breed="Angus",
            sex="female",
            is_active=True,
        )
        db.add_all([cow_farm1, cow_farm2])
        db.flush()

        # Permissions
        db.add_all([
            Permission(role="farm_worker", module="alerts", can_view=True, can_create=True, can_edit=True, can_delete=False),
            Permission(role="farm_worker", module="health", can_view=True, can_create=True, can_edit=False, can_delete=False),
            Permission(role="farm_admin", module="alerts", can_view=True, can_create=True, can_edit=True, can_delete=True),
            Permission(role="farm_admin", module="health", can_view=True, can_create=True, can_edit=True, can_delete=False),
            Permission(role="veterinarian", module="alerts", can_view=True, can_create=True, can_edit=True, can_delete=False),
            Permission(role="veterinarian", module="health", can_view=True, can_create=True, can_edit=True, can_delete=False),
        ])

        # Existing Alerts
        alert_farm1 = Alert(
            id=100,
            livestock_id=10,
            farm_id=1,
            created_by=1,
            alert_type="health_risk",
            severity="warning",
            title="Medium Risk Alert Farm 1",
            message="Model estimated medium risk",
            status="active",
            is_read=False,
            is_resolved=False,
            model_version="health-risk-model-inrae-v1.0",
            risk_probability=0.45,
            risk_level="medium",
            reference_date=date(2026, 9, 15),
        )
        alert_farm2 = Alert(
            id=200,
            livestock_id=20,
            farm_id=2,
            created_by=2,
            alert_type="health_risk",
            severity="danger",
            title="High Risk Alert Farm 2",
            message="Model estimated high risk",
            status="active",
            is_read=False,
            is_resolved=False,
            model_version="health-risk-model-inrae-v1.0",
            risk_probability=0.85,
            risk_level="high",
            reference_date=date(2026, 9, 15),
        )
        db.add_all([alert_farm1, alert_farm2])

        # Batches
        batch_farm1 = ActivityIngestionBatch(
            id=1000,
            source_system="INRAE",
            source_dataset_version="1.1",
            ingestion_schema_version="1.0",
            status="completed",
            created_by=2,  # farm1_worker
            total_source_rows=1,
            accepted_rows=1,
        )
        batch_farm2 = ActivityIngestionBatch(
            id=2000,
            source_system="INRAE",
            source_dataset_version="1.1",
            ingestion_schema_version="1.0",
            status="completed",
            created_by=3,  # farm2_worker
            total_source_rows=1,
            accepted_rows=1,
        )
        db.add_all([batch_farm1, batch_farm2])
        db.commit()

    def override_get_db():
        with factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, factory
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)


def auth_header(client: TestClient, username: str, password: str = "WorkerPass123!") -> dict[str, str]:
    resp = client.post("/auth/login", json={"identifier": username, "password": password})
    assert resp.status_code == 200, f"Login failed for {username}: {resp.text}"
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


# =============================================================================
# 1. READINESS PROBE TESTS
# =============================================================================

def test_readiness_probe_success(hardening_db):
    client, _ = hardening_db
    response = client.get("/health/ready")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ready"
    assert data["database"] == "connected"
    assert data["ml_model"] == "available"
    assert data["details"]["model_version"] == "health-risk-model-inrae-v1.0"

    # Alias /ready
    alias_resp = client.get("/ready")
    assert alias_resp.status_code == 200
    assert alias_resp.json()["status"] == "ready"


def test_readiness_probe_database_failure(hardening_db):
    client, _ = hardening_db

    class BrokenSession:
        def execute(self, *args, **kwargs):
            raise RuntimeError("Database connection refused")

    app.dependency_overrides[get_db] = lambda: BrokenSession()
    try:
        response = client.get("/health/ready")
        assert response.status_code == 503
        data = response.json()["detail"]
        assert data["status"] == "not_ready"
        assert "unavailable" in data["database"]
    finally:
        del app.dependency_overrides[get_db]


def test_readiness_probe_model_unavailable(hardening_db, monkeypatch):
    client, _ = hardening_db
    monkeypatch.setattr(get_settings(), "ml_model_dir", "nonexistent/artifacts/dir")
    monkeypatch.setattr(get_settings(), "health_risk_model_version", "invalid-model-v99.0")
    response = client.get("/health/ready")
    assert response.status_code == 503
    data = response.json()["detail"]
    assert data["status"] == "not_ready"
    assert data["ml_model"] == "metadata_missing"


# =============================================================================
# 2. HTTP SECURITY HEADERS TESTS
# =============================================================================

def test_http_security_headers_present_on_api_responses(hardening_db):
    client, _ = hardening_db
    response = client.get("/health")
    assert response.status_code == 200
    assert response.headers.get("X-Content-Type-Options") == "nosniff"
    assert response.headers.get("X-Frame-Options") == "DENY"
    assert response.headers.get("X-XSS-Protection") == "1; mode=block"


def test_http_security_headers_present_on_error_responses(hardening_db):
    client, _ = hardening_db
    headers = auth_header(client, "superadmin", "SuperSecret123!")
    response = client.get("/alerts/999999", headers=headers)
    assert response.status_code == 404
    assert response.headers.get("X-Content-Type-Options") == "nosniff"
    assert response.headers.get("X-Frame-Options") == "DENY"


# =============================================================================
# 3. MULTI-FARM DATA ISOLATION ON ALERTS
# =============================================================================

def test_farm_isolation_on_alert_retrieval(hardening_db):
    client, _ = hardening_db

    # Farm 1 worker can view Farm 1 alert (100)
    resp1 = client.get("/alerts/100", headers=auth_header(client, "worker_farm1", "WorkerPass123!"))
    assert resp1.status_code == 200
    assert resp1.json()["id"] == 100

    # Farm 1 worker CANNOT view Farm 2 alert (200) -> 404 Not Found
    resp2 = client.get("/alerts/200", headers=auth_header(client, "worker_farm1", "WorkerPass123!"))
    assert resp2.status_code == 404
    assert resp2.json()["detail"] == "Alert not found"

    # Super admin can view both
    resp_sa1 = client.get("/alerts/100", headers=auth_header(client, "superadmin", "SuperSecret123!"))
    resp_sa2 = client.get("/alerts/200", headers=auth_header(client, "superadmin", "SuperSecret123!"))
    assert resp_sa1.status_code == 200
    assert resp_sa2.status_code == 200


def test_farm_isolation_on_alert_state_transitions(hardening_db):
    client, _ = hardening_db
    admin1_headers = auth_header(client, "admin_farm1", "AdminPass123!")

    # Farm 1 admin CANNOT acknowledge Farm 2 alert (200) -> 404 Not Found
    ack_fail = client.post("/alerts/200/acknowledge", headers=admin1_headers)
    assert ack_fail.status_code == 404

    # Farm 1 admin CANNOT resolve Farm 2 alert (200) -> 404 Not Found
    res_fail = client.post("/alerts/200/resolve", headers=admin1_headers)
    assert res_fail.status_code == 404

    # Farm 1 admin CANNOT dismiss Farm 2 alert (200) -> 404 Not Found
    dis_fail = client.post("/alerts/200/dismiss", headers=admin1_headers)
    assert dis_fail.status_code == 404

    # Farm 1 admin CAN acknowledge Farm 1 alert (100)
    ack_ok = client.post("/alerts/100/acknowledge", headers=admin1_headers)
    assert ack_ok.status_code == 200
    assert ack_ok.json()["status"] == "acknowledged"


# =============================================================================
# 4. MULTI-FARM DATA ISOLATION ON ACTIVITY INGESTION & BATCHES
# =============================================================================

def test_activity_ingest_prevents_cross_farm_animal_linkage(hardening_db):
    client, _ = hardening_db

    # Farm 1 worker attempts to ingest observation referencing Farm 2 animal (livestock_id=20)
    payload = {
        "source_system": "INRAE",
        "source_dataset_version": "1.1",
        "ingestion_schema_version": "v1.0",
        "observations": [
            {
                "source_cow_id": "COW-CROSS-01",
                "observation_date": "2026-09-01",
                "observation_hour": 10,
                "in_alleys": 0.5,
                "rest": 0.3,
                "eat": 0.2,
                "activity_level": 1.2,
                "livestock_id": 20,  # belongs to Farm 2!
            }
        ],
    }

    response = client.post("/activity/ingest", json=payload, headers=auth_header(client, "worker_farm1", "WorkerPass123!"))
    assert response.status_code == 201
    data = response.json()
    assert data["accepted_count"] == 0
    assert data["error_count"] == 1
    assert "not in assigned farm" in data["errors"][0]["reason"]


def test_activity_batch_farm_isolation(hardening_db):
    client, _ = hardening_db
    worker1_headers = auth_header(client, "worker_farm1", "WorkerPass123!")
    sa_headers = auth_header(client, "superadmin", "SuperSecret123!")

    # Farm 1 worker can view Batch 1000 created by Farm 1 worker
    resp1 = client.get("/activity/batches/1000", headers=worker1_headers)
    assert resp1.status_code == 200

    # Farm 1 worker CANNOT view Batch 2000 created by Farm 2 worker -> 404
    resp2 = client.get("/activity/batches/2000", headers=worker1_headers)
    assert resp2.status_code == 404

    # Super admin can view both
    resp_sa1 = client.get("/activity/batches/1000", headers=sa_headers)
    resp_sa2 = client.get("/activity/batches/2000", headers=sa_headers)
    assert resp_sa1.status_code == 200
    assert resp_sa2.status_code == 200


def test_activity_observation_query_farm_isolation(hardening_db):
    client, _ = hardening_db

    # Farm 1 worker querying observations for Farm 2 animal (livestock_id=20) -> 404
    resp = client.get("/activity/observations?livestock_id=20", headers=auth_header(client, "worker_farm1", "WorkerPass123!"))
    assert resp.status_code == 404
    assert resp.json()["detail"] == "Livestock record not found"


def test_activity_features_farm_isolation(hardening_db):
    client, _ = hardening_db

    # Farm 1 worker querying features for Farm 2 animal (animal_id="COW-FARM2-02") -> 404
    resp = client.get("/activity/features/COW-FARM2-02?target_date=2026-09-01", headers=auth_header(client, "worker_farm1", "WorkerPass123!"))
    assert resp.status_code == 404
    assert resp.json()["detail"] == "Livestock record not found"


# =============================================================================
# 5. MODEL CACHING & PREDICTION PROBABILITY BOUNDS
# =============================================================================

def test_model_bundle_in_memory_caching():
    clear_bundle_cache()
    bundle1 = load_health_risk_bundle(MODEL_DIR, "health-risk-model-inrae-v1.0")
    bundle2 = load_health_risk_bundle(MODEL_DIR, "health-risk-model-inrae-v1.0")
    assert bundle1 is bundle2  # Exact object identity from cache

    clear_bundle_cache()
    bundle3 = load_health_risk_bundle(MODEL_DIR, "health-risk-model-inrae-v1.0")
    assert bundle3 is not bundle1  # Freshly loaded after cache clear
    assert bundle3[2]["model_version"] == "health-risk-model-inrae-v1.0"


def test_predict_health_risk_rejects_out_of_bounds_probability(monkeypatch):
    meta_path = MODEL_DIR / "metadata_health-risk-model-inrae-v1.0.json"
    metadata = json.loads(meta_path.read_text(encoding="utf-8"))
    features = {col: 0.0 for col in metadata["feature_columns"]}

    # Simulate a corrupted model predicting probability > 1.0
    mock_model = MagicMock()
    mock_model.predict.return_value = [1]
    mock_model.predict_proba.return_value = np.array([[0.0, 1.5]])  # Out-of-bounds 1.5!

    monkeypatch.setattr(
        "app.ml.health_risk.load_health_risk_bundle",
        lambda *args, **kwargs: (mock_model, None, metadata),
    )

    with pytest.raises(HealthRiskModelUnavailable, match="out-of-bounds probability"):
        predict_health_risk(features, model_dir=MODEL_DIR, model_version="health-risk-model-inrae-v1.0")


# =============================================================================
# 6. TRANSACTION ROLLBACK TESTS
# =============================================================================

def test_alert_evaluation_transaction_rollback_on_commit_failure(hardening_db, monkeypatch):
    client, factory = hardening_db

    # Make predict_health_risk succeed
    def mock_pred(*args, **kwargs):
        from app.ml.health_risk import HealthRiskPrediction
        return HealthRiskPrediction(
            model_version="health-risk-model-inrae-v1.0",
            prediction=0,
            risk_probability=0.25,
            risk_level="low",
            target_definition="test",
            feature_count=24,
            missing_features=[],
        )

    monkeypatch.setattr("app.api.routes.alerts.predict_health_risk", mock_pred)

    headers = auth_header(client, "superadmin", "SuperSecret123!")

    # Patch Session.commit to fail on evaluate
    with patch("sqlalchemy.orm.Session.commit", side_effect=RuntimeError("Simulated DB Disk Failure")):
        payload = {
            "animal_id": 10,
            "reference_date": "2026-09-20",
            "features": {"REST": 1.0},
        }
        with pytest.raises(RuntimeError, match="Simulated DB Disk Failure"):
            client.post("/alerts/evaluate", json=payload, headers=headers)

    # Verify no partial alert record was committed
    with factory() as session:
        alert = session.scalar(select(Alert).where(Alert.reference_date == date(2026, 9, 20)))
        assert alert is None


# =============================================================================
# 7. CONFIGURATION HARDENING TESTS
# =============================================================================

def test_production_environment_requires_explicit_jwt_secret():
    # Production without secret must fail closed
    with pytest.raises(ValueError, match="JWT_SECRET must be explicitly configured when APP_ENV is production"):
        Settings(app_env="production", jwt_secret="")

    # Production with valid secret succeeds
    prod_settings = Settings(app_env="production", jwt_secret="prod-secret-at-least-32-chars-long")
    assert prod_settings.app_env == "production"

    # Development allows default (fails closed at token creation time)
    dev_settings = Settings(app_env="development", jwt_secret="")
    assert dev_settings.app_env == "development"
