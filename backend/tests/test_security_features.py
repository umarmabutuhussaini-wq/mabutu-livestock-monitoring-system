"""Tests for security features, session lifecycle, OTP verification, and tenant isolation.

Covers:
1. Provider-agnostic Email OTP delivery, attempt limits, lockout, and generic responses
2. Remember-me login persistence, rotation, session restoration, and logout revocation
3. Super-admin runtime permissions management with ActivityLog audit records
4. Disease prediction persistence and tenant-isolated querying
5. Secure animal photo access (authenticated streaming, farm isolation, path traversal, orphan cleanup, rollback cleanup)
6. Verification that unmapped legacy routes return 404 Not Found
"""

import io
import json
import os
import shutil
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.core.security import decode_access_token, hash_password
from app.database.base import Base
from app.database.models import ActivityLog, Disease, DiseasePrediction, Farm, Livestock, Permission, User
from app.database.session import get_db
from app.main import app
from app.services.email import DeliveredEmail, reset_email_transport, set_email_transport

ROOT = Path(__file__).resolve().parents[2]
MODEL_DIR = ROOT / "backend" / "app" / "ml" / "models" / "inrae"
METADATA_FILE = MODEL_DIR / "metadata_health-risk-model-inrae-v1.0.json"


@pytest.fixture()
def parity_env(monkeypatch, tmp_path):
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    animals_dir = upload_dir / "animals"
    animals_dir.mkdir(parents=True, exist_ok=True)

    sent_emails: list[DeliveredEmail] = []

    def mock_email_transport(email: DeliveredEmail) -> None:
        sent_emails.append(email)

    set_email_transport(mock_email_transport)

    settings = Settings(
        APP_ENV="development",
        JWT_SECRET="test-parity-jwt-secret-key-32-bytes-minimum!",
        ACCESS_TOKEN_EXPIRE_MINUTES=30,
        ML_MODEL_DIR=str(MODEL_DIR),
        HEALTH_RISK_MODEL_VERSION="health-risk-model-inrae-v1.0",
        HEALTH_RISK_LOW_THRESHOLD=0.33,
        HEALTH_RISK_HIGH_THRESHOLD=0.66,
        UPLOAD_DIR=str(upload_dir),
        UPLOAD_MAX_SIZE_BYTES=5 * 1024 * 1024,
        SMTP_HOST="smtp.example.com",
        SMTP_PORT=587,
        SMTP_FROM_EMAIL="noreply@livestock.test",
        SMTP_FROM_NAME="Livestock Health Monitor",
    )

    monkeypatch.setattr("app.core.config.get_settings", lambda: settings)
    monkeypatch.setattr("app.services.auth.get_settings", lambda: settings)
    monkeypatch.setattr("app.api.routes.health_risk.get_settings", lambda: settings)
    monkeypatch.setattr("app.api.routes.livestock.settings", settings)

    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    pwd = hash_password("CorrectHorseBatteryStaple!")

    with factory() as db:
        db.add_all([
            User(
                id=1,
                username="superadmin",
                email="superadmin@farm.test",
                full_name="Super Admin",
                password_hash=pwd,
                role="super_admin",
                is_active=True,
                is_approved=True,
            ),
            User(
                id=2,
                farm_id=1,
                username="farmadmin1",
                email="admin1@farm.test",
                full_name="Farm Admin 1",
                password_hash=pwd,
                role="farm_admin",
                is_active=True,
                is_approved=True,
            ),
            User(
                id=3,
                farm_id=1,
                username="worker1",
                email="worker1@farm.test",
                full_name="Worker 1",
                password_hash=pwd,
                role="farm_worker",
                is_active=True,
                is_approved=True,
            ),
            User(
                id=4,
                farm_id=2,
                username="farmadmin2",
                email="admin2@farm.test",
                full_name="Farm Admin 2",
                password_hash=pwd,
                role="farm_admin",
                is_active=True,
                is_approved=True,
            ),
        ])
        db.add_all([
            Farm(id=1, owner_id=2, farm_name="Alpha Farm", farm_code="ALF-01", farm_type="cattle", is_active=True),
            Farm(id=2, owner_id=4, farm_name="Beta Farm", farm_code="BET-02", farm_type="cattle", is_active=True),
        ])
        db.add_all([
            Permission(role="farm_admin", module="livestock", can_view=True, can_create=True, can_edit=True, can_delete=True),
            Permission(role="farm_admin", module="health", can_view=True, can_create=True, can_edit=True, can_delete=False),
            Permission(role="farm_worker", module="livestock", can_view=True, can_create=False, can_edit=False, can_delete=False),
            Permission(role="farm_worker", module="health", can_view=True, can_create=False, can_edit=False, can_delete=False),
        ])
        db.add(
            Disease(
                id=1,
                name="Bovine Respiratory Disease",
                species_affected="cattle",
                category="bacterial",
                description="Respiratory infection",
            )
        )
        db.add_all([
            Livestock(
                id=101,
                farm_id=1,
                owner_id=2,
                animal_id="ALF-COW-001",
                name="Bessie",
                species="cattle",
                breed="Holstein",
                sex="female",
                health_status="healthy",
                risk_level="low",
                risk_score=15,
                is_active=True,
            ),
            Livestock(
                id=102,
                farm_id=2,
                owner_id=4,
                animal_id="BET-COW-002",
                name="Bella",
                species="cattle",
                breed="Angus",
                sex="female",
                health_status="healthy",
                risk_level="low",
                risk_score=10,
                is_active=True,
            ),
        ])
        db.commit()

    def override_get_db():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield {
            "client": client,
            "factory": factory,
            "upload_dir": upload_dir,
            "animals_dir": animals_dir,
            "sent_emails": sent_emails,
        }
    app.dependency_overrides.clear()
    reset_email_transport()
    Base.metadata.drop_all(engine)


def auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def get_token(client: TestClient, username: str, remember_me: bool = False) -> dict:
    resp = client.post(
        "/auth/login",
        json={"identifier": username, "password": "CorrectHorseBatteryStaple!", "remember_me": remember_me},
    )
    assert resp.status_code == 200
    return resp.json()


# ==============================================================================
# 1. REMEMBER-ME FUNCTIONALITY & LIFECYCLE
# ==============================================================================

def test_remember_me_disabled_by_default(parity_env):
    client = parity_env["client"]
    data = get_token(client, "farmadmin1", remember_me=False)
    assert data["token_type"] == "bearer"
    assert data["remember_token"] is None

    claims = decode_access_token(data["access_token"])
    duration_minutes = (claims["exp"] - claims["iat"]) / 60
    assert 29 <= duration_minutes <= 31


def test_remember_me_enabled_extends_token_and_persists_cookie_token(parity_env):
    client = parity_env["client"]
    factory = parity_env["factory"]
    data = get_token(client, "farmadmin1", remember_me=True)

    assert data["token_type"] == "bearer"
    assert data["remember_token"] is not None
    assert len(data["remember_token"]) == 64

    claims = decode_access_token(data["access_token"])
    duration_days = (claims["exp"] - claims["iat"]) / 86400
    assert 29 <= duration_days <= 31

    with factory() as db:
        user = db.get(User, 2)
        assert user.remember_token == data["remember_token"]


