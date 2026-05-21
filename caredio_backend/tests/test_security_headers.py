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

from fast_api.api.dependencies import get_current_user
from fast_api.main import app, _API_CACHE_HEADERS
from packages.core.auth_user import AuthUser


@pytest.fixture
def client():
    app.dependency_overrides.clear()
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture
def authenticated_client():
    async def _override() -> AuthUser:
        return AuthUser(
            sub="doctor-sub",
            username="doctor_test",
            email="doctor_test@example.com",
            roles=["doctor"],
            client_id="oceansbio-windows",
        )

    app.dependency_overrides[get_current_user] = _override
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


# ── /api/* cache-control 헤더 존재 확인 ─────────────────────────
# API 응답(클레임·세션·ECG 데이터 포함 가능)의 캐시 방지는
# Nginx에 없으므로 FastAPI에서 책임진다.


def test_api_401_response_has_cache_control(client):
    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401
    assert response.headers["Cache-Control"] == "no-store"


def test_api_401_response_has_pragma(client):
    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401
    assert response.headers["Pragma"] == "no-cache"


def test_api_401_response_has_expires(client):
    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401
    assert response.headers["Expires"] == "0"


def test_api_200_response_has_cache_control_headers(authenticated_client):
    response = authenticated_client.get("/api/v1/auth/me")

    assert response.status_code == 200
    for header, expected_value in _API_CACHE_HEADERS.items():
        assert response.headers[header] == expected_value, (
            f"Missing or wrong value for header {header!r}"
        )


# ── HSTS: FastAPI에서 설정하지 않음 ─────────────────────────────
# HSTS와 TLS 종단은 Nginx에서 처리한다.


def test_api_response_does_not_have_hsts(client):
    response = client.get("/api/v1/auth/me")

    assert "Strict-Transport-Security" not in response.headers


# ── Nginx 담당 헤더: FastAPI에서 설정하지 않음 ──────────────────
# 아래 헤더는 운영 Nginx에서 이미 적용 중이므로 FastAPI에서
# 중복 설정하지 않는다. 이 테스트는 그 분리를 문서화한다.

_NGINX_MANAGED_HEADERS = [
    "X-Frame-Options",
    "Content-Security-Policy",
    "X-Content-Type-Options",
    "Referrer-Policy",
    "Permissions-Policy",
]


def test_api_response_does_not_set_nginx_managed_headers(client):
    response = client.get("/api/v1/auth/me")

    for header in _NGINX_MANAGED_HEADERS:
        assert header not in response.headers, (
            f"FastAPI should not set {header!r} — this is Nginx's responsibility"
        )


# ── 비-API 경로: cache-control 헤더 미적용 확인 ─────────────────
# /docs, /redoc, /openapi.json, /에는 API cache-control을 적용하지 않는다.


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json", "/"])
def test_non_api_paths_do_not_have_cache_control_headers(client, path):
    response = client.get(path)

    assert response.headers.get("Cache-Control") != "no-store"
    assert "Pragma" not in response.headers
    assert "Expires" not in response.headers
