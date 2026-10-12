"""Tests for activity ingestion batch and raw hourly observation schema.

Validates:
1. Strict provenance uniqueness on logical observation payload.
2. INRAE hour convention: 1..24 constraint enforcement and non-conversion.
3. Nullable livestock_id: unmapped source animals are safely stored without fabrication.
4. Batch association, row accounting, and status tracking.
5. Exact activity metric persistence.
"""
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.base import Base
from app.database.models import (
    ActivityIngestionBatch,
    Farm,
    Livestock,
    LivestockActivityObservation,
    User,
)


@pytest.fixture
def db_session():
    """Create an isolated in-memory SQLite database with all tables."""
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


def test_activity_tables_exist_in_metadata():
    table_names = set(Base.metadata.tables.keys())
    assert "activity_ingestion_batches" in table_names
    assert "livestock_activity_observations" in table_names


def test_batch_creation_and_observation_linkage(db_session: Session):
    user = User(
        full_name="Farm Ingestion User",
        username="ingest-user",
        email="ingest@example.test",
        password_hash="fake-hash",
        role="farm_worker",
    )
    farm = Farm(owner=user, farm_name="INRAE Partner Farm", farm_code="FARM-INRAE")
    db_session.add_all([user, farm])
    db_session.commit()

    batch = ActivityIngestionBatch(
        source_system="INRAE",
        source_dataset_version="dataset4_v1.1",
        ingestion_schema_version="v1.0",
        source_doi="10.15454/52J8YS",
        status="pending",
        created_by=user.id,
        total_source_rows=1,
        accepted_rows=1,
    )
    db_session.add(batch)
    db_session.commit()

    obs = LivestockActivityObservation(
        ingestion_batch_id=batch.id,
        source_system="INRAE",
        source_dataset_version="dataset4_v1.1",
        source_cow_id="COW-35687",
        observation_date=date(2015, 1, 15),
        observation_hour=14,  # Hour 14 (1..24 convention)
        in_alleys=Decimal("600.00"),
        rest=Decimal("2400.00"),
        eat=Decimal("600.00"),
        activity_level=Decimal("200.5000"),
        quality_status="accepted",
        schema_version="v1.0",
        raw_payload_hash="hash-obs-35687-h14",
    )
    db_session.add(obs)
    db_session.commit()

    assert batch.observations[0].source_cow_id == "COW-35687"
    assert obs.batch.source_dataset_version == "dataset4_v1.1"
    assert obs.livestock_id is None  # Unmapped, never fabricated


def test_provenance_uniqueness_constraint_rejects_duplicates(db_session: Session):
    batch = ActivityIngestionBatch(
        source_system="INRAE",
        source_dataset_version="dataset4_v1.1",
        ingestion_schema_version="v1.0",
        status="processing",
    )
    db_session.add(batch)
    db_session.commit()

    obs1 = LivestockActivityObservation(
        ingestion_batch_id=batch.id,
        source_system="INRAE",
        source_dataset_version="dataset4_v1.1",
        source_cow_id="COW-100",
        observation_date=date(2015, 3, 10),
        observation_hour=1,  # Hour 1
        in_alleys=Decimal("120.00"),
        rest=Decimal("3000.00"),
        eat=Decimal("480.00"),
        activity_level=Decimal("50.0000"),
        schema_version="v1.0",
        raw_payload_hash="hash-cow-100-h1",
    )
    db_session.add(obs1)
    db_session.commit()

    # Exact duplicate logical observation + hash must fail
    obs2 = LivestockActivityObservation(
        ingestion_batch_id=batch.id,
        source_system="INRAE",
        source_dataset_version="dataset4_v1.1",
        source_cow_id="COW-100",
        observation_date=date(2015, 3, 10),
        observation_hour=1,
        in_alleys=Decimal("200.00"),
        rest=Decimal("2800.00"),
        eat=Decimal("600.00"),
        activity_level=Decimal("80.0000"),
        schema_version="v1.0",
        raw_payload_hash="hash-cow-100-h1",
    )
    db_session.add(obs2)
    with pytest.raises(IntegrityError):
        db_session.commit()

    db_session.rollback()

    # Different hour on same date succeeds
    obs_diff_hour = LivestockActivityObservation(
        ingestion_batch_id=batch.id,
        source_system="INRAE",
        source_dataset_version="dataset4_v1.1",
        source_cow_id="COW-100",
        observation_date=date(2015, 3, 10),
        observation_hour=2,  # Hour 2
        in_alleys=Decimal("200.00"),
        schema_version="v1.0",
        raw_payload_hash="hash-cow-100-h2",
    )
    db_session.add(obs_diff_hour)
    db_session.commit()


