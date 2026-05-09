import time
from typing import Any

import jwt
import structlog
from fastapi import HTTPException, status
from jwt import PyJWKClient
from jwt.exceptions import (
    ExpiredSignatureError,
    InvalidAudienceError,
    InvalidIssuerError,
    InvalidSignatureError,
    InvalidTokenError,
    PyJWKClientError,
)

from packages.core.auth_user import AuthUser
from packages.core.auth_error_codes import (
    ALLOWED_CLIENTS_NOT_CONFIGURED,
    AUTH_ERROR_MESSAGES,
    INVALID_AUDIENCE,
    INVALID_CLIENT,
    INVALID_ISSUER,
    INVALID_TOKEN,
    TOKEN_EXPIRED,
    TOKEN_VERIFICATION_FAILED,
)
from packages.core.audit.log_helper import access_step
from packages.core.audit.constants import AuditMessage, AuditAction
from packages.core.config import settings

log = structlog.get_logger("security")

_jwk_client: PyJWKClient | None = None
_jwk_client_expires_at: float = 0


def _auth_exception(code: str, message: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail={"code": code, "message": message},
        headers={"WWW-Authenticate": "Bearer"},
    )

# Keycloak JWKS URL로 공개키 가져오기
def _get_jwk_client(force_refresh: bool = False) -> PyJWKClient:
    global _jwk_client, _jwk_client_expires_at
    now = time.time()
    if force_refresh or _jwk_client is None or now >= _jwk_client_expires_at:
        _jwk_client = PyJWKClient(settings.KEYCLOAK_JWKS_URL)
        _jwk_client_expires_at = now + settings.KEYCLOAK_JWKS_CACHE_TTL_SECONDS
    return _jwk_client

# 허용 client 확인
def _allowed_client_ids() -> set[str]:
    return {
        client_id
        for client_id in (
            settings.KEYCLOAK_WINDOWS_CLIENT_ID,
            settings.KEYCLOAK_ANDROID_CLIENT_ID,
        )
        if client_id
    }

# azp(authorized party) 검증
def _validate_authorized_party(payload: dict[str, Any]) -> None:
    allowed_clients = _allowed_client_ids()
    if not allowed_clients:
        access_step(
            AuditMessage.SECURITY_TOKEN_VALIDATE,
            step="validation_failed",
            action=AuditAction.SECURITY_TOKEN_VALIDATE,
            task_name="security.validate_authorized_party",
            level="error",
            reason=ALLOWED_CLIENTS_NOT_CONFIGURED,
        )
        raise _auth_exception(
            ALLOWED_CLIENTS_NOT_CONFIGURED,
            "Allowed Keycloak client IDs are not configured",
        )

    client_id = payload.get("azp")
    if client_id not in allowed_clients:
        access_step(
            AuditMessage.SECURITY_TOKEN_VALIDATE,
            step="validation_failed",
            action=AuditAction.SECURITY_TOKEN_VALIDATE,
            task_name="security.validate_authorized_party",
            level="warning",
            reason=INVALID_CLIENT,
            azp=client_id,
        )
        raise _auth_exception(
            INVALID_CLIENT,
            "Token authorized party is not allowed",
        )

# 실제 JWT 검증
def _decode_token(token: str, force_refresh_jwks: bool = False) -> dict[str, Any]:
    signing_key = _get_jwk_client(force_refresh=force_refresh_jwks).get_signing_key_from_jwt(token)
    payload = jwt.decode(
        token,
        signing_key.key,
        algorithms=["RS256"],
        issuer=settings.KEYCLOAK_ISSUER_URL,
        audience=settings.KEYCLOAK_AUDIENCE,
    )
    _validate_authorized_party(payload)
    return payload


async def verify_token(token: str) -> dict[str, Any]:
    try:
        try:
            # First, validate with the currently cached JWKS client.
            return _decode_token(token)
        except (PyJWKClientError, InvalidSignatureError):
            # Keycloak key rotation may change the token kid/signing key.
            # Refresh JWKS and retry exactly once; a second failure is mapped
            # by the outer except blocks below, avoiding an infinite retry loop.
            return _decode_token(token, force_refresh_jwks=True)
    except ExpiredSignatureError:
        access_step(
            AuditMessage.SECURITY_TOKEN_VALIDATE,
            step="validation_failed",
            action=AuditAction.SECURITY_TOKEN_VALIDATE,
            task_name="security.verify_token",
            level="warning",
            reason=TOKEN_EXPIRED,
        )
        raise _auth_exception(TOKEN_EXPIRED, AUTH_ERROR_MESSAGES[TOKEN_EXPIRED])
    except InvalidIssuerError:
        access_step(
            AuditMessage.SECURITY_TOKEN_VALIDATE,
            step="validation_failed",
            action=AuditAction.SECURITY_TOKEN_VALIDATE,
            task_name="security.verify_token",
            level="warning",
            reason=INVALID_ISSUER,
        )
        raise _auth_exception(INVALID_ISSUER, AUTH_ERROR_MESSAGES[INVALID_ISSUER])
    except InvalidAudienceError:
        access_step(
            AuditMessage.SECURITY_TOKEN_VALIDATE,
            step="validation_failed",
            action=AuditAction.SECURITY_TOKEN_VALIDATE,
            task_name="security.verify_token",
            level="warning",
            reason=INVALID_AUDIENCE,
        )
        raise _auth_exception(INVALID_AUDIENCE, AUTH_ERROR_MESSAGES[INVALID_AUDIENCE])
    except PyJWKClientError:
        access_step(
            AuditMessage.SECURITY_TOKEN_VALIDATE,
            step="validation_failed",
            action=AuditAction.SECURITY_TOKEN_VALIDATE,
            task_name="security.verify_token",
            level="warning",
            reason="JWKS_FETCH_FAILED",
        )
        raise _auth_exception(TOKEN_VERIFICATION_FAILED, AUTH_ERROR_MESSAGES[TOKEN_VERIFICATION_FAILED])
    except InvalidTokenError:
        access_step(
            AuditMessage.SECURITY_TOKEN_VALIDATE,
            step="validation_failed",
            action=AuditAction.SECURITY_TOKEN_VALIDATE,
            task_name="security.verify_token",
            level="warning",
            reason=INVALID_TOKEN,
        )
        raise _auth_exception(INVALID_TOKEN, "Token is invalid")

    except HTTPException:
        # _validate_authorized_party 등에서 던진 예외는 이미 로그 남김
        raise
    except Exception as ex:
        log.exception("token_verification_failed", reason="UNEXPECTED_ERROR", error=str(ex))
        raise _auth_exception(TOKEN_VERIFICATION_FAILED, "Token verification failed")

# claims를 AuthUser로 변환
def claims_to_auth_user(claims: dict[str, Any]) -> AuthUser:
    subject = claims.get("sub")
    if not subject:
        access_step(
            AuditMessage.SECURITY_TOKEN_VALIDATE,
            step="validation_failed",
            action=AuditAction.SECURITY_TOKEN_VALIDATE,
            task_name="security.claims_to_auth_user",
            level="warning",
            reason="INVALID_TOKEN_CLAIMS",
        )
        raise _auth_exception("INVALID_TOKEN_CLAIMS", "Token subject is missing")
    
    realm_access = claims.get("realm_access") or {}
    roles = realm_access.get("roles") or []
    if not isinstance(roles, list):
        roles = []

    return AuthUser(
        sub=subject,
        username=claims.get("preferred_username"),
        email=claims.get("email"),
        roles=roles,
        client_id=claims.get("azp"),
        raw_claims=claims,
    )
