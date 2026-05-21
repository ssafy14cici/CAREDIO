from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from ...models.user import Doctor, Patient


def get_doctor_by_keycloak_id(db: Session, keycloak_id: str) -> Optional[Doctor]:
    return db.query(Doctor).filter(Doctor.keycloak_id == keycloak_id).first()


def get_patient(db: Session, patient_id: int) -> Optional[Patient]:
    return db.query(Patient).filter(Patient.id == patient_id).first()


def assign_patient_to_doctor(db: Session, doctor_id: int, patient_id: int) -> tuple[Patient, datetime]:
    assigned_at = datetime.now(timezone.utc)
    patient = db.query(Patient).filter(Patient.id == patient_id).first()
    patient.doctor_id = doctor_id
    patient.updated_at = assigned_at
    try:
        db.commit()
        db.refresh(patient)
    except Exception:
        db.rollback()
        raise
    return patient, assigned_at


def unassign_patient_from_doctor(db: Session, *, patient: Patient) -> Patient:
    patient.doctor_id = None
    patient.updated_at = datetime.now(timezone.utc)
    try:
        db.commit()
        db.refresh(patient)
    except Exception:
        db.rollback()
        raise
    return patient


def get_patient_by_id(db: Session, patient_id: int) -> Optional[Patient]:
    return (
        db.query(Patient)
        .filter(
            Patient.id == patient_id,
            Patient.deleted_at.is_(None),
        )
        .first()
    )


def count_patients_assigned_to_doctor(db: Session, doctor_id: int) -> int:
    return (
        db.query(Patient)
        .filter(
            Patient.doctor_id == doctor_id,
            Patient.deleted_at.is_(None),
        )
        .count()
    )


def list_patients_assigned_to_doctor(
    db: Session,
    doctor_id: int,
    *,
    offset: int,
    limit: int,
) -> list[Patient]:
    return (
        db.query(Patient)
        .filter(
            Patient.doctor_id == doctor_id,
            Patient.deleted_at.is_(None),
        )
        .order_by(Patient.id.asc())
        .offset(offset)
        .limit(limit)
        .all()
    )


def count_unassigned_patients(db: Session) -> int:
    return (
        db.query(Patient)
        .filter(
            Patient.doctor_id.is_(None),
            Patient.deleted_at.is_(None),
        )
        .count()
    )


def list_unassigned_patients(
    db: Session,
    *,
    offset: int,
    limit: int,
) -> list[Patient]:
    return (
        db.query(Patient)
        .filter(
            Patient.doctor_id.is_(None),
            Patient.deleted_at.is_(None),
        )
        .order_by(Patient.id.asc())
        .offset(offset)
        .limit(limit)
        .all()
    )
