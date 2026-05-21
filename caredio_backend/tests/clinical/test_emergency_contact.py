import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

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
os.environ.setdefault("AWS_ACCESS_KEY_ID", "test")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "test")
os.environ.setdefault("S3_BUCKET_NAME", "test")
os.environ.setdefault("KEYCLOAK_ISSUER_URL", "http://127.0.0.1:8080/realms/oceansbio")
os.environ.setdefault(
    "KEYCLOAK_JWKS_URL",
    "http://127.0.0.1:8080/realms/oceansbio/protocol/openid-connect/certs",
)
os.environ.setdefault("KEYCLOAK_AUDIENCE", "oceansbio-backend")
os.environ.setdefault("KEYCLOAK_WINDOWS_CLIENT_ID", "oceansbio-windows")
os.environ.setdefault("KEYCLOAK_ANDROID_CLIENT_ID", "oceansbio-android")

from fastapi.testclient import TestClient

from fast_api.api.dependencies import require_patient
from fast_api.main import app
from packages.core.auth_user import AuthUser
from packages.core.config import settings
from packages.db.session import get_db

_CRUD_MODULE = "fast_api.api.v1.endpoints.clinical.emergency_contact"
_API_PATH = "/api/v1/emergency-contacts"
_NOW = datetime(2026, 5, 12, 1, 2, 3, tzinfo=timezone.utc)

_PATIENT_AUTH_USER = AuthUser(
    sub="patient-keycloak-uuid",
    username="patient_test",
    email="patient@example.com",
    roles=["patient"],
    client_id="oceansbio-windows",
)


def _patient_override():
    async def _override() -> AuthUser:
        return _PATIENT_AUTH_USER

    return _override


def _mock_db():
    def _override():
        yield MagicMock()

    return _override


def _make_patient(patient_id: int = 5) -> SimpleNamespace:
    return SimpleNamespace(id=patient_id, keycloak_id=_PATIENT_AUTH_USER.sub)


def _make_contact(contact_id: int = 1, patient_id: int = 5) -> SimpleNamespace:
    return SimpleNamespace(
        id=contact_id,
        patient_id=patient_id,
        contact_name="Guardian",
        phone_number="010-1234-5678",
        relationship="mother",
        created_at=_NOW,
        updated_at=None,
        deleted_at=None,
    )


def _make_sms_message(sms_message_id: int = 10) -> SimpleNamespace:
    return SimpleNamespace(id=sms_message_id)


def _set_overrides():
    app.dependency_overrides[require_patient] = _patient_override()
    app.dependency_overrides[get_db] = _mock_db()


def _clear_overrides():
    app.dependency_overrides.clear()


def test_create_emergency_contact_uses_current_patient():
    contact = _make_contact()
    body = {
        "contact_name": "Guardian",
        "phone_number": "010-1234-5678",
        "relationship": "mother",
    }
    _set_overrides()

    with (
        patch(f"{_CRUD_MODULE}.get_patient_by_keycloak_id", return_value=_make_patient()),
        patch(f"{_CRUD_MODULE}.create_emergency_contact", return_value=contact) as mock_create,
        TestClient(app) as client,
    ):
        response = client.post(_API_PATH, json=body)

    _clear_overrides()

    assert response.status_code == 201
    assert response.json()["data"]["phone_number"] == "010-1234-5678"
    assert mock_create.call_args.kwargs["patient_id"] == 5
    assert mock_create.call_args.kwargs["contact_name"] == "Guardian"


def test_list_emergency_contacts_returns_current_patient_contacts():
    _set_overrides()

    with (
        patch(f"{_CRUD_MODULE}.get_patient_by_keycloak_id", return_value=_make_patient()),
        patch(f"{_CRUD_MODULE}.list_emergency_contacts", return_value=[_make_contact()]) as mock_list,
        TestClient(app) as client,
    ):
        response = client.get(_API_PATH)

    _clear_overrides()

    assert response.status_code == 200
    assert response.json()["data"]["items"][0]["contact_name"] == "Guardian"
    assert mock_list.call_args.kwargs["patient_id"] == 5


def test_update_emergency_contact_checks_ownership_and_updates_fields():
    contact = _make_contact()

    def _update(_db, obj, **kwargs):
        for key, value in kwargs.items():
            setattr(obj, key, value)
        obj.updated_at = _NOW
        return obj

    _set_overrides()

    with (
        patch(f"{_CRUD_MODULE}.get_patient_by_keycloak_id", return_value=_make_patient()),
        patch(f"{_CRUD_MODULE}.get_emergency_contact", return_value=contact),
        patch(f"{_CRUD_MODULE}.update_emergency_contact", side_effect=_update) as mock_update,
        TestClient(app) as client,
    ):
        response = client.patch(f"{_API_PATH}/1", json={"relationship": "father"})

    _clear_overrides()

    assert response.status_code == 200
    assert response.json()["data"]["relationship"] == "father"
    assert mock_update.call_args.kwargs == {"relationship": "father"}


