from datetime import datetime, timezone
from uuid import uuid4

from worker.celery_app import celery_app
from packages.core.audit.audit_log import insert_audit_log
from packages.core.audit.constants import AuditResult
from packages.core.audit.log_helper import celery_step, get_today_celery_log_filename, task_audit_log
from packages.core.realtime_events import publish_active_session_changed, publish_patient_event
from packages.db.session import SessionLocal
from packages.db.models.recording import RecordSession, RecordSessionStatusEnum, Signal
from packages.db.crud.caredio import update_session

SESSION_MARK_TIMEOUT_SEC = 60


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


def _last_seen_source(signal: Signal | None, session: RecordSession) -> str:
    if signal and signal.received_at:
        return "received_at"
    if signal and signal.send_at:
        return "send_at"
    if session.start_at:
        return "session_start_at"
    return "session_created_at"


def _record_timeout_audit(
    *,
    session: RecordSession,
    task_name: str,
    elapsed_sec: float,
    last_seen_at,
    last_seen_source: str,
) -> None:
    now = datetime.now(timezone.utc)
    try:
        insert_audit_log(
            keycloak_id=None,
            task_id=str(uuid4()),
            request_id=None,
            session_id=session.id,
            task_name=task_name,
            service_name="celery-worker",
            result=AuditResult.SUCCESS,
            content={
                "event_type": "session_timeout",
                "reason": "no_signal_for_60_sec",
                "input": {
                    "session_id": session.id,
                    "patient_id": session.patient_id,
                    "previous_status": RecordSessionStatusEnum.RECORDING.value,
                },
                "output": {
                    "session_status": RecordSessionStatusEnum.TIMEOUT.value,
                },
                "elapsed_sec": round(elapsed_sec, 3),
                "threshold_sec": SESSION_MARK_TIMEOUT_SEC,
                "last_seen_at": last_seen_at.isoformat() if last_seen_at else None,
                "last_seen_source": last_seen_source,
            },
            access_log_path=get_today_celery_log_filename(),
            created_at=now,
            completed_at=now,
        )
    except Exception as ex:
        celery_step(
            "session_timeout_audit_failed",
            task_name=task_name,
            level="warning",
            session_id=session.id,
            error_type=ex.__class__.__name__,
            error_message=str(ex),
        )


@celery_app.task(name="worker.tasks.mark_session_timeout")
@task_audit_log(task_name="celery.mark_session_timeout")
def mark_session_timeout(session_id: int):
    task_name = "celery.mark_session_timeout"
    db = SessionLocal()
    try:
        session = db.query(RecordSession).filter(RecordSession.id == session_id).first()
        if not session or session.status != RecordSessionStatusEnum.RECORDING.value:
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
        last_seen_at = _signal_seen_at(last_signal) or session.start_at or session.created_at
        if not last_seen_at:
            return

        last_seen_at = _ensure_utc(last_seen_at)
        elapsed_sec = (datetime.now(timezone.utc) - last_seen_at).total_seconds()
        if elapsed_sec < SESSION_MARK_TIMEOUT_SEC:
            celery_step(
                "session_timeout_skipped_recent_signal",
                task_name=task_name,
                session_id=session_id,
                elapsed_sec=round(elapsed_sec, 3),
                last_seen_at=last_seen_at.isoformat(),
                last_seen_source=_last_seen_source(last_signal, session),
            )
            return

        update_session(db, session_id, status=RecordSessionStatusEnum.TIMEOUT.value)
        last_seen_source = _last_seen_source(last_signal, session)
        celery_step(
            "session_marked_timeout",
            task_name=task_name,
            level="warning",
            session_id=session_id,
            elapsed_sec=round(elapsed_sec, 3),
            threshold_sec=SESSION_MARK_TIMEOUT_SEC,
            last_seen_at=last_seen_at.isoformat(),
            last_seen_source=last_seen_source,
        )
        _record_timeout_audit(
            session=session,
            task_name=task_name,
            elapsed_sec=elapsed_sec,
            last_seen_at=last_seen_at,
            last_seen_source=last_seen_source,
        )
        publish_patient_event(
            patient_id=session.patient_id,
            event_type="SESSION_TIMEOUT",
            data={
                "session_id": session_id,
                "session_status": RecordSessionStatusEnum.TIMEOUT.value,
            },
        )
        publish_active_session_changed(db, session.patient_id, reason="SESSION_TIMEOUT")
    finally:
        db.close()
