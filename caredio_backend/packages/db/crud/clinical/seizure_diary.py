from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from ...models.clinical import SeizureDiary
from ...models.user import Patient
from ....core.datetime_utils import ensure_aware_utc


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


def create_seizure_diary(db: Session, patient_id: int, **kwargs) -> SeizureDiary:
    if "start_at" in kwargs and kwargs["start_at"] is not None:
        kwargs["start_at"] = ensure_aware_utc(kwargs["start_at"], field_name="start_at")
    obj = SeizureDiary(patient_id=patient_id, **kwargs)
    return _commit(db, obj)


def get_seizure_diary(db: Session, diary_id: int) -> Optional[SeizureDiary]:
    return (
        db.query(SeizureDiary)
        .filter(SeizureDiary.id == diary_id, SeizureDiary.deleted_at.is_(None))
        .first()
    )


def update_seizure_diary(db: Session, diary: SeizureDiary, **kwargs) -> SeizureDiary:
    if "start_at" in kwargs and kwargs["start_at"] is not None:
        kwargs["start_at"] = ensure_aware_utc(kwargs["start_at"], field_name="start_at")
    for key, value in kwargs.items():
        setattr(diary, key, value)
    try:
        db.commit()
        db.refresh(diary)
    except Exception:
        db.rollback()
        raise
    return diary


def soft_delete_seizure_diary(db: Session, diary: SeizureDiary) -> SeizureDiary:
    diary.deleted_at = datetime.now(timezone.utc)
    try:
        db.commit()
        db.refresh(diary)
    except Exception:
        db.rollback()
        raise
    return diary
