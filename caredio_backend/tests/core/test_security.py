import os
import sys
import asyncio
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

from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
from starlette.requests import Request

from fast_api.api import dependencies as api_dependencies
from packages.core.auth_error_codes import (
    ALLOWED_CLIENTS_NOT_CONFIGURED,
    AUTHORIZATION_HEADER_MISSING,
    INSUFFICIENT_ROLE,
    INVALID_AUDIENCE,
    INVALID_CLIENT,
    INVALID_ISSUER,
    INVALID_TOKEN,
)
from packages.core.auth_user import AuthUser
from packages.core.dependencies import require_role
from packages.core import security


class DummySigningKey:
    key = "dummy-public-key"


class DummyJwkClient:
    def get_signing_key_from_jwt(self, token: str) -> DummySigningKey:
        return DummySigningKey()


def set_allowed_clients(monkeypatch, windows: str = "oceansbio-windows", android: str = "oceansbio-android") -> None:
    monkeypatch.setattr(security.settings, "KEYCLOAK_WINDOWS_CLIENT_ID", windows)
    monkeypatch.setattr(security.settings, "KEYCLOAK_ANDROID_CLIENT_ID", android)


def set_token_claims(monkeypatch, claims: dict) -> None:
    monkeypatch.setattr(security, "_get_jwk_client", lambda force_refresh=False: DummyJwkClient())

    def fake_decode(token, key, algorithms, issuer, audience):
        assert key == "dummy-public-key"
        assert algorithms == ["RS256"]

        if claims.get("iss") != issuer:
            raise security.InvalidIssuerError("invalid issuer")

        token_audience = claims.get("aud")
        if isinstance(token_audience, list):
            audience_matches = audience in token_audience
        else:
            audience_matches = token_audience == audience

        if not audience_matches:
            raise security.InvalidAudienceError("invalid audience")

        return claims

    monkeypatch.setattr(security.jwt, "decode", fake_decode)


def assert_auth_error(exc_info: pytest.ExceptionInfo, code: str) -> None:
    exc = exc_info.value
    assert exc.status_code == 401
    assert exc.detail["code"] == code


def assert_forbidden_role_error(exc_info: pytest.ExceptionInfo, required_role: str) -> None:
    exc = exc_info.value
    assert exc.status_code == 403
    assert exc.detail["code"] == INSUFFICIENT_ROLE
    assert exc.detail["message"] == f"{required_role} role is required"


def auth_user_with_roles(roles: list[str]) -> AuthUser:
    return AuthUser(
        sub="test-sub",
        username="test-user",
        email="test@example.com",
        roles=roles,
        client_id="oceansbio-windows",
    )


def run_role_guard(required_role: str, roles: list[str]) -> AuthUser:
    role_dependency = require_role(required_role)
    return asyncio.run(role_dependency(request=make_request(), current_user=auth_user_with_roles(roles)))


def make_request(
    *,
    path: str = "/api/v1/auth/me",
    method: str = "GET",
    headers: dict[str, str] | None = None,
) -> Request:
    raw_headers = [
        (name.lower().encode("latin-1"), value.encode("latin-1"))
        for name, value in (headers or {}).items()
    ]
    return Request(
        {
            "type": "http",
            "method": method,
            "path": path,
            "headers": raw_headers,
            "client": ("127.0.0.1", 12345),
            "server": ("testserver", 80),
            "scheme": "http",
        }
    )


def test_validate_authorized_party_fails_when_allowed_clients_not_configured(monkeypatch):
    set_allowed_clients(monkeypatch, windows="", android="")

    with pytest.raises(HTTPException) as exc_info:
        security._validate_authorized_party({"azp": "oceansbio-windows"})

    assert_auth_error(exc_info, ALLOWED_CLIENTS_NOT_CONFIGURED)


def test_validate_authorized_party_fails_when_azp_missing(monkeypatch):
    set_allowed_clients(monkeypatch)

    with pytest.raises(HTTPException) as exc_info:
        security._validate_authorized_party({})

    assert_auth_error(exc_info, INVALID_CLIENT)


def test_validate_authorized_party_fails_when_azp_is_not_allowed(monkeypatch):
    set_allowed_clients(monkeypatch)

    with pytest.raises(HTTPException) as exc_info:
        security._validate_authorized_party({"azp": "unknown-client"})

    assert_auth_error(exc_info, INVALID_CLIENT)


def test_validate_authorized_party_allows_windows_client(monkeypatch):
    set_allowed_clients(monkeypatch)

    security._validate_authorized_party({"azp": "oceansbio-windows"})


def test_validate_authorized_party_allows_android_client(monkeypatch):
    set_allowed_clients(monkeypatch)

    security._validate_authorized_party({"azp": "oceansbio-android"})


def test_verify_token_fails_when_issuer_mismatches(monkeypatch):
    set_allowed_clients(monkeypatch)
    set_token_claims(
        monkeypatch,
        {
            "iss": "http://127.0.0.1:8080/realms/other",
            "aud": "oceansbio-backend",
            "azp": "oceansbio-windows",
        },
    )

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(security.verify_token("token"))

    assert_auth_error(exc_info, INVALID_ISSUER)


def test_verify_token_fails_when_audience_mismatches(monkeypatch):
    set_allowed_clients(monkeypatch)
    set_token_claims(
        monkeypatch,
        {
            "iss": "http://127.0.0.1:8080/realms/oceansbio",
            "aud": "unknown-audience",
            "azp": "oceansbio-windows",
        },
    )

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(security.verify_token("token"))

    assert_auth_error(exc_info, INVALID_AUDIENCE)


