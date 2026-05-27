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

from fast_api.api.dependencies import get_current_user, require_patient
from fast_api.main import app
from packages.core.auth_user import AuthUser
from packages.db.models.clinical import MedicationDiary, SeizureDiary
from packages.db.session import get_db

_CRUD_MODULE = "fast_api.api.v1.endpoints.clinical.diary"
_API_PATH = "/api/v1/diary/search"
_MONTHLY_API_PATH = "/api/v1/diary/search/monthly"

_PATIENT_AUTH_USER = AuthUser(
    sub="patient-keycloak-uuid",
    username="patient_test",
    email="patient@example.com",
    roles=["patient"],
    client_id="oceansbio-android",
)

_DOCTOR_AUTH_USER = AuthUser(
    sub="doctor-keycloak-uuid",
    username="doctor_test",
    email="doctor@example.com",
    roles=["doctor"],
    client_id="oceansbio-windows",
)


class _FakeQuery:
    def __init__(self, rows):
        self.rows = rows
        self.filters: list[str] = []
        self.raw_filters = []
        self.order_by_calls: list[str] = []

    def filter(self, *conditions):
        self.raw_filters.extend(conditions)
        self.filters.extend(str(condition) for condition in conditions)
        return self

    def order_by(self, *conditions):
        self.order_by_calls.extend(str(condition) for condition in conditions)
        return self

    def all(self):
        rows = self.rows
        for condition in self.raw_filters:
            rows = [row for row in rows if self._matches(row, condition)]
        return rows

    def _matches(self, row, condition):
        left = getattr(condition, "left", None)
        right = getattr(condition, "right", None)
        key = str(getattr(left, "key", left))
        op_name = getattr(getattr(condition, "operator", None), "__name__", "")
        value = getattr(right, "value", None)

        if "patient_id" in key and value is not None:
            return row.patient_id == value
        if "deleted_at" in key:
            return getattr(row, "deleted_at", None) is None
        if "taken_at" in key and value is not None:
            if op_name == "ge":
                return row.taken_at >= value
            if op_name == "lt":
                return row.taken_at < value
        if "start_at" in key and value is not None:
            if op_name == "ge":
                return row.start_at >= value
            if op_name == "lt":
                return row.start_at < value
        return True


class _FakeDb:
    def __init__(self, medicines=None, seizures=None):
        self.medication_query = _FakeQuery(medicines or [])
        self.seizure_query = _FakeQuery(seizures or [])

    def query(self, model):
        if model is MedicationDiary:
            return self.medication_query
        if model is SeizureDiary:
            return self.seizure_query
        return _FakeQuery([])


def _patient_override():
    async def _override() -> AuthUser:
        return _PATIENT_AUTH_USER

    return _override


def _db_override(db):
    def _override():
        yield db

    return _override


def _make_patient(patient_id: int = 5):
    return SimpleNamespace(id=patient_id, keycloak_id=_PATIENT_AUTH_USER.sub)


def _make_medicine(
    medicine_id: int = 1,
    patient_id: int = 5,
    taken_at: datetime | None = None,
    deleted_at=None,
):
    return SimpleNamespace(
        id=medicine_id,
        patient_id=patient_id,
        medicine_name="페니토인",
        dosage=3,
        taken_at=taken_at or datetime(2026, 4, 26, 11, 11, 11, tzinfo=timezone.utc),
        unit="mg",
        deleted_at=deleted_at,
    )


def _make_seizure(
    seizure_id: int = 1,
    patient_id: int = 5,
    start_at: datetime | None = None,
    deleted_at=None,
):
    return SimpleNamespace(
        id=seizure_id,
        patient_id=patient_id,
        start_at=start_at or datetime(2026, 4, 26, 14, 30, 0, tzinfo=timezone.utc),
        duration_sec=120,
        category="CONVULSIVE",
        intensity="MODERATE",
        is_warning=False,
        trigger="수면 부족",
        deleted_at=deleted_at,
    )


def _request_with_patient(db):
    app.dependency_overrides[require_patient] = _patient_override()
    app.dependency_overrides[get_db] = _db_override(db)

    with (
        patch(f"{_CRUD_MODULE}.get_patient_by_keycloak_id", return_value=_make_patient()),
        TestClient(app) as client,
    ):
        response = client.get(_API_PATH, params={"date": "2026-04-26"})

    app.dependency_overrides.clear()
    return response


def _request_monthly_with_patient(db, year: int = 2026, month: int = 5):
    app.dependency_overrides[require_patient] = _patient_override()
    app.dependency_overrides[get_db] = _db_override(db)

    with (
        patch(f"{_CRUD_MODULE}.get_patient_by_keycloak_id", return_value=_make_patient()),
        TestClient(app) as client,
    ):
        response = client.get(_MONTHLY_API_PATH, params={"year": year, "month": month})

    app.dependency_overrides.clear()
    return response


def test_search_diaries_returns_medicines_and_seizures_for_patient():
    db = _FakeDb(medicines=[_make_medicine()], seizures=[_make_seizure()])

    response = _request_with_patient(db)

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "success"
    assert body["message"] == "일지 조회 완료"
    data = body["data"]
    assert data["medicines"][0]["medicineDiary_id"] == 1
    assert data["medicines"][0]["medicine_name"] == "페니토인"
    assert data["seizureDiaries"][0]["seizureDiary_id"] == 1
    assert data["seizureDiaries"][0]["category"] == "CONVULSIVE"


