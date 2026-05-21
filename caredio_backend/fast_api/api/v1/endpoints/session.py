import io
import pickle
import structlog
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from uuid import uuid4
from packages.core.audit.log_helper import access_log, access_step
from packages.core.datetime_utils import ensure_aware_utc, utc_isoformat
from packages.core.hash_util import compute_sha256_from_bytes
from packages.core.realtime_events import publish_active_session_changed, publish_patient_event

import numpy as np
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse
from sqlalchemy import func
from sqlalchemy.orm import Session
from starlette import status

from fast_api.api.dependencies import require_patient, require_role
from packages.core.auth_user import AuthUser
from packages.core.config import settings
from packages.core.redis_client import get_redis_buffer, get_redis_signal, get_redis_feature
from fast_api.celery_client import celery_app, complete_session, terminate_session_by_timeout, mark_session_timeout
from packages.db.session import get_db
from packages.db.models.recording import RecordSessionStatusEnum, Signal
from packages.db.models.user import Doctor, Patient
from packages.db.crud.caredio import (
    create_session,
    get_session,
    get_active_recording_session_by_patient,
    get_session_blocking_start_by_patient,
    update_session,
    get_last_signal,
    create_signal_with_batch,
    get_patient_by_keycloak_id,
    bulk_update_signal_status,
    bulk_update_feature_status,
)
from packages.db.crud.system import get_latest_config
from packages.schemas.session import (
    StartRecordRequest, StartRecordResponse,
    SendRecordResponse,
    FinishRecordRequest, FinishRecordResponse,
)

router = APIRouter()

MARK_TIMEOUT_TASK_PREFIX = "mark_timeout_task:"
SESSION_START_LOCK_PREFIX = "session_start_lock:"
SESSION_START_LOCK_TTL_SEC = 30
SESSION_START_RETRY_AFTER_SEC = 2
SESSION_MARK_TIMEOUT_SEC = 60
SIGNAL_UNRELIABLE_THRESHOLD_SEC = 5
SESSION_REPLACEMENT_SUPERSEDING_STATUS = RecordSessionStatusEnum.SUPERSEDING.value


def _is_sha256_hex(value: str) -> bool:
    return len(value) == 64 and all(char in "0123456789abcdef" for char in value)


def _schedule_session_mark_timeout(session_id: int) -> None:
    redis = get_redis_buffer()
    key = f"{MARK_TIMEOUT_TASK_PREFIX}{session_id}"
    old_task_id = redis.get(key)
    if old_task_id:
        celery_app.control.revoke(old_task_id.decode())

    result = mark_session_timeout.apply_async(
        args=[session_id],
        countdown=SESSION_MARK_TIMEOUT_SEC,
    )
    redis.set(key, result.id, ex=SESSION_MARK_TIMEOUT_SEC + 60)


def _cancel_session_mark_timeout(session_id: int) -> None:
    redis = get_redis_buffer()
    key = f"{MARK_TIMEOUT_TASK_PREFIX}{session_id}"
    old_task_id = redis.get(key)
    if old_task_id:
        celery_app.control.revoke(old_task_id.decode())
        redis.delete(key)


def _build_signal_audit_summary(db: Session, session_id: int) -> dict:
    status_rows = db.query(Signal.status, func.count()).filter(Signal.session_id == session_id).group_by(Signal.status).all()
    seq_min, seq_max, total = db.query(func.min(Signal.seq_no), func.max(Signal.seq_no), func.count(Signal.id)).filter(Signal.session_id == session_id).one()
    return {
        "signals_total": int(total or 0),
        "first_seq_no": seq_min,
        "last_seq_no": seq_max,
        "statuses": {str(signal_status or "UNKNOWN"): int(count) for signal_status, count in status_rows},
    }


def _session_start_lock_key(patient_id: int) -> str:
    return f"{SESSION_START_LOCK_PREFIX}{patient_id}"


def _acquire_session_start_lock(patient_id: int) -> str | None:
    holder = str(uuid4())
    acquired = get_redis_buffer().set(
        _session_start_lock_key(patient_id),
        holder,
        nx=True,
        ex=SESSION_START_LOCK_TTL_SEC,
    )
    return holder if acquired else None


def _release_session_start_lock(patient_id: int, holder: str | None) -> None:
    if holder is None:
        return
    redis = get_redis_buffer()
    key = _session_start_lock_key(patient_id)
    current_holder = redis.get(key)
    if isinstance(current_holder, bytes):
        current_holder = current_holder.decode()
    if current_holder == holder:
        redis.delete(key)


