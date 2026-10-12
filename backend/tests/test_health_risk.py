"""Saved-model health-risk inference tests."""

import json
from pathlib import Path

import joblib
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.security import hash_password
from app.database.base import Base
from app.database.models import Permission, User
from app.database.session import get_db
from app.main import app
from app.ml.health_risk import (
    HealthRiskInputError,
    HealthRiskModelUnavailable,
    load_health_risk_bundle,
    predict_health_risk,
)


ROOT = Path(__file__).resolve().parents[2]
MODEL_DIR = ROOT / "backend" / "app" / "ml" / "models" / "inrae"
METADATA_FILE = MODEL_DIR / "metadata_health-risk-model-inrae-v1.0.json"


@pytest.fixture()
def auth_client():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as db:
        db.add(User(
            id=1,
            username="admin",
            email="admin@example.test",
            full_name="Admin User",
            password_hash=hash_password("CorrectHorseBatteryStaple!"),
            role="super_admin",
            is_active=True,
            is_approved=True,
        ))
        db.add(User(
            id=2,
            username="worker",
            email="worker@example.test",
            full_name="Farm Worker",
            password_hash=hash_password("CorrectHorseBatteryStaple!"),
            role="farm_worker",
            is_active=True,
            is_approved=True,
        ))
        db.add(Permission(role="farm_worker", module="health", can_view=False))
        db.commit()

    def override_get_db():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)


def real_features() -> dict[str, float]:
    metadata = json.loads(METADATA_FILE.read_text(encoding="utf-8"))
    return {name: 0.0 for name in metadata["feature_columns"]}


def configured_settings(monkeypatch, model_dir=MODEL_DIR):
    from app.core.config import Settings
    settings = Settings(
        ML_MODEL_DIR=str(model_dir),
        HEALTH_RISK_MODEL_VERSION="health-risk-model-inrae-v1.0",
        HEALTH_RISK_LOW_THRESHOLD=0.33,
        HEALTH_RISK_HIGH_THRESHOLD=0.66,
    )
    monkeypatch.setattr("app.api.routes.health_risk.get_settings", lambda: settings)
    return settings


def login(client: TestClient, username: str) -> str:
    response = client.post(
        "/auth/login",
        json={"identifier": username, "password": "CorrectHorseBatteryStaple!"},
    )
    assert response.status_code == 200
    return response.json()["access_token"]


def test_real_v1_inference_reports_probability_version_and_disclaimer():
    result = predict_health_risk(
        real_features(),
        model_dir=MODEL_DIR,
        model_version="health-risk-model-inrae-v1.0",
    )
    assert result.model_version == "health-risk-model-inrae-v1.0"
    assert result.prediction in (0, 1)
    assert 0 <= result.risk_probability <= 1
    assert result.feature_count == 24
    assert result.missing_features == []
    assert result.is_diagnosis is False
    assert "not a veterinary diagnosis" in result.as_dict()["interpretation"]


def test_pipeline_supported_missing_values_are_reported():
    features = real_features()
    del features["REST"]
    result = predict_health_risk(features, model_dir=MODEL_DIR, model_version="health-risk-model-inrae-v1.0")
    assert result.missing_features == ["REST"]


def test_separate_preprocessing_is_verified_but_not_executed(monkeypatch):
    model, preprocessing, metadata = load_health_risk_bundle(MODEL_DIR, "health-risk-model-inrae-v1.0")

    def forbidden_transform(*args, **kwargs):
        raise AssertionError("the separate preprocessing artifact must not transform inference input")

    monkeypatch.setattr(preprocessing, "transform", forbidden_transform)
    monkeypatch.setattr(
        "app.ml.health_risk.load_health_risk_bundle",
        lambda *args, **kwargs: (model, preprocessing, metadata),
    )
    result = predict_health_risk(real_features(), model_dir=MODEL_DIR, model_version="health-risk-model-inrae-v1.0")
    assert result.feature_count == 24


def test_unsupported_malformed_and_nonfinite_features_fail():
    with pytest.raises(HealthRiskInputError, match="Unsupported feature"):
        predict_health_risk({"heart_rate_bpm": 80}, model_dir=MODEL_DIR, model_version="health-risk-model-inrae-v1.0")
    features = real_features()
    features["REST"] = "bad"
    with pytest.raises(HealthRiskInputError, match="numeric"):
        predict_health_risk(features, model_dir=MODEL_DIR, model_version="health-risk-model-inrae-v1.0")
    features["REST"] = float("nan")
    with pytest.raises(HealthRiskInputError, match="finite"):
        predict_health_risk(features, model_dir=MODEL_DIR, model_version="health-risk-model-inrae-v1.0")
    with pytest.raises(HealthRiskInputError, match="non-empty object"):
        predict_health_risk({}, model_dir=MODEL_DIR, model_version="health-risk-model-inrae-v1.0")