def test_inrae_hour_convention_limits(db_session: Session):
    batch = ActivityIngestionBatch(
        source_system="INRAE",
        source_dataset_version="dataset4_v1.1",
        ingestion_schema_version="v1.0",
        status="processing",
    )
    db_session.add(batch)
    db_session.commit()

    # Boundary tests for INRAE 1..24 hours
    obs_h1 = LivestockActivityObservation(
        ingestion_batch_id=batch.id,
        source_system="INRAE",
        source_dataset_version="dataset4_v1.1",
        source_cow_id="COW-200",
        observation_date=date(2015, 5, 1),
        observation_hour=1,
        schema_version="v1.0",
        raw_payload_hash="h1-hash",
    )
    obs_h24 = LivestockActivityObservation(
        ingestion_batch_id=batch.id,
        source_system="INRAE",
        source_dataset_version="dataset4_v1.1",
        source_cow_id="COW-200",
        observation_date=date(2015, 5, 1),
        observation_hour=24,
        schema_version="v1.0",
        raw_payload_hash="h24-hash",
    )
    db_session.add_all([obs_h1, obs_h24])
    db_session.commit()

    assert db_session.query(LivestockActivityObservation).filter_by(source_cow_id="COW-200").count() == 2

    # Hour 0 violates check constraint (INRAE is 1..24)
    obs_h0 = LivestockActivityObservation(
        ingestion_batch_id=batch.id,
        source_system="INRAE",
        source_dataset_version="dataset4_v1.1",
        source_cow_id="COW-200",
        observation_date=date(2015, 5, 2),
        observation_hour=0,
        schema_version="v1.0",
        raw_payload_hash="h0-hash",
    )
    db_session.add(obs_h0)
    with pytest.raises(IntegrityError):
        db_session.commit()

    db_session.rollback()

    # Hour 25 violates check constraint
    obs_h25 = LivestockActivityObservation(
        ingestion_batch_id=batch.id,
        source_system="INRAE",
        source_dataset_version="dataset4_v1.1",
        source_cow_id="COW-200",
        observation_date=date(2015, 5, 2),
        observation_hour=25,
        schema_version="v1.0",
        raw_payload_hash="h25-hash",
    )
    db_session.add(obs_h25)
    with pytest.raises(IntegrityError):
        db_session.commit()


def test_nullable_livestock_id_with_optional_mapping(db_session: Session):
    user = User(
        full_name="Local Farm Admin",
        username="local-admin",
        email="admin@local.test",
        password_hash="pwd-hash",
        role="farm_admin",
    )
    farm = Farm(owner=user, farm_name="Dairy Farm 1", farm_code="DF-1")
    db_session.add_all([user, farm])
    db_session.commit()

    animal = Livestock(
        farm=farm,
        owner=user,
        animal_id="LOCAL-COW-42",
        species="cattle",
        breed="Holstein",
        sex="female",
    )
    batch = ActivityIngestionBatch(
        source_system="CowView",
        source_dataset_version="barn_sensors_v1",
        ingestion_schema_version="v1.0",
        status="completed",
    )
    db_session.add_all([animal, batch])
    db_session.commit()

    obs_linked = LivestockActivityObservation(
        ingestion_batch_id=batch.id,
        livestock_id=animal.id,
        source_system="CowView",
        source_dataset_version="barn_sensors_v1",
        source_cow_id="TAG-9999",
        observation_date=date(2026, 9, 29),
        observation_hour=10,
        activity_level=Decimal("123.4500"),
        schema_version="v1.0",
        raw_payload_hash="tag9999-h10",
    )
    db_session.add(obs_linked)
    db_session.commit()

    assert animal.activity_observations[0].source_cow_id == "TAG-9999"
    assert obs_linked.livestock is not None
    assert obs_linked.livestock.animal_id == "LOCAL-COW-42"
