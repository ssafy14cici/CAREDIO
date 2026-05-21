import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import ANY, MagicMock, patch

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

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

from fast_api.api.dependencies import get_current_user, require_doctor
from fast_api.main import app
from packages.core.auth_user import AuthUser
from packages.db.crud.assignments import patient_assignment as assignment_crud
from packages.db.models.user import Doctor, Patient
from packages.db.session import Base
from packages.db.session import get_db

_CRUD_MODULE = "fast_api.api.v1.endpoints.assignments.patient_assignment"
_API_PATH = "/api/v1/assignments"

_ASSIGNED_AT = datetime(2026, 4, 26, 9, 0, 0, tzinfo=timezone.utc)

_DOCTOR_AUTH_USER = AuthUser(
    sub="doctor-keycloak-uuid",
    username="doctor_test",
    email="doctor_test@example.com",
    roles=["doctor"],
    client_id="oceansbio-windows",
)


def _doctor_override():
    async def _override() -> AuthUser:
        return _DOCTOR_AUTH_USER
    return _override


def _mock_db():
    def _override():
        yield MagicMock()
    return _override


@pytest.fixture
def assignment_db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(
        bind=engine,
        tables=[
            Doctor.__table__,
            Patient.__table__,
        ],
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


def _make_doctor(doctor_id: int = 3, name: str = "doctor-name") -> MagicMock:
    d = MagicMock()
    d.id = doctor_id
    d.name = name
    d.keycloak_id = _DOCTOR_AUTH_USER.sub
    return d


def _make_patient(
    patient_id: int = 12,
    name: str = "patient-name",
    doctor_id=None,
    updated_at: datetime = _ASSIGNED_AT,
) -> MagicMock:
    p = MagicMock()
    p.id = patient_id
    p.name = name
    p.doctor_id = doctor_id
    p.updated_at = updated_at
    return p


def _make_list_patient(
    patient_id: int = 12,
    name: str = "patient-name",
    created_at: datetime = _ASSIGNED_AT,
) -> MagicMock:
    p = MagicMock()
    p.id = patient_id
    p.name = name
    p.created_at = created_at
    return p




def test_assign_patient_returns_201_with_full_body():
    doctor = _make_doctor()
    patient = _make_patient(doctor_id=None)
    assigned = _make_patient(doctor_id=doctor.id)

    app.dependency_overrides[require_doctor] = _doctor_override()
    app.dependency_overrides[get_db] = _mock_db()

    with (
        patch(f"{_CRUD_MODULE}.get_doctor_by_keycloak_id", return_value=doctor),
        patch(f"{_CRUD_MODULE}.get_patient", return_value=patient),
        patch(f"{_CRUD_MODULE}.assign_patient_to_doctor", return_value=(assigned, _ASSIGNED_AT)),
        TestClient(app) as client,
    ):
        response = client.post(_API_PATH, json={"patient_id": 12})

    app.dependency_overrides.clear()

    assert response.status_code == 201

    body = response.json()
    assert body["status"] == "success"
    assert body["message"] == "환자 배정 완료"

    data = body["data"]
    assert data["patient_id"] == assigned.id
    assert data["patient_name"] == assigned.name
    assert data["doctor_id"] == doctor.id
    assert data["doctor_name"] == doctor.name
    assert "assigned_at" in data




def test_assign_patient_returns_404_when_doctor_not_found():
    app.dependency_overrides[require_doctor] = _doctor_override()
    app.dependency_overrides[get_db] = _mock_db()

    with (
        patch(f"{_CRUD_MODULE}.get_doctor_by_keycloak_id", return_value=None),
        TestClient(app) as client,
    ):
        response = client.post(_API_PATH, json={"patient_id": 12})

    app.dependency_overrides.clear()

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "DOCTOR_NOT_FOUND"




def test_assign_patient_returns_404_when_patient_not_found():
    doctor = _make_doctor()

    app.dependency_overrides[require_doctor] = _doctor_override()
    app.dependency_overrides[get_db] = _mock_db()

    with (
        patch(f"{_CRUD_MODULE}.get_doctor_by_keycloak_id", return_value=doctor),
        patch(f"{_CRUD_MODULE}.get_patient", return_value=None),
        TestClient(app) as client,
    ):
        response = client.post(_API_PATH, json={"patient_id": 999})

    app.dependency_overrides.clear()

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "PATIENT_NOT_FOUND"




def test_assign_patient_returns_409_when_already_assigned():
    doctor = _make_doctor()
    patient = _make_patient(doctor_id=99)  # 다른 의사에게 이미 배정

    app.dependency_overrides[require_doctor] = _doctor_override()
    app.dependency_overrides[get_db] = _mock_db()

    with (
        patch(f"{_CRUD_MODULE}.get_doctor_by_keycloak_id", return_value=doctor),
        patch(f"{_CRUD_MODULE}.get_patient", return_value=patient),
        TestClient(app) as client,
    ):
        response = client.post(_API_PATH, json={"patient_id": 12})

    app.dependency_overrides.clear()

    assert response.status_code == 409
    assert response.json()["detail"]["code"] == "PATIENT_ALREADY_ASSIGNED"




def test_assign_patient_returns_403_without_doctor_role():
    patient_auth_user = AuthUser(
        sub="patient-sub",
        username="patient_test",
        email="patient_test@example.com",
        roles=["patient"],
        client_id="oceansbio-windows",
    )

    async def _patient_override() -> AuthUser:
        return patient_auth_user

    app.dependency_overrides[get_current_user] = _patient_override

    with TestClient(app) as client:
        response = client.post(_API_PATH, json={"patient_id": 12})

    app.dependency_overrides.clear()

    assert response.status_code == 403




def test_assign_patient_returns_422_when_patient_id_missing():
    app.dependency_overrides[require_doctor] = _doctor_override()
    app.dependency_overrides[get_db] = _mock_db()

    with TestClient(app) as client:
        response = client.post(_API_PATH, json={})

    app.dependency_overrides.clear()

    assert response.status_code == 422


# GET /api/v1/assignments  (272)



def test_list_assigned_patients_returns_200_with_envelope():
    doctor = _make_doctor()
    patients = [
        _make_list_patient(patient_id=1, name="patient-one"),
        _make_list_patient(patient_id=2, name="김환자"),
    ]

    app.dependency_overrides[require_doctor] = _doctor_override()
    app.dependency_overrides[get_db] = _mock_db()

    with (
        patch(f"{_CRUD_MODULE}.get_doctor_by_keycloak_id", return_value=doctor),
        patch(f"{_CRUD_MODULE}.count_patients_assigned_to_doctor", return_value=2),
        patch(f"{_CRUD_MODULE}.list_patients_assigned_to_doctor", return_value=patients),
        TestClient(app) as client,
    ):
        response = client.get(_API_PATH)

    app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "success"
    assert body["message"] == "조회 성공"

    data = body["data"]
    assert data["total"] == 2
    assert data["page"] == 1
    assert data["size"] == 20
    assert len(data["items"]) == 2
    assert data["items"][0]["patient_id"] == 1
    assert data["items"][0]["name"] == "patient-one"
    assert "gender" not in data["items"][0]
    assert "birthday" not in data["items"][0]
    assert "phone_number" not in data["items"][0]
    assert "created_at" in data["items"][0]




def test_list_assigned_patients_returns_empty_when_no_patients():
    doctor = _make_doctor()

    app.dependency_overrides[require_doctor] = _doctor_override()
    app.dependency_overrides[get_db] = _mock_db()

    with (
        patch(f"{_CRUD_MODULE}.get_doctor_by_keycloak_id", return_value=doctor),
        patch(f"{_CRUD_MODULE}.count_patients_assigned_to_doctor", return_value=0),
        patch(f"{_CRUD_MODULE}.list_patients_assigned_to_doctor", return_value=[]),
        TestClient(app) as client,
    ):
        response = client.get(_API_PATH)

    app.dependency_overrides.clear()

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["total"] == 0
    assert data["items"] == []




def test_list_assigned_patients_pagination():
    doctor = _make_doctor()
    page2_patients = [_make_list_patient(patient_id=3, name="patient-three")]

    app.dependency_overrides[require_doctor] = _doctor_override()
    app.dependency_overrides[get_db] = _mock_db()

    with (
        patch(f"{_CRUD_MODULE}.get_doctor_by_keycloak_id", return_value=doctor),
        patch(f"{_CRUD_MODULE}.count_patients_assigned_to_doctor", return_value=3),
        patch(f"{_CRUD_MODULE}.list_patients_assigned_to_doctor", return_value=page2_patients) as mock_list,
        TestClient(app) as client,
    ):
        response = client.get(_API_PATH, params={"page": 2, "size": 2})

    app.dependency_overrides.clear()

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["total"] == 3
    assert data["page"] == 2
    assert data["size"] == 2
    assert len(data["items"]) == 1

    mock_list.assert_called_once_with(
        ANY,
        doctor.id,
        offset=2,   # (page-1)*size = (2-1)*2 = 2
        limit=2,
    )




def test_list_assigned_patients_returns_403_without_doctor_role():
    patient_auth_user = AuthUser(
        sub="patient-sub",
        username="patient_test",
        email="patient_test@example.com",
        roles=["patient"],
        client_id="oceansbio-windows",
    )

    async def _patient_override() -> AuthUser:
        return patient_auth_user

    app.dependency_overrides[get_current_user] = _patient_override

    with TestClient(app) as client:
        response = client.get(_API_PATH)

    app.dependency_overrides.clear()

    assert response.status_code == 403




def test_list_assigned_patients_returns_404_when_doctor_not_found():
    app.dependency_overrides[require_doctor] = _doctor_override()
    app.dependency_overrides[get_db] = _mock_db()

    with (
        patch(f"{_CRUD_MODULE}.get_doctor_by_keycloak_id", return_value=None),
        TestClient(app) as client,
    ):
        response = client.get(_API_PATH)

    app.dependency_overrides.clear()

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "DOCTOR_NOT_FOUND"




def test_list_assigned_patients_openapi_schema_is_object():
    with TestClient(app) as client:
        schema = client.get("/openapi.json").json()

    path_schema = (
        schema["paths"][_API_PATH]["get"]
        ["responses"]["200"]
        ["content"]["application/json"]
        ["schema"]
    )
    if "$ref" in path_schema:
        ref = path_schema["$ref"].lstrip("#/").split("/")
        node = schema
        for part in ref:
            node = node[part]
        path_schema = node

    assert path_schema.get("type") == "object"


def test_list_unassigned_patients_returns_200_with_envelope():
    doctor = _make_doctor()
    patients = [
        _make_list_patient(patient_id=8, name="김환자"),
        _make_list_patient(patient_id=9, name="박환자"),
    ]

    app.dependency_overrides[require_doctor] = _doctor_override()
    app.dependency_overrides[get_db] = _mock_db()

    with (
        patch(f"{_CRUD_MODULE}.get_doctor_by_keycloak_id", return_value=doctor),
        patch(f"{_CRUD_MODULE}.count_unassigned_patients", return_value=2),
        patch(f"{_CRUD_MODULE}.list_unassigned_patients", return_value=patients),
        TestClient(app) as client,
    ):
        response = client.get(f"{_API_PATH}/unassigned-patients")

    app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "success"
    assert body["message"] == "조회 성공"
    assert body["data"]["total"] == 2
    assert body["data"]["page"] == 1
    assert body["data"]["size"] == 20
    assert len(body["data"]["items"]) == 2
    assert body["data"]["items"][0]["patient_id"] == 8
    assert body["data"]["items"][0]["name"] == "김환자"
    assert "gender" not in body["data"]["items"][0]
    assert "birthday" not in body["data"]["items"][0]
    assert "phone_number" not in body["data"]["items"][0]
    assert "created_at" in body["data"]["items"][0]


def test_list_unassigned_patients_uses_unassigned_crud_only():
    doctor = _make_doctor()

    app.dependency_overrides[require_doctor] = _doctor_override()
    app.dependency_overrides[get_db] = _mock_db()

    with (
        patch(f"{_CRUD_MODULE}.get_doctor_by_keycloak_id", return_value=doctor),
        patch(f"{_CRUD_MODULE}.count_unassigned_patients", return_value=0) as mock_count,
        patch(f"{_CRUD_MODULE}.list_unassigned_patients", return_value=[]) as mock_list,
        patch(f"{_CRUD_MODULE}.list_patients_assigned_to_doctor") as mock_assigned_list,
        TestClient(app) as client,
    ):
        response = client.get(f"{_API_PATH}/unassigned-patients")

    app.dependency_overrides.clear()

    assert response.status_code == 200
    mock_count.assert_called_once_with(ANY)
    mock_list.assert_called_once_with(ANY, offset=0, limit=20)
    mock_assigned_list.assert_not_called()


def test_list_unassigned_patients_returns_empty_when_no_patients():
    doctor = _make_doctor()

    app.dependency_overrides[require_doctor] = _doctor_override()
    app.dependency_overrides[get_db] = _mock_db()

    with (
        patch(f"{_CRUD_MODULE}.get_doctor_by_keycloak_id", return_value=doctor),
        patch(f"{_CRUD_MODULE}.count_unassigned_patients", return_value=0),
        patch(f"{_CRUD_MODULE}.list_unassigned_patients", return_value=[]),
        TestClient(app) as client,
    ):
        response = client.get(f"{_API_PATH}/unassigned-patients")

    app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json()["data"]["total"] == 0
    assert response.json()["data"]["items"] == []


def test_list_unassigned_patients_pagination():
    doctor = _make_doctor()
    patients = [_make_list_patient(patient_id=10, name="최환자")]

    app.dependency_overrides[require_doctor] = _doctor_override()
    app.dependency_overrides[get_db] = _mock_db()

    with (
        patch(f"{_CRUD_MODULE}.get_doctor_by_keycloak_id", return_value=doctor),
        patch(f"{_CRUD_MODULE}.count_unassigned_patients", return_value=3),
        patch(f"{_CRUD_MODULE}.list_unassigned_patients", return_value=patients) as mock_list,
        TestClient(app) as client,
    ):
        response = client.get(f"{_API_PATH}/unassigned-patients", params={"page": 2, "size": 2})

    app.dependency_overrides.clear()

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["total"] == 3
    assert data["page"] == 2
    assert data["size"] == 2
    mock_list.assert_called_once_with(ANY, offset=2, limit=2)


def test_list_unassigned_patients_returns_403_without_doctor_role():
    patient_auth_user = AuthUser(
        sub="patient-sub",
        username="patient_test",
        email="patient_test@example.com",
        roles=["patient"],
        client_id="oceansbio-windows",
    )

    async def _patient_override() -> AuthUser:
        return patient_auth_user

    app.dependency_overrides[get_current_user] = _patient_override

    with TestClient(app) as client:
        response = client.get(f"{_API_PATH}/unassigned-patients")

    app.dependency_overrides.clear()

    assert response.status_code == 403


def test_list_unassigned_patients_returns_404_when_doctor_not_found():
    app.dependency_overrides[require_doctor] = _doctor_override()
    app.dependency_overrides[get_db] = _mock_db()

    with (
        patch(f"{_CRUD_MODULE}.get_doctor_by_keycloak_id", return_value=None),
        TestClient(app) as client,
    ):
        response = client.get(f"{_API_PATH}/unassigned-patients")

    app.dependency_overrides.clear()

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "DOCTOR_NOT_FOUND"


def test_list_unassigned_patients_openapi_schema_is_object_and_route_is_static():
    with TestClient(app) as client:
        schema = client.get("/openapi.json").json()

    path_schema = (
        schema["paths"][f"{_API_PATH}/unassigned-patients"]["get"]
        ["responses"]["200"]
        ["content"]["application/json"]
        ["schema"]
    )
    if "$ref" in path_schema:
        ref = path_schema["$ref"].lstrip("#/").split("/")
        node = schema
        for part in ref:
            node = node[part]
        path_schema = node

    assert path_schema.get("type") == "object"
    assert f"{_API_PATH}/unassigned-patients" in schema["paths"]
    assert f"{_API_PATH}/{{patient_id}}" in schema["paths"]


def test_unassigned_patient_crud_returns_only_unassigned_not_deleted_patients(assignment_db):
    visible = Patient(
        id=8,
        name="김환자",
        keycloak_id="patient-visible",
        doctor_id=None,
        created_at=_ASSIGNED_AT,
        deleted_at=None,
    )
    assigned = Patient(
        id=9,
        name="배정환자",
        keycloak_id="patient-assigned",
        doctor_id=3,
        created_at=_ASSIGNED_AT,
        deleted_at=None,
    )
    deleted = Patient(
        id=10,
        name="삭제환자",
        keycloak_id="patient-deleted",
        doctor_id=None,
        created_at=_ASSIGNED_AT,
        deleted_at=_ASSIGNED_AT,
    )
    assignment_db.add_all([visible, assigned, deleted])
    assignment_db.commit()

    assert assignment_crud.count_unassigned_patients(assignment_db) == 1
    patients = assignment_crud.list_unassigned_patients(assignment_db, offset=0, limit=20)
    assert [p.id for p in patients] == [8]


def test_unassigned_patient_crud_applies_pagination_and_id_order(assignment_db):
    assignment_db.add_all(
        [
            Patient(id=3, name="세번째", keycloak_id="patient-3", doctor_id=None, created_at=_ASSIGNED_AT),
            Patient(id=1, name="첫번째", keycloak_id="patient-1", doctor_id=None, created_at=_ASSIGNED_AT),
            Patient(id=2, name="두번째", keycloak_id="patient-2", doctor_id=None, created_at=_ASSIGNED_AT),
        ]
    )
    assignment_db.commit()

    patients = assignment_crud.list_unassigned_patients(assignment_db, offset=1, limit=1)

    assert [p.id for p in patients] == [2]


# GET /api/v1/assignments/{patient_id}  (상세)

_DETAIL_CRUD_MODULE = "fast_api.api.v1.endpoints.assignments.patient_assignment"


def _make_detail_patient(
    patient_id: int = 12,
    name: str = "patient-name",
    doctor_id: int | None = 3,
    created_at: datetime = _ASSIGNED_AT,
) -> MagicMock:
    p = MagicMock()
    p.id = patient_id
    p.name = name
    p.doctor_id = doctor_id
    p.created_at = created_at
    p.deleted_at = None
    return p




def test_get_patient_detail_returns_200_with_full_body():
    doctor = _make_doctor()
    patient = _make_detail_patient(doctor_id=doctor.id)

    app.dependency_overrides[require_doctor] = _doctor_override()
    app.dependency_overrides[get_db] = _mock_db()

    with (
        patch(f"{_DETAIL_CRUD_MODULE}.get_doctor_by_keycloak_id", return_value=doctor),
        patch(f"{_DETAIL_CRUD_MODULE}.get_patient_by_id", return_value=patient),
        TestClient(app) as client,
    ):
        response = client.get(f"{_API_PATH}/12")

    app.dependency_overrides.clear()

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "success"
    assert body["message"] == "조회 성공"

    data = body["data"]
    assert data["patient_id"] == patient.id
    assert data["name"] == patient.name
    assert "gender" not in data
    assert "birthday" not in data
    assert "phone_number" not in data
    assert data["doctor_id"] == doctor.id
    assert data["doctor_name"] == doctor.name
    assert "created_at" in data




def test_get_patient_detail_returns_404_when_doctor_not_found():
    app.dependency_overrides[require_doctor] = _doctor_override()
    app.dependency_overrides[get_db] = _mock_db()

    with (
        patch(f"{_DETAIL_CRUD_MODULE}.get_doctor_by_keycloak_id", return_value=None),
        TestClient(app) as client,
    ):
        response = client.get(f"{_API_PATH}/12")

    app.dependency_overrides.clear()

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "DOCTOR_NOT_FOUND"




def test_get_patient_detail_returns_404_when_patient_not_found():
    doctor = _make_doctor()

    app.dependency_overrides[require_doctor] = _doctor_override()
    app.dependency_overrides[get_db] = _mock_db()

    with (
        patch(f"{_DETAIL_CRUD_MODULE}.get_doctor_by_keycloak_id", return_value=doctor),
        patch(f"{_DETAIL_CRUD_MODULE}.get_patient_by_id", return_value=None),
        TestClient(app) as client,
    ):
        response = client.get(f"{_API_PATH}/999")

    app.dependency_overrides.clear()

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "PATIENT_NOT_FOUND"




def test_get_patient_detail_returns_403_when_assigned_to_other_doctor():
    doctor = _make_doctor(doctor_id=3)
    patient = _make_detail_patient(doctor_id=99)  # 다른 doctor

    app.dependency_overrides[require_doctor] = _doctor_override()
    app.dependency_overrides[get_db] = _mock_db()

    with (
        patch(f"{_DETAIL_CRUD_MODULE}.get_doctor_by_keycloak_id", return_value=doctor),
        patch(f"{_DETAIL_CRUD_MODULE}.get_patient_by_id", return_value=patient),
        TestClient(app) as client,
    ):
        response = client.get(f"{_API_PATH}/12")

    app.dependency_overrides.clear()

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "PATIENT_NOT_ASSIGNED_TO_DOCTOR"




def test_get_patient_detail_returns_403_when_patient_not_assigned():
    doctor = _make_doctor()
    patient = _make_detail_patient(doctor_id=None)  # 미배정

    app.dependency_overrides[require_doctor] = _doctor_override()
    app.dependency_overrides[get_db] = _mock_db()

    with (
        patch(f"{_DETAIL_CRUD_MODULE}.get_doctor_by_keycloak_id", return_value=doctor),
        patch(f"{_DETAIL_CRUD_MODULE}.get_patient_by_id", return_value=patient),
        TestClient(app) as client,
    ):
        response = client.get(f"{_API_PATH}/12")

    app.dependency_overrides.clear()

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "PATIENT_NOT_ASSIGNED_TO_DOCTOR"




def test_get_patient_detail_returns_403_without_doctor_role():
    patient_auth_user = AuthUser(
        sub="patient-sub",
        username="patient_test",
        email="patient_test@example.com",
        roles=["patient"],
        client_id="oceansbio-windows",
    )

    async def _patient_override() -> AuthUser:
        return patient_auth_user

    app.dependency_overrides[get_current_user] = _patient_override

    with TestClient(app) as client:
        response = client.get(f"{_API_PATH}/12")

    app.dependency_overrides.clear()

    assert response.status_code == 403




def test_get_patient_detail_openapi_schema_is_object():
    with TestClient(app) as client:
        schema = client.get("/openapi.json").json()

    detail_path = f"{_API_PATH}/{{patient_id}}"
    path_schema = (
        schema["paths"][detail_path]["get"]
        ["responses"]["200"]
        ["content"]["application/json"]
        ["schema"]
    )
    if "$ref" in path_schema:
        ref = path_schema["$ref"].lstrip("#/").split("/")
        node = schema
        for part in ref:
            node = node[part]
        path_schema = node

    assert path_schema.get("type") == "object"


def test_unassign_patient_returns_200_and_clears_doctor_id():
    doctor = _make_doctor()
    patient = _make_detail_patient(doctor_id=doctor.id)

    def _unassign_side_effect(db, *, patient):
        patient.doctor_id = None
        patient.updated_at = datetime.now(timezone.utc)
        return patient

    app.dependency_overrides[require_doctor] = _doctor_override()
    app.dependency_overrides[get_db] = _mock_db()

    with (
        patch(f"{_CRUD_MODULE}.get_doctor_by_keycloak_id", return_value=doctor),
        patch(f"{_CRUD_MODULE}.get_patient_by_id", return_value=patient),
        patch(f"{_CRUD_MODULE}.unassign_patient_from_doctor", side_effect=_unassign_side_effect) as mock_unassign,
        TestClient(app) as client,
    ):
        response = client.delete(f"{_API_PATH}/12")

    app.dependency_overrides.clear()

    assert response.status_code == 200
    assert response.json() == {"status": "success", "message": "배정 해제 완료"}
    assert patient.doctor_id is None
    mock_unassign.assert_called_once_with(ANY, patient=patient)


def test_unassign_patient_returns_404_when_patient_not_found():
    doctor = _make_doctor()

    app.dependency_overrides[require_doctor] = _doctor_override()
    app.dependency_overrides[get_db] = _mock_db()

    with (
        patch(f"{_CRUD_MODULE}.get_doctor_by_keycloak_id", return_value=doctor),
        patch(f"{_CRUD_MODULE}.get_patient_by_id", return_value=None),
        TestClient(app) as client,
    ):
        response = client.delete(f"{_API_PATH}/999")

    app.dependency_overrides.clear()

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "PATIENT_NOT_FOUND"


def test_unassign_patient_returns_403_when_assigned_to_other_doctor():
    doctor = _make_doctor(doctor_id=3)
    patient = _make_detail_patient(doctor_id=99)

    app.dependency_overrides[require_doctor] = _doctor_override()
    app.dependency_overrides[get_db] = _mock_db()

    with (
        patch(f"{_CRUD_MODULE}.get_doctor_by_keycloak_id", return_value=doctor),
        patch(f"{_CRUD_MODULE}.get_patient_by_id", return_value=patient),
        TestClient(app) as client,
    ):
        response = client.delete(f"{_API_PATH}/12")

    app.dependency_overrides.clear()

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "PATIENT_NOT_ASSIGNED_TO_DOCTOR"


def test_unassign_patient_returns_403_when_patient_not_assigned():
    doctor = _make_doctor()
    patient = _make_detail_patient(doctor_id=None)

    app.dependency_overrides[require_doctor] = _doctor_override()
    app.dependency_overrides[get_db] = _mock_db()

    with (
        patch(f"{_CRUD_MODULE}.get_doctor_by_keycloak_id", return_value=doctor),
        patch(f"{_CRUD_MODULE}.get_patient_by_id", return_value=patient),
        TestClient(app) as client,
    ):
        response = client.delete(f"{_API_PATH}/12")

    app.dependency_overrides.clear()

    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "PATIENT_NOT_ASSIGNED_TO_DOCTOR"


def test_unassign_patient_returns_403_without_doctor_role():
    patient_auth_user = AuthUser(
        sub="patient-sub",
        username="patient_test",
        email="patient_test@example.com",
        roles=["patient"],
        client_id="oceansbio-windows",
    )

    async def _patient_override() -> AuthUser:
        return patient_auth_user

    app.dependency_overrides[get_current_user] = _patient_override

    with TestClient(app) as client:
        response = client.delete(f"{_API_PATH}/12")

    app.dependency_overrides.clear()

    assert response.status_code == 403


def test_unassign_patient_returns_404_when_doctor_not_found():
    app.dependency_overrides[require_doctor] = _doctor_override()
    app.dependency_overrides[get_db] = _mock_db()

    with (
        patch(f"{_CRUD_MODULE}.get_doctor_by_keycloak_id", return_value=None),
        TestClient(app) as client,
    ):
        response = client.delete(f"{_API_PATH}/12")

    app.dependency_overrides.clear()

    assert response.status_code == 404
    assert response.json()["detail"]["code"] == "DOCTOR_NOT_FOUND"


def test_unassign_patient_openapi_schema_is_object():
    with TestClient(app) as client:
        schema = client.get("/openapi.json").json()

    detail_path = f"{_API_PATH}/{{patient_id}}"
    path_schema = (
        schema["paths"][detail_path]["delete"]
        ["responses"]["200"]
        ["content"]["application/json"]
        ["schema"]
    )
    if "$ref" in path_schema:
        ref = path_schema["$ref"].lstrip("#/").split("/")
        node = schema
        for part in ref:
            node = node[part]
        path_schema = node

    assert path_schema.get("type") == "object"
