from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from fast_api.api.dependencies import (
    ensure_doctor_profile,
    ensure_patient_profile,
    get_current_user,
    require_doctor,
    require_patient,
)
from packages.core.auth_user import AuthUser
from packages.core.audit.log_helper import access_log
from packages.db.models.user import Doctor, Patient
from packages.db.session import get_db
from packages.schemas.auth_resource import RoleGuardResponse


router = APIRouter(prefix="/auth", tags=["auth"])


@router.get("/me")
@access_log(task_name="auth.me")
async def get_me(
    current_user: AuthUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    response = {
        "sub": current_user.sub,
        "username": current_user.username,
        "email": current_user.email,
        "roles": current_user.roles,
        "client_id": current_user.client_id,
    }

    if "doctor" in current_user.roles:
        await ensure_doctor_profile(current_user, db)
        doctor = db.query(Doctor).filter(Doctor.keycloak_id == current_user.sub).first()
        response["doctor_id"] = doctor.id if doctor else None
    elif "patient" in current_user.roles:
        await ensure_patient_profile(current_user, db)
        patient = db.query(Patient).filter(Patient.keycloak_id == current_user.sub).first()
        response["patient_id"] = patient.id if patient else None
        response["doctor_id"] = patient.doctor_id if patient else None

    return response


@router.get("/doctor-only", response_model=RoleGuardResponse)
@access_log(task_name="auth.doctor_only")
async def doctor_only(
    current_user: AuthUser = Depends(require_doctor),
):
    return {
        "message": "doctor role access granted",
        "sub": current_user.sub,
        "username": current_user.username,
        "roles": current_user.roles,
        "client_id": current_user.client_id,
    }


@router.get("/patient-only", response_model=RoleGuardResponse)
@access_log(task_name="auth.patient_only")
async def patient_only(
    current_user: AuthUser = Depends(require_patient),
):
    return {
        "message": "patient role access granted",
        "sub": current_user.sub,
        "username": current_user.username,
        "roles": current_user.roles,
        "client_id": current_user.client_id,
    }
