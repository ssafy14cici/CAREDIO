# worker/tasks/complete_session.py

import pickle
from datetime import datetime, timezone
import structlog
from worker.celery_app import celery_app
from worker.pipeline.buffer import buffer_length
from worker.pipeline.signal import window_length, get_window, clear_window
from worker.pipeline.feature import get_features, clear_features
from worker.task_common import redis_buffer, acquire_session_complete_lock, release_session_complete_lock
from packages.core.realtime_events import publish_active_session_changed, publish_patient_event
from packages.core.audit.audit_log import update_audit_content_celery
from packages.core.audit.log_helper import celery_step, task_audit_log
from packages.db.session import SessionLocal
from packages.db.models.recording import RecordSession, RecordSessionStatusEnum, Signal
from packages.db.models.analysis import Feature
from packages.db.crud.caredio import update_session, bulk_update_signal_status, bulk_update_feature_status
from packages.db.crud.s3_migration import migrate_session_to_s3
from worker.tasks.retry_s3_migration import enqueue_s3_migration_retry_if_needed

TASK_NAME = "celery.complete_session"
RETRY_COUNTDOWN = 5   # 미처리 신호 남아있을 때 재시도 간격(초)
MAX_RETRIES     = 60  # 최대 5분(5s × 60) 대기


def _update_session_finish_audit(
    session_id: int,
    task_key: str,
    status: str,
    *,
    request_id: str | None = None,
    pipeline_status: str | None = None,
    pipeline_result: str | None = None,
    **fields,
) -> None:
    content_updates = {}
    if pipeline_status is not None:
        content_updates["pipeline_status"] = pipeline_status
    if pipeline_result is not None:
        content_updates["pipeline_result"] = pipeline_result

    inserted = update_audit_content_celery(
        task_key=task_key,
        celery_content={"status": status, "updated_at": datetime.now(timezone.utc).isoformat(), **fields},
        content_updates=content_updates or None,
        request_id=request_id,
        session_id=session_id,
        task_name="session.finish",
    )
    if not inserted:
        celery_step("session_finish_audit_insert_skipped", task_name=TASK_NAME, level="warning", session_id=session_id, request_id=request_id, task_key=task_key, status=status)


def _completion_status(session_status: str | None, has_gap: bool) -> tuple[str, bool]:
    """Return the target status and whether it waits for S3 migration."""
    if session_status == RecordSessionStatusEnum.TERMINATED_BY_TIMEOUT.value:
        return RecordSessionStatusEnum.TERMINATED_BY_TIMEOUT.value, False

    if session_status == RecordSessionStatusEnum.SUPERSEDING.value:
        return RecordSessionStatusEnum.COMPLETED_AS_SUPERSEDED.value, False

    if session_status == RecordSessionStatusEnum.COMPLETING.value:
        return (
            RecordSessionStatusEnum.COMPLETED_WITH_GAP.value
            if has_gap
            else RecordSessionStatusEnum.COMPLETED.value
        ), False

    if session_status == RecordSessionStatusEnum.COMPLETING_WITH_TIMEOUT.value:
        return RecordSessionStatusEnum.COMPLETED_WITH_TIMEOUT.value, True

    if session_status in {
        RecordSessionStatusEnum.TIMEOUT.value,
        RecordSessionStatusEnum.TIMEOUT_PROCESSING.value,
    }:
        return RecordSessionStatusEnum.COMPLETED_WITH_TIMEOUT.value, True

    if has_gap:
        return RecordSessionStatusEnum.COMPLETED_WITH_GAP.value, False

    return session_status or RecordSessionStatusEnum.COMPLETED.value, False