def test_remember_login_lifecycle_rotation_and_revocation(parity_env):
    client = parity_env["client"]
    factory = parity_env["factory"]

    # Step 1: Initial login with remember_me=True
    login_data = get_token(client, "farmadmin1", remember_me=True)
    initial_remember_token = login_data["remember_token"]
    assert initial_remember_token is not None

    # Step 2: Use remember-login to restore authentication
    restore_resp = client.post(
        "/auth/remember-login",
        json={"remember_token": initial_remember_token},
    )
    assert restore_resp.status_code == 200
    restore_data = restore_resp.json()
    new_jwt = restore_data["access_token"]
    new_remember_token = restore_data["remember_token"]

    # Verify new JWT claims (30 days)
    claims = decode_access_token(new_jwt)
    duration_days = (claims["exp"] - claims["iat"]) / 86400
    assert 29 <= duration_days <= 31
    assert claims["sub"] == "2"

    # Token rotation: new token must differ from old token
    assert new_remember_token != initial_remember_token

    # Verify DB now contains rotated token
    with factory() as db:
        user = db.get(User, 2)
        assert user.remember_token == new_remember_token

    # Replay protection: old remember token is no longer valid
    replay_resp = client.post(
        "/auth/remember-login",
        json={"remember_token": initial_remember_token},
    )
    assert replay_resp.status_code == 401
    assert "Invalid or expired" in replay_resp.json()["detail"]

    # Step 3: Logout revokes remember token
    logout_resp = client.post(
        "/auth/logout",
        headers=auth_header(new_jwt),
    )
    assert logout_resp.status_code == 200
    assert "Successfully logged out" in logout_resp.json()["message"]

    # Verify DB record has cleared remember_token
    with factory() as db:
        user = db.get(User, 2)
        assert user.remember_token is None

    # Subsequent remember-login with rotated token fails after logout
    post_logout_resp = client.post(
        "/auth/remember-login",
        json={"remember_token": new_remember_token},
    )
    assert post_logout_resp.status_code == 401


def test_remember_login_invalid_token_rejected(parity_env):
    client = parity_env["client"]
    resp = client.post(
        "/auth/remember-login",
        json={"remember_token": "a" * 64},
    )
    assert resp.status_code == 401
    assert "Invalid or expired" in resp.json()["detail"]


# ==============================================================================
# 2. EMAIL OTP DELIVERY & PASSWORD RESET LIFECYCLE
# ==============================================================================

def test_forgot_password_generic_response_for_nonexistent_email(parity_env):
    client = parity_env["client"]
    sent_emails = parity_env["sent_emails"]

    resp = client.post("/auth/forgot-password", json={"email": "nobody@nowhere.test"})
    assert resp.status_code == 200
    body = resp.json()
    assert "If this email is registered" in body["message"]
    # No OTP returned in payload
    assert "dev_otp_code" not in body
    assert "dev_reset_token" not in body
    # No email sent for non-existent user
    assert len(sent_emails) == 0


def test_forgot_password_dispatches_real_email_via_transport(parity_env):
    client = parity_env["client"]
    sent_emails = parity_env["sent_emails"]

    resp = client.post("/auth/forgot-password", json={"email": "admin1@farm.test"})
    assert resp.status_code == 200
    body = resp.json()
    assert "If this email is registered" in body["message"]
    # Verify no OTP in response body
    assert "dev_otp_code" not in body
    assert "dev_reset_token" not in body

    # Verify email delivery occurred via transport
    assert len(sent_emails) == 1
    delivered = sent_emails[0]
    assert delivered.recipient == "admin1@farm.test"
    assert "verification code is:" in delivered.body_text
    assert delivered.body_html is not None
    assert "6-digit" in delivered.body_html


