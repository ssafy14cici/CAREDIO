import io
import pickle
from packages.core.integrity import compute_and_verify_on_upload
import structlog
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from packages.core.audit.log_helper import access_log, access_step
from packages.core.audit.constants import AuditAction, AuditMessage
from packages.core.datetime_utils import ensure_aware_utc, utc_isoformat
from packages.core.realtime_events import publish_active_session_changed, publish_patient_event

import numpy as np
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session
from starlette import status

from fast_api.api.dependencies import require_patient, require_role
from packages.core.auth_user import AuthUser
from packages.core.config import settings
from packages.core.redis_client import get_redis_buffer
from fast_api.celery_client import complete_session, terminate_session_by_timeout, mark_session_timeout
from packages.db.session import get_db
from packages.db.models.recording import Signal
from packages.db.models.user import Doctor, Patient
from packages.db.crud.caredio import (
    create_session,
    get_session,
    get_active_session_by_patient,
    update_session,
    create_batch,
    create_preprocessing,
    get_last_signal,
    create_signal_with_batch,
    get_patient_by_keycloak_id,
)
from packages.db.crud.system import get_latest_config
from packages.schemas.session import (
    StartRecordRequest, StartRecordResponse,
    SendRecordResponse,
    FinishRecordRequest, FinishRecordResponse,
)

log = structlog.get_logger("session")
router = APIRouter()


def _get_signal_window_count(db: Session) -> int:
    config = get_latest_config(db)
    if config is None or not config.redis_signals_max_count:
        log.error("analysis_config_missing", field="redis_signals_max_count")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Analysis config is not configured.",
        )
    return config.redis_signals_max_count


def _get_current_patient(db: Session, current_user: AuthUser):
    patient = get_patient_by_keycloak_id(db, current_user.sub)
    if not patient:
        access_step("api_patient_auth", step="validation_failed", action="patient_lookup", task_name="patient.lookup", level="warning", reason="patient_not_found", keycloak_id=current_user.sub)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found.")
    return patient


def _assert_patient_owns_session(session, patient_id: int) -> None:
    if session.patient_id != patient_id:
        access_step("api_session_auth", step="validation_failed", action="session_access_check", task_name="session.access_check", level="warning", reason="session_access_denied", session_id=session.id, patient_id=patient_id)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Session access denied.")


@router.get("/active")
@access_log(task_name="session.active", action=AuditAction.SESSION_ACTIVE_GET)
def get_active_session(
    patient_id: int,
    current_user: AuthUser = Depends(require_role("doctor")),
    db: Session = Depends(get_db),
):
    doctor = db.query(Doctor).filter(Doctor.keycloak_id == current_user.sub).first()
    if not doctor:
        access_step("api_session_active", step="validation_failed", action=AuditAction.SESSION_ACTIVE_GET, task_name="session.active", level="warning", reason="doctor_not_found", keycloak_id=current_user.sub)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Doctor not found")

    patient = db.query(Patient).filter(
        Patient.id == patient_id,
        Patient.doctor_id == doctor.id,
    ).first()
    if not patient:
        access_step("api_session_active", step="validation_failed", action=AuditAction.SESSION_ACTIVE_GET, task_name="session.active", level="warning", reason="patient_access_denied", patient_id=patient_id, doctor_id=doctor.id)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied for this patient")

    active_session = get_active_session_by_patient(db, patient_id)
    if not active_session:
        access_step("api_session_active", step="validation_failed", action=AuditAction.SESSION_ACTIVE_GET, task_name="session.active", level="warning", reason="active_session_not_found", patient_id=patient_id)
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Active session not found")

    access_step("api_session_active", step="active_session_found", action=AuditAction.SESSION_ACTIVE_GET, task_name="session.active", patient_id=patient_id, session_id=active_session.id, session_status=active_session.status)
    return {
        "status": "success",
        "data": {
            "session_id": active_session.id,
            "status": active_session.status,
            "start_at": utc_isoformat(active_session.start_at),
        },
    }



# ──────────────────────────────────────────────────────────────
# POST /api/v1/session/start
# ──────────────────────────────────────────────────────────────