def test_search_diaries_returns_medicines_only():
    db = _FakeDb(medicines=[_make_medicine()], seizures=[])

    response = _request_with_patient(db)

    assert response.status_code == 200
    data = response.json()["data"]
    assert len(data["medicines"]) == 1
    assert data["seizureDiaries"] == []


def test_search_diaries_returns_seizures_only():
    db = _FakeDb(medicines=[], seizures=[_make_seizure()])

    response = _request_with_patient(db)

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["medicines"] == []
    assert len(data["seizureDiaries"]) == 1


def test_search_diaries_returns_empty_arrays_when_no_diaries():
    db = _FakeDb(medicines=[], seizures=[])

    response = _request_with_patient(db)

    assert response.status_code == 200
    assert response.json()["data"] == {"medicines": [], "seizureDiaries": []}


def test_search_diaries_returns_403_with_doctor_role():
    async def _doctor_override() -> AuthUser:
        return _DOCTOR_AUTH_USER

    app.dependency_overrides[get_current_user] = _doctor_override

    with TestClient(app) as client:
        response = client.get(_API_PATH, params={"date": "2026-04-26"})

    app.dependency_overrides.clear()

    assert response.status_code == 403


def test_search_diaries_invalid_date_returns_422():
    app.dependency_overrides[require_patient] = _patient_override()
    app.dependency_overrides[get_db] = _db_override(_FakeDb())

    with TestClient(app) as client:
        response = client.get(_API_PATH, params={"date": "invalid"})

    app.dependency_overrides.clear()

    assert response.status_code == 422


def test_search_diaries_excludes_soft_deleted_rows_in_query():
    db = _FakeDb(medicines=[_make_medicine()], seizures=[_make_seizure()])

    response = _request_with_patient(db)

    assert response.status_code == 200
    assert any("deleted_at IS NULL" in value for value in db.medication_query.filters)
    assert any("deleted_at IS NULL" in value for value in db.seizure_query.filters)


def test_search_diaries_uses_date_filters_and_ascending_sort():
    db = _FakeDb(medicines=[_make_medicine()], seizures=[_make_seizure()])

    response = _request_with_patient(db)

    assert response.status_code == 200
    assert any("date(" in value and "taken_at" in value for value in db.medication_query.filters)
    assert any("date(" in value and "start_at" in value for value in db.seizure_query.filters)
    assert any("taken_at ASC" in value for value in db.medication_query.order_by_calls)
    assert any("start_at ASC" in value for value in db.seizure_query.order_by_calls)
    assert any("id ASC" in value for value in db.seizure_query.order_by_calls)


def test_search_monthly_diaries_returns_only_requested_month_and_patient():
    db = _FakeDb(
        medicines=[
            _make_medicine(1, taken_at=datetime(2026, 5, 1, 0, 0, tzinfo=timezone.utc)),
            _make_medicine(2, taken_at=datetime(2026, 4, 30, 23, 59, tzinfo=timezone.utc)),
            _make_medicine(3, patient_id=99, taken_at=datetime(2026, 5, 10, 9, 0, tzinfo=timezone.utc)),
        ],
        seizures=[
            _make_seizure(4, start_at=datetime(2026, 5, 31, 23, 59, tzinfo=timezone.utc)),
            _make_seizure(5, start_at=datetime(2026, 6, 1, 0, 0, tzinfo=timezone.utc)),
        ],
    )

    response = _request_monthly_with_patient(db)

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["year"] == 2026
    assert data["month"] == 5
    assert data["total"] == 2
    assert [item["diary_id"] for item in data["items"]] == [1, 4]
    assert [item["diary_type"] for item in data["items"]] == ["medicine", "seizure"]


def test_search_monthly_diaries_returns_empty_items_when_no_diaries():
    response = _request_monthly_with_patient(_FakeDb())

    assert response.status_code == 200
    assert response.json()["data"] == {
        "year": 2026,
        "month": 5,
        "total": 0,
        "items": [],
    }


def test_search_monthly_diaries_invalid_month_returns_400():
    for month in (0, 13):
        response = _request_monthly_with_patient(_FakeDb(), month=month)

        assert response.status_code == 400
        assert response.json()["detail"]["code"] == "INVALID_MONTH"


def test_search_monthly_diaries_returns_403_with_doctor_role():
    async def _doctor_override() -> AuthUser:
        return _DOCTOR_AUTH_USER

    app.dependency_overrides[get_current_user] = _doctor_override

    with TestClient(app) as client:
        response = client.get(_MONTHLY_API_PATH, params={"year": 2026, "month": 5})

    app.dependency_overrides.clear()

    assert response.status_code == 403


def test_search_monthly_diaries_uses_range_filters_and_ascending_sort():
    db = _FakeDb(medicines=[_make_medicine()], seizures=[_make_seizure()])

    response = _request_monthly_with_patient(db)

    assert response.status_code == 200
    assert any("taken_at >=" in value for value in db.medication_query.filters)
    assert any("taken_at <" in value for value in db.medication_query.filters)
    assert any("start_at >=" in value for value in db.seizure_query.filters)
    assert any("start_at <" in value for value in db.seizure_query.filters)
    assert any("taken_at ASC" in value for value in db.medication_query.order_by_calls)
    assert any("id ASC" in value for value in db.medication_query.order_by_calls)
    assert any("start_at ASC" in value for value in db.seizure_query.order_by_calls)
    assert any("id ASC" in value for value in db.seizure_query.order_by_calls)
