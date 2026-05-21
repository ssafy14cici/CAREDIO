# worker/tasks/terminate_session_by_timeout.py
#
# 세션 시작 시 countdown=3600으로 예약.
# /finish 없이 클라이언트가 사라진 경우 세션을 강제 종료.
#
# 호출 예시 (FastAPI session/start):
#   celery_app.send_task(
#       "worker.tasks.terminate_session_by_timeout",
#       args=[session_id],
#       countdown=3600,
#   )

from datetime import datetime, timezone

from worker.celery_app import celery_app
from worker.task_common import acquire_session_complete_lock, release_session_complete_lock
from packages.core.audit.log_helper import celery_step, task_audit_log
from packages.core.realtime_events import publish_active_session_changed, publish_patient_event
from packages.db.session import SessionLocal
from packages.db.models.recording import RecordSession, RecordSessionStatusEnum, Signal
from packages.db.crud.caredio import update_session


LIVE_STATUSES = {
    RecordSessionStatusEnum.RECORDING.value,
    RecordSessionStatusEnum.TIMEOUT.value,
    RecordSessionStatusEnum.TIMEOUT_PROCESSING.value,
}
SESSION_TIMEOUT_SEC = 3600


def _ensure_utc(value):
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _signal_seen_at(signal: Signal | None):
    if signal is None:
        return None
    return signal.received_at or signal.send_at


@celery_app.task(name="worker.tasks.terminate_session_by_timeout")
@task_audit_log(task_name="celery.terminate_session_by_timeout")
def terminate_session_by_timeout(session_id: int):
    task_name = "celery.terminate_session_by_timeout"
    db = SessionLocal()
    try:
        session = db.query(RecordSession).filter(RecordSession.id == session_id).first()
        if not session:
            celery_step("session_not_found", task_name=task_name, level="warning", session_id=session_id)
            return

        if session.status not in LIVE_STATUSES:
            celery_step("session_already_ended", task_name=task_name, session_id=session_id, session_status=session.status)
            return

        last_signal = (
            db.query(Signal)
            .filter(Signal.session_id == session_id)
            .filter((Signal.received_at.isnot(None)) | (Signal.send_at.isnot(None)))
            .order_by(
                Signal.received_at.desc().nullslast(),
                Signal.send_at.desc().nullslast(),
                Signal.seq_no.desc(),
            )
            .first()
        )
        last_seen_at = _ensure_utc(_signal_seen_at(last_signal))
        if last_seen_at:
            elapsed = (datetime.now(timezone.utc) - last_seen_at).total_seconds()
            if elapsed < SESSION_TIMEOUT_SEC:
                remaining = max(int(SESSION_TIMEOUT_SEC - elapsed), 60)
                celery_app.send_task(
                    "worker.tasks.terminate_session_by_timeout",
                    args=[session_id],
                    countdown=remaining,
                )
                celery_step(
                    "session_terminate_rescheduled",
                    task_name=task_name,
                    session_id=session_id,
                    elapsed_sec=int(elapsed),
                    retry_after_sec=remaining,
                    last_seen_at=last_seen_at.isoformat(),
                    last_seen_source="received_at" if last_signal and last_signal.received_at else "send_at",
                )
                return

        if not acquire_session_complete_lock(session_id, f"terminate_session:{session_id}"):
            celery_step("terminate_session_lock_failed", task_name=task_name, session_id=session_id)
            return

        try:
            update_session(
                db,
                session_id,
                status=RecordSessionStatusEnum.TERMINATED_BY_TIMEOUT.value,
                end_at=datetime.now(timezone.utc),
            )
            celery_step("session_terminated_by_timeout", task_name=task_name, level="warning", session_id=session_id, prev_status=session.status)
            publish_patient_event(
                patient_id=session.patient_id,
                event_type="SESSION_TERMINATED_BY_TIMEOUT",
                data={
                    "session_id": session_id,
                    "session_status": RecordSessionStatusEnum.TERMINATED_BY_TIMEOUT.value,
                },
            )
            publish_active_session_changed(db, session.patient_id, reason="SESSION_TERMINATED_BY_TIMEOUT")
        finally:
            release_session_complete_lock(session_id)
    finally:
        db.close()

    celery_app.send_task("worker.tasks.complete_session", args=[session_id])