def _replacement_in_progress_response(session_id: int) -> JSONResponse:
    return JSONResponse(
        status_code=status.HTTP_202_ACCEPTED,
        headers={"Retry-After": str(SESSION_START_RETRY_AFTER_SEC)},
        content={
            "status": "pending",
            "code": "PREVIOUS_SESSION_CLOSING",
            "message": "Previous session is closing. Retry session start shortly.",
            "data": {
                "closing_session_id": session_id,
                "session_status": SESSION_REPLACEMENT_SUPERSEDING_STATUS,
                "retry_after_sec": SESSION_START_RETRY_AFTER_SEC,
            },
        },
    )


def _start_conflict(message: str, *, patient_id: int, reason: str) -> None:
    access_step(
        "api_session_start",
        step="session_start_conflict",
        task_name="session.start",
        level="warning",
        patient_id=patient_id,
        reason=reason,
    )
    raise HTTPException(
        status_code=status.HTTP_409_CONFLICT,
        detail=message,
    )


def _close_existing_session_before_replacement(db: Session, patient_id: int) -> JSONResponse | None:
    existing_session = get_session_blocking_start_by_patient(db, patient_id)
    if existing_session is None:
        return

    previous_status = existing_session.status
    close_status = SESSION_REPLACEMENT_SUPERSEDING_STATUS

    if previous_status == close_status:
        return _replacement_in_progress_response(existing_session.id)

    _cancel_session_mark_timeout(existing_session.id)

    last_signal = get_last_signal(db, existing_session.id)
    final_seq_no = last_signal.seq_no if last_signal else None
    update_session(
        db,
        existing_session.id,
        status=close_status,
        end_at=datetime.now(timezone.utc),
        final_seq_no=final_seq_no,
    )

    access_step(
        "api_session_start",
        step="existing_session_close_started",
        task_name="session.start",
        level="warning",
        patient_id=patient_id,
        closing_session_id=existing_session.id,
        prev_status=previous_status,
        close_status=close_status,
        final_seq_no=final_seq_no,
    )

    complete_session.apply_async(args=[existing_session.id])
    publish_active_session_changed(db, patient_id, reason="SESSION_SUPERSEDING")
    access_step(
        "api_session_start",
        step="existing_session_close_enqueued",
        task_name="session.start",
        patient_id=patient_id,
        closing_session_id=existing_session.id,
        close_status=close_status,
        final_seq_no=final_seq_no,
    )
    return _replacement_in_progress_response(existing_session.id)


def _get_signal_window_count(db: Session) -> int:
    config = get_latest_config(db)
    if config is None or not config.redis_signals_max_count:
        access_step("analysis config missing", step="system_error", task_name="session.send", level="error", reason="analysis_config_missing", field="redis_signals_max_count")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Analysis config is not configured.",
        )
    return config.redis_signals_max_count


def _is_unreliable_signal(send_time: datetime, received_at: datetime) -> tuple[bool, float]:
    receive_delay_sec = abs((received_at - send_time).total_seconds())
    return receive_delay_sec >= SIGNAL_UNRELIABLE_THRESHOLD_SEC, receive_delay_sec


def _is_hash_unreliable(reason: str | None) -> bool:
    return reason in {"hash_invalid", "hash_mismatch"}


def _parse_form_datetime(value: str, *, field_name: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return ensure_aware_utc(parsed, field_name=field_name)
    except ValueError as ex:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{field_name} must be a valid UTC ISO8601 datetime.",
        ) from ex


def _hash_rejection_detail(reason: str, signal_id: int, seq_no: int) -> dict[str, object]:
    return {
        "code": reason.upper(),
        "message": "Hash mismatch." if reason == "hash_mismatch" else "Invalid hash format.",
        "signal_id": signal_id,
        "seq_no": seq_no,
        "signal_status": "UNRELIABLE",
    }


def _signal_seen_at(signal: Signal | None) -> datetime | None:
    if signal is None:
        return None
    return signal.received_at or signal.send_at


