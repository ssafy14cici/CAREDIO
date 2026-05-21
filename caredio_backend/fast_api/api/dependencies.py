import logging
from collections.abc import Callable
from typing import Any

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from packages.core.auth_audit import (
    AUTH_FAILED,
    AUTH_FORBIDDEN,
    extract_unverified_token_claims,
    record_auth_audit_event,
)
from packages.core.auth_error_codes import (
    AUTH_ERROR_MESSAGES,
    AUTHORIZATION_HEADER_MISSING,
    INSUFFICIENT_ROLE,
    INVALID_AUTH_SCHEME,
    INVALID_TOKEN,
)
from packages.core.auth_user import AuthUser
from packages.core.audit.log_helper import access_step
from packages.core.security import claims_to_auth_user, verify_token
from packages.db.crud.auth_profile import (
    get_or_create_doctor_profile,
    get_or_create_patient_profile,
)
from packages.db.session import get_db

logger = logging.getLogger(__name__)

# Bearer 토큰 추출
bearer_scheme = HTTPBearer(auto_error=False)
# auto_error = False 에러 응답을 통일하려고 / FastAPI 자체 에러를 막음


# 인증 실패 응답 생성
def _auth_exception(code: str, message: str) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail={"code": code, "message": message},
        headers={"WWW-Authenticate": "Bearer"},
    )


def _record_auth_audit_event(**kwargs: Any) -> None:
    """
    AUTH audit 기록 실패가 기존 401/403 응답 흐름을 깨지 않도록 방어한다.
    """
    try:
        record_auth_audit_event(**kwargs)
    except Exception:
        logger.warning("auth_audit_record_failed", exc_info=True)


def _raise_auth_exception(
    *,
    code: str,
    message: str,
    request: Request,
    token: str | None = None,
) -> None:
    access_step(
        "api_auth",
        step="validation_failed",
        task_name="auth.get_current_user",
        level="warning",
        code=code,
        reason=message,
        path=request.url.path,
        method=request.method,
    )
    _record_auth_audit_event(
        action=AUTH_FAILED,
        code=code,
        message=message,
        request=request,
        token_claims=extract_unverified_token_claims(token),
    )
    raise _auth_exception(code, message)


# 현재 사용자 가져오기
async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> AuthUser:
    authorization = request.headers.get("Authorization")

    if not authorization:
        _raise_auth_exception(
            code=AUTHORIZATION_HEADER_MISSING,
            message=AUTH_ERROR_MESSAGES[AUTHORIZATION_HEADER_MISSING],
            request=request,
        )

    scheme = authorization.split(" ", 1)[0]
    if scheme.lower() != "bearer":
        _raise_auth_exception(
            code=INVALID_AUTH_SCHEME,
            message=AUTH_ERROR_MESSAGES[INVALID_AUTH_SCHEME],
            request=request,
        )

    if credentials is None or not credentials.credentials:
        _raise_auth_exception(
            code=INVALID_TOKEN,
            message=AUTH_ERROR_MESSAGES[INVALID_TOKEN],
            request=request,
        )

    try:
        claims = await verify_token(credentials.credentials)
        return claims_to_auth_user(claims)
    except HTTPException as exc:
        detail = exc.detail if isinstance(exc.detail, dict) else {}
        code = detail.get("code", "AUTH_FAILED")
        message = detail.get("message", "Authentication failed")
        token_claims = extract_unverified_token_claims(credentials.credentials)

        access_step(
            "api_auth",
            step="validation_failed",
            task_name="auth.get_current_user",
            level="warning",
            code=code,
            reason=message,
            path=request.url.path,
            method=request.method,
            keycloak_id=(token_claims or {}).get("sub"),
            azp=(token_claims or {}).get("azp"),
            token_exp=(token_claims or {}).get("exp"),
        )

        _record_auth_audit_event(
            action=AUTH_FAILED,
            code=code,
            message=message,
            request=request,
            token_claims=token_claims,
        )
        raise


# role 검사
def require_role(required_role: str) -> Callable[..., Any]:
    async def role_dependency(
        request: Request,
        current_user: AuthUser = Depends(get_current_user),
    ) -> AuthUser:
        if required_role not in current_user.roles:
            access_step(
                "api_auth",
                step="validation_failed",
                task_name="auth.require_role",
                level="warning",
                code=INSUFFICIENT_ROLE,
                reason="insufficient_role",
                required_role=required_role,
                user_roles=current_user.roles,
                keycloak_id=current_user.sub,
                path=request.url.path,
                method=request.method,
            )
            _record_auth_audit_event(
                action=AUTH_FORBIDDEN,
                code=INSUFFICIENT_ROLE,
                message=f"{required_role} role is required",
                request=request,
                user=current_user,
                token_claims=getattr(current_user, "raw_claims", None),
                required_role=required_role,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": INSUFFICIENT_ROLE,
                    "message": f"{required_role} role is required",
                },
            )

        return current_user

    return role_dependency


async def ensure_doctor_profile(
    current_user: AuthUser,
    db: Session,
) -> AuthUser:
    if "doctor" not in current_user.roles:
        return current_user

    doctor = get_or_create_doctor_profile(db, current_user)
    access_step(
        "api_auth",
        step="doctor_profile_ready",
        task_name="auth.ensure_doctor_profile",
        keycloak_id=current_user.sub,
        doctor_id=doctor.id,
    )
    return current_user


async def require_doctor(
    current_user: AuthUser = Depends(require_role("doctor")),
    db: Session = Depends(get_db),
) -> AuthUser:
    await ensure_doctor_profile(current_user, db)
    return current_user


async def ensure_patient_profile(
    current_user: AuthUser,
    db: Session,
) -> AuthUser:
    if "patient" not in current_user.roles:
        return current_user

    patient = get_or_create_patient_profile(db, current_user)
    access_step(
        "api_auth",
        step="patient_profile_ready",
        task_name="auth.ensure_patient_profile",
        keycloak_id=current_user.sub,
        patient_id=patient.id,
        doctor_id=patient.doctor_id,
    )
    return current_user


async def require_patient(
    current_user: AuthUser = Depends(require_role("patient")),
    db: Session = Depends(get_db),
) -> AuthUser:
    await ensure_patient_profile(current_user, db)
    return current_user
