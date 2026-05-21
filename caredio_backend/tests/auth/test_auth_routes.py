import os
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

os.environ.setdefault("APP_ENV", "dev")
os.environ.setdefault("LOG_FORMAT", "dev")
os.environ.setdefault("DB_HOST", "localhost")
os.environ.setdefault("DB_PORT", "5432")
os.environ.setdefault("DB_USER", "test")
os.environ.setdefault("DB_PASSWORD", "test")
os.environ.setdefault("APP_DB_NAME", "test")
os.environ.setdefault("AUDIT_DB_NAME", "test")
os.environ.setdefault("REDIS_HOST", "localhost")
os.environ.setdefault("REDIS_PORT", "6379")
os.environ.setdefault("ECG_SEGMENT_DIR", "test")
os.environ.setdefault("ECG_PREPROCESS_DIR", "test")
os.environ.setdefault("ECG_MERGE_DIR", "test")
os.environ.setdefault("KEYCLOAK_ISSUER_URL", "http://127.0.0.1:8080/realms/oceansbio")
os.environ.setdefault(
    "KEYCLOAK_JWKS_URL",
    "http://127.0.0.1:8080/realms/oceansbio/protocol/openid-connect/certs",
)
os.environ.setdefault("KEYCLOAK_AUDIENCE", "oceansbio-backend")
os.environ.setdefault("KEYCLOAK_WINDOWS_CLIENT_ID", "oceansbio-windows")
os.environ.setdefault("KEYCLOAK_ANDROID_CLIENT_ID", "oceansbio-android")

from fastapi.testclient import TestClient

from fast_api.api.dependencies import get_current_user
from fast_api.api.v1 import auth as auth_routes
from fast_api.main import app
from packages.core.auth_user import AuthUser
from packages.db.session import get_db


@pytest.fixture
def client():
    app.dependency_overrides.clear()

    def _db_override():
        from unittest.mock import MagicMock

        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = MagicMock(
            id=1,
            doctor_id=None,
        )
        yield db

    app.dependency_overrides[get_db] = _db_override
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def auth_user(role: str) -> AuthUser:
    return auth_user_with_roles([role])


def auth_user_with_roles(roles: list[str]) -> AuthUser:
    primary_role = roles[0]
    return AuthUser(
        sub=f"{primary_role}-sub",
        username=f"{primary_role}_test",
        email=f"{primary_role}_test@example.com",
        roles=roles,
        client_id="oceansbio-windows",
    )


def override_current_user(user: AuthUser) -> None:
    async def _override() -> AuthUser:
        return user

    app.dependency_overrides[get_current_user] = _override


def test_me_without_authorization_header_returns_401(client):
    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401


def test_doctor_can_access_me(client):
    override_current_user(auth_user("doctor"))

    response = client.get("/api/v1/auth/me")

    assert response.status_code == 200
    assert response.json()["username"] == "doctor_test"


def test_doctor_can_access_doctor_only(client):
    override_current_user(auth_user("doctor"))

    response = client.get("/api/v1/auth/doctor-only")

    assert response.status_code == 200


def test_doctor_cannot_access_patient_only(client):
    override_current_user(auth_user("doctor"))

    response = client.get("/api/v1/auth/patient-only")

    assert response.status_code == 403


def test_patient_can_access_me(client):
    override_current_user(auth_user("patient"))

    response = client.get("/api/v1/auth/me")

    assert response.status_code == 200
    assert response.json()["username"] == "patient_test"


def test_patient_can_access_patient_only(client):
    override_current_user(auth_user("patient"))

    response = client.get("/api/v1/auth/patient-only")

    assert response.status_code == 200


def test_patient_cannot_access_doctor_only(client):
    override_current_user(auth_user("patient"))

    response = client.get("/api/v1/auth/doctor-only")

    assert response.status_code == 403


def test_me_syncs_doctor_profile_before_patient_profile_for_dual_role(client, monkeypatch):
    calls = []

    async def fake_doctor_sync(current_user, db):
        calls.append("doctor")
        return current_user

    async def fake_patient_sync(current_user, db):
        calls.append("patient")
        return current_user

    monkeypatch.setattr(auth_routes, "ensure_doctor_profile", fake_doctor_sync)
    monkeypatch.setattr(auth_routes, "ensure_patient_profile", fake_patient_sync)
    override_current_user(auth_user_with_roles(["doctor", "patient"]))

    response = client.get("/api/v1/auth/me")

    assert response.status_code == 200
    assert calls == ["doctor"]


def test_me_does_not_sync_profile_for_pending_doctor_only(client, monkeypatch):
    calls = []

    async def fake_doctor_sync(current_user, db):
        calls.append("doctor")
        return current_user

    async def fake_patient_sync(current_user, db):
        calls.append("patient")
        return current_user

    monkeypatch.setattr(auth_routes, "ensure_doctor_profile", fake_doctor_sync)
    monkeypatch.setattr(auth_routes, "ensure_patient_profile", fake_patient_sync)
    override_current_user(auth_user_with_roles(["pending_doctor"]))

    response = client.get("/api/v1/auth/me")

    assert response.status_code == 200
    assert calls == []
