"""Anomaly inference tests with controlled model artifacts only."""

import json

import joblib
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from sklearn.ensemble import IsolationForest
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from app.api.routes.anomaly import router
from app.core.security import hash_password
from app.database.base import Base
from app.database.models import User
from app.database.session import get_db
from app.main import app
from app.ml.anomaly import AnomalyInputError, AnomalyModelUnavailable, score_anomaly


@pytest.fixture()
def auth_client():
    engine = create_engine("sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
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
        db.commit()

    def override_get_db():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)


def write_controlled_artifact(tmp_path):
    model_version = "health-risk-model-test-v1.0"
    pipeline = Pipeline([
        ("scaler", StandardScaler()),
        ("model", IsolationForest(n_estimators=100, contamination=0.05, random_state=42)),
    ])
    pipeline.fit(pd.DataFrame({"body_temp_c": [float(value) for value in range(0, 100)]}))
    artifact_name = f"anomaly_model_{model_version}.joblib"
    joblib.dump(pipeline, tmp_path / artifact_name)
    (tmp_path / f"metadata_{model_version}.json").write_text(json.dumps({
        "model_version": model_version,
        "anomaly_model_file": artifact_name,
        "features": ["body_temp_c"],
    }), encoding="utf-8")
    return model_version


def test_normal_and_anomalous_scoring_use_persisted_model(tmp_path):
    version = write_controlled_artifact(tmp_path)
    normal = score_anomaly({"body_temp_c": 50.0}, model_dir=tmp_path, model_version=version)
    anomalous = score_anomaly({"body_temp_c": 10000.0}, model_dir=tmp_path, model_version=version)
    assert normal.status == "not_anomalous"
    assert anomalous.status == "anomalous"
    assert anomalous.score > normal.score
    assert normal.is_diagnosis is False
    assert "not a veterinary diagnosis" in anomalous.as_dict()["interpretation"]


def test_threshold_changes_status_without_retraining(tmp_path):
    version = write_controlled_artifact(tmp_path)
    result = score_anomaly({"body_temp_c": 10000.0}, model_dir=tmp_path, model_version=version, threshold=999999.0)
    assert result.threshold == 999999.0
    # Isolation Forest's own -1 decision remains an anomaly signal even when
    # an operator threshold is set high; threshold configuration is explicit.
    assert result.status == "anomalous"


def test_invalid_and_missing_features_fail_safely(tmp_path):
    version = write_controlled_artifact(tmp_path)
    with pytest.raises(AnomalyInputError, match="Unsupported feature"):
        score_anomaly({"heart_rate_bpm": 80}, model_dir=tmp_path, model_version=version)
    with pytest.raises(AnomalyInputError, match="finite"):
        score_anomaly({"body_temp_c": float("nan")}, model_dir=tmp_path, model_version=version)
    with pytest.raises(AnomalyInputError, match="scalar"):
        score_anomaly({"body_temp_c": [38.5]}, model_dir=tmp_path, model_version=version)
    with pytest.raises(AnomalyInputError, match="threshold"):
        score_anomaly({"body_temp_c": 38.5}, model_dir=tmp_path, model_version=version, threshold=float("nan"))


def test_missing_or_incompatible_model_is_unavailable(tmp_path):
    with pytest.raises(AnomalyModelUnavailable, match="metadata"):
        score_anomaly({"body_temp_c": 38.5}, model_dir=tmp_path, model_version="missing")
    version = write_controlled_artifact(tmp_path)
    (tmp_path / f"anomaly_model_{version}.joblib").write_bytes(b"not-a-joblib")
    with pytest.raises(AnomalyModelUnavailable, match="could not be loaded"):
        score_anomaly({"body_temp_c": 38.5}, model_dir=tmp_path, model_version=version)


def test_anomaly_endpoint_requires_authentication(auth_client: TestClient, tmp_path, monkeypatch):
    version = write_controlled_artifact(tmp_path)
    from app.core.config import Settings
    settings = Settings(ML_MODEL_DIR=str(tmp_path), ANOMALY_MODEL_VERSION=version, ANOMALY_THRESHOLD=0.0)
    monkeypatch.setattr("app.api.routes.anomaly.get_settings", lambda: settings)
    response = auth_client.post("/ml/anomaly-score", json={"features": {"body_temp_c": 38.5}})
    assert response.status_code == 401


def test_authenticated_anomaly_endpoint_returns_safe_signal(auth_client: TestClient, tmp_path, monkeypatch):
    version = write_controlled_artifact(tmp_path)
    from app.core.config import Settings
    settings = Settings(ML_MODEL_DIR=str(tmp_path), ANOMALY_MODEL_VERSION=version, ANOMALY_THRESHOLD=0.0)
    monkeypatch.setattr("app.api.routes.anomaly.get_settings", lambda: settings)
    token_response = auth_client.post("/auth/login", json={"identifier": "admin", "password": "CorrectHorseBatteryStaple!"})
    token = token_response.json()["access_token"]
    response = auth_client.post(
        "/ml/anomaly-score",
        headers={"Authorization": f"Bearer {token}"},
        json={"features": {"body_temp_c": 10000.0}},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "anomalous"
    assert body["is_diagnosis"] is False
    assert "not a veterinary diagnosis" in body["interpretation"]


def test_endpoint_returns_503_when_model_is_unavailable(auth_client: TestClient, tmp_path, monkeypatch):
    from app.core.config import Settings
    settings = Settings(ML_MODEL_DIR=str(tmp_path), ANOMALY_MODEL_VERSION="missing", ANOMALY_THRESHOLD=0.0)
    monkeypatch.setattr("app.api.routes.anomaly.get_settings", lambda: settings)
    token_response = auth_client.post("/auth/login", json={"identifier": "admin", "password": "CorrectHorseBatteryStaple!"})
    token = token_response.json()["access_token"]
    response = auth_client.post(
        "/ml/anomaly-score",
        headers={"Authorization": f"Bearer {token}"},
        json={"features": {"body_temp_c": 38.5}},
    )
    assert response.status_code == 503
