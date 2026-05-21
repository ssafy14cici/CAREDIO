from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session

from ..models.clinical import HrvBookmark


def create_hrv_bookmark(
    db: Session,
    session_id: int,
    doctor_id: int,
    start_at: datetime,
    end_at: datetime,
    note: Optional[str] = None,
    hrv_metric: Optional[str] = None,
) -> HrvBookmark:
    obj = HrvBookmark(
        session_id=session_id,
        doctor_id=doctor_id,
        start_at=start_at,
        end_at=end_at,
        note=note,
        hrv_metric=hrv_metric,
    )
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


def list_hrv_bookmarks(db: Session, session_id: int) -> list[HrvBookmark]:
    return (
        db.query(HrvBookmark)
        .filter(HrvBookmark.session_id == session_id)
        .order_by(HrvBookmark.start_at)
        .all()
    )


def get_hrv_bookmark(db: Session, bookmark_id: int) -> Optional[HrvBookmark]:
    return db.query(HrvBookmark).filter(HrvBookmark.id == bookmark_id).first()


def update_hrv_bookmark(db: Session, bookmark: HrvBookmark, note: Optional[str]) -> HrvBookmark:
    bookmark.note = note
    db.commit()
    db.refresh(bookmark)
    return bookmark


def delete_hrv_bookmark(db: Session, bookmark: HrvBookmark) -> None:
    db.delete(bookmark)
    db.commit()
