import os
import sys
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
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


@pytest.fixture(scope="module")
def openapi_schema():
    with TestClient(app) as client:
        response = client.get("/openapi.json")
    assert response.status_code == 200
    return response.json()


def _resolve_ref(schema: dict, ref: str) -> dict:
    """$ref 문자열('#/components/schemas/Foo')을 실제 schema dict로 해석한다."""
    parts = ref.lstrip("#/").split("/")
    node = schema
    for part in parts:
        node = node[part]
    return node


def _get_200_schema(openapi_schema: dict, path: str, method: str = "get") -> dict:
    """지정 path/method 의 200 응답 schema를 반환한다 ($ref 해석 포함)."""
    raw = (
        openapi_schema["paths"][path][method]
        ["responses"]["200"]
        ["content"]["application/json"]
        ["schema"]
    )
    if "$ref" in raw:
        return _resolve_ref(openapi_schema, raw["$ref"])
    return raw


# ── /api/v1/auth/me ────────────────────────────────────────────


def test_auth_me_200_schema_is_object(openapi_schema):
    schema = _get_200_schema(openapi_schema, "/api/v1/auth/me")

    assert schema.get("type") == "object", (
        f"/api/v1/auth/me 200 schema should be 'object', got: {schema}"
    )


def test_auth_me_200_schema_has_required_properties(openapi_schema):
    schema = _get_200_schema(openapi_schema, "/api/v1/auth/me")
    props = schema.get("properties", {})

    assert "sub" in props
    assert "username" in props
    assert "email" in props
    assert "roles" in props
    assert "client_id" in props


def test_auth_me_200_schema_roles_is_array(openapi_schema):
    schema = _get_200_schema(openapi_schema, "/api/v1/auth/me")

    assert schema["properties"]["roles"]["type"] == "array"


# ── /api/v1/auth/doctor-only ───────────────────────────────────


def test_auth_doctor_only_200_schema_is_object(openapi_schema):
    schema = _get_200_schema(openapi_schema, "/api/v1/auth/doctor-only")

    assert schema.get("type") == "object", (
        f"/api/v1/auth/doctor-only 200 schema should be 'object', got: {schema}"
    )


def test_auth_doctor_only_200_schema_has_message(openapi_schema):
    schema = _get_200_schema(openapi_schema, "/api/v1/auth/doctor-only")
    props = schema.get("properties", {})

    assert "message" in props
    assert "sub" in props
    assert "roles" in props


# ── /api/v1/auth/patient-only ─────────────────────────────────


def test_auth_patient_only_200_schema_is_object(openapi_schema):
    schema = _get_200_schema(openapi_schema, "/api/v1/auth/patient-only")

    assert schema.get("type") == "object", (
        f"/api/v1/auth/patient-only 200 schema should be 'object', got: {schema}"
    )


def test_auth_patient_only_200_schema_has_message(openapi_schema):
    schema = _get_200_schema(openapi_schema, "/api/v1/auth/patient-only")
    props = schema.get("properties", {})

    assert "message" in props
    assert "sub" in props
    assert "roles" in props


# ── 제거된 BFF endpoint가 OpenAPI에 없는지 확인 ─────────────────


_REMOVED_BFF_PATHS = [
    "/api/v1/auth/authorize-url",
    "/api/v1/auth/login",
    "/api/v1/auth/refresh",
    "/api/v1/auth/logout",
]


@pytest.mark.parametrize("path", _REMOVED_BFF_PATHS)
def test_removed_bff_endpoints_absent_from_openapi(openapi_schema, path):
    assert path not in openapi_schema.get("paths", {}), (
        f"Removed BFF endpoint {path!r} should not appear in OpenAPI schema"
    )
