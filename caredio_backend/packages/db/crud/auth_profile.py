from datetime import datetime, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from packages.core.auth_user import AuthUser
from packages.db.models.user import Doctor, Patient


def _profile_name_from_token(user: AuthUser) -> str:
    claims = user.raw_claims or {}
    name = user.username or claims.get("name") or "unknown"
    return str(name)[:50]


def get_or_create_patient_profile(db: Session, user: AuthUser) -> Patient:
    patient = (
        db.query(Patient)
        .filter(Patient.keycloak_id == user.sub, Patient.deleted_at.is_(None))
        .first()
    )
    if patient:
        return patient

    patient = Patient(
        keycloak_id=user.sub,
        name=_profile_name_from_token(user),
        doctor_id=None,
        created_at=datetime.now(timezone.utc),
    )
    db.add(patient)
    try:
        db.commit()
        db.refresh(patient)
        return patient
    except IntegrityError:
        db.rollback()
        patient = (
            db.query(Patient)
            .filter(Patient.keycloak_id == user.sub, Patient.deleted_at.is_(None))
            .first()
        )
        if patient:
            return patient
        raise


def get_or_create_doctor_profile(db: Session, user: AuthUser) -> Doctor:
    doctor = (
        db.query(Doctor)
        .filter(Doctor.keycloak_id == user.sub, Doctor.deleted_at.is_(None))
        .first()
    )
    if doctor:
        return doctor

    doctor = Doctor(
        keycloak_id=user.sub,
        name=_profile_name_from_token(user),
        created_at=datetime.now(timezone.utc),
    )
    db.add(doctor)
    try:
        db.commit()
        db.refresh(doctor)
        return doctor
    except IntegrityError:
        db.rollback()
        doctor = (
            db.query(Doctor)
            .filter(Doctor.keycloak_id == user.sub, Doctor.deleted_at.is_(None))
            .first()
        )
        if doctor:
            return doctor
        raise
