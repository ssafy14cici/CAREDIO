from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from ...models.clinical import EmergencyContact
from ...models.user import Patient


def get_patient_by_keycloak_id(db: Session, keycloak_id: str) -> Optional[Patient]:
    return (
        db.query(Patient)
        .filter(Patient.keycloak_id == keycloak_id, Patient.deleted_at.is_(None))
        .first()
    )


def _commit(db: Session, obj):
    try:
        db.add(obj)
        db.commit()
        db.refresh(obj)
        return obj
    except Exception:
        db.rollback()
        raise


def create_emergency_contact(db: Session, patient_id: int, **kwargs) -> EmergencyContact:
    obj = EmergencyContact(patient_id=patient_id, **kwargs)
    return _commit(db, obj)


def get_emergency_contact(db: Session, contact_id: int) -> Optional[EmergencyContact]:
    return (
        db.query(EmergencyContact)
        .filter(
            EmergencyContact.id == contact_id,
            EmergencyContact.deleted_at.is_(None),
        )
        .first()
    )


def list_emergency_contacts(db: Session, patient_id: int) -> list[EmergencyContact]:
    return (
        db.query(EmergencyContact)
        .filter(
            EmergencyContact.patient_id == patient_id,
            EmergencyContact.deleted_at.is_(None),
        )
        .order_by(EmergencyContact.created_at.desc())
        .all()
    )


def update_emergency_contact(
    db: Session,
    contact: EmergencyContact,
    **kwargs,
) -> EmergencyContact:
    for key, value in kwargs.items():
        setattr(contact, key, value)
    contact.updated_at = datetime.now(timezone.utc)
    try:
        db.commit()
        db.refresh(contact)
    except Exception:
        db.rollback()
        raise
    return contact


def soft_delete_emergency_contact(
    db: Session,
    contact: EmergencyContact,
) -> EmergencyContact:
    contact.deleted_at = datetime.now(timezone.utc)
    try:
        db.commit()
        db.refresh(contact)
    except Exception:
        db.rollback()
        raise
    return contact