@celery_app.task(name="worker.tasks.complete_session", bind=True, max_retries=MAX_RETRIES)
@task_audit_log(task_name=TASK_NAME)
def complete_session(self, session_id: int, request_id: str | None = None):
    sid = str(session_id)
    structlog.contextvars.bind_contextvars(request_id=request_id, session_id=session_id)
    _update_session_finish_audit(session_id, "complete_session", "processing", request_id=request_id, pipeline_status="processing")

    # 1. 수신 buffer(redis_buffer)가 비워질 때까지 대기
    #    win_len(redis_signal sliding window)은 0이 아닌 게 정상 → 대기 조건 제외
    buf_len = buffer_length(sid)
    win_len = window_length(sid)
    if buf_len > 0:
    # if buf_len > 0:
        celery_step("complete_session_waiting", task_name=TASK_NAME, session_id=session_id, buf_len=buf_len, win_len=win_len)
        structlog.contextvars.unbind_contextvars("request_id", "session_id")
        raise self.retry(countdown=RETRY_COUNTDOWN)

    celery_step("complete_session_ready_for_migration", task_name=TASK_NAME, session_id=session_id, buf_len=buf_len, win_len=win_len)

    # 2. LOST signal 존재 여부 + session 상태로 최종 상태 결정
    if not acquire_session_complete_lock(session_id, f"complete_session:{session_id}"):
        celery_step("complete_session_lock_failed", task_name=TASK_NAME, session_id=session_id)
        structlog.contextvars.unbind_contextvars("request_id", "session_id")
        raise self.retry(countdown=RETRY_COUNTDOWN)

    db = SessionLocal()
    patient_id = None
    try:
        session = db.query(RecordSession).filter(RecordSession.id == session_id).first()
        session_status = session.status if session else None
        patient_id = session.patient_id if session else None

        has_gap = (
            db.query(Signal)
            .filter(Signal.session_id == session_id, Signal.status == "LOST")
            .first()
            is not None
        )

        final_status, defer_status_update_until_s3 = _completion_status(session_status, has_gap)

        if defer_status_update_until_s3:
            celery_step("session_completion_waiting_for_s3", task_name=TASK_NAME, session_id=session_id, current_status=session_status, final_status=final_status)
        else:
            update_session(db, session_id, status=final_status)
            celery_step("session_completed", task_name=TASK_NAME, session_id=session_id, status=final_status)

            if patient_id is not None:
                publish_patient_event(
                    patient_id=patient_id,
                    event_type="SESSION_COMPLETED",
                    data={
                        "session_id": session_id,
                        "session_status": final_status,
                    },
                )
                publish_active_session_changed(db, patient_id, reason="SESSION_COMPLETED")
    finally:
        db.close()
        release_session_complete_lock(session_id)

    # 3. window 잔여 신호 전부 DROPPED 처리 후 Redis 정리
    # pop될 때 이미 DONE 처리됐으므로 window에 남은 것은 분석에 기여 못 한 신호
    window_raw = get_window(sid)
    if window_raw:
        remaining_ids = [pickle.loads(r)["signal_id"] for r in window_raw]
        db = SessionLocal()
        try:
            bulk_update_signal_status(db, remaining_ids, "DROPPED")
        finally:
            db.close()
        celery_step("signals_dropped_on_completion", task_name=TASK_NAME, session_id=session_id, dropped_signal_ids=remaining_ids, dropped_count=len(remaining_ids))

    clear_window(sid)

    # feature 잔여 처리: pop될 때 이미 DONE 처리됐으므로 window에 남은 것은 전부 DROPPED
    features_raw = get_features(sid)
    if features_raw:
        remaining_feature_ids = [pickle.loads(r)["batch_id"] for r in features_raw]
        db = SessionLocal()
        try:
            bulk_update_feature_status(db, remaining_feature_ids, "DROPPED")
        finally:
            db.close()
        celery_step("features_dropped_on_completion", task_name=TASK_NAME, session_id=session_id, dropped_feature_ids=remaining_feature_ids, dropped_count=len(remaining_feature_ids))

    clear_features(sid)
    redis_buffer.delete(f"last_seq:{sid}")
    redis_buffer.delete(f"gap_wait:{sid}")

    # timeout task 취소 (정상 종료 시 불필요한 강제 종료 방지)
    timeout_task_id = redis_buffer.get(f"timeout_task:{sid}")
    if timeout_task_id:
        celery_app.control.revoke(timeout_task_id.decode())
        redis_buffer.delete(f"timeout_task:{sid}")

    # 4. NFS → S3 이관 (세션 완전 종료 후 단 한 번)
    db = SessionLocal()
    try:
        celery_step("s3_migration_call_start", task_name=TASK_NAME, session_id=session_id, request_id=request_id)
        result = migrate_session_to_s3(db, session_id)
        celery_step("s3_migration_call_complete", task_name=TASK_NAME, session_id=session_id, request_id=request_id, result=result)
        celery_step("s3_migration_complete", task_name=TASK_NAME, session_id=session_id, request_id=request_id, success=result["success_count"], failed=result["failed_count"])
        if result["failed_count"] > 0:
            celery_step("s3_migration_partial_failure", task_name=TASK_NAME, level="error", session_id=session_id, request_id=request_id, failed_items=result["failed_items"])
            retry_scheduled = enqueue_s3_migration_retry_if_needed(session_id, countdown=300, request_id=request_id)
            _update_session_finish_audit(session_id, "s3_migration", "retry_scheduled" if retry_scheduled else "failed", request_id=request_id, pipeline_status="retry_scheduled" if retry_scheduled else "failed", pipeline_result=None if retry_scheduled else "failed", result=result, retry_scheduled=retry_scheduled)
        elif defer_status_update_until_s3:
            update_session(db, session_id, status=final_status)
            celery_step("session_completed", task_name=TASK_NAME, session_id=session_id, request_id=request_id, status=final_status, completed_after="s3_migration")
            _update_session_finish_audit(session_id, "s3_migration", "success", request_id=request_id, pipeline_status="success", pipeline_result="success", result=result, final_status=final_status)
        else:
            _update_session_finish_audit(session_id, "s3_migration", "success", request_id=request_id, pipeline_status="success", pipeline_result="success", result=result, final_status=final_status)
    except Exception as ex:
        celery_step("s3_migration_failed", task_name=TASK_NAME, level="error", session_id=session_id, request_id=request_id, error_type=ex.__class__.__name__, error_message=str(ex))
        retry_scheduled = enqueue_s3_migration_retry_if_needed(session_id, countdown=300, request_id=request_id)
        _update_session_finish_audit(session_id, "s3_migration", "retry_scheduled" if retry_scheduled else "failed", request_id=request_id, pipeline_status="retry_scheduled" if retry_scheduled else "failed", pipeline_result=None if retry_scheduled else "failed", retry_scheduled=retry_scheduled, exception={"type": ex.__class__.__name__, "message": str(ex)})
    finally:
        db.close()
        structlog.contextvars.unbind_contextvars("request_id", "session_id")