def test_password_reset_otp_complete_successful_flow(parity_env):
    client = parity_env["client"]
    factory = parity_env["factory"]
    sent_emails = parity_env["sent_emails"]

    # Step 1: Request reset
    req_resp = client.post("/auth/forgot-password", json={"email": "admin1@farm.test"})
    assert req_resp.status_code == 200
    assert len(sent_emails) == 1
    delivered = sent_emails[0]

    with factory() as db:
        user = db.get(User, 2)
        otp = user.otp_code
        assert otp is not None
        assert len(otp) == 6
        assert otp.isdigit()
        # Verify the delivered email contains the actual OTP
        assert otp in delivered.body_text

    # Step 2: Verify OTP
    # Invalid OTP rejected
    bad_verify = client.post("/auth/verify-otp", json={"email": "admin1@farm.test", "otp_code": "000000"})
    assert bad_verify.status_code == 400

    # Valid OTP accepted
    good_verify = client.post("/auth/verify-otp", json={"email": "admin1@farm.test", "otp_code": otp})
    assert good_verify.status_code == 200
    verify_body = good_verify.json()
    assert verify_body["verified"] is True
    reset_token = verify_body["reset_token"]
    assert reset_token is not None

    # Step 3: Reset Password
    # Mismatch passwords rejected
    mismatch_resp = client.post(
        "/auth/reset-password",
        json={
            "email": "admin1@farm.test",
            "reset_token": reset_token,
            "new_password": "NewSecurePassword123!",
            "confirm_password": "DifferentPassword123!",
        },
    )
    assert mismatch_resp.status_code == 400
    assert "Passwords do not match" in mismatch_resp.json()["detail"]

    # Short password rejected by validation schema
    short_resp = client.post(
        "/auth/reset-password",
        json={
            "email": "admin1@farm.test",
            "reset_token": reset_token,
            "new_password": "short",
            "confirm_password": "short",
        },
    )
    assert short_resp.status_code == 422

    # Successful reset
    reset_resp = client.post(
        "/auth/reset-password",
        json={
            "email": "admin1@farm.test",
            "reset_token": reset_token,
            "new_password": "NewBrandNewPassword123!",
            "confirm_password": "NewBrandNewPassword123!",
        },
    )
    assert reset_resp.status_code == 200
    assert "successfully reset" in reset_resp.json()["message"]

    # Step 4: Verify Old Password Fails, New Password Works
    old_login = client.post(
        "/auth/login",
        json={"identifier": "farmadmin1", "password": "CorrectHorseBatteryStaple!"},
    )
    assert old_login.status_code == 401

    new_login = client.post(
        "/auth/login",
        json={"identifier": "farmadmin1", "password": "NewBrandNewPassword123!"},
    )
    assert new_login.status_code == 200

    # Step 5: Verify OTP state is cleaned up in DB
    with factory() as db:
        user = db.get(User, 2)
        assert user.otp_code is None
        assert user.reset_token is None


def test_password_reset_otp_expiry(parity_env):
    client = parity_env["client"]
    factory = parity_env["factory"]

    client.post("/auth/forgot-password", json={"email": "admin1@farm.test"})

    # Manually expire the OTP in database
    with factory() as db:
        user = db.get(User, 2)
        otp = user.otp_code
        user.otp_expires = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=5)
        db.commit()

    resp = client.post("/auth/verify-otp", json={"email": "admin1@farm.test", "otp_code": otp})
    assert resp.status_code == 400
    assert "expired" in resp.json()["detail"].lower()


def test_password_reset_otp_attempt_limits_and_lockout(parity_env):
    client = parity_env["client"]
    factory = parity_env["factory"]

    client.post("/auth/forgot-password", json={"email": "admin1@farm.test"})

    # 4 invalid attempts should return 400 with attempts countdown
    for attempt in range(1, 5):
        resp = client.post("/auth/verify-otp", json={"email": "admin1@farm.test", "otp_code": "999999"})
        assert resp.status_code == 400
        assert "attempts remaining" in resp.json()["detail"].lower()

    # 5th invalid attempt triggers lockout
    resp5 = client.post("/auth/verify-otp", json={"email": "admin1@farm.test", "otp_code": "999999"})
    assert resp5.status_code == 400
    assert "locked" in resp5.json()["detail"].lower()

    # Check DB user is locked and OTP invalidated
    with factory() as db:
        user = db.get(User, 2)
        assert user.otp_code is None
        assert user.locked_until is not None
        assert user.locked_until > datetime.now(timezone.utc).replace(tzinfo=None)


# ==============================================================================
# 3. RUNTIME PERMISSIONS MANAGEMENT & AUDIT LOGGING
# ==============================================================================

def test_permissions_editor_security_boundaries(parity_env):
    client = parity_env["client"]

    # Anonymous denied
    anon_resp = client.put("/auth/permissions", json={"permissions": []})
    assert anon_resp.status_code == 401

    # Worker denied
    worker_token = get_token(client, "worker1")["access_token"]
    worker_resp = client.put(
        "/auth/permissions",
        headers=auth_header(worker_token),
        json={"permissions": [{"role": "farm_worker", "module": "health", "can_view": True}]},
    )
    assert worker_resp.status_code == 403

    # Farm admin denied
    farmadmin_token = get_token(client, "farmadmin1")["access_token"]
    farmadmin_resp = client.put(
        "/auth/permissions",
        headers=auth_header(farmadmin_token),
        json={"permissions": [{"role": "farm_worker", "module": "health", "can_view": True}]},
    )
    assert farmadmin_resp.status_code == 403


