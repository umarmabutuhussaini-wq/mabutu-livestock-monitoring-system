"""SQLAlchemy metadata, relationship, and isolated DB tests."""

from datetime import date

from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import Session

from app.database.base import Base
from app.database.models import Farm, HealthRecord, Livestock, User


EXPECTED_LEGACY_TABLES = {
    "users", "farms", "livestock", "health_records", "medical_attachments",
    "diseases", "disease_predictions", "risk_assessments", "vaccinations",
    "treatments", "alerts", "ml_models", "activity_logs", "login_history",
    "permissions", "production_records", "weather_data", "api_keys",
    "system_settings", "breeding_records", "birth_records", "feed_types",
    "feed_schedules", "feed_consumption", "water_intake", "growth_records",
    "vet_examinations", "vet_referrals", "lab_results",
}

ACTIVITY_TABLES = {
    "activity_ingestion_batches",
    "livestock_activity_observations",
}

EXPECTED_TABLES = EXPECTED_LEGACY_TABLES | ACTIVITY_TABLES


def test_metadata_contains_all_legacy_tables() -> None:
    assert EXPECTED_LEGACY_TABLES.issubset(set(Base.metadata.tables))
    assert set(Base.metadata.tables) == EXPECTED_TABLES


def test_core_foreign_keys_and_relationships_are_defined() -> None:
    livestock_table = Base.metadata.tables["livestock"]
    assert {key.target_fullname for key in livestock_table.foreign_keys} == {
        "farms.id", "users.id", "livestock.id"
    }
    assert Farm.owner.property.mapper.class_ is User
    assert Livestock.farm.property.mapper.class_ is Farm
    assert HealthRecord.livestock.property.mapper.class_ is Livestock


def test_core_models_persist_in_isolated_sqlite_database() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        user = User(
            full_name="Test Owner",
            username="test-owner",
            email="owner@example.test",
            password_hash="not-a-real-password-hash",
            role="farm_admin",
        )
        farm = Farm(owner=user, farm_name="Test Farm", farm_code="TEST-001")
        animal = Livestock(
            farm=farm,
            owner=user,
            animal_id="TAG-001",
            species="cattle",
            breed="Test Breed",
            sex="female",
        )
        record = HealthRecord(
            livestock=animal,
            recorder=user,
            record_date=date(2026, 9, 8),
            body_temp_c=38.5,
            heart_rate_bpm=65,
        )
        session.add(record)
        session.commit()

        assert session.query(User).count() == 1
        assert session.query(Farm).one().livestock[0].animal_id == "TAG-001"
        assert session.query(Livestock).one().health_records[0].heart_rate_bpm == 65

    assert set(inspect(engine).get_table_names()) == EXPECTED_TABLES