@router.post("/start", response_model=StartRecordResponse)
@access_log(task_name="session.start", action=AuditAction.SESSION_START)
def start_record(
    body: StartRecordRequest,
    current_user: AuthUser = Depends(require_patient),
    db: Session = Depends(get_db),
):
    structlog.contextvars.bind_contextvars(keycloak_id=current_user.sub)

    session = None
    try:
        patient = _get_current_patient(db, current_user)
        structlog.contextvars.bind_contextvars(patient_id=patient.id)

        # 1. 세션 생성 (upload_type / batch_duration은 현재 고정값)
        session = create_session(db, patient_id=patient.id, fs=body.fs, upload_type="STREAM")

        # 2. 세션 디렉토리 경로 기록
        session_dir = Path(settings.ECG_MERGE_DIR) / str(session.id)
        update_session(db, session.id, file_path=str(session_dir))

        # 3. 첫 번째 batch + preprocessing 생성 (session과 원자적으로 묶임)
        batch = create_batch(db, session_id=session.id, batch_duration=300)
        create_preprocessing(db, batch_id=batch.id)

        mark_session_timeout.apply_async(args=[session.id], countdown=60)
        terminate_session_by_timeout.apply_async(args=[session.id], countdown=3600)

        access_step(AuditMessage.API_SESSION_START, step="session_start_success", action=AuditAction.SESSION_START, task_name="session.start", patient_id=patient.id, session_id=session.id, session_status="RECORDING", fs=body.fs, upload_type="STREAM")

        publish_patient_event(
            patient_id=patient.id,
            event_type="SESSION_STARTED",
            data={
                "session_id": session.id,
                "session_status": "RECORDING",
            },
        )
        publish_active_session_changed(db, patient.id, reason="SESSION_STARTED")

        return StartRecordResponse(
            session_id=session.id,
            status="RECORDING",
            message="Recording started.",
        )

    except HTTPException:
        raise
    except Exception as ex:
        # batch/preprocessing 생성 실패 시 orphan session 정리
        if session:
            update_session(db, session.id, status="FAILED")
        log.exception(AuditMessage.API_SESSION_START, step="system_error", action=AuditAction.SESSION_START, task_name="session.start", session_id=session.id if session else None, error_type=ex.__class__.__name__, error_message=str(ex))
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to start recording.")
    finally:
        structlog.contextvars.clear_contextvars()


# ──────────────────────────────────────────────────────────────
# POST /api/v1/session/send
# ──────────────────────────────────────────────────────────────