def test_permissions_editor_validation_and_audit_logging(parity_env):
    client = parity_env["client"]
    factory = parity_env["factory"]
    admin_token = get_token(client, "superadmin")["access_token"]

    # Invalid role rejected
    bad_role_resp = client.put(
        "/auth/permissions",
        headers=auth_header(admin_token),
        json={"permissions": [{"role": "hacker_role", "module": "health"}]},
    )
    assert bad_role_resp.status_code == 422

    # Invalid module rejected
    bad_module_resp = client.put(
        "/auth/permissions",
        headers=auth_header(admin_token),
        json={"permissions": [{"role": "farm_worker", "module": "secret_vault"}]},
    )
    assert bad_module_resp.status_code == 422

    # Valid update
    update_payload = {
        "permissions": [
            {
                "role": "farm_worker",
                "module": "livestock",
                "can_view": True,
                "can_create": True,
                "can_edit": False,
                "can_delete": False,
            }
        ]
    }
    update_resp = client.put(
        "/auth/permissions",
        headers=auth_header(admin_token),
        json=update_payload,
    )
    assert update_resp.status_code == 200
    data = update_resp.json()
    assert isinstance(data, list)
    worker_perm = next(p for p in data if p["role"] == "farm_worker" and p["module"] == "livestock")
    assert worker_perm["can_create"] is True

    # Confirm in DB
    with factory() as db:
        perm = db.query(Permission).filter_by(role="farm_worker", module="livestock").one()
        assert perm.can_create is True

        # Verify ActivityLog audit entry
        logs = db.query(ActivityLog).filter_by(entity_type="permission").all()
        assert len(logs) >= 1
        log = logs[-1]
        assert log.user_id == 1  # Super Admin ID
        assert "update_permission:farm_worker:livestock" in log.action
        assert log.entity_id == perm.id
        assert log.new_values is not None
        assert log.new_values.get("can_create") is True
        # Verify no secrets in logs
        log_str = json.dumps(log.new_values)
        assert "password" not in log_str
        assert "secret" not in log_str


# ==============================================================================
# 4. ML DISEASE PREDICTION COMPATIBILITY LOGGING
# ==============================================================================

def test_ml_health_risk_prediction_persistence_and_query(parity_env):
    client = parity_env["client"]
    factory = parity_env["factory"]
    admin_token = get_token(client, "farmadmin1")["access_token"]
    metadata = json.loads(METADATA_FILE.read_text(encoding="utf-8"))
    features = {name: 0.0 for name in metadata["feature_columns"]}

    # Non-persisted prediction
    predict_resp1 = client.post(
        "/ml/health-risk/predict",
        headers=auth_header(admin_token),
        json={
            "features": features,
            "persist_prediction": False,
        },
    )
    assert predict_resp1.status_code == 200
    assert predict_resp1.json()["disease_prediction_id"] is None

    with factory() as db:
        assert db.query(DiseasePrediction).count() == 0

    # Persisted prediction for animal 101
    predict_resp2 = client.post(
        "/ml/health-risk/predict",
        headers=auth_header(admin_token),
        json={
            "features": features,
            "livestock_id": 101,
            "disease_id": 1,
            "persist_prediction": True,
        },
    )
    assert predict_resp2.status_code == 200
    pred_id = predict_resp2.json()["disease_prediction_id"]
    assert pred_id is not None

    with factory() as db:
        rec = db.get(DiseasePrediction, pred_id)
        assert rec is not None
        assert rec.livestock_id == 101
        assert rec.disease_id == 1
        assert rec.risk_level in {"low", "medium", "high"}

    # Query predictions: farm admin 1 sees their farm's animal
    query_resp1 = client.get(
        "/ml/disease-predictions?livestock_id=101",
        headers=auth_header(admin_token),
    )
    assert query_resp1.status_code == 200
    preds = query_resp1.json()
    assert len(preds) == 1
    assert preds[0]["id"] == pred_id

    # Farm isolation: farm admin 2 on Farm 2 cannot see animal 101's predictions
    admin2_token = get_token(client, "farmadmin2")["access_token"]
    query_resp2 = client.get(
        "/ml/disease-predictions?livestock_id=101",
        headers=auth_header(admin2_token),
    )
    assert query_resp2.status_code == 200
    assert query_resp2.json() == []