def test_missing_corrupt_and_mismatched_artifacts_fail_closed(tmp_path):
    with pytest.raises(HealthRiskModelUnavailable, match="(?i)metadata"):
        predict_health_risk(real_features(), model_dir=tmp_path, model_version="missing")
    metadata = json.loads(METADATA_FILE.read_text(encoding="utf-8"))
    metadata["model_version"] = "wrong-version"
    (tmp_path / "metadata_health-risk-model-inrae-v1.0.json").write_text(json.dumps(metadata), encoding="utf-8")
    with pytest.raises(HealthRiskModelUnavailable, match="version"):
        predict_health_risk(real_features(), model_dir=tmp_path, model_version="health-risk-model-inrae-v1.0")
    metadata["model_version"] = "health-risk-model-inrae-v1.0"
    metadata["model_file"] = "corrupt.joblib"
    metadata["preprocessing_file"] = "preprocessing.joblib"
    (tmp_path / "metadata_health-risk-model-inrae-v1.0.json").write_text(json.dumps(metadata), encoding="utf-8")
    (tmp_path / "corrupt.joblib").write_bytes(b"not-a-model")
    joblib.dump(object(), tmp_path / "preprocessing.joblib")
    with pytest.raises(HealthRiskModelUnavailable, match="loaded safely"):
        predict_health_risk(real_features(), model_dir=tmp_path, model_version="health-risk-model-inrae-v1.0")


def test_prediction_never_calls_fit(monkeypatch):
    from sklearn.pipeline import Pipeline
    original_fit = Pipeline.fit

    def forbidden_fit(self, *args, **kwargs):
        raise AssertionError("fit must never be called during prediction")

    monkeypatch.setattr(Pipeline, "fit", forbidden_fit)
    result = predict_health_risk(real_features(), model_dir=MODEL_DIR, model_version="health-risk-model-inrae-v1.0")
    assert result.prediction in (0, 1)
    monkeypatch.setattr(Pipeline, "fit", original_fit)


def test_protected_endpoint_returns_real_v1_response(auth_client, monkeypatch):
    configured_settings(monkeypatch)
    response = auth_client.post("/ml/health-risk-predict", json={"features": real_features()})
    assert response.status_code == 401
    token = login(auth_client, "admin")
    response = auth_client.post(
        "/ml/health-risk-predict",
        headers={"Authorization": f"Bearer {token}"},
        json={"features": real_features()},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["model_version"] == "health-risk-model-inrae-v1.0"
    assert body["feature_count"] == 24
    assert 0 <= body["risk_probability"] <= 1
    assert body["is_diagnosis"] is False
    assert "not a veterinary diagnosis" in body["interpretation"]


def test_endpoint_rejects_unsupported_and_malformed_input(auth_client, monkeypatch):
    configured_settings(monkeypatch)
    token = login(auth_client, "admin")
    headers = {"Authorization": f"Bearer {token}"}
    response = auth_client.post(
        "/ml/health-risk-predict",
        headers=headers,
        json={"features": {**real_features(), "temperature_c": 38.5}},
    )
    assert response.status_code == 422
    response = auth_client.post(
        "/ml/health-risk-predict",
        headers=headers,
        json={"features": real_features(), "unexpected": True},
    )
    assert response.status_code == 422


def test_endpoint_enforces_health_permission(auth_client, monkeypatch):
    configured_settings(monkeypatch)
    token = login(auth_client, "worker")
    response = auth_client.post(
        "/ml/health-risk-predict",
        headers={"Authorization": f"Bearer {token}"},
        json={"features": real_features()},
    )
    assert response.status_code == 403


def test_endpoint_returns_503_for_unavailable_model(auth_client, monkeypatch, tmp_path):
    configured_settings(monkeypatch, tmp_path)
    token = login(auth_client, "admin")
    response = auth_client.post(
        "/ml/health-risk-predict",
        headers={"Authorization": f"Bearer {token}"},
        json={"features": real_features()},
    )
    assert response.status_code == 503