@router.post("/send", response_model=SendRecordResponse)
@access_log(task_name="session.send", action=AuditAction.SIGNAL_SEND)
async def send_record(
    session_id: int = Form(...),
    seq_no: int = Form(...),
    start_at: datetime = Form(...),
    duration: int = Form(...),
    file: UploadFile = File(..., description="CSV 신호 파일"),
    hash: str = Form(..., description="SHA-256 무결성 해시"),
    current_user: AuthUser = Depends(require_patient),
    db: Session = Depends(get_db),
):
    structlog.contextvars.bind_contextvars(
        session_id=session_id,
        seq_no=seq_no,
        keycloak_id=current_user.sub,
    )

    signal_file: Path | None = None
    try:
        patient = _get_current_patient(db, current_user)
        structlog.contextvars.bind_contextvars(patient_id=patient.id)

        try:
            start_at = ensure_aware_utc(start_at, field_name="start_at")
        except ValueError as ex:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ex)) from ex

        # 1. 세션 유효성 검사
        # 활성 세션은 end_at 이 비어 있고 RECORDING / TIMEOUT / TIMEOUT_PROCESSING 상태만 허용한다.
        # TIMEOUT 으로 마킹된 세션도 client 가 밀린 신호를 보내올 수 있으므로 수신을 계속 허용한다.
        session = get_session(db, session_id)
        if not session:
            access_step("api_session_active", step="validation_failed", action=AuditAction.SESSION_ACTIVE_GET, task_name="session.active", level="warning", reason="active_session_not_found")
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found.")
        _assert_patient_owns_session(session, patient.id)
        if session.end_at is not None:
            log.warning("validation_failed", reason="SESSION_ALREADY_ENDED", session_id=session_id)
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Session is already ended.")
        if session.status not in ("RECORDING", "TIMEOUT", "TIMEOUT_PROCESSING"):
            log.warning("validation_failed", reason="INVALID_SESSION_STATUS", status=session.status, session_id=session_id)
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Session is not accepting signals: {session.status}")

        # 2. seq_no 연속성 검증 + 60초 갭 검사
        last_signal = get_last_signal(db, session_id)

        # 진입 시점 status 스냅샷 — update_session 후 SQLAlchemy identity map에 의해
        # session.status 가 즉시 갱신되므로, 같은 요청 안에서 RECORDING→TIMEOUT→TIMEOUT_PROCESSING
        # 연쇄 전이가 발생하지 않도록 분기 기준은 entry_status로 고정한다.
        entry_status = session.status

        # 직전 send 후 60초 이상 경과 → RECORDING이었던 세션을 TIMEOUT으로 마킹 (요청은 정상 수신)
        if (
            entry_status == "RECORDING"
            and last_signal is not None
            and last_signal.send_at is not None
            and (datetime.now(timezone.utc) - last_signal.send_at).total_seconds() >= 60
        ):
            update_session(db, session_id, status="TIMEOUT")
            log.warning(
                "session_marked_timeout_on_send",
                session_id=session_id,
                gap_sec=int((datetime.now(timezone.utc) - last_signal.send_at).total_seconds()),
            )
            publish_patient_event(
                patient_id=patient.id,
                event_type="SESSION_TIMEOUT",
                data={
                    "session_id": session_id,
                    "session_status": "TIMEOUT",
                },
            )
            publish_active_session_changed(db, patient.id, reason="SESSION_TIMEOUT")
        # 이미 TIMEOUT으로 마킹된 세션에 다음 신호가 들어옴 → TIMEOUT_PROCESSING 으로 전이
        elif entry_status == "TIMEOUT":
            update_session(db, session_id, status="TIMEOUT_PROCESSING")
            log.info("session_timeout_processing", session_id=session_id)
            publish_patient_event(
                patient_id=patient.id,
                event_type="SESSION_TIMEOUT_PROCESSING",
                data={
                    "session_id": session_id,
                    "session_status": "TIMEOUT_PROCESSING",
                },
            )
            publish_active_session_changed(db, patient.id, reason="SESSION_TIMEOUT_PROCESSING")

        # 중복 검사: 같은 session_id + seq_no 가 이미 있으면 차단. 갭/역순/시작값은 허용.
        duplicate = (
            db.query(Signal)
            .filter(Signal.session_id == session_id, Signal.seq_no == seq_no)
            .first()
        )
        if duplicate is not None:
            log.warning("validation_failed", reason="DUPLICATE_SEQ_NO", seq_no=seq_no, session_id=session_id)
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Duplicate seq_no={seq_no} for session {session_id}.",
            )

        # 3. CSV 파일 읽기 및 NFS 저장
        raw_bytes = await file.read()
        segment_dir = Path(settings.ECG_SEGMENT_DIR) / str(session_id)
        segment_dir.mkdir(parents=True, exist_ok=True)

        signal_file = segment_dir / f"{seq_no}.csv"
        signal_file.write_bytes(raw_bytes)

        # 4. 해시 계산 (클라이언트가 안 보내면 서버에서 생성)
        # computed_hash = hashlib.sha256(raw_bytes).hexdigest()
        # if hash and hash != computed_hash:
        #     signal_file.unlink(missing_ok=True)
        #     raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="Hash mismatch.")
        # 4. ★ 해시 검증 (새 hash_util 사용) ★
        try:
            computed_hash = compute_and_verify_on_upload(
                raw_data=raw_bytes,
                expected_hash=hash,
                target_id=f"session_id={session_id}, seq_no={seq_no}",
            )
        except ValueError:
            signal_file.unlink(missing_ok=True)
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Hash mismatch."
            )

        # 5. signal DB 기록 — batch 매핑은 후속 단계(슬라이딩 윈도우 로직)에서 batch_signal 로 처리
        end_at = datetime.fromtimestamp(
            start_at.timestamp() + duration, tz=timezone.utc
        )

        # TIMEOUT / TIMEOUT_PROCESSING: 한번 갭 발생 후 수신된 신호는 전부 DELAYED
        if entry_status in ("TIMEOUT", "TIMEOUT_PROCESSING"):
            signal, batch = create_signal_with_batch(
                db,
                session_id=session_id,
                seq_no=seq_no,
                duration=duration,
                batch_duration=duration * _get_signal_window_count(db),
                start_at=start_at,
                end_at=end_at,
                file_path=str(signal_file),
                hash_value=computed_hash,
                send_at=datetime.now(timezone.utc),
                status="DELAYED",
            )
            log.warning("signal_delayed_on_timeout", session_id=session_id, seq_no=seq_no, signal_id=signal.id)
            return SendRecordResponse(
                session_id=session_id,
                seq_no=seq_no,
                signal_id=signal.id,
                status="DELAYED",
                message="Signal delayed due to session timeout.",
            )

        signal, batch = create_signal_with_batch(
            db,
            session_id=session_id,
            seq_no=seq_no,
            duration=duration,
            batch_duration=duration * _get_signal_window_count(db),
            start_at=start_at,
            end_at=end_at,
            file_path=str(signal_file),
            hash_value=computed_hash,
            send_at=datetime.now(timezone.utc),
        )

        # 6. CSV → numpy array → Redis buffer push
        # shape 고정: (2500, n_channels) — 250Hz × 10초
        # 워커에서 np.frombuffer(data, dtype=np.float64).reshape(2500, -1) 로 복원
        arr = np.genfromtxt(io.BytesIO(raw_bytes), delimiter=",")
        entry = pickle.dumps({
            "signal_id": signal.id,
            "batch_id": batch.id,
            "seq_no": seq_no,
            "data": arr.tobytes(),
            "start_at": utc_isoformat(start_at),
        })
        get_redis_buffer().rpush(f"buffers:{session_id}", entry)

        log.info(
            "signal_received",
            session_id=session_id,
            seq_no=seq_no,
            signal_id=signal.id,
            batch_id=batch.id,
        )

        return SendRecordResponse(
            session_id=session_id,
            seq_no=seq_no,
            signal_id=signal.id,
            status="RECEIVED",
            message="Signal received.",
        )

    except HTTPException:
        raise
    except Exception as ex:
        if signal_file and signal_file.exists():
            signal_file.unlink(missing_ok=True)
        log.exception("system_error", task="SIGNAL_SEND", error=str(ex))
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to receive signal.")
    finally:
        structlog.contextvars.clear_contextvars()


