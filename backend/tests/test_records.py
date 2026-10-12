"""Health and historical livestock-record API tests."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import hash_password
from app.database.base import Base
from app.database.models import (
    Disease, DiseasePrediction, Farm, FeedType, Livestock, Permission, User,
)
from app.database.session import get_db
from app.main import app


@pytest.fixture()
def records_client():
    engine = create_engine("sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    password = hash_password("TestFixtureSecret123!")
    with factory() as db:
        db.add_all([
            User(id=1, username="admin", email="admin@s6.test", full_name="Admin", password_hash=password, role="super_admin", is_active=True, is_approved=True),
            User(id=2, farm_id=1, username="farmadmin", email="farmadmin@s6.test", full_name="Farm Admin", password_hash=password, role="farm_admin", is_active=True, is_approved=True),
            User(id=3, farm_id=1, username="worker", email="worker@s6.test", full_name="Worker", password_hash=password, role="farm_worker", is_active=True, is_approved=True),
        ])
        db.add_all([
            Farm(id=1, owner_id=2, farm_name="Health Farm", farm_code="S6-001", farm_type="mixed", is_active=True),
            Farm(id=2, owner_id=2, farm_name="Other Farm", farm_code="S6-002", farm_type="cattle", is_active=True),
            Livestock(id=10, farm_id=1, owner_id=2, animal_id="S6-COW-001", species="cattle", breed="Bunaji", sex="female", health_status="healthy", risk_level="low", is_active=True),
            Livestock(id=11, farm_id=2, owner_id=2, animal_id="S6-COW-002", species="cattle", breed="Bunaji", sex="male", health_status="healthy", risk_level="low", is_active=True),
            Disease(id=1, name="Mastitis", code="S6-MAST", species_affected="cattle", category="bacterial", description="Test disease", is_zoonotic=False, is_notifiable=False),
            FeedType(id=1, farm_id=1, name="Hay", category="hay", unit="kg", cost_per_unit=1),
            Permission(role="farm_admin", module="health", can_view=True, can_create=True, can_edit=True),
            Permission(role="farm_admin", module="disease", can_view=True, can_create=False),
            Permission(role="farm_admin", module="treatment", can_view=True, can_create=True, can_edit=True),
            Permission(role="farm_admin", module="vaccination", can_view=True, can_create=True, can_edit=True),
            Permission(role="farm_admin", module="livestock", can_view=True, can_create=True, can_edit=True),
            Permission(role="farm_worker", module="health", can_view=True, can_create=False, can_edit=False),
            Permission(role="farm_worker", module="disease", can_view=True),
        ])
        db.add(DiseasePrediction(livestock_id=10, disease_id=1, model_name="legacy-record", probability=0.8, confidence=0.9, risk_level="high", explanation="Existing recorded result"))
        db.commit()

    def override_get_db():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)


def auth(client: TestClient, username: str) -> dict[str, str]:
    response = client.post("/auth/login", json={"identifier": username, "password": "TestFixtureSecret123!"})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_create_retrieve_update_and_history_health_record(records_client: TestClient) -> None:
    headers = auth(records_client, "farmadmin")
    payload = {
        "record_date": "2026-09-08",
        "body_temp_c": 39.2,
        "heart_rate_bpm": 78,
        "respiratory_rate": 32,
        "weight_kg": 410.5,
        "body_condition": 3,
        "feed_intake_kg": 12.5,
        "water_intake_l": 35,
        "rumination_min": 420,
        "activity_level": "low",
        "symptoms": "Reduced appetite",
        "is_abnormal": True,
    }
    created = records_client.post("/animals/10/health-records", headers=headers, json=payload)
    assert created.status_code == 201
    record_id = created.json()["id"]
    assert created.json()["recorded_by"] == 2
    fetched = records_client.get(f"/animals/10/health-records", headers=headers)
    assert fetched.status_code == 200
    assert fetched.json()[0]["body_temp_c"] == "39.20"
    updated = records_client.patch(f"/animals/10/health-records/{record_id}", headers=headers, json={"daily_health_score": 55, "stress_level": "moderate"})
    assert updated.status_code == 200
    history = records_client.get("/animals/10/history?limit=10", headers=headers)
    assert history.status_code == 200
    assert history.json()[0]["id"] == record_id


def test_disease_treatment_vaccination_and_veterinary_records(records_client: TestClient) -> None:
    headers = auth(records_client, "farmadmin")
    catalog = records_client.get("/animals/disease-catalog", headers=headers)
    assert catalog.status_code == 200
    assert catalog.json()[0]["code"] == "S6-MAST"
    disease_history = records_client.get("/animals/10/diseases", headers=headers)
    assert disease_history.status_code == 200
    assert disease_history.json()[0]["disease"]["name"] == "Mastitis"

    treatment = records_client.post("/animals/10/treatments", headers=headers, json={"diagnosis": "Mastitis", "medication": "Antibiotic", "dosage": "10 ml", "start_date": "2026-09-08"})
    assert treatment.status_code == 201
    assert records_client.get("/animals/10/treatments", headers=headers).json()[0]["diagnosis"] == "Mastitis"

    vaccination = records_client.post("/animals/10/vaccinations", headers=headers, json={"vaccine_name": "FMD", "date_given": "2026-09-08", "status": "completed"})
    assert vaccination.status_code == 201
    assert records_client.get("/animals/10/vaccinations", headers=headers).status_code == 200

    exam = records_client.post("/animals/10/veterinary-examinations", headers=headers, json={"exam_date": "2026-09-08", "body_temp_c": 38.8, "primary_diagnosis": "Routine check"})
    assert exam.status_code == 201
    assert records_client.get("/animals/10/veterinary-examinations", headers=headers).json()[0]["primary_diagnosis"] == "Routine check"


def test_growth_feeding_breeding_and_production_records(records_client: TestClient) -> None:
    headers = auth(records_client, "farmadmin")
    growth = records_client.post("/animals/10/growth-records", headers=headers, json={"record_date": "2026-09-08", "weight_kg": 415, "body_condition": 4})
    assert growth.status_code == 201
    feed = records_client.post("/animals/10/feed-consumption", headers=headers, json={"feed_type_id": 1, "record_date": "2026-09-08", "quantity_kg": 14.5})
    assert feed.status_code == 201
    breeding = records_client.post("/animals/10/breeding-records", headers=headers, json={"mating_date": "2026-09-08", "expected_delivery_date": "2026-10-01"})
    assert breeding.status_code == 201
    production = records_client.post("/animals/10/production-records", headers=headers, json={"record_date": "2026-09-08", "milk_yield_l": 18.2})
    assert production.status_code == 201
    assert records_client.get("/animals/10/growth-records", headers=headers).status_code == 200
    assert records_client.get("/animals/10/feed-consumption", headers=headers).status_code == 200
    assert records_client.get("/animals/10/breeding-records", headers=headers).status_code == 200
    assert records_client.get("/animals/10/production-records", headers=headers).status_code == 200


def test_validation_nonexistent_animal_and_cross_farm_restrictions(records_client: TestClient) -> None:
    admin_headers = auth(records_client, "farmadmin")
    invalid = records_client.post("/animals/10/health-records", headers=admin_headers, json={"record_date": "2030-01-01", "body_temp_c": 100})
    assert invalid.status_code == 422
    missing = records_client.get("/animals/999/health-records", headers=admin_headers)
    assert missing.status_code == 404
    cross_farm = records_client.get("/animals/11/health-records", headers=admin_headers)
    assert cross_farm.status_code == 404


def test_worker_can_view_health_but_cannot_create_and_cannot_cross_farm(records_client: TestClient) -> None:
    headers = auth(records_client, "worker")
    assert records_client.get("/animals/10/health-records", headers=headers).status_code == 200
    denied = records_client.post("/animals/10/health-records", headers=headers, json={"record_date": "2026-09-08", "body_temp_c": 38.5})
    assert denied.status_code == 403
    assert records_client.get("/animals/11/health-records", headers=headers).status_code == 404


def test_persistence_is_visible_in_animal_history(records_client: TestClient) -> None:
    headers = auth(records_client, "farmadmin")
    response = records_client.post("/animals/10/health-records", headers=headers, json={"record_date": "2026-09-07", "daily_health_score": 80, "activity_level": "normal"})
    assert response.status_code == 201
    history = records_client.get("/animals/10/history", headers=headers)
    assert any(item["daily_health_score"] == 80 for item in history.json())