def _compute_hash_status(raw_bytes: bytes, expected_hash: str, target_id: str) -> tuple[str, str | None]:
    computed_hash = compute_sha256_from_bytes(raw_bytes)
    normalized_hash = (expected_hash or "").strip().lower()

    if not _is_sha256_hex(normalized_hash):
        access_step(
            "hash_invalid_on_upload",
            step="hash_verify",
            task_name="integrity.upload_hash_verify",
            level="warning",
            target=target_id,
            reason="invalid_hash_format",
            expected_len=len(normalized_hash),
            actual_len=len(computed_hash),
        )
        return computed_hash, "hash_invalid"

    if computed_hash != normalized_hash:
        access_step(
            "hash_mismatch_on_upload",
            step="hash_verify",
            task_name="integrity.upload_hash_verify",
            level="warning",
            target=target_id,
            reason="hash_mismatch",
            expected_prefix=normalized_hash[:16],
            expected_suffix=normalized_hash[-8:],
            actual_prefix=computed_hash[:16],
            actual_suffix=computed_hash[-8:],
        )
        return computed_hash, "hash_mismatch"

    access_step(
        "hash_verified_on_upload",
        step="hash_verify",
        task_name="integrity.upload_hash_verify",
        target=target_id,
        sha256=computed_hash[:12],
    )
    return computed_hash, None


def _decode_redis_items(raw_items: list[bytes]) -> list[dict]:
    items = []
    for raw in raw_items:
        try:
            item = pickle.loads(raw)
        except Exception:
            continue
        if isinstance(item, dict):
            items.append(item)
    return items


def _clear_analysis_windows_for_unreliable(db: Session, session_id: int, seq_no: int) -> tuple[list[int], list[int]]:
    sid = str(session_id)
    signal_redis = get_redis_signal()
    feature_redis = get_redis_feature()
    buffer_redis = get_redis_buffer()

    signal_key = f"signals:{sid}"
    feature_key = f"features:{sid}"

    signal_items = _decode_redis_items(signal_redis.lrange(signal_key, 0, -1))
    feature_items = _decode_redis_items(feature_redis.lrange(feature_key, 0, -1))

    signal_ids = [
        item["signal_id"]
        for item in signal_items
        if item.get("signal_id") is not None
    ]
    feature_ids = [
        item["batch_id"]
        for item in feature_items
        if item.get("batch_id") is not None
    ]

    if signal_ids:
        bulk_update_signal_status(db, signal_ids, "DROPPED")
    if feature_ids:
        bulk_update_feature_status(db, feature_ids, "DROPPED")

    signal_redis.delete(signal_key)
    feature_redis.delete(feature_key)
    buffer_redis.delete(f"gap_wait:{sid}")
    buffer_redis.set(f"last_seq:{sid}", seq_no)

    return signal_ids, feature_ids


def _validate_signal_timing(db: Session, session_id: int, start_at: datetime) -> None:
    previous = (
        db.query(Signal)
        .filter(Signal.session_id == session_id, Signal.end_at.isnot(None))
        .filter(~Signal.status.in_(("UNRELIABLE", "DELAYED", "LOST", "DROPPED")))
        .order_by(Signal.end_at.desc())
        .first()
    )
    if previous and previous.end_at and start_at < previous.end_at:
        access_step("signal timing invalid", step="validation_failed", task_name="session.send", level="warning", reason="SIGNAL_START_BEFORE_PREVIOUS_END", session_id=session_id, previous_seq_no=previous.seq_no, previous_end_at=previous.end_at.isoformat(), start_at=start_at.isoformat())
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="start_at must be greater than or equal to previous signal end_at.",
        )


def _get_current_patient(db: Session, current_user: AuthUser):
    patient = get_patient_by_keycloak_id(db, current_user.sub)
    if not patient:
        access_step("api_patient_auth", step="validation_failed", task_name="patient.lookup", level="warning", reason="patient_not_found", keycloak_id=current_user.sub)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Patient not found.")
    return patient


def _assert_patient_owns_session(session, patient_id: int) -> None:
    if session.patient_id != patient_id:
        access_step("api_session_auth", step="validation_failed", task_name="session.access_check", level="warning", reason="session_access_denied", session_id=session.id, patient_id=patient_id)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Session access denied.")