# ──────────────────────────────────────────────────────────────
# POST /api/v1/session/finish
# ──────────────────────────────────────────────────────────────

@router.post("/finish", response_model=FinishRecordResponse)
@access_log(task_name="session.finish")
def finish_record(
    body: FinishRecordRequest,
    current_user: AuthUser = Depends(require_patient),
    db: Session = Depends(get_db),
):
    structlog.contextvars.bind_contextvars(
        session_id=body.session_id,
        keycloak_id=current_user.sub,
    )

    try:
        patient = _get_current_patient(db, current_user)
        structlog.contextvars.bind_contextvars(patient_id=patient.id)

        # 1. 세션 유효성 검사
        session = get_session(db, body.session_id)
        if not session:
            log.warning("validation_failed", reason="SESSION_NOT_FOUND", session_id=body.session_id)
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found.")
        _assert_patient_owns_session(session, patient.id)
        finishable_statuses = {"RECORDING", "TIMEOUT", "TIMEOUT_PROCESSING"}
        if session.status not in finishable_statuses:
            log.warning("validation_failed", reason="INVALID_SESSION_STATUS", status=session.status, session_id=body.session_id)
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Session cannot be finished in state: {session.status}")

        # 2. 마지막 seq_no 검증
        last_signal = get_last_signal(db, body.session_id)
        if last_signal and last_signal.seq_no != body.final_seq_no:
            log.warning(
                "validation_failed",
                reason="FINAL_SEQ_NO_MISMATCH",
                expected=last_signal.seq_no,
                received=body.final_seq_no,
            )

        # 3. 세션 완료 처리
        if session.status == "TIMEOUT":
            new_status = "TERMINATED_BY_TIMEOUT"
        elif session.status == "TIMEOUT_PROCESSING":
            new_status = "COMPLETING_WITH_TIMEOUT"
        else:
            new_status = "COMPLETING"

        update_session(
            db,
            body.session_id,
            status=new_status,
            end_at=datetime.now(timezone.utc),
            final_seq_no=body.final_seq_no,
        )

        complete_session.delay(body.session_id)

        access_step(AuditMessage.API_SESSION_FINISH, step="session_finishing", action=AuditAction.SESSION_FINISH, task_name="session.finish", session_id=body.session_id, patient_id=patient.id, final_seq_no=body.final_seq_no, session_status=new_status)

        publish_patient_event(
            patient_id=patient.id,
            event_type="SESSION_FINISHING",
            data={
                "session_id": body.session_id,
                "session_status": new_status,
                "final_seq_no": body.final_seq_no,
            },
        )
        publish_active_session_changed(db, patient.id, reason="SESSION_FINISHING")


        return FinishRecordResponse(
            session_id=body.session_id,
            final_seq_no=body.final_seq_no,
            status=new_status,
            message="Recording finishing.",
        )

    except HTTPException:
        raise
    except Exception as ex:
        log.exception(AuditMessage.API_SESSION_FINISH, step="system_error", action=AuditAction.SESSION_FINISH, task_name="session.finish", session_id=body.session_id, final_seq_no=body.final_seq_no, error_type=ex.__class__.__name__, error_message=str(ex))
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to finish recording.")
    finally:
        structlog.contextvars.clear_contextvars()
