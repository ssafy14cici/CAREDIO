from fastapi import APIRouter, Depends

from fast_api.api.dependencies import get_current_user, require_role
from packages.core.audit.constants import AuditAction
from packages.core.auth_user import AuthUser
from packages.core.audit.log_helper import access_log
from packages.schemas.auth_resource import AuthUserResponse, RoleGuardResponse


router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/me")
@access_log(task_name="auth.me", action=AuditAction.AUTH_ME)
async def get_me(
    current_user: AuthUser = Depends(get_current_user),
):
    return {
        "sub": current_user.sub,
        "username": current_user.username,
        "email": current_user.email,
        "roles": current_user.roles,
        "client_id": current_user.client_id,
    }


@router.get("/doctor-only", response_model=RoleGuardResponse)
@access_log(task_name="auth.doctor_only", action=AuditAction.AUTH_DOCTOR_ONLY)
async def doctor_only(
    current_user: AuthUser = Depends(require_role("doctor")),
):
    return {
        "message": "doctor role access granted",
        "sub": current_user.sub,
        "username": current_user.username,
        "roles": current_user.roles,
        "client_id": current_user.client_id,
    }


@router.get("/patient-only", response_model=RoleGuardResponse)
@access_log(task_name="auth.patient_only", action=AuditAction.AUTH_PATIENT_ONLY)
async def patient_only(
    current_user: AuthUser = Depends(require_role("patient")),
):
    return {
        "message": "patient role access granted",
        "sub": current_user.sub,
        "username": current_user.username,
        "roles": current_user.roles,
        "client_id": current_user.client_id,
    }
