import structlog

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from starlette import status

from fast_api.api.dependencies import require_patient
from packages.core.auth_user import AuthUser
from packages.db.session import get_db
from packages.db.crud.clinical.seizure_diary import (
    get_patient_by_keycloak_id,
    create_seizure_diary,
    get_seizure_diary,
    update_seizure_diary,
    soft_delete_seizure_diary,
)
from packages.schemas.clinical.seizure_diary import (
    SeizureDiaryCreate,
    SeizureDiaryUpdate,
    SeizureDiaryCreateEnvelope,
    SeizureDiaryDetailEnvelope,
    SeizureDiaryUpdateEnvelope,
    SeizureDiaryDeleteEnvelope,
    SeizureDiaryDeleteData,
    SeizureDiaryResponse,
)
from packages.core.datetime_utils import utc_isoformat

log = structlog.get_logger("seizure_diary")

router = APIRouter()


def _get_patient_or_404(db: Session, keycloak_id: str):
    patient = get_patient_by_keycloak_id(db, keycloak_id)
    if not patient:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "PATIENT_NOT_FOUND", "message": "환자 정보를 찾을 수 없습니다."},
        )
    return patient


def _get_diary_or_404(db: Session, diary_id: int):
    diary = get_seizure_diary(db, diary_id)
    if not diary:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "DIARY_NOT_FOUND", "message": "해당 발작일지를 찾을 수 없습니다."},
        )
    return diary


def _check_ownership(diary, patient_id: int, action: str):
    if diary.patient_id != patient_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "FORBIDDEN", "message": f"본인의 발작일지만 {action}할 수 있습니다."},
        )


# ── POST /api/v1/seizure-diaries ─────────────────────────────
@router.post("", response_model=SeizureDiaryCreateEnvelope, status_code=status.HTTP_201_CREATED)
async def create_diary(
    body: SeizureDiaryCreate,
    current_user: AuthUser = Depends(require_patient),
    db: Session = Depends(get_db),
):
    patient = _get_patient_or_404(db, current_user.sub)
    diary = create_seizure_diary(
        db,
        patient_id=patient.id,
        start_at=body.start_at,
        duration_sec=body.duration_sec,
        category=body.category,
        seizure_type=body.seizure_type,
        intensity=body.intensity,
        is_warning=body.is_warning,
        trigger=body.trigger,
        location=body.location,
        content=body.content,
        note=body.note,
    )
    return SeizureDiaryCreateEnvelope(
        status="success",
        message="등록 완료",
        data=SeizureDiaryResponse.model_validate(diary),
    )


@router.get("/{diary_id}", response_model=SeizureDiaryDetailEnvelope)
async def get_diary(
    diary_id: int,
    current_user: AuthUser = Depends(require_patient),
    db: Session = Depends(get_db),
):
    patient = _get_patient_or_404(db, current_user.sub)
    diary = _get_diary_or_404(db, diary_id)
    _check_ownership(diary, patient.id, "조회")
    return SeizureDiaryDetailEnvelope(
        status="success",
        message="조회 성공",
        data=SeizureDiaryResponse.model_validate(diary),
    )


# ── PATCH /api/v1/seizure-diaries/{diary_id} ─────────────────
@router.patch("/{diary_id}", response_model=SeizureDiaryUpdateEnvelope)
async def update_diary(
    diary_id: int,
    body: SeizureDiaryUpdate,
    current_user: AuthUser = Depends(require_patient),
    db: Session = Depends(get_db),
):
    patient = _get_patient_or_404(db, current_user.sub)
    diary = _get_diary_or_404(db, diary_id)
    _check_ownership(diary, patient.id, "수정")
    updates = body.model_dump(exclude_none=True)
    if updates:
        update_seizure_diary(db, diary, **updates)
    return SeizureDiaryUpdateEnvelope(
        status="success",
        message="수정 완료",
        data=SeizureDiaryResponse.model_validate(diary),
    )


# ── DELETE /api/v1/seizure-diaries/{diary_id} ────────────────
@router.delete("/{diary_id}", response_model=SeizureDiaryDeleteEnvelope)
async def delete_diary(
    diary_id: int,
    current_user: AuthUser = Depends(require_patient),
    db: Session = Depends(get_db),
):
    patient = _get_patient_or_404(db, current_user.sub)
    diary = _get_diary_or_404(db, diary_id)
    _check_ownership(diary, patient.id, "삭제")
    soft_delete_seizure_diary(db, diary)
    deleted_at = diary.deleted_at
    return SeizureDiaryDeleteEnvelope(
        status="success",
        message="삭제 완료",
        data=SeizureDiaryDeleteData(
            id=str(diary.id),
            deleted_at=utc_isoformat(deleted_at) or "",
        ),
    )
