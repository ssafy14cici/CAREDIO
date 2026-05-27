from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

import jwt
import structlog
from fastapi import Request

from packages.core.audit.audit_log import insert_audit_log
from packages.core.audit.constants import AuditResult
from packages.core.auth_user import AuthUser
from packages.core.audit.log_helper import get_today_log_filename

log = structlog.get_logger()

AUTH_FAILED = "AUTH_FAILED"
AUTH_FORBIDDEN = "AUTH_FORBIDDEN"
TASK_VERIFY_TOKEN = "auth.verify_token"
TASK_REQUIRE_ROLE = "auth.require_role"
ANONYMOUS = "anonymous"


def extract_unverified_token_claims(token: str | None) -> dict[str, Any] | None:
    if not token:
        return None

    try:
        claims = jwt.decode(token, options={"verify_signature": False, "verify_aud": False})
    except Exception:
        return None

    return claims if isinstance(claims, dict) else None


def record_auth_audit_event(
    *,
    action: str,
    code: str,
    message: str,
    request: Request | None = None,
    user: AuthUser | None = None,
    token_claims: dict[str, Any] | None = None,
    required_role: str | None = None,
) -> None:
    try:
        created_at = datetime.now(timezone.utc)
        request_id = _request_id(request)
        task_name = TASK_REQUIRE_ROLE if action == AUTH_FORBIDDEN else TASK_VERIFY_TOKEN
        content = _content(
            code=code,
            message=message,
            request=request,
            user=user,
            token_claims=token_claims,
            required_role=required_role,
            request_id=request_id,
        )

        insert_audit_log(
            keycloak_id=_keycloak_id(user=user, token_claims=token_claims),
            task_id=request_id,
            request_id=request_id,
            session_id=None,
            task_name=task_name,
            result=AuditResult.FAILED,
            content=content,
            access_log_path=get_today_log_filename(),
            created_at=created_at,
            completed_at=created_at,
        )
    except Exception as exc:
        log.warning("auth_audit_record_failed", error=str(exc), task_name=TASK_REQUIRE_ROLE if action == AUTH_FORBIDDEN else TASK_VERIFY_TOKEN, code=_normalize_reason_code(code))


def _request_id(request: Request | None) -> str:
    if request is not None:
        state_request_id = getattr(request.state, "request_id", None)
        if state_request_id:
            return str(state_request_id)

        header_request_id = request.headers.get("X-Request-ID")
        if header_request_id:
            return header_request_id

    return str(uuid4())


def _keycloak_id(
    *,
    user: AuthUser | None,
    token_claims: dict[str, Any] | None,
) -> str:
    if user and user.sub:
        return user.sub

    subject = (token_claims or {}).get("sub")
    return str(subject) if subject else ANONYMOUS


def _content(
    *,
    code: str,
    message: str,
    request: Request | None,
    user: AuthUser | None,
    token_claims: dict[str, Any] | None,
    required_role: str | None,
    request_id: str,
) -> dict[str, Any]:
    claims = token_claims or {}
    roles = user.roles if user else _roles_from_claims(claims)
    client_id = user.client_id if user else claims.get("azp")
    method = request.method if request else None
    path = request.url.path if request else None
    auth_input = {
        "code": _normalize_reason_code(code),
        "message": message,
        "request_id": request_id,
        "client_id": client_id,
        "roles": roles,
        "required_role": required_role,
        "issuer": claims.get("iss"),
        "audience": claims.get("aud"),
        "azp": claims.get("azp"),
        "token_exp": claims.get("exp"),
        "client_ip": request.client.host if request and request.client else None,
        "user_agent": request.headers.get("user-agent") if request else None,
    }

    return {
        "method": method,
        "path": path,
        "input": auth_input,
        "output": None,
        "exception": {"type": "HTTPException", "reason": _normalize_reason_code(code), "message": message},
        "http_status": 403 if required_role else 401,
        "elapsed_ms": 0,
    }


def _roles_from_claims(claims: dict[str, Any]) -> list[str]:
    realm_access = claims.get("realm_access") or {}
    roles = realm_access.get("roles") or []
    return roles if isinstance(roles, list) else []


def _normalize_reason_code(value: str) -> str:
    return value.strip().replace("-", "_").replace(" ", "_").lower()