def test_delete_emergency_contact_soft_deletes_owned_contact():
    contact = _make_contact()

    def _delete(_db, obj):
        obj.deleted_at = _NOW
        return obj

    _set_overrides()

    with (
        patch(f"{_CRUD_MODULE}.get_patient_by_keycloak_id", return_value=_make_patient()),
        patch(f"{_CRUD_MODULE}.get_emergency_contact", return_value=contact),
        patch(f"{_CRUD_MODULE}.soft_delete_emergency_contact", side_effect=_delete) as mock_delete,
        TestClient(app) as client,
    ):
        response = client.delete(f"{_API_PATH}/1")

    _clear_overrides()

    assert response.status_code == 200
    assert response.json()["data"]["id"] == "1"
    assert response.json()["data"]["deleted_at"] == "2026-05-12T01:02:03Z"
    mock_delete.assert_called_once()


def test_update_emergency_contact_rejects_other_patient_contact():
    _set_overrides()

    with (
        patch(f"{_CRUD_MODULE}.get_patient_by_keycloak_id", return_value=_make_patient(patient_id=5)),
        patch(f"{_CRUD_MODULE}.get_emergency_contact", return_value=_make_contact(patient_id=9)),
        TestClient(app) as client,
    ):
        response = client.patch(f"{_API_PATH}/1", json={"relationship": "father"})

    _clear_overrides()

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "FORBIDDEN"


def test_notify_contacts_queues_sms_with_alert_location_link():
    contacts = [_make_contact(contact_id=1), _make_contact(contact_id=2)]
    sms_messages = [_make_sms_message(10), _make_sms_message(11)]
    async_result = SimpleNamespace(id="celery-task-id")
    body = {
        "message": "응급 상황입니다.",
        "latitude": 37.5665,
        "longitude": 126.978,
        "occurred_at": "2026-05-12T01:02:03+09:00",
    }
    _set_overrides()

    with (
        patch.object(settings, "SMS_ENABLED", True),
        patch.object(settings, "ALERT_PAGE_BASE_URL", "https://alerts.example.com"),
        patch(f"{_CRUD_MODULE}.get_patient_by_keycloak_id", return_value=_make_patient()),
        patch(f"{_CRUD_MODULE}.list_emergency_contacts", return_value=contacts),
        patch(f"{_CRUD_MODULE}.create_sms_message", side_effect=sms_messages) as mock_create_sms,
        patch(f"{_CRUD_MODULE}.set_sms_message_task_id") as mock_set_task_id,
        patch(f"{_CRUD_MODULE}.send_sms_task.apply_async", return_value=async_result) as mock_apply_async,
        TestClient(app) as client,
    ):
        response = client.post(f"{_API_PATH}/notify", json=body)

    _clear_overrides()

    assert response.status_code == 202
    data = response.json()["data"]
    assert data["queued_count"] == 2
    assert data["sms_message_ids"] == [10, 11]
    assert data["alert_page_url"].startswith("https://alerts.example.com?")
    assert "lat=37.566500" in data["alert_page_url"]
    assert "lng=126.978000" in data["alert_page_url"]
    assert "time=2026-05-11T16%3A02%3A03Z" in data["alert_page_url"]

    assert mock_create_sms.call_count == 2
    first_sms_kwargs = mock_create_sms.call_args_list[0].kwargs
    assert first_sms_kwargs["patient_id"] == 5
    assert first_sms_kwargs["emergency_contact_id"] == 1
    assert first_sms_kwargs["latitude"] == 37.5665
    assert first_sms_kwargs["longitude"] == 126.978
    assert first_sms_kwargs["message"].startswith("응급 상황입니다.")
    assert data["alert_page_url"] in first_sms_kwargs["message"]

    first_task_kwargs = mock_apply_async.call_args_list[0].kwargs["kwargs"]
    assert first_task_kwargs["sms_message_id"] == 10
    assert first_task_kwargs["metadata"]["sms_message_id"] == 10
    assert data["alert_page_url"] in first_task_kwargs["text"]
    assert mock_set_task_id.call_args_list[0].args[1:] == (10, "celery-task-id")
    assert mock_set_task_id.call_args_list[1].args[1:] == (11, "celery-task-id")


def test_notify_contacts_rejects_blank_alert_page_base_url():
    body = {
        "message": "Emergency alert",
        "latitude": 37.5665,
        "longitude": 126.978,
        "occurred_at": "2026-05-12T01:02:03+09:00",
    }
    _set_overrides()

    with (
        patch.object(settings, "SMS_ENABLED", True),
        patch.object(settings, "ALERT_PAGE_BASE_URL", ""),
        patch(f"{_CRUD_MODULE}.get_patient_by_keycloak_id", return_value=_make_patient()),
        patch(f"{_CRUD_MODULE}.list_emergency_contacts", return_value=[_make_contact()]),
        patch(f"{_CRUD_MODULE}.send_sms_task.apply_async") as mock_apply_async,
        TestClient(app) as client,
    ):
        response = client.post(f"{_API_PATH}/notify", json=body)

    _clear_overrides()

    assert response.status_code == 503
    assert response.json()["detail"]["code"] == "ALERT_PAGE_BASE_URL_NOT_CONFIGURED"
    mock_apply_async.assert_not_called()
