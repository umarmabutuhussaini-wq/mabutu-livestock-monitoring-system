"""Alert and decision-support recommendation tests."""
from datetime import date
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from app.core.security import hash_password
from app.database.base import Base
from app.database.models import Alert, Farm, Livestock, Permission, User
from app.database.session import get_db
from app.main import app
from app.ml.health_risk import HealthRiskInputError, HealthRiskPrediction
from app.ml.recommendations import recommendation_for

@pytest.fixture()
def alert_client():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as db:
        admin = User(id=1, username="admin", email="admin@example.test", full_name="Admin", password_hash=hash_password("CorrectHorseBatteryStaple!"), role="super_admin", is_active=True, is_approved=True)
        worker = User(id=2, username="worker", email="worker@example.test", full_name="Worker", password_hash=hash_password("CorrectHorseBatteryStaple!"), role="farm_worker", farm_id=10, is_active=True, is_approved=True)
        farm = Farm(id=10, owner_id=1, farm_name="Test Farm", farm_code="TEST-1", farm_type="dairy", is_active=True)
        animal = Livestock(id=100, farm_id=10, owner_id=1, animal_id="COW-100", species="cattle", breed="Holstein", sex="female", is_active=True)
        db.add_all([admin, worker, farm, animal, Permission(role="farm_worker", module="alerts", can_view=False, can_create=False, can_edit=False)])
        db.commit()
    def override_get_db():
        with factory() as db:
            yield db
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)

def login(client: TestClient, identifier: str = "admin") -> str:
    response = client.post("/auth/login", json={"identifier": identifier, "password": "CorrectHorseBatteryStaple!"})
    assert response.status_code == 200
    return response.json()["access_token"]

def prediction(level: str = "high") -> HealthRiskPrediction:
    return HealthRiskPrediction(
        model_version="health-risk-model-inrae-v1.0",
        prediction=1 if level == "high" else 0,
        risk_probability={"low": 0.10, "medium": 0.50, "high": 0.80}[level],
        risk_level=level,
        target_definition="Recorded lameness, mastitis, or other-disease event within the next 7 days",
        feature_count=24,
        missing_features=[],
    )

def payload():
    return {"animal_id": 100, "reference_date": "2026-09-12", "features": {"IN_ALLEYS": 0.0}}

def test_recommendations_are_nonclinical_and_safe():
    for level in ("low", "medium", "high"):
        title, severity, text = recommendation_for(level)
        assert level in {"low", "medium", "high"}
        assert "model-estimated risk" in title
        assert severity in {"info", "warning", "danger"}
        assert "veterinary professionals remain responsible" in text.lower()
        assert all(term not in text.lower() for term in ("antibiotic", "dosage", "medication"))

def test_alert_generation_delegates_to_model_and_is_idempotent(alert_client, monkeypatch):
    called = []
    def fake_predict(features, **kwargs):
        called.append((features, kwargs))
        return prediction("high")
    monkeypatch.setattr("app.api.routes.alerts.predict_health_risk", fake_predict)
    headers = {"Authorization": f"Bearer {login(alert_client)}"}
    first = alert_client.post("/alerts/evaluate", headers=headers, json=payload())
    second = alert_client.post("/alerts/evaluate", headers=headers, json=payload())
    assert first.status_code == 201
    assert second.status_code == 201
    assert first.json()["id"] == second.json()["id"]
    assert first.json()["status"] == "active"
    assert first.json()["risk_level"] == "high"
    assert "not a veterinary diagnosis" in first.json()["diagnosis_disclaimer"].lower()
    assert "recorded lameness, mastitis, or other-disease" in first.json()["message"]
    assert "sick" not in first.json()["message"].lower()
    assert len(called) == 2

def test_alert_lifecycle_filters_and_audit_fields(alert_client, monkeypatch):
    monkeypatch.setattr("app.api.routes.alerts.predict_health_risk", lambda *args, **kwargs: prediction("medium"))
    headers = {"Authorization": f"Bearer {login(alert_client)}"}
    created = alert_client.post("/alerts/evaluate", headers=headers, json=payload())
    alert_id = created.json()["id"]
    listed = alert_client.get("/alerts?animal_id=100&status=active&model_version=health-risk-model-inrae-v1.0&date=2026-09-12", headers=headers)
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["recommendation_policy_version"] == "decision-support-v1.0"
    acknowledged = alert_client.post(f"/alerts/{alert_id}/acknowledge", headers=headers)
    assert acknowledged.status_code == 200
    assert acknowledged.json()["status"] == "acknowledged"
    assert acknowledged.json()["acknowledged_by"] == 1
    resolved = alert_client.post(f"/alerts/{alert_id}/resolve", headers=headers)
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "resolved"
    assert resolved.json()["is_resolved"] is True
    duplicate_transition = alert_client.post(f"/alerts/{alert_id}/dismiss", headers=headers)
    assert duplicate_transition.status_code == 409

def test_dismissal_and_risk_band_outputs(alert_client, monkeypatch):
    levels = iter(("low", "high"))
    monkeypatch.setattr("app.api.routes.alerts.predict_health_risk", lambda *args, **kwargs: prediction(next(levels)))
    headers = {"Authorization": f"Bearer {login(alert_client)}"}
    low = alert_client.post("/alerts/evaluate", headers=headers, json=payload())
    high_payload = {**payload(), "reference_date": "2026-09-13"}
    high = alert_client.post("/alerts/evaluate", headers=headers, json=high_payload)
    assert low.json()["severity"] == "info"
    assert high.json()["severity"] == "danger"
    dismissed = alert_client.post(f"/alerts/{high.json()['id']}/dismiss", headers=headers)
    assert dismissed.status_code == 200
    assert dismissed.json()["status"] == "dismissed"
    assert dismissed.json()["dismissed_by"] == 1

def test_alert_security_and_invalid_inputs(alert_client, monkeypatch):
    assert alert_client.get("/alerts").status_code == 401
    worker_headers = {"Authorization": f"Bearer {login(alert_client, 'worker')}"}
    assert alert_client.get("/alerts", headers=worker_headers).status_code == 403
    admin_headers = {"Authorization": f"Bearer {login(alert_client)}"}
    assert alert_client.post("/alerts/evaluate", headers=admin_headers, json={**payload(), "animal_id": 999}).status_code == 404
    def invalid_predict(*args, **kwargs):
        raise HealthRiskInputError("Unsupported feature")
    monkeypatch.setattr("app.api.routes.alerts.predict_health_risk", invalid_predict)
    response = alert_client.post("/alerts/evaluate", headers=admin_headers, json=payload())
    assert response.status_code == 422

def test_alert_table_contains_no_duplicate_for_idempotent_key(alert_client, monkeypatch):
    monkeypatch.setattr("app.api.routes.alerts.predict_health_risk", lambda *args, **kwargs: prediction("low"))
    headers = {"Authorization": f"Bearer {login(alert_client)}"}
    alert_client.post("/alerts/evaluate", headers=headers, json=payload())
    alert_client.post("/alerts/evaluate", headers=headers, json=payload())
    # The endpoint's idempotency key is animal + model version + reference date + type.
    response = alert_client.get("/alerts?animal_id=100", headers=headers)
    assert response.json()["total"] == 1
