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

from fast_api.main import app
from packages.db.session import get_db

_CRUD_MODULE = "fast_api.api.v1.endpoints.clinical.medication_diary"
_API_PATH = "/api/v1/medication-diary/"


def _mock_db():
    def _override():
        yield MagicMock()

    return _override


def test_create_medication_diary_accepts_korean_text_fields():
    taken_at = datetime(2026, 5, 6, 8, 47, 36, 603000, tzinfo=timezone.utc)
    diary = SimpleNamespace(
        id=1,
        patient_id=5,
        medicine_name="테스트약",
        dosage=10,
        unit="mg",
        taken_at=taken_at,
        note="한글 복약일지 테스트",
        created_at=taken_at,
        updated_at=None,
    )
    body = {
        "patient_id": 5,
        "medicine_name": "테스트약",
        "dosage": 10,
        "unit": "mg",
        "taken_at": taken_at.isoformat(),
        "note": "한글 복약일지 테스트",
    }

    app.dependency_overrides[get_db] = _mock_db()

    with (
        patch(f"{_CRUD_MODULE}.create_medication_diary", return_value=diary) as mock_create,
        TestClient(app) as client,
    ):
        response = client.post(_API_PATH, json=body)

    app.dependency_overrides.clear()

    assert response.status_code == 201
    assert response.json()["medicine_name"] == "테스트약"
    call_kwargs = mock_create.call_args.kwargs
    assert call_kwargs["medicine_name"] == "테스트약"
    assert call_kwargs["note"] == "한글 복약일지 테스트"