@router.get("/active")
@access_log(task_name="session.active", success_to_audit=False)
def get_active_session(
    patient_id: int,
    current_user: AuthUser = Depends(require_role("doctor")),
    db: Session = Depends(get_db),
):
    doctor = db.query(Doctor).filter(Doctor.keycloak_id == current_user.sub).first()
    if not doctor:
        access_step("api_session_active", step="validation_failed", task_name="session.active", level="warning", reason="doctor_not_found", keycloak_id=current_user.sub)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Doctor not found")

    patient = db.query(Patient).filter(
        Patient.id == patient_id,
        Patient.doctor_id == doctor.id,
    ).first()
    if not patient:
        access_step("api_session_active", step="validation_failed", task_name="session.active", level="warning", reason="patient_access_denied", patient_id=patient_id, doctor_id=doctor.id)
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied for this patient")

    active_session = get_active_recording_session_by_patient(db, patient_id)
    if not active_session:
        return {"status": "success", "data": None}

    access_step("api_session_active", step="active_session_found", task_name="session.active", patient_id=patient_id, session_id=active_session.id, session_status=active_session.status)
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
@access_log(task_name="session.start")
def start_record(
    body: StartRecordRequest,
    current_user: AuthUser = Depends(require_patient),
    db: Session = Depends(get_db),
):
    structlog.contextvars.bind_contextvars(keycloak_id=current_user.sub)

    session = None
    patient_id = None
    session_start_lock_holder = None
    try:
        patient = _get_current_patient(db, current_user)
        patient_id = patient.id
        structlog.contextvars.bind_contextvars(patient_id=patient.id)
        session_start_lock_holder = _acquire_session_start_lock(patient.id)
        if session_start_lock_holder is None:
            _start_conflict(
                "Session start is already being processed. Please retry shortly.",
                patient_id=patient.id,
                reason="SESSION_START_LOCKED",
            )

        replacement_response = _close_existing_session_before_replacement(db, patient.id)
        if replacement_response is not None:
            return replacement_response

        # 1. 세션 생성 (upload_type / batch_duration은 현재 고정값)
        session = create_session(db, patient_id=patient.id, fs=body.fs, upload_type="STREAM")

        # 2. 세션 디렉토리 경로 기록
        session_dir = Path(settings.ECG_MERGE_DIR) / str(session.id)
        update_session(db, session.id, file_path=str(session_dir))

        _schedule_session_mark_timeout(session.id)
        terminate_session_by_timeout.apply_async(args=[session.id], countdown=3600)

        access_step("api_session_start", step="session_start_success", task_name="session.start", patient_id=patient.id, session_id=session.id, session_status=RecordSessionStatusEnum.RECORDING.value, fs=body.fs, upload_type="STREAM")

        publish_patient_event(
            patient_id=patient.id,
            event_type="SESSION_STARTED",
            data={
                "session_id": session.id,
                "session_status": RecordSessionStatusEnum.RECORDING.value,
            },
        )
        publish_active_session_changed(db, patient.id, reason="SESSION_STARTED")

        return StartRecordResponse(
            session_id=session.id,
            status=RecordSessionStatusEnum.RECORDING.value,
            message="Recording started.",
        )

    except HTTPException:
        raise
    except Exception as ex:
        access_step("api_session_start", step="system_error", task_name="session.start", level="exception", session_id=session.id if session else None, error_type=ex.__class__.__name__, error_message=str(ex))
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to start recording.")
    finally:
        if patient_id is not None:
            _release_session_start_lock(patient_id, session_start_lock_holder)
        structlog.contextvars.clear_contextvars()


# ──────────────────────────────────────────────────────────────
# POST /api/v1/session/send
# ──────────────────────────────────────────────────────────────

