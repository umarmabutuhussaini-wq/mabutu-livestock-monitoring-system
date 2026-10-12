"""Livestock management API tests."""

from datetime import date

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
def livestock_client():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    password_hash = hash_password("TestFixtureSecret123!")
    with factory() as db:
        db.add_all(
            [
                User(id=1, username="admin", email="admin@x.test", full_name="Admin", password_hash=password_hash, role="super_admin", is_active=True, is_approved=True),
                User(id=2, farm_id=1, username="farmadmin", email="farmadmin@x.test", full_name="Farm Admin", password_hash=password_hash, role="farm_admin", is_active=True, is_approved=True),
                User(id=3, farm_id=1, username="worker", email="worker@x.test", full_name="Farm Worker", password_hash=password_hash, role="farm_worker", is_active=True, is_approved=True),
            ]
        )
        db.add_all([
            Farm(id=1, owner_id=2, farm_name="Green Farm", farm_code="GF-001", farm_type="mixed", is_active=True),
            Farm(id=2, owner_id=2, farm_name="Blue Farm", farm_code="BF-002", farm_type="cattle", is_active=True),
        ])
        db.add_all([
            Permission(role="farm_admin", module="livestock", can_view=True, can_create=True, can_edit=True, can_delete=False),
            Permission(role="farm_worker", module="livestock", can_view=True, can_create=False, can_edit=False, can_delete=False),
        ])
        db.add_all([
            Livestock(id=101, farm_id=1, owner_id=2, animal_id="CTL-001", name="Bella", species="cattle", breed="Bunaji", sex="female", health_status="healthy", risk_level="low", risk_score=10, is_active=True),
            Livestock(id=102, farm_id=2, owner_id=2, animal_id="PIG-002", name="Pinky", species="pig", breed="Landrace", sex="female", health_status="sick", risk_level="high", risk_score=80, is_active=True),
            Livestock(id=103, farm_id=1, owner_id=2, animal_id="GOAT-003", name="Nanny", species="goat", breed="Boer", sex="female", health_status="deceased", risk_level="critical", risk_score=100, is_active=False),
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


def token(client: TestClient, username: str) -> str:
    response = client.post("/auth/login", json={"identifier": username, "password": "TestFixtureSecret123!"})
    assert response.status_code == 200
    return response.json()["access_token"]


def headers(client: TestClient, username: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token(client, username)}"}


def test_authenticated_listing_and_default_active_filter(livestock_client: TestClient) -> None:
    response = livestock_client.get("/livestock", headers=headers(livestock_client, "admin"))
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 2
    assert [item["animal_id"] for item in body["items"]] == ["PIG-002", "CTL-001"]


def test_retrieve_existing_and_nonexistent_livestock(livestock_client: TestClient) -> None:
    auth = headers(livestock_client, "admin")
    found = livestock_client.get("/livestock/101", headers=auth)
    assert found.status_code == 200
    assert found.json()["name"] == "Bella"
    missing = livestock_client.get("/livestock/99999", headers=auth)
    assert missing.status_code == 404


def test_search_and_farm_filtering(livestock_client: TestClient) -> None:
    auth = headers(livestock_client, "admin")
    search = livestock_client.get("/livestock?q=Bunaji", headers=auth)
    assert search.status_code == 200
    assert search.json()["total"] == 1
    farm = livestock_client.get("/livestock?farm_id=1", headers=auth)
    assert farm.status_code == 200
    assert {x["animal_id"] for x in farm.json()["items"]} == {"CTL-001"}
    status_filter = livestock_client.get("/livestock?status=sick&active_only=true", headers=auth)
    assert status_filter.json()["total"] == 1


def test_farm_admin_is_scoped_to_assigned_farm(livestock_client: TestClient) -> None:
    auth = headers(livestock_client, "farmadmin")
    visible = livestock_client.get("/livestock", headers=auth)
    assert visible.status_code == 200
    assert {x["animal_id"] for x in visible.json()["items"]} == {"CTL-001"}
    hidden = livestock_client.get("/livestock/102", headers=auth)
    assert hidden.status_code == 404
    cross_farm = livestock_client.get("/livestock?farm_id=2", headers=auth)
    assert cross_farm.json()["total"] == 0


def test_worker_can_view_but_cannot_create_or_update(livestock_client: TestClient) -> None:
    auth = headers(livestock_client, "worker")
    assert livestock_client.get("/livestock/101", headers=auth).status_code == 200
    create = livestock_client.post("/livestock", headers=auth, json={"farm_id": 1, "species": "cattle", "breed": "Angus", "sex": "female"})
    assert create.status_code == 403
    update = livestock_client.patch("/livestock/101", headers=auth, json={"name": "Not Allowed"})
    assert update.status_code == 403


def test_farm_admin_can_create_and_update_with_persistence(livestock_client: TestClient) -> None:
    auth = headers(livestock_client, "farmadmin")
    create = livestock_client.post(
        "/livestock",
        headers=auth,
        json={
            "farm_id": 1,
            "animal_id": "NEW-001",
            "name": "New Animal",
            "species": "cattle",
            "breed": "Angus",
            "sex": "female",
            "date_of_birth": "2024-01-15",
            "weight_kg": "350.50",
        },
    )
    assert create.status_code == 201
    created = create.json()
    assert created["animal_id"] == "NEW-001"
    assert created["risk_level"] == "low"
    update = livestock_client.patch("/livestock/101", headers=auth, json={"name": "Bella Updated", "weight_kg": 401.25, "health_status": "recovering"})
    assert update.status_code == 200
    assert update.json()["name"] == "Bella Updated"
    assert update.json()["health_status"] == "recovering"
    persisted = livestock_client.get("/livestock/101", headers=auth)
    assert persisted.json()["weight_kg"] == "401.25"


def test_validation_and_relationship_errors(livestock_client: TestClient) -> None:
    auth = headers(livestock_client, "farmadmin")
    admin_auth = headers(livestock_client, "admin")
    invalid = livestock_client.post("/livestock", headers=auth, json={"farm_id": 1, "species": "dragon", "breed": "", "sex": "unknown"})
    assert invalid.status_code == 422
    invalid_number = livestock_client.post("/livestock", headers=auth, json={"farm_id": 1, "species": "cattle", "breed": "Angus", "sex": "female", "weight_kg": -1})
    assert invalid_number.status_code == 422
    bad_farm = livestock_client.post("/livestock", headers=admin_auth, json={"farm_id": 999, "species": "cattle", "breed": "Angus", "sex": "female"})
    assert bad_farm.status_code == 422
    cross_farm = livestock_client.post("/livestock", headers=auth, json={"farm_id": 2, "species": "cattle", "breed": "Angus", "sex": "female"})
    assert cross_farm.status_code == 403


def test_unauthenticated_access_is_rejected(livestock_client: TestClient) -> None:
    response = livestock_client.get("/livestock")
    assert response.status_code == 401