# ==============================================================================
# 5. SECURE ANIMAL PHOTO ACCESS & ORPHAN LIFECYCLE
# ==============================================================================

def test_photo_upload_security_and_storage(parity_env):
    client = parity_env["client"]
    factory = parity_env["factory"]
    admin1_token = get_token(client, "farmadmin1")["access_token"]
    worker_token = get_token(client, "worker1")["access_token"]
    admin2_token = get_token(client, "farmadmin2")["access_token"]

    # Anonymous denied
    anon_resp = client.post(
        "/livestock/101/photo",
        files={"file": ("cow.png", b"\x89PNG\r\n\x1a\nfakeimagecontent", "image/png")},
    )
    assert anon_resp.status_code == 401

    # Worker without edit permission denied
    worker_resp = client.post(
        "/livestock/101/photo",
        headers=auth_header(worker_token),
        files={"file": ("cow.png", b"\x89PNG\r\n\x1a\nfakeimagecontent", "image/png")},
    )
    assert worker_resp.status_code == 403

    # Disallowed extension rejected
    bad_ext_resp = client.post(
        "/livestock/101/photo",
        headers=auth_header(admin1_token),
        files={"file": ("exploit.php", b"<?php echo 'bad'; ?>", "application/x-php")},
    )
    assert bad_ext_resp.status_code == 400
    assert "Invalid image extension" in bad_ext_resp.json()["detail"]

    # Spoofed magic bytes rejected (PNG extension with plaintext content)
    spoof_resp = client.post(
        "/livestock/101/photo",
        headers=auth_header(admin1_token),
        files={"file": ("cow.png", b"NOT_A_REAL_PNG_HEADER", "image/png")},
    )
    assert spoof_resp.status_code == 400
    assert "PNG image format" in spoof_resp.json()["detail"]

    # Cross-farm isolation: Admin 2 cannot upload photo for animal 101 on Farm 1
    cross_resp = client.post(
        "/livestock/101/photo",
        headers=auth_header(admin2_token),
        files={"file": ("cow.png", b"\x89PNG\r\n\x1a\nvalidpngdata", "image/png")},
    )
    assert cross_resp.status_code == 404

    # Valid PNG upload succeeds
    valid_png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x00" * 64
    success_resp = client.post(
        "/livestock/101/photo",
        headers=auth_header(admin1_token),
        files={"file": ("bessie.png", valid_png_bytes, "image/png")},
    )
    assert success_resp.status_code == 200
    upload_data = success_resp.json()
    assert upload_data["livestock_id"] == 101
    assert upload_data["filename"].startswith("animal_101_")
    assert upload_data["filename"].endswith(".png")
    assert upload_data["photo_url"] == "/livestock/101/photo"
    assert upload_data["size_bytes"] == len(valid_png_bytes)

    # Verify DB record updated
    with factory() as db:
        animal = db.get(Livestock, 101)
        assert animal.photo == f"uploads/animals/{upload_data['filename']}"

    # Verify physical file written to disk
    uploaded_file_path = parity_env["animals_dir"] / upload_data["filename"]
    assert uploaded_file_path.exists()
    assert uploaded_file_path.read_bytes() == valid_png_bytes


