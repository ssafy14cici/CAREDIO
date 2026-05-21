from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from ...models.clinical import MedicationDiary
from ....core.datetime_utils import ensure_aware_utc


def _commit(db: Session, obj):
    try:
        db.add(obj)
        db.commit()
        db.refresh(obj)
        return obj
    except Exception:
        db.rollback()
        raise


# ── Create ───────────────────────────────────────────────────
def create_medication_diary(
    db: Session,
    patient_id: int,
    medicine_name: str,
    taken_at: datetime,
    dosage: Optional[int] = None,
    unit: Optional[str] = None,
    note: Optional[str] = None,
) -> MedicationDiary:
    taken_at = ensure_aware_utc(taken_at, field_name="taken_at")
    obj = MedicationDiary(
        patient_id=patient_id,
        medicine_name=medicine_name,
        dosage=dosage,
        unit=unit,
        taken_at=taken_at,
        note=note,
    )
    return _commit(db, obj)


# ── Read (단건) ──────────────────────────────────────────────
def get_medication_diary(db: Session, diary_id: int) -> Optional[MedicationDiary]:
    return (
        db.query(MedicationDiary)
        .filter(
            MedicationDiary.id == diary_id,
            MedicationDiary.deleted_at.is_(None),
        )
        .first()
    )


# ── Read (목록) ──────────────────────────────────────────────
def get_medication_diaries(
    db: Session,
    patient_id: int,
) -> list[MedicationDiary]:
    return (
        db.query(MedicationDiary)
        .filter(
            MedicationDiary.patient_id == patient_id,
            MedicationDiary.deleted_at.is_(None),
        )
        .all()
    )


# ── Update ───────────────────────────────────────────────────
def update_medication_diary(db: Session, diary_id: int, **kwargs) -> Optional[MedicationDiary]:
    obj = get_medication_diary(db, diary_id)
    if not obj:
        return None

    if "taken_at" in kwargs and kwargs["taken_at"] is not None:
        kwargs["taken_at"] = ensure_aware_utc(kwargs["taken_at"], field_name="taken_at")

    for key, value in kwargs.items():
        setattr(obj, key, value)

    obj.updated_at = datetime.now(timezone.utc)

    try:
        db.commit()
        db.refresh(obj)
    except Exception:
        db.rollback()
        raise
    return obj


# ── Delete (soft) ────────────────────────────────────────────
def delete_medication_diary(db: Session, diary_id: int) -> Optional[MedicationDiary]:
    obj = get_medication_diary(db, diary_id)
    if not obj:
        return None

    obj.deleted_at = datetime.now(timezone.utc)

    try:
        db.commit()
        db.refresh(obj)
    except Exception:
        db.rollback()
        raise
    return obj
