"""Frontend & Super Admin Control Center Integration Tests.

Validates:
1. Static SPA delivery and hygiene: absence of demo/hardcoded credentials in index.html.
2. Production authentication UI elements: telemetry canvas, forgot-password modal, theme selectors.
3. Super Admin Control Center backend endpoints (/auth/system-status, /auth/audit-logs, /auth/users).
4. Command Center and Animal Timeline endpoint integration.
5. Super Admin bootstrap idempotency and password encryption.
"""

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.security import create_access_token, hash_password
from app.database.base import Base
from app.database.models import Farm, Livestock, Permission, User
from app.database.session import get_db
from app.main import app
from app.services.auth import bootstrap_super_admin


@pytest.fixture()
def client_and_db():
    """Create in-memory SQLite test database and overridden client."""
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    with factory() as db:
        admin = User(
            id=1,
            full_name="Super Admin",
            username="test_super_admin_18c",
            email="test_super_admin_18c@farm.test",
            password_hash=hash_password("SuperSecret123!"),
            role="super_admin",
            is_active=True,
            is_approved=True,
        )
        worker = User(
            id=2,
            full_name="Farm Worker",
            username="test_worker_18c",
            email="test_worker_18c@farm.test",
            password_hash=hash_password("WorkerSecret123!"),
            role="farm_worker",
            is_active=True,
            is_approved=True,
        )
        db.add_all([admin, worker])
        db.commit()

    def override_get_db():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client, factory
    app.dependency_overrides.clear()


def test_frontend_spa_served(client_and_db) -> None:
    """Verify that FastAPI mounts and serves the frontend single page app at /ui/."""
    client, _ = client_and_db
    response = client.get("/ui/")
    assert response.status_code == 200
    assert "SmartLivestock" in response.text
    assert "<!DOCTYPE html>" in response.text


def test_frontend_demo_credentials_removed(client_and_db) -> None:
    """Verify that index.html contains ZERO prefilled credentials or student demo buttons."""
    client, _ = client_and_db
    response = client.get("/ui/index.html")
    assert response.status_code == 200
    html = response.text

    # Must NOT have prefilled demo password
    assert 'value="AdminPass123!"' not in html
    # Must NOT have quick-fill role pill buttons
    assert 'class="demo-role-btn"' not in html
    assert "Quick Fill Role Credentials" not in html

    # MUST contain production UI controls
    assert 'id="login-modal"' in html
    assert 'id="btn-toggle-pw"' in html
    assert 'id="login-remember"' in html
    assert 'id="forgot-modal"' in html
    assert 'id="telemetry-canvas"' in html
    assert 'id="theme-selector"' in html


def test_frontend_navigation_structure(client_and_db) -> None:
    """Verify that index.html contains all 10 navigation items."""
    client, _ = client_and_db
    response = client.get("/ui/index.html")
    assert response.status_code == 200
    html = response.text

    expected_tabs = [
        'data-tab="command_center"',
        'data-tab="dashboard"',
        'data-tab="animal_timeline"',
        'data-tab="ingestion"',
        'data-tab="features"',
        'data-tab="prediction"',
        'data-tab="alerts"',
        'data-tab="livestock"',
        'data-tab="model_intelligence"',
        'data-tab="control_center"',
    ]
    for tab in expected_tabs:
        assert tab in html, f"Expected tab {tab} not found in index.html"


def test_css_theme_tokens_present(client_and_db) -> None:
    """Verify styles.css includes theme tokens for light, dark, blue, and green themes."""
    client, _ = client_and_db
    response = client.get("/ui/css/styles.css")
    assert response.status_code == 200
    css = response.text

    assert '[data-theme="dark"]' in css
    assert '[data-theme="light"]' in css
    assert '[data-theme="blue"]' in css
    assert '[data-theme="green"]' in css
    assert ".telemetry-canvas" in css
    assert ".modal-overlay" in css


def test_js_modules_served(client_and_db) -> None:
    """Verify all JS modules are accessible via HTTP."""
    client, _ = client_and_db
    modules = [
        "/ui/js/app.js",
        "/ui/js/api.js",
        "/ui/js/auth.js",
        "/ui/js/config.js",
        "/ui/js/components/command_center.js",
        "/ui/js/components/control_center.js",
        "/ui/js/components/animal_timeline.js",
        "/ui/js/components/model_transparency.js",
    ]
    for mod in modules:
        res = client.get(mod)
        assert res.status_code == 200, f"Module {mod} returned {res.status_code}"


def test_control_center_endpoints_rbac(client_and_db) -> None:
    """Verify that Control Center endpoints are protected and only accessible to super_admin."""
    client, _ = client_and_db
    super_admin_token = create_access_token("1", "super_admin")
    worker_token = create_access_token("2", "farm_worker")

    # 1. Unauthenticated should fail 401
    res = client.get("/auth/system-status")
    assert res.status_code == 401

    res = client.get("/auth/audit-logs")
    assert res.status_code == 401

    res = client.get("/auth/users")
    assert res.status_code == 401

    # 2. Worker should fail 403 Forbidden
    headers_worker = {"Authorization": f"Bearer {worker_token}"}
    res = client.get("/auth/system-status", headers=headers_worker)
    assert res.status_code == 403

    res = client.get("/auth/audit-logs", headers=headers_worker)
    assert res.status_code == 403

    res = client.get("/auth/users", headers=headers_worker)
    assert res.status_code == 403

    # 3. Super Admin should succeed 200
    headers_admin = {"Authorization": f"Bearer {super_admin_token}"}
    res = client.get("/auth/system-status", headers=headers_admin)
    assert res.status_code == 200
    data = res.json()
    assert data["status"] == "healthy"
    assert "health_risk_model_version" in data
    assert "total_users" in data

    res = client.get("/auth/audit-logs?limit=5", headers=headers_admin)
    assert res.status_code == 200
    assert isinstance(res.json(), list)

    res = client.get("/auth/users?limit=5", headers=headers_admin)
    assert res.status_code == 200
    assert isinstance(res.json(), list)


def test_command_center_and_timeline_routes(client_and_db) -> None:
    """Verify backend routes for Feature #1 and Feature #2."""
    client, _ = client_and_db
    super_admin_token = create_access_token("1", "super_admin")
    headers = {"Authorization": f"Bearer {super_admin_token}"}

    # Command Center summary
    res = client.get("/monitoring/command-center", headers=headers)
    assert res.status_code == 200
    data = res.json()
    assert "total_animals" in data
    assert "active_alerts_count" in data
    assert "prediction_distribution" in data

    # Animal Timeline
    res = client.get("/animals/1/timeline", headers=headers)
    assert res.status_code in (200, 404)


def test_bootstrap_super_admin_service(client_and_db) -> None:
    """Verify bootstrap_super_admin utility creates/updates the user securely."""
    _, factory = client_and_db
    settings = get_settings()
    orig_email = settings.super_admin_email
    orig_pwd = settings.super_admin_password

    try:
        settings.super_admin_email = "bootstrap_test_admin@farm.test"
        settings.super_admin_password = "TemporaryBootstrapPass123!"

        with factory() as db:
            user = bootstrap_super_admin(db)
            assert user is not None
            assert user.role == "super_admin"
            assert user.email == "bootstrap_test_admin@farm.test"
            assert user.password_hash != "TemporaryBootstrapPass123!"

            user2 = bootstrap_super_admin(db)
            assert user2 is not None
            assert user2.id == user.id
    finally:
        settings.super_admin_email = orig_email
        settings.super_admin_password = orig_pwd
