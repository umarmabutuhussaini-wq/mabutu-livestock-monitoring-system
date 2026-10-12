"""Comprehensive automated test suite for Individual Animal Monitoring (Part B).

Verifies:
1. Valid animal monitoring retrieval
2. Nonexistent animal (404)
3. Cross-farm isolation (restricted roles cannot access animals in another farm)
4. RBAC role enforcement (super_admin, farm_admin, veterinarian, farm_worker, researcher)
5. Individual baseline calculation with sufficient history (>= 7 days)
6. Honest reporting on insufficient history (< 7 days)
7. Strict temporal leakage prevention: baseline data < observation date T
8. Genuine deviations from individual baseline (REST, EAT, IN_ALLEYS, ACTIVITY_LEVEL)
9. Stored ML predictions, anomalies, alerts, and health records integration
10. Timeline chronological sorting (newest first)
11. Data quality audit flags and truthful empty states
"""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import hash_password
from app.database.base import Base
from app.database.models import (
    ActivityIngestionBatch,
    Alert,
    Disease,
    DiseasePrediction,
    Farm,
    HealthRecord,
    Livestock,
    LivestockActivityObservation,
    Permission,
    Treatment,
    User,
    Vaccination,
)
from app.database.session import get_db
from app.main import app


@pytest.fixture()
def mon_client():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    password = hash_password("ValidPassword123!")

    with factory() as db:
        # Create users for all RBAC roles
        db.add_all([
            User(id=1, username="superadmin", email="admin@mon.test", full_name="Super Admin", password_hash=password, role="super_admin", is_active=True, is_approved=True),
            User(id=2, farm_id=1, username="farmadmin1", email="admin1@mon.test", full_name="Farm 1 Admin", password_hash=password, role="farm_admin", is_active=True, is_approved=True),
            User(id=3, farm_id=2, username="farmadmin2", email="admin2@mon.test", full_name="Farm 2 Admin", password_hash=password, role="farm_admin", is_active=True, is_approved=True),
            User(id=4, farm_id=1, username="worker1", email="worker1@mon.test", full_name="Farm 1 Worker", password_hash=password, role="farm_worker", is_active=True, is_approved=True),
            User(id=5, username="vet1", email="vet@mon.test", full_name="Veterinarian", password_hash=password, role="veterinarian", is_active=True, is_approved=True),
            User(id=6, username="researcher1", email="researcher@mon.test", full_name="Researcher", password_hash=password, role="researcher", is_active=True, is_approved=True),
        ])

        # Farms
        db.add_all([
            Farm(id=1, owner_id=2, farm_name="Alpha Dairy", farm_code="FARM-ALPHA", farm_type="cattle", is_active=True),
            Farm(id=2, owner_id=3, farm_name="Beta Ranch", farm_code="FARM-BETA", farm_type="cattle", is_active=True),
        ])

        # Livestock
        db.add_all([
            Livestock(id=101, farm_id=1, owner_id=2, animal_id="COW-HIST-01", species="cattle", breed="Holstein", sex="female", health_status="healthy", risk_level="low", is_active=True),
            Livestock(id=102, farm_id=1, owner_id=2, animal_id="COW-INSUFF-02", species="cattle", breed="Holstein", sex="female", health_status="healthy", risk_level="low", is_active=True),
            Livestock(id=103, farm_id=2, owner_id=3, animal_id="COW-FARM2-03", species="cattle", breed="Jersey", sex="female", health_status="healthy", risk_level="low", is_active=True),
        ])

        # Permissions
        db.add_all([
            Permission(role="super_admin", module="health", can_view=True, can_create=True, can_edit=True, can_delete=True),
            Permission(role="farm_admin", module="health", can_view=True, can_create=True, can_edit=True),
            Permission(role="farm_worker", module="health", can_view=True, can_create=False, can_edit=False),
            Permission(role="veterinarian", module="health", can_view=True, can_create=True, can_edit=True),
            Permission(role="researcher", module="health", can_view=True, can_create=False, can_edit=False),
        ])

        # Batch for observations
        batch = ActivityIngestionBatch(
            source_system="INRAE",
            source_dataset_version="v1.1",
            ingestion_schema_version="1.0",
            status="completed",
            total_source_rows=240,
            accepted_rows=240,
        )
        db.add(batch)
        db.flush()

        # Seed 10 days of sensor observations for COW-HIST-01 (Jan 1 to Jan 10)
        start_d = date(2025, 1, 1)
        for day_offset in range(10):
            d = start_d + timedelta(days=day_offset)
            rest_val = Decimal(str(75.0 + (day_offset % 4) * 5.0))
            eat_val = Decimal(str(30.0 + (day_offset % 3) * 4.0))
            for h in range(1, 25):
                db.add(
                    LivestockActivityObservation(
                        ingestion_batch_id=batch.id,
                        source_system="INRAE",
                        source_dataset_version="v1.1",
                        source_cow_id="COW-HIST-01",
                        livestock_id=101,
                        observation_date=d,
                        observation_hour=h,
                        in_alleys=Decimal("25.0"),
                        rest=rest_val,
                        eat=eat_val,
                        activity_level=Decimal("2.0"),
                        quality_status="accepted",
                        raw_payload_hash=f"hash-{d}-{h}",
                    )
                )

        # Seed 2 days of sensor observations for COW-INSUFF-02 (insufficient history: < 7 days)
        for day_offset in range(2):
            d = start_d + timedelta(days=day_offset)
            for h in range(1, 25):
                db.add(
                    LivestockActivityObservation(
                        ingestion_batch_id=batch.id,
                        source_system="INRAE",
                        source_dataset_version="v1.1",
                        source_cow_id="COW-INSUFF-02",
                        livestock_id=102,
                        observation_date=d,
                        observation_hour=h,
                        in_alleys=Decimal("20.0"),
                        rest=Decimal("70.0"),
                        eat=Decimal("40.0"),
                        activity_level=Decimal("1.5"),
                        quality_status="accepted",
                        raw_payload_hash=f"hash-insuff-{d}-{h}",
                    )
                )

        # Disease & Prediction for COW-HIST-01
        disease = Disease(id=1, name="Bovine Lameness", code="LAME-01", species_affected="cattle", category="musculoskeletal")
        db.add(disease)
        db.flush()

        db.add(
            DiseasePrediction(
                livestock_id=101,
                disease_id=1,
                model_name="health-risk-model-inrae-v1.0",
                probability=Decimal("0.1850"),
                confidence=Decimal("0.8150"),
                risk_level="medium",
                explanation="Elevated activity variability relative to prior week.",
                prediction_date=date(2025, 1, 10),
            )
        )

        # Alert for COW-HIST-01
        db.add(
            Alert(
                livestock_id=101,
                farm_id=1,
                alert_type="health_risk",
                severity="warning",
                title="Moderate Health-Risk Detected",
                message="Rest duration declined by 1.8 sigma from historical baseline.",
                status="active",
                model_version="health-risk-model-inrae-v1.0",
                risk_probability=Decimal("0.1850"),
                risk_level="medium",
                recommendation="Inspect hooves and gait within 24 hours.",
                created_at=datetime(2025, 1, 10, 8, 30, tzinfo=timezone.utc),
            )
        )

        # Health Record for COW-HIST-01
        db.add(
            HealthRecord(
                livestock_id=101,
                recorded_by=2,
                record_date=date(2025, 1, 8),
                body_temp_c=Decimal("38.6"),
                heart_rate_bpm=64,
                respiratory_rate=22,
                daily_health_score=85,
                symptoms="Mild stiffness upon rising.",
                clinical_notes="Routine observation; mobility test normal.",
                is_abnormal=False,
            )
        )

        # Abnormal Health Record for Anomaly check
        db.add(
            HealthRecord(
                livestock_id=101,
                recorded_by=2,
                record_date=date(2025, 1, 9),
                body_temp_c=Decimal("39.8"),
                heart_rate_bpm=88,
                daily_health_score=55,
                symptoms="Elevated rectal temperature and reduced appetite.",
                clinical_notes="Marked as abnormal clinical observation.",
                is_abnormal=True,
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


def login(client: TestClient, username: str) -> dict[str, str]:
    res = client.post("/auth/login", json={"identifier": username, "password": "ValidPassword123!"})
    assert res.status_code == 200, f"Login failed: {res.text}"
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_monitoring_valid_animal_sufficient_history(mon_client: TestClient):
    headers = login(mon_client, "farmadmin1")
    # COW-HIST-01 has 10 days of observations. Evaluating at 2025-01-10 yields 9 prior days (>= 7 days required)
    res = mon_client.get("/animals/101/monitoring?reference_date=2025-01-10", headers=headers)
    assert res.status_code == 200, res.text
    data = res.json()

    # Profile
    assert data["animal"]["animal_id"] == "COW-HIST-01"
    assert data["animal"]["farm_id"] == 1

    # Baseline
    b = data["baseline"]
    assert b["status"] == "computed"
    assert b["has_sufficient_history"] is True
    assert b["available_history_days"] == 9
    assert b["required_history_days"] == 7
    assert "REST" in b["deviations"]
    assert b["deviations"]["REST"]["status"] == "computed"
    assert b["deviations"]["REST"]["label"] == "Deviation from individual historical baseline"

    # Leakage check: Baseline window end MUST be strictly before reference date (2025-01-10)
    assert b["baseline_window_end"] == "2025-01-09"


def test_monitoring_strict_temporal_leakage_control(mon_client: TestClient):
    headers = login(mon_client, "superadmin")
    # Reference date set to 2025-01-05
    res = mon_client.get("/animals/101/monitoring?reference_date=2025-01-05", headers=headers)
    assert res.status_code == 200
    data = res.json()
    b = data["baseline"]

    # At 2025-01-05, only 4 prior days exist (Jan 1, 2, 3, 4).
    # Since 4 < 7 (minimum_history_days), baseline must strictly refuse to calculate!
    assert b["has_sufficient_history"] is False
    assert b["status"] == "insufficient_history"
    assert b["available_history_days"] == 4
    assert "Insufficient historical data" in b["message"]


def test_monitoring_insufficient_history_honest_reporting(mon_client: TestClient):
    headers = login(mon_client, "farmadmin1")
    # COW-INSUFF-02 only has 2 days of observations
    res = mon_client.get("/animals/102/monitoring", headers=headers)
    assert res.status_code == 200
    data = res.json()
    b = data["baseline"]

    assert b["status"] == "insufficient_history"
    assert b["has_sufficient_history"] is False
    assert b["available_history_days"] < 7
    assert "REST" in b["variables_insufficient"]
    assert data["data_quality"]["has_sufficient_history"] is False


def test_monitoring_nonexistent_animal(mon_client: TestClient):
    headers = login(mon_client, "farmadmin1")
    res = mon_client.get("/animals/9999/monitoring", headers=headers)
    assert res.status_code == 404
    assert "not found" in res.json()["detail"].lower()


def test_monitoring_cross_farm_isolation(mon_client: TestClient):
    # FarmAdmin1 is assigned to Farm 1. Trying to access animal 103 (in Farm 2) must return 404
    headers = login(mon_client, "farmadmin1")
    res = mon_client.get("/animals/103/monitoring", headers=headers)
    assert res.status_code == 404, "Tenant leakage: Farm 1 admin accessed Farm 2 animal!"


def test_monitoring_rbac_roles(mon_client: TestClient):
    # 1. Super Admin: Global access to both Farm 1 and Farm 2
    sa_headers = login(mon_client, "superadmin")
    assert mon_client.get("/animals/101/monitoring", headers=sa_headers).status_code == 200
    assert mon_client.get("/animals/103/monitoring", headers=sa_headers).status_code == 200

    # 2. Veterinarian: Access permitted
    vet_headers = login(mon_client, "vet1")
    assert mon_client.get("/animals/101/monitoring", headers=vet_headers).status_code == 200

    # 3. Farm Worker: Assigned farm access permitted
    worker_headers = login(mon_client, "worker1")
    assert mon_client.get("/animals/101/monitoring", headers=worker_headers).status_code == 200
    assert mon_client.get("/animals/103/monitoring", headers=worker_headers).status_code == 404

    # 4. Researcher: Read-only access permitted
    res_headers = login(mon_client, "researcher1")
    assert mon_client.get("/animals/101/monitoring", headers=res_headers).status_code == 200


def test_monitoring_predictions_alerts_and_timeline(mon_client: TestClient):
    headers = login(mon_client, "superadmin")
    res = mon_client.get("/animals/101/monitoring?reference_date=2025-01-10", headers=headers)
    assert res.status_code == 200
    data = res.json()

    # Predictions
    assert len(data["risk_predictions"]) == 1
    pred = data["risk_predictions"][0]
    assert pred["risk_level"] == "medium"
    assert pred["risk_probability"] == 0.1850
    assert "Non-diagnostic" in pred["disclaimer"]

    # Alerts
    assert len(data["alerts"]) == 1
    alert = data["alerts"][0]
    assert alert["alert_type"] == "health_risk"
    assert alert["severity"] == "warning"

    # Anomalies (should include the abnormal HealthRecord and health_risk alert)
    assert len(data["anomalies"]) >= 2

    # Health Records
    assert len(data["health_records"]) == 2

    # Timeline (sorted descending by date)
    timeline = data["timeline"]
    assert len(timeline) >= 4
    categories = {ev["event_category"] for ev in timeline}
    assert "HEALTH RECORD" in categories
    assert "MODEL PREDICTION" in categories
    assert "ALERT" in categories
    assert "DATA EVENT" in categories

    # Verify descending sort
    dates = [ev["date"] for ev in timeline if ev["date"]]
    assert dates == sorted(dates, reverse=True)


def test_monitoring_string_animal_id_resolution(mon_client: TestClient):
    headers = login(mon_client, "superadmin")
    # Lookup using animal_id string "COW-HIST-01" instead of database integer 101
    res = mon_client.get("/animals/COW-HIST-01/monitoring", headers=headers)
    assert res.status_code == 200
    assert res.json()["animal"]["id"] == 101
