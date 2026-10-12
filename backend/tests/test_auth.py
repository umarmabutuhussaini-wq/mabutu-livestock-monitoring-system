"""Authentication, JWT, protection, and role tests."""

from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from jose import jwt
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.security import create_access_token, decode_access_token, hash_password, verify_password
from app.database.base import Base
from app.database.models import Permission, User
from app.database.session import get_db
from app.main import app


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
        db.add_all(
            [
                User(
                    id=1,
                    username="admin",
                    email="admin@example.test",
                    full_name="Admin User",
                    password_hash=hash_password("CorrectHorseBatteryStaple!"),
                    role="super_admin",
                    is_active=True,
                    is_approved=True,
                ),
                User(
                    id=2,
                    username="worker",
                    email="worker@example.test",
                    full_name="Worker User",
                    password_hash=hash_password("CorrectHorseBatteryStaple!"),
                    role="farm_worker",
                    is_active=True,
                    is_approved=True,
                ),
            ]
        )
        db.add(Permission(role="farm_worker", module="health", can_view=True))
        db.commit()

    def override_get_db():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)


def login(client: TestClient, identifier: str = "admin") -> str:
    response = client.post(
        "/auth/login",
        json={"identifier": identifier, "password": "CorrectHorseBatteryStaple!"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    return body["access_token"]


def test_password_hashing_never_returns_plaintext() -> None:
    password = "CorrectHorseBatteryStaple!"
    hashed = hash_password(password)
    assert hashed != password
    assert verify_password(password, hashed)
    assert not verify_password("wrong", hashed)


def test_modular_crypt_bcrypt_hash_is_accepted() -> None:
    # Modular crypt format hashes using the `$2y$` prefix are normalized and verified.
    alt_hash = hash_password("test-password").replace("$2b$", "$2y$", 1)
    assert verify_password("test-password", alt_hash)
    assert not verify_password("wrong-password", alt_hash)


def test_successful_login_and_jwt_claims(auth_client: TestClient) -> None:
    token = login(auth_client, "admin@example.test")
    claims = decode_access_token(token)
    assert claims["sub"] == "1"
    assert claims["role"] == "super_admin"
    assert claims["exp"] > claims["iat"]


def test_invalid_login_returns_401(auth_client: TestClient) -> None:
    response = auth_client.post(
        "/auth/login",
        json={"identifier": "admin", "password": "wrong-password"},
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid username/email or password"


def test_protected_endpoint_requires_token(auth_client: TestClient) -> None:
    response = auth_client.get("/auth/me")
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


def test_current_user_endpoint_returns_safe_fields(auth_client: TestClient) -> None:
    token = login(auth_client)
    response = auth_client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    body = response.json()
    assert body["username"] == "admin"
    assert "password_hash" not in body


def test_invalid_and_expired_tokens_are_rejected(auth_client: TestClient) -> None:
    invalid = auth_client.get("/auth/me", headers={"Authorization": "Bearer not-a-token"})
    assert invalid.status_code == 401

    expired = create_access_token("1", "super_admin", timedelta(seconds=-1))
    response = auth_client.get("/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert response.status_code == 401


def test_role_and_permission_authorization(auth_client: TestClient) -> None:
    admin_token = login(auth_client, "admin")
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    assert auth_client.get("/auth/admin-check", headers=admin_headers).status_code == 200

    worker_response = auth_client.post(
        "/auth/login",
        json={"identifier": "worker", "password": "CorrectHorseBatteryStaple!"},
    )
    worker_token = worker_response.json()["access_token"]
    worker_headers = {"Authorization": f"Bearer {worker_token}"}
    assert auth_client.get("/auth/admin-check", headers=worker_headers).status_code == 403
    assert auth_client.get("/auth/health-view-check", headers=worker_headers).status_code == 200


def test_login_attempt_lockout(auth_client: TestClient) -> None:
    for _ in range(get_settings().max_login_attempts):
        response = auth_client.post(
            "/auth/login",
            json={"identifier": "worker", "password": "wrong-password"},
        )
        assert response.status_code == 401
    locked = auth_client.post(
        "/auth/login",
        json={"identifier": "worker", "password": "CorrectHorseBatteryStaple!"},
    )
    assert locked.status_code == 423