def test_authenticated_photo_retrieval_and_tenant_isolation(parity_env):
    client = parity_env["client"]
    factory = parity_env["factory"]
    admin1_token = get_token(client, "farmadmin1")["access_token"]
    worker1_token = get_token(client, "worker1")["access_token"]
    admin2_token = get_token(client, "farmadmin2")["access_token"]

    # Upload photo for animal 101
    valid_png_bytes = b"\x89PNG\r\n\x1a\n" + b"\x12\x34\x56\x78"
    upload_resp = client.post(
        "/livestock/101/photo",
        headers=auth_header(admin1_token),
        files={"file": ("bessie.png", valid_png_bytes, "image/png")},
    )
    assert upload_resp.status_code == 200

    # 1. Unauthenticated request to /livestock/101/photo rejected with 401
    anon_resp = client.get("/livestock/101/photo")
    assert anon_resp.status_code == 401

    # 2. Authenticated retrieval by same-farm admin succeeds
    get_resp1 = client.get("/livestock/101/photo", headers=auth_header(admin1_token))
    assert get_resp1.status_code == 200
    assert get_resp1.headers["content-type"].startswith("image/png")
    assert get_resp1.content == valid_png_bytes

    # 3. Authenticated retrieval by same-farm worker (who has can_view) succeeds
    get_resp2 = client.get("/livestock/101/photo", headers=auth_header(worker1_token))
    assert get_resp2.status_code == 200
    assert get_resp2.content == valid_png_bytes

    # 4. Cross-farm access: Admin 2 on Farm 2 cannot access animal 101's photo (returns 404)
    cross_resp = client.get("/livestock/101/photo", headers=auth_header(admin2_token))
    assert cross_resp.status_code == 404

    # 5. Animal without photo returns 404
    no_photo_resp = client.get("/livestock/102/photo", headers=auth_header(admin2_token))
    assert no_photo_resp.status_code == 404
    assert "attached photo" in no_photo_resp.json()["detail"].lower()


def test_photo_replacement_and_orphan_cleanup(parity_env):
    client = parity_env["client"]
    animals_dir = parity_env["animals_dir"]
    admin1_token = get_token(client, "farmadmin1")["access_token"]

    # Upload first photo
    first_bytes = b"\x89PNG\r\n\x1a\n" + b"FIRST_PHOTO_BYTES"
    first_resp = client.post(
        "/livestock/101/photo",
        headers=auth_header(admin1_token),
        files={"file": ("first.png", first_bytes, "image/png")},
    )
    assert first_resp.status_code == 200
    first_filename = first_resp.json()["filename"]
    first_file_path = animals_dir / first_filename
    assert first_file_path.exists()

    # Upload replacement photo
    second_bytes = b"\x89PNG\r\n\x1a\n" + b"SECOND_PHOTO_BYTES"
    second_resp = client.post(
        "/livestock/101/photo",
        headers=auth_header(admin1_token),
        files={"file": ("second.png", second_bytes, "image/png")},
    )
    assert second_resp.status_code == 200
    second_filename = second_resp.json()["filename"]
    second_file_path = animals_dir / second_filename

    # Old photo was safely unlinked from disk
    assert not first_file_path.exists()
    # New photo is present on disk
    assert second_file_path.exists()
    assert second_file_path.read_bytes() == second_bytes


def test_photo_rollback_cleanup_on_db_failure(parity_env):
    client = parity_env["client"]
    animals_dir = parity_env["animals_dir"]
    admin1_token = get_token(client, "farmadmin1")["access_token"]

    # Simulate DB failure during commit
    with patch("sqlalchemy.orm.Session.commit", side_effect=RuntimeError("Simulated DB failure")):
        valid_png_bytes = b"\x89PNG\r\n\x1a\n" + b"WILL_BE_ROLLED_BACK"
        try:
            client.post(
                "/livestock/101/photo",
                headers=auth_header(admin1_token),
                files={"file": ("fail.png", valid_png_bytes, "image/png")},
            )
        except RuntimeError:
            pass

    # Ensure no orphan files remain in animals_dir
    files_in_dir = list(animals_dir.glob("*"))
    assert len(files_in_dir) == 0


def test_unmapped_endpoints_return_not_found(parity_env):
    """
    Verification:
    Direct requests to unmapped or decommissioned endpoints are not intercepted or served,
    returning standard 404 Not Found.
    """
    client = parity_env["client"]

    assert client.get("/index.php", follow_redirects=False).status_code == 404
    assert client.get("/profile.php?id=101", follow_redirects=False).status_code == 404
    assert client.get("/register.php", follow_redirects=False).status_code == 404
    assert client.get("/ml_predict.php", follow_redirects=False).status_code == 404

