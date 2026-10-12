"""Tests for authenticated activity ingestion API.

Validates:
1. POST /activity/ingest creates batch, persists observations, and returns counts.
2. Idempotent duplicate ingestion is safely counted without error.
3. Conflicting duplicates are rejected with a clear error.
4. Hour validation enforces INRAE 1..24 convention via Pydantic.
5. Negative duration seconds are rejected.
6. Non-finite (NaN/Inf) metrics are rejected.
7. Unauthenticated access is rejected.
8. GET /activity/observations returns stored data with filtering.
9. GET /activity/batches/{id} returns batch status.
"""
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import create_access_token, hash_password
from app.database.base import Base
from app.database.models import Permission, User
from app.database.session import get_db
from app.main import app


@pytest.fixture()
def activity_client():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    with factory() as db:
        db.add(
            User(
                id=1,
                username="researcher",
                email="researcher@example.test",
                full_name="Researcher User",
                password_hash=hash_password("ResearchPass123!"),
                role="researcher",
                is_active=True,
                is_approved=True,
            )
        )
        db.commit()

    def override_get_db():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)


def _token() -> str:
    return create_access_token("1", "researcher")


def _auth_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {_token()}"}


def _sample_payload(
    cow_id: str = "COW-50249",
    obs_date: str = "2015-06-15",
    hour: int = 10,
    in_alleys: str = "600.00",
    rest: str = "2400.00",
    eat: str = "600.00",
    activity_level: str = "123.45",
) -> dict:
    return {
        "source_system": "INRAE",
        "source_dataset_version": "dataset4_v1.1",
        "source_doi": "10.15454/52J8YS",
        "ingestion_schema_version": "v1.0",
        "observations": [
            {
                "source_cow_id": cow_id,
                "observation_date": obs_date,
                "observation_hour": hour,
                "in_alleys": in_alleys,
                "rest": rest,
                "eat": eat,
                "activity_level": activity_level,
            }
        ],
    }


def test_unauthenticated_access_is_rejected(activity_client: TestClient):
    resp = activity_client.post("/activity/ingest", json=_sample_payload())
    assert resp.status_code == 401


def test_successful_single_observation_ingestion(activity_client: TestClient):
    resp = activity_client.post(
        "/activity/ingest",
        json=_sample_payload(),
        headers=_auth_headers(),
    )
    assert resp.status_code == 201
    body = resp.json()
    assert body["status"] == "completed"
    assert body["total_submitted"] == 1
    assert body["accepted_count"] == 1
    assert body["rejected_count"] == 0
    assert body["duplicate_count"] == 0
    assert body["error_count"] == 0
    assert body["batch_id"] > 0


def test_idempotent_duplicate_is_safely_counted(activity_client: TestClient):
    payload = _sample_payload(cow_id="COW-DUP-1")

    # First ingestion
    resp1 = activity_client.post("/activity/ingest", json=payload, headers=_auth_headers())
    assert resp1.status_code == 201
    assert resp1.json()["accepted_count"] == 1

    # Second identical ingestion
    resp2 = activity_client.post("/activity/ingest", json=payload, headers=_auth_headers())
    assert resp2.status_code == 201
    body2 = resp2.json()
    assert body2["duplicate_count"] == 1
    assert body2["accepted_count"] == 0


def test_conflicting_duplicate_is_rejected(activity_client: TestClient):
    payload1 = _sample_payload(cow_id="COW-CONFLICT-1", in_alleys="600.00")
    resp1 = activity_client.post("/activity/ingest", json=payload1, headers=_auth_headers())
    assert resp1.status_code == 201

    # Same provenance key but different metrics
    payload2 = _sample_payload(cow_id="COW-CONFLICT-1", in_alleys="999.99")
    resp2 = activity_client.post("/activity/ingest", json=payload2, headers=_auth_headers())
    assert resp2.status_code == 201
    body2 = resp2.json()
    assert body2["rejected_count"] == 1
    assert len(body2["errors"]) == 1
    assert "Conflicting duplicate" in body2["errors"][0]["reason"]


def test_multiple_observations_in_single_batch(activity_client: TestClient):
    payload = {
        "source_system": "INRAE",
        "source_dataset_version": "dataset4_v1.1",
        "ingestion_schema_version": "v1.0",
        "observations": [
            {
                "source_cow_id": "COW-MULTI-1",
                "observation_date": "2015-07-01",
                "observation_hour": h,
                "in_alleys": "300.00",
                "rest": "2700.00",
                "eat": "600.00",
                "activity_level": "100.00",
            }
            for h in range(1, 25)  # All 24 hours
        ],
    }
    resp = activity_client.post("/activity/ingest", json=payload, headers=_auth_headers())
    assert resp.status_code == 201
    body = resp.json()
    assert body["total_submitted"] == 24
    assert body["accepted_count"] == 24


