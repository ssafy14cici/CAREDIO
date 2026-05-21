import structlog
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from starlette import status

from fast_api.api.dependencies import require_doctor
from packages.core.auth_user import AuthUser
from packages.db.session import get_db
from packages.db.models.user import Doctor
from packages.db.crud.bookmark import (
    create_hrv_bookmark,
    list_hrv_bookmarks,
    get_hrv_bookmark,
    update_hrv_bookmark,
    delete_hrv_bookmark,
)
from packages.schemas.bookmark import HrvBookmarkCreate, HrvBookmarkUpdate, HrvBookmarkResponse

log = structlog.get_logger("hrv_bookmark")
router = APIRouter()


def _get_doctor_or_404(db: Session, keycloak_id: str) -> Doctor:
    doctor = db.query(Doctor).filter(Doctor.keycloak_id == keycloak_id).first()
    if not doctor:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "DOCTOR_NOT_FOUND", "message": "의사 정보를 찾을 수 없습니다."},
        )
    return doctor


def _get_bookmark_or_404(db: Session, bookmark_id: int):
    bookmark = get_hrv_bookmark(db, bookmark_id)
    if not bookmark:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "BOOKMARK_NOT_FOUND", "message": "북마크를 찾을 수 없습니다."},
        )
    return bookmark


def _check_ownership(bookmark, doctor_id: int) -> None:
    if bookmark.doctor_id != doctor_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "FORBIDDEN", "message": "본인의 북마크만 수정/삭제할 수 있습니다."},
        )


def _bookmark_dict(bookmark) -> dict:
    return HrvBookmarkResponse.model_validate(bookmark).model_dump()


# ── POST /api/v1/bookmarks ────────────────────────────────────
@router.post("", status_code=status.HTTP_201_CREATED)
def create_bookmark(
    body: HrvBookmarkCreate,
    current_user: AuthUser = Depends(require_doctor),
    db: Session = Depends(get_db),
):
    doctor = _get_doctor_or_404(db, current_user.sub)
    bookmark = create_hrv_bookmark(
        db,
        session_id=body.session_id,
        doctor_id=doctor.id,
        start_at=body.start_at,
        end_at=body.end_at,
        note=body.note,
        hrv_metric=body.hrv_metric,
    )
    return {"status": "success", "message": "북마크 생성 완료", "data": _bookmark_dict(bookmark)}


# ── GET /api/v1/bookmarks?session_id=X ───────────────────────
@router.get("")
def list_bookmarks(
    session_id: int,
    current_user: AuthUser = Depends(require_doctor),
    db: Session = Depends(get_db),
):
    bookmarks = list_hrv_bookmarks(db, session_id)
    return {"status": "success", "data": {"bookmarks": [_bookmark_dict(b) for b in bookmarks]}}


# ── PATCH /api/v1/bookmarks/{bookmark_id} ────────────────────
@router.patch("/{bookmark_id}")
def update_bookmark(
    bookmark_id: int,
    body: HrvBookmarkUpdate,
    current_user: AuthUser = Depends(require_doctor),
    db: Session = Depends(get_db),
):
    doctor = _get_doctor_or_404(db, current_user.sub)
    bookmark = _get_bookmark_or_404(db, bookmark_id)
    _check_ownership(bookmark, doctor.id)
    bookmark = update_hrv_bookmark(db, bookmark, note=body.note)
    return {"status": "success", "message": "북마크 수정 완료", "data": _bookmark_dict(bookmark)}


# ── DELETE /api/v1/bookmarks/{bookmark_id} ───────────────────
@router.delete("/{bookmark_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_bookmark(
    bookmark_id: int,
    current_user: AuthUser = Depends(require_doctor),
    db: Session = Depends(get_db),
):
    doctor = _get_doctor_or_404(db, current_user.sub)
    bookmark = _get_bookmark_or_404(db, bookmark_id)
    _check_ownership(bookmark, doctor.id)
    delete_hrv_bookmark(db, bookmark)
