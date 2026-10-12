"""Physiological and behavioral monitoring tests."""

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import hash_password
from app.database.base import Base
from app.database.models import Farm, Livestock, Permission, User
from app.database.session import get_db
from app.main import app


@pytest.fixture()
def monitoring_client():
    engine = create_engine("sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    password = hash_password("TestFixtureSecret123!")
    with factory() as db:
        db.add_all([
            User(id=1, username="admin", email="admin@s7.test", full_name="Admin", password_hash=password, role="super_admin", is_active=True, is_approved=True),
            User(id=2, farm_id=1, username="farmadmin", email="farmadmin@s7.test", full_name="Farm Admin", password_hash=password, role="farm_admin", is_active=True, is_approved=True),
            User(id=3, farm_id=1, username="worker", email="worker@s7.test", full_name="Worker", password_hash=password, role="farm_worker", is_active=True, is_approved=True),
        ])
        db.add_all([
            Farm(id=1, owner_id=2, farm_name="Monitoring Farm", farm_code="S7-001", farm_type="mixed", is_active=True),
            Farm(id=2, owner_id=2, farm_name="Other Monitoring Farm", farm_code="S7-002", farm_type="cattle", is_active=True),
            Livestock(id=20, farm_id=1, owner_id=2, animal_id="S7-COW-001", species="cattle", breed="Bunaji", sex="female", health_status="healthy", risk_level="low", is_active=True),
            Livestock(id=21, farm_id=2, owner_id=2, animal_id="S7-COW-002", species="cattle", breed="Bunaji", sex="female", health_status="healthy", risk_level="low", is_active=True),
            Permission(role="farm_admin", module="health", can_view=True, can_create=True, can_edit=True),
            Permission(role="farm_worker", module="health", can_view=True, can_create=False, can_edit=False),
        ])
        db.commit()

    def override_get_db():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)


def headers(client: TestClient, username: str) -> dict[str, str]:
    response = client.post("/auth/login", json={"identifier": username, "password": "TestFixtureSecret123!"})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def seed_observations(client: TestClient, auth: dict[str, str]) -> None:
    for record_date, weight, temperature, movement in [
        ("2026-09-01", 400, 38.2, 80),
        ("2026-09-03", 404, 38.5, 70),
        ("2026-09-04", 406, 38.8, 60),
    ]:
        response = client.post("/monitoring/20/observations", headers=auth, json={"record_date": record_date, "weight_kg": weight, "body_temp_c": temperature, "movement_score": movement, "activity_level": "normal", "feed_intake_kg": 12.5})
        assert response.status_code == 201


def test_observation_creation_and_date_range_retrieval(monitoring_client: TestClient) -> None:
    auth = headers(monitoring_client, "farmadmin")
    seed_observations(monitoring_client, auth)
    all_records = monitoring_client.get("/monitoring/20/observations", headers=auth)
    assert all_records.status_code == 200
    assert len(all_records.json()) == 3
    ranged = monitoring_client.get("/monitoring/20/observations?start_date=2026-09-02&end_date=2026-09-03", headers=auth)
    assert ranged.status_code == 200
    assert len(ranged.json()) == 1
    assert ranged.json()[0]["record_date"] == "2026-09-03"


def test_latest_measurements_and_historical_observations(monitoring_client: TestClient) -> None:
    auth = headers(monitoring_client, "farmadmin")
    seed_observations(monitoring_client, auth)
    latest = monitoring_client.get("/monitoring/20/latest", headers=auth)
    assert latest.status_code == 200
    assert latest.json()["record_date"] == "2026-09-04"
    assert latest.json()["measurements"]["weight_kg"] == "406.00"


def test_trend_calculation_is_deterministic_and_descriptive(monitoring_client: TestClient) -> None:
    auth = headers(monitoring_client, "farmadmin")
    seed_observations(monitoring_client, auth)
    trend = monitoring_client.get("/monitoring/20/trends?metric=weight_kg", headers=auth)
    assert trend.status_code == 200
    body = trend.json()
    assert body["observation_count"] == 3
    assert body["direction"] == "increasing"
    assert body["slope_per_day"] > 0
    assert len(body["points"]) == 3


def test_missing_data_detection_and_baseline_comparison(monitoring_client: TestClient) -> None:
    auth = headers(monitoring_client, "farmadmin")
    seed_observations(monitoring_client, auth)
    gaps = monitoring_client.get("/monitoring/20/gaps?start_date=2026-09-01&end_date=2026-09-04&expected_interval_days=1", headers=auth)
    assert gaps.status_code == 200
    assert gaps.json()["missing_dates"] == ["2026-09-02"]
    baseline = monitoring_client.get("/monitoring/20/baseline?metric=weight_kg", headers=auth)
    assert baseline.status_code == 200
    assert baseline.json()["historical_count"] == 2
    assert baseline.json()["comparison"] == "above"
    assert "not a clinical abnormality" in baseline.json()["method"]


def test_validation_and_missing_animal(monitoring_client: TestClient) -> None:
    auth = headers(monitoring_client, "farmadmin")
    invalid_measurement = monitoring_client.post("/monitoring/20/observations", headers=auth, json={"record_date": "2026-09-08", "body_temp_c": 100})
    assert invalid_measurement.status_code == 422
    invalid_range = monitoring_client.get("/monitoring/20/observations?start_date=2026-09-05&end_date=2026-09-01", headers=auth)
    assert invalid_range.status_code == 422
    tomorrow = date.today() + timedelta(days=1)
    future_range = monitoring_client.get(f"/monitoring/20/observations?start_date={tomorrow.isoformat()}&end_date={tomorrow.isoformat()}", headers=auth)
    assert future_range.status_code == 422
    missing = monitoring_client.get("/monitoring/999/latest", headers=auth)
    assert missing.status_code == 404


def test_worker_scope_and_permissions(monitoring_client: TestClient) -> None:
    worker = headers(monitoring_client, "worker")
    assert monitoring_client.get("/monitoring/20/observations", headers=worker).status_code == 200
    denied = monitoring_client.post("/monitoring/20/observations", headers=worker, json={"record_date": "2026-09-08", "weight_kg": 410})
    assert denied.status_code == 403
    assert monitoring_client.get("/monitoring/21/observations", headers=worker).status_code == 404


def test_observation_persistence_is_visible_to_latest_and_trend(monitoring_client: TestClient) -> None:
    auth = headers(monitoring_client, "farmadmin")
    response = monitoring_client.post("/monitoring/20/observations", headers=auth, json={"record_date": "2026-09-07", "rumination_min": 390, "water_intake_l": 30})
    assert response.status_code == 201
    latest = monitoring_client.get("/monitoring/20/latest", headers=auth)
    assert latest.json()["record_date"] == "2026-09-07"
    assert latest.json()["measurements"]["rumination_min"] == 390
