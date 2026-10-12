"""Tests for the process-level API foundation."""

from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_root_describes_the_api() -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert response.json()["health"] == "/health"


def test_health_endpoint_returns_ok() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "AI-Driven Livestock Health Monitoring API"
    assert body["environment"]
    assert body["timestamp"].endswith("Z")
