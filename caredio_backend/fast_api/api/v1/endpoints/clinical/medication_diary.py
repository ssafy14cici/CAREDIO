import structlog
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from starlette import status
from packages.core.auth_user import AuthUser
from packages.core.datetime_utils import utc_isoformat
from fast_api.api.dependencies import require_patient
from packages.db.session import get_db
from packages.db.crud.caredio import get_patient_by_keycloak_id
from packages.db.crud.clinical.medication_diary import (
    create_medication_diary,
    get_medication_diary,
    get_medication_diaries,
    update_medication_diary,
    delete_medication_diary,
)
from packages.schemas.clinical.medication_diary import (
    MedicationDiaryCreateRequest,
    MedicationDiaryUpdateRequest,
)

log = structlog.get_logger("medication_diary")

router = APIRouter()


def _get_patient_or_404(db: Session, keycloak_id: str):
    patient = get_patient_by_keycloak_id(db, keycloak_id)
    if not patient:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "PATIENT_NOT_FOUND", "message": "환자를 찾을 수 없습니다."},
        )
    return patient


def _diary_detail(diary) -> dict:
    return {
        "medication_diary_id": diary.id,
        "patient_id": diary.patient_id,
        "medicine_name": diary.medicine_name,
        "dosage": diary.dosage,
        "unit": diary.unit,
        "taken_at": utc_isoformat(diary.taken_at),
        "note": diary.note,
        "created_at": utc_isoformat(diary.created_at),
        "updated_at": utc_isoformat(diary.updated_at),
    }


# ── POST /api/v1/medication-diary/ ───────────────────────────
@router.post("/", status_code=status.HTTP_201_CREATED)
def create_diary(
    body: MedicationDiaryCreateRequest,
    current_user: AuthUser = Depends(require_patient),
    db: Session = Depends(get_db),
):
    patient = _get_patient_or_404(db, current_user.sub)
    structlog.contextvars.bind_contextvars(patient_id=patient.id)
    try:
        diary = create_medication_diary(
            db,
            patient_id=patient.id,
            medicine_name=body.medicine_name,
            dosage=body.dosage,
            unit=body.unit,
            taken_at=body.taken_at,
            note=body.note,
        )
        log.info("medication_diary_created", diary_id=diary.id)
        return {
            "status": "success",
            "message": "복약 일지 등록 완료",
            "data": {
                "medication_diary_id": diary.id,
                "created_at": utc_isoformat(diary.created_at),
            },
        }
    except HTTPException:
        raise
    except Exception as ex:
        log.exception("medication_diary_create_failed", error=str(ex))
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="복약일지 생성에 실패했습니다.")
    finally:
        structlog.contextvars.clear_contextvars()


# ── GET /api/v1/medication-diary/ ────────────────────────────
@router.get("/")
def list_diaries(
    current_user: AuthUser = Depends(require_patient),
    db: Session = Depends(get_db),
):
    patient = _get_patient_or_404(db, current_user.sub)
    structlog.contextvars.bind_contextvars(patient_id=patient.id)
    try:
        items = get_medication_diaries(db, patient_id=patient.id)
        return {
            "status": "success",
            "message": "복약 일지 목록 조회 완료",
            "data": {
                "items": [_diary_detail(d) for d in items],
            },
        }
    except HTTPException:
        raise
    except Exception as ex:
        log.exception("medication_diary_list_failed", error=str(ex))
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="복약일지 목록 조회에 실패했습니다.")
    finally:
        structlog.contextvars.clear_contextvars()


# ── GET /api/v1/medication-diary/{diary_id} ──────────────────
@router.get("/{diary_id}")
def get_diary(
    diary_id: int,
    current_user: AuthUser = Depends(require_patient),
    db: Session = Depends(get_db),
):
    patient = _get_patient_or_404(db, current_user.sub)
    structlog.contextvars.bind_contextvars(diary_id=diary_id, patient_id=patient.id)
    try:
        diary = get_medication_diary(db, diary_id)
        if not diary:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="복약일지를 찾을 수 없습니다.")
        if diary.patient_id != patient.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="해당 복약일지에 접근 권한이 없습니다.")
        return {
            "status": "success",
            "message": "복약 일지 조회 완료",
            "data": _diary_detail(diary),
        }
    except HTTPException:
        raise
    except Exception as ex:
        log.exception("medication_diary_get_failed", error=str(ex))
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="복약일지 조회에 실패했습니다.")
    finally:
        structlog.contextvars.clear_contextvars()


# ── PATCH /api/v1/medication-diary/{diary_id} ────────────────
@router.patch("/{diary_id}")
def update_diary(
    diary_id: int,
    body: MedicationDiaryUpdateRequest,
    current_user: AuthUser = Depends(require_patient),
    db: Session = Depends(get_db),
):
    patient = _get_patient_or_404(db, current_user.sub)
    structlog.contextvars.bind_contextvars(diary_id=diary_id, patient_id=patient.id)
    try:
        diary = get_medication_diary(db, diary_id)
        if not diary:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="복약일지를 찾을 수 없습니다.")
        if diary.patient_id != patient.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="해당 복약일지에 접근 권한이 없습니다.")
        diary = update_medication_diary(db, diary_id, **body.model_dump(exclude_none=True))
        log.info("medication_diary_updated", diary_id=diary_id)
        return {
            "status": "success",
            "message": "복약 일지 수정 완료",
            "data": _diary_detail(diary),
        }
    except HTTPException:
        raise
    except Exception as ex:
        log.exception("medication_diary_update_failed", error=str(ex))
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="복약일지 수정에 실패했습니다.")
    finally:
        structlog.contextvars.clear_contextvars()


# ── DELETE /api/v1/medication-diary/{diary_id} ───────────────
@router.delete("/{diary_id}")
def delete_diary(
    diary_id: int,
    current_user: AuthUser = Depends(require_patient),
    db: Session = Depends(get_db),
):
    patient = _get_patient_or_404(db, current_user.sub)
    structlog.contextvars.bind_contextvars(diary_id=diary_id, patient_id=patient.id)
    try:
        diary = get_medication_diary(db, diary_id)
        if not diary:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="복약일지를 찾을 수 없습니다.")
        if diary.patient_id != patient.id:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="해당 복약일지에 접근 권한이 없습니다.")
        diary = delete_medication_diary(db, diary_id)
        log.info("medication_diary_deleted", diary_id=diary_id)
        return {
            "status": "success",
            "message": "복약 일지 삭제 완료",
            "data": {
                "medication_diary_id": diary_id,
                "deleted_at": utc_isoformat(diary.deleted_at),
            },
        }
    except HTTPException:
        raise
    except Exception as ex:
        log.exception("medication_diary_delete_failed", error=str(ex))
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="복약일지 삭제에 실패했습니다.")
    finally:
        structlog.contextvars.clear_contextvars()