@router.post("/send", response_model=SendRecordResponse)
@access_log(task_name="session.send", success_to_audit=False)
async def send_record(
    request: Request,
    session_id: int = Form(...),
    seq_no: int = Form(...),
    start_at: str = Form(...),
    duration: int = Form(...),
    send_time: str = Form(...),
    fs: Optional[int] = Form(None),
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
        server_received_at = getattr(request.state, "received_at", None)
        if server_received_at is None:
            server_received_at = datetime.now(timezone.utc)
        else:
            server_received_at = ensure_aware_utc(server_received_at, field_name="received_at")
        patient = _get_current_patient(db, current_user)
        structlog.contextvars.bind_contextvars(patient_id=patient.id)

        start_at = _parse_form_datetime(start_at, field_name="start_at")
        send_time = _parse_form_datetime(send_time, field_name="send_time")
        if duration <= 0:
            raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="duration must be greater than 0.")

        # 1. 세션 유효성 검사
        # 활성 세션은 end_at 이 비어 있고 RECORDING / TIMEOUT / TIMEOUT_PROCESSING 상태만 허용한다.
        # TIMEOUT 으로 마킹된 세션도 client 가 밀린 신호를 보내올 수 있으므로 수신을 계속 허용한다.
        session = get_session(db, session_id)
        if not session:
            access_step("api_signal_send", step="validation_failed", task_name="session.send", level="warning", reason="session_not_found", session_id=session_id)
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found.")
        _assert_patient_owns_session(session, patient.id)
        if session.end_at is not None:
            access_step("api_signal_send", step="validation_failed", task_name="session.send", level="warning", reason="SESSION_ALREADY_ENDED", session_id=session_id)
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Session is already ended.")
        if session.status not in {
            RecordSessionStatusEnum.RECORDING.value,
            RecordSessionStatusEnum.TIMEOUT.value,
            RecordSessionStatusEnum.TIMEOUT_PROCESSING.value,
        }:
            access_step("api_signal_send", step="validation_failed", task_name="session.send", level="warning", reason="INVALID_SESSION_STATUS", session_id=session_id, session_status=session.status)
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Session is not accepting signals: {session.status}")
        if fs is not None:
            if fs <= 0:
                raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="fs must be greater than 0.")
            if session.fs is not None and fs != session.fs:
                access_step("api_signal_send", step="validation_failed", task_name="session.send", level="warning", reason="FS_MISMATCH", session_id=session_id, session_fs=session.fs, signal_fs=fs)
                raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="fs does not match session fs.")

        # 2. seq_no 연속성 검증 + 60초 갭 검사
        last_signal = get_last_signal(db, session_id)

        # 진입 시점 status 스냅샷 — update_session 후 SQLAlchemy identity map에 의해
        # session.status 가 즉시 갱신되므로, 같은 요청 안에서 RECORDING→TIMEOUT→TIMEOUT_PROCESSING
        # 연쇄 전이가 발생하지 않도록 분기 기준은 entry_status로 고정한다.
        entry_status = session.status

        # 직전 send 후 60초 이상 경과 → RECORDING이었던 세션을 TIMEOUT으로 마킹 (요청은 정상 수신)
        last_seen_at = _signal_seen_at(last_signal)
        if last_seen_at is not None:
            last_seen_at = ensure_aware_utc(last_seen_at, field_name="last_seen_at")
        elapsed_since_last_seen = (
            (server_received_at - last_seen_at).total_seconds()
            if last_seen_at is not None
            else None
        )

        if (
            entry_status == RecordSessionStatusEnum.RECORDING.value
            and elapsed_since_last_seen is not None
            and elapsed_since_last_seen >= SESSION_MARK_TIMEOUT_SEC
        ):
            update_session(db, session_id, status=RecordSessionStatusEnum.TIMEOUT.value)
            structlog.contextvars.bind_contextvars(
                audit_content_extra={
                    "session_timeout": {
                        "event_type": "session_timeout",
                        "reason": "no_signal_for_60_sec",
                        "session_id": session_id,
                        "previous_status": entry_status,
                        "session_status": RecordSessionStatusEnum.TIMEOUT.value,
                        "elapsed_sec": round(elapsed_since_last_seen, 3),
                        "last_seen_at": last_seen_at.isoformat(),
                        "last_seen_source": "received_at" if last_signal and last_signal.received_at else "send_at",
                    }
                }
            )
            access_step(
                "api_signal_send",
                step="session_marked_timeout_on_send",
                task_name="session.send",
                level="warning",
                session_id=session_id,
                previous_status=entry_status,
                session_status=RecordSessionStatusEnum.TIMEOUT.value,
                elapsed_sec=round(elapsed_since_last_seen, 3),
                last_seen_at=last_seen_at.isoformat(),
                last_seen_source="received_at" if last_signal and last_signal.received_at else "send_at",
            )
            publish_patient_event(
                patient_id=patient.id,
                event_type="SESSION_TIMEOUT",
                data={
                    "session_id": session_id,
                    "session_status": RecordSessionStatusEnum.TIMEOUT.value,
                },
            )
            publish_active_session_changed(db, patient.id, reason="SESSION_TIMEOUT")
        # 이미 TIMEOUT으로 마킹된 세션에 다음 신호가 들어옴 → TIMEOUT_PROCESSING 으로 전이
        elif entry_status == RecordSessionStatusEnum.TIMEOUT.value:
            update_session(db, session_id, status=RecordSessionStatusEnum.TIMEOUT_PROCESSING.value)
            access_step("api_signal_send", step="session_timeout_processing", task_name="session.send", session_id=session_id)
            publish_patient_event(
                patient_id=patient.id,
                event_type="SESSION_TIMEOUT_PROCESSING",
                data={
                    "session_id": session_id,
                    "session_status": RecordSessionStatusEnum.TIMEOUT_PROCESSING.value,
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
            access_step(
                "api_signal_send",
                step="validation_failed",
                task_name="session.send",
                level="warning",
                reason="DUPLICATE_SEQ_NO",
                session_id=session_id,
                seq_no=seq_no,
                existing_signal_id=duplicate.id,
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=f"Duplicate seq_no={seq_no} for session {session_id}.",
            )
        _validate_signal_timing(db, session_id, start_at)

        # 3. CSV 파일 읽기 및 NFS 저장
        raw_bytes = await file.read()
        segment_dir = Path(settings.ECG_SEGMENT_DIR) / str(session_id)
        segment_dir.mkdir(parents=True, exist_ok=True)

        signal_file = segment_dir / f"{seq_no}.csv"
        signal_file.write_bytes(raw_bytes)

        # 4. 해시 계산 (클라이언트가 안 보내면 서버에서 생성)
        computed_hash, hash_unreliable_reason = _compute_hash_status(
            raw_bytes,
            hash,
            target_id=f"session_id={session_id}, seq_no={seq_no}",
        )

        # 5. signal DB 기록 — batch 매핑은 후속 단계(슬라이딩 윈도우 로직)에서 batch_signal 로 처리
        end_at = datetime.fromtimestamp(
            start_at.timestamp() + duration, tz=timezone.utc
        )
        is_time_unreliable, receive_delay_sec = _is_unreliable_signal(send_time, server_received_at)
        unreliable_reasons = []
        if hash_unreliable_reason:
            unreliable_reasons.append(hash_unreliable_reason)
        if is_time_unreliable:
            unreliable_reasons.append("receive_time_gap")
        is_unreliable = bool(unreliable_reasons)

        # TIMEOUT / TIMEOUT_PROCESSING: 한번 갭 발생 후 수신된 신호는 전부 DELAYED
        if entry_status in {
            RecordSessionStatusEnum.TIMEOUT.value,
            RecordSessionStatusEnum.TIMEOUT_PROCESSING.value,
        }:
            signal_status = "UNRELIABLE" if is_unreliable else "DELAYED"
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
                send_at=send_time,
                received_at=server_received_at,
                status=signal_status,
            )
            if is_unreliable:
                dropped_signal_ids, dropped_feature_ids = _clear_analysis_windows_for_unreliable(db, session_id, seq_no)
                access_step("signal_unreliable", step="signal_unreliable", task_name="session.send", level="warning", session_id=session_id, signal_id=signal.id, seq_no=seq_no, unreliable_reasons=unreliable_reasons, receive_delay_sec=round(receive_delay_sec, 3), dropped_signal_ids=dropped_signal_ids, dropped_feature_ids=dropped_feature_ids)
                if _is_hash_unreliable(hash_unreliable_reason):
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail=_hash_rejection_detail(hash_unreliable_reason, signal.id, seq_no),
                    )
            else:
                access_step("signal_delayed_on_timeout", step="signal_delayed", task_name="session.send", level="warning", session_id=session_id, signal_id=signal.id, seq_no=seq_no, receive_delay_sec=round(receive_delay_sec, 3))
            return SendRecordResponse(
                session_id=session_id,
                seq_no=seq_no,
                signal_id=signal.id,
                status=signal_status,
                message="Signal received but marked unreliable." if is_unreliable else "Signal delayed due to session timeout.",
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
            send_at=send_time,
            received_at=server_received_at,
            status="UNRELIABLE" if is_unreliable else "WAITING",
        )

        if is_unreliable:
            dropped_signal_ids, dropped_feature_ids = _clear_analysis_windows_for_unreliable(db, session_id, seq_no)
            access_step(
                "signal_unreliable",
                step="signal_unreliable",
                task_name="session.send",
                level="warning",
                session_id=session_id,
                signal_id=signal.id,
                seq_no=seq_no,
                unreliable_reasons=unreliable_reasons,
                receive_delay_sec=round(receive_delay_sec, 3),
                dropped_signal_ids=dropped_signal_ids,
                dropped_feature_ids=dropped_feature_ids,
            )
            _schedule_session_mark_timeout(session_id)
            if _is_hash_unreliable(hash_unreliable_reason):
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=_hash_rejection_detail(hash_unreliable_reason, signal.id, seq_no),
                )
            return SendRecordResponse(
                session_id=session_id,
                seq_no=seq_no,
                signal_id=signal.id,
                status="UNRELIABLE",
                message="Signal discarded as unreliable. Please correct device time and retry with synchronized UTC send_time.",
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
            "send_time": utc_isoformat(send_time),
            "fs": fs if fs is not None else session.fs,
            "status": signal.status,
            "receive_delay_sec": receive_delay_sec,
            "unreliable_reasons": unreliable_reasons,
            "request_id": getattr(request.state, "request_id", None),
        })
        get_redis_buffer().rpush(f"buffers:{session_id}", entry)
        _schedule_session_mark_timeout(session_id)

        access_step("api_signal_send", step="signal_received", task_name="session.send", session_id=session_id, seq_no=seq_no, signal_id=signal.id, batch_id=batch.id)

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
        access_step("api_signal_send", step="system_error", task_name="session.send", level="exception", session_id=session_id, seq_no=seq_no, error_type=ex.__class__.__name__, error_message=str(ex))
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
    request: Request,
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
            access_step("api_session_finish", step="validation_failed", task_name="session.finish", level="warning", reason="SESSION_NOT_FOUND", session_id=body.session_id)
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found.")
        _assert_patient_owns_session(session, patient.id)
        finishable_statuses = {
            RecordSessionStatusEnum.RECORDING.value,
            RecordSessionStatusEnum.TIMEOUT.value,
            RecordSessionStatusEnum.TIMEOUT_PROCESSING.value,
        }
        if session.status not in finishable_statuses:
            access_step("api_session_finish", step="validation_failed", task_name="session.finish", level="warning", reason="INVALID_SESSION_STATUS", session_id=body.session_id, session_status=session.status)
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"Session cannot be finished in state: {session.status}")

        # 2. 마지막 seq_no 검증
        last_signal = get_last_signal(db, body.session_id)
        if last_signal and last_signal.seq_no != body.final_seq_no:
            access_step("api_session_finish", step="validation_failed", task_name="session.finish", level="warning", reason="FINAL_SEQ_NO_MISMATCH", session_id=body.session_id, expected_seq_no=last_signal.seq_no, received_seq_no=body.final_seq_no)
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=(
                    f"final_seq_no must match the last received seq_no "
                    f"({last_signal.seq_no})."
                ),
            )

        # 3. 세션 완료 처리
        if session.status == RecordSessionStatusEnum.TIMEOUT.value:
            new_status = RecordSessionStatusEnum.TERMINATED_BY_TIMEOUT.value
        elif session.status == RecordSessionStatusEnum.TIMEOUT_PROCESSING.value:
            new_status = RecordSessionStatusEnum.COMPLETING_WITH_TIMEOUT.value
        else:
            new_status = RecordSessionStatusEnum.COMPLETING.value

        update_session(
            db,
            body.session_id,
            status=new_status,
            end_at=datetime.now(timezone.utc),
            final_seq_no=body.final_seq_no,
        )

        complete_session.apply_async(
            args=[body.session_id],
            kwargs={
                "request_id": getattr(request.state, "request_id", None),
            },
        )

        access_step("api_session_finish", step="session_finishing", task_name="session.finish", session_id=body.session_id, patient_id=patient.id, final_seq_no=body.final_seq_no, session_status=new_status)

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

        structlog.contextvars.bind_contextvars(
            audit_content_extra={
                "signal_summary": _build_signal_audit_summary(db, body.session_id),
            }
        )

        return FinishRecordResponse(
            session_id=body.session_id,
            final_seq_no=body.final_seq_no,
            status=new_status,
            message="Recording finishing.",
        )

    except HTTPException:
        raise
    except Exception as ex:
        access_step("api_session_finish", step="system_error", task_name="session.finish", level="exception", session_id=body.session_id, final_seq_no=body.final_seq_no, error_type=ex.__class__.__name__, error_message=str(ex))
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to finish recording.")
    finally:
        structlog.contextvars.clear_contextvars()