def test_hour_0_rejected_by_validation(activity_client: TestClient):
    payload = _sample_payload(hour=0)
    resp = activity_client.post("/activity/ingest", json=payload, headers=_auth_headers())
    assert resp.status_code == 422  # Pydantic validation error


def test_hour_25_rejected_by_validation(activity_client: TestClient):
    payload = _sample_payload(hour=25)
    resp = activity_client.post("/activity/ingest", json=payload, headers=_auth_headers())
    assert resp.status_code == 422


def test_negative_duration_rejected_by_validation(activity_client: TestClient):
    payload = _sample_payload(in_alleys="-100.00")
    resp = activity_client.post("/activity/ingest", json=payload, headers=_auth_headers())
    assert resp.status_code == 422


def test_nonfinite_values_rejected_by_validation(activity_client: TestClient):
    payload = _sample_payload(in_alleys="NaN")
    resp = activity_client.post("/activity/ingest", json=payload, headers=_auth_headers())
    assert resp.status_code == 422


def test_missing_metrics_are_rejected_in_quality(activity_client: TestClient):
    """Observations with missing activity metrics are stored as rejected quality."""
    payload = {
        "source_system": "INRAE",
        "source_dataset_version": "dataset4_v1.1",
        "ingestion_schema_version": "v1.0",
        "observations": [
            {
                "source_cow_id": "COW-PARTIAL",
                "observation_date": "2015-08-01",
                "observation_hour": 5,
                "in_alleys": "300.00",
                # rest, eat, activity_level missing
            }
        ],
    }
    resp = activity_client.post("/activity/ingest", json=payload, headers=_auth_headers())
    assert resp.status_code == 201
    body = resp.json()
    assert body["rejected_count"] == 1
    assert body["accepted_count"] == 0


def test_get_batch_returns_status(activity_client: TestClient):
    # Ingest first
    resp = activity_client.post(
        "/activity/ingest",
        json=_sample_payload(cow_id="COW-BATCH-Q"),
        headers=_auth_headers(),
    )
    batch_id = resp.json()["batch_id"]

    # Query batch
    resp2 = activity_client.get(f"/activity/batches/{batch_id}", headers=_auth_headers())
    assert resp2.status_code == 200
    body = resp2.json()
    assert body["status"] == "completed"
    assert body["source_system"] == "INRAE"
    assert body["total_source_rows"] == 1


def test_get_batch_not_found(activity_client: TestClient):
    resp = activity_client.get("/activity/batches/99999", headers=_auth_headers())
    assert resp.status_code == 404


def test_list_observations_with_filters(activity_client: TestClient):
    # Ingest data
    activity_client.post(
        "/activity/ingest",
        json=_sample_payload(cow_id="COW-QUERY-1", obs_date="2015-09-01", hour=3),
        headers=_auth_headers(),
    )
    activity_client.post(
        "/activity/ingest",
        json=_sample_payload(cow_id="COW-QUERY-2", obs_date="2015-09-02", hour=5),
        headers=_auth_headers(),
    )

    # Unfiltered
    resp = activity_client.get("/activity/observations", headers=_auth_headers())
    assert resp.status_code == 200
    assert len(resp.json()) >= 2

    # Filter by cow
    resp_cow = activity_client.get(
        "/activity/observations?source_cow_id=COW-QUERY-1",
        headers=_auth_headers(),
    )
    assert resp_cow.status_code == 200
    data = resp_cow.json()
    assert len(data) == 1
    assert data[0]["source_cow_id"] == "COW-QUERY-1"
    assert data[0]["observation_hour"] == 3

    # Filter by date
    resp_date = activity_client.get(
        "/activity/observations?observation_date=2015-09-02",
        headers=_auth_headers(),
    )
    assert resp_date.status_code == 200
    assert all(o["observation_date"] == "2015-09-02" for o in resp_date.json())


def test_future_observation_date_rejected_by_validation(activity_client: TestClient):
    from datetime import date, timedelta
    future_date = (date.today() + timedelta(days=10)).isoformat()
    payload = _sample_payload(obs_date=future_date)
    resp = activity_client.post("/activity/ingest", json=payload, headers=_auth_headers())
    assert resp.status_code == 422
    assert "cannot be in the future" in resp.text