def test_verify_token_allows_string_audience(monkeypatch):
    set_allowed_clients(monkeypatch)
    claims = {
        "iss": "http://127.0.0.1:8080/realms/oceansbio",
        "aud": "oceansbio-backend",
        "azp": "oceansbio-windows",
    }
    set_token_claims(monkeypatch, claims)

    assert asyncio.run(security.verify_token("token")) == claims


def test_verify_token_allows_list_audience(monkeypatch):
    set_allowed_clients(monkeypatch)
    claims = {
        "iss": "http://127.0.0.1:8080/realms/oceansbio",
        "aud": ["account", "oceansbio-backend"],
        "azp": "oceansbio-android",
    }
    set_token_claims(monkeypatch, claims)

    assert asyncio.run(security.verify_token("token")) == claims


def test_doctor_role_allows_doctor_guard():
    user = run_role_guard("doctor", ["doctor"])

    assert user.roles == ["doctor"]


def test_patient_role_allows_patient_guard():
    user = run_role_guard("patient", ["patient"])

    assert user.roles == ["patient"]


def test_patient_role_fails_doctor_guard():
    with pytest.raises(HTTPException) as exc_info:
        run_role_guard("doctor", ["patient"])

    assert_forbidden_role_error(exc_info, "doctor")


def test_doctor_role_fails_patient_guard():
    with pytest.raises(HTTPException) as exc_info:
        run_role_guard("patient", ["doctor"])

    assert_forbidden_role_error(exc_info, "patient")


def test_missing_roles_fail_role_guards():
    with pytest.raises(HTTPException) as doctor_exc_info:
        run_role_guard("doctor", [])

    assert_forbidden_role_error(doctor_exc_info, "doctor")

    with pytest.raises(HTTPException) as patient_exc_info:
        run_role_guard("patient", [])

    assert_forbidden_role_error(patient_exc_info, "patient")


def test_keycloak_default_roles_do_not_satisfy_doctor_or_patient_guards():
    default_roles = [
        "default-roles-oceansbio",
        "offline_access",
        "uma_authorization",
    ]

    with pytest.raises(HTTPException) as doctor_exc_info:
        run_role_guard("doctor", default_roles)

    assert_forbidden_role_error(doctor_exc_info, "doctor")

    with pytest.raises(HTTPException) as patient_exc_info:
        run_role_guard("patient", default_roles)

    assert_forbidden_role_error(patient_exc_info, "patient")


def test_missing_authorization_header_keeps_401_and_records_audit(monkeypatch):
    audit_calls = []
    monkeypatch.setattr(api_dependencies, "record_auth_audit_event", lambda **kwargs: audit_calls.append(kwargs))

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(api_dependencies.get_current_user(request=make_request(), credentials=None))

    assert_auth_error(exc_info, AUTHORIZATION_HEADER_MISSING)
    assert len(audit_calls) == 1
    assert audit_calls[0]["action"] == "AUTH_FAILED"
    assert audit_calls[0]["code"] == AUTHORIZATION_HEADER_MISSING


def test_invalid_token_keeps_401_and_records_audit(monkeypatch):
    async def fake_verify_token(token: str):
        raise HTTPException(
            status_code=401,
            detail={"code": INVALID_TOKEN, "message": "Token is invalid"},
        )

    audit_calls = []
    monkeypatch.setattr(api_dependencies, "verify_token", fake_verify_token)
    monkeypatch.setattr(api_dependencies, "record_auth_audit_event", lambda **kwargs: audit_calls.append(kwargs))

    request = make_request(headers={"Authorization": "Bearer invalid-token"})
    credentials = HTTPAuthorizationCredentials(scheme="Bearer", credentials="invalid-token")

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(api_dependencies.get_current_user(request=request, credentials=credentials))

    assert_auth_error(exc_info, INVALID_TOKEN)
    assert len(audit_calls) == 1
    assert audit_calls[0]["action"] == "AUTH_FAILED"
    assert audit_calls[0]["code"] == INVALID_TOKEN


def test_auth_audit_failure_does_not_change_401(monkeypatch):
    def fail_audit(**kwargs):
        raise RuntimeError("audit db down")

    monkeypatch.setattr(api_dependencies, "record_auth_audit_event", fail_audit)

    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(api_dependencies.get_current_user(request=make_request(), credentials=None))

    assert_auth_error(exc_info, AUTHORIZATION_HEADER_MISSING)


def test_patient_doctor_guard_keeps_403_and_records_audit(monkeypatch):
    audit_calls = []
    monkeypatch.setattr(api_dependencies, "record_auth_audit_event", lambda **kwargs: audit_calls.append(kwargs))

    role_dependency = require_role("doctor")
    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(
            role_dependency(
                request=make_request(path="/api/v1/auth/doctor-only"),
                current_user=auth_user_with_roles(["patient"]),
            )
        )

    assert_forbidden_role_error(exc_info, "doctor")
    assert len(audit_calls) == 1
    assert audit_calls[0]["action"] == "AUTH_FORBIDDEN"
    assert audit_calls[0]["code"] == INSUFFICIENT_ROLE
    assert audit_calls[0]["required_role"] == "doctor"


def test_role_audit_failure_does_not_change_403(monkeypatch):
    def fail_audit(**kwargs):
        raise RuntimeError("audit db down")

    monkeypatch.setattr(api_dependencies, "record_auth_audit_event", fail_audit)

    role_dependency = require_role("doctor")
    with pytest.raises(HTTPException) as exc_info:
        asyncio.run(
            role_dependency(
                request=make_request(path="/api/v1/auth/doctor-only"),
                current_user=auth_user_with_roles(["patient"]),
            )
        )

    assert_forbidden_role_error(exc_info, "doctor")
