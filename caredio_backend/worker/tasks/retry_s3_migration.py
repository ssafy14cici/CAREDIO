# worker/tasks/retry_s3_migration.py

from pathlib import Path
from datetime import datetime, timezone
import structlog

from worker.celery_app import celery_app
from packages.core.config import settings
from packages.core.audit.audit_log import update_audit_content_celery
from packages.core.audit.log_helper import celery_step
from packages.db.crud.s3_migration import migrate_session_to_s3
from packages.db.models.recording import RecordSession, RecordSessionStatusEnum
from packages.db.session import SessionLocal

TASK_NAME = "celery.retry_s3_migration"

MIGRATION_RECOVERY_STATUSES = {
    RecordSessionStatusEnum.COMPLETED.value,
    RecordSessionStatusEnum.COMPLETED_WITH_GAP.value,
    RecordSessionStatusEnum.COMPLETED_WITH_TIMEOUT.value,
    RecordSessionStatusEnum.TERMINATED_BY_TIMEOUT.value,
    RecordSessionStatusEnum.COMPLETED_AS_SUPERSEDED.value,
}


def _update_session_finish_audit(session_id: int, task_key: str, status: str, *, pipeline_status: str | None = None, pipeline_result: str | None = None, **fields) -> None:
    content_updates = {}
    if pipeline_status is not None:
        content_updates["pipeline_status"] = pipeline_status
    if pipeline_result is not None:
        content_updates["pipeline_result"] = pipeline_result

    updated = update_audit_content_celery(
        task_key=task_key,
        celery_content={"status": status, "updated_at": datetime.now(timezone.utc).isoformat(), **fields},
        content_updates=content_updates or None,
        session_id=session_id,
        task_name="session.finish",
    )
    if not updated:
        celery_step("session_finish_audit_update_skipped", task_name=TASK_NAME, level="warning", session_id=session_id, task_key=task_key, status=status)


def _session_dir_exists(session_id: int) -> bool:
    for root_dir in (
        settings.ECG_SEGMENT_DIR,
        settings.ECG_PREPROCESS_DIR,
        settings.ECG_MERGE_DIR,
    ):
        if (Path(root_dir) / str(session_id)).exists():
            return True
    return False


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


def enqueue_s3_migration_retry_if_needed(session_id: int, *, countdown: int = 300, request_id: str | None = None) -> bool:
    if not _session_dir_exists(session_id):
        celery_step("s3_migration_retry_not_scheduled", task_name=TASK_NAME, session_id=session_id, request_id=request_id, reason="NO_NFS_SESSION_DIR")
        return False

    celery_app.send_task(
        "worker.tasks.retry_s3_migration",
        args=[session_id],
        kwargs={"request_id": request_id},
        countdown=countdown,
    )
    celery_step("s3_migration_retry_scheduled", task_name=TASK_NAME, session_id=session_id, request_id=request_id, target_task_name="worker.tasks.retry_s3_migration", countdown_sec=countdown)
    return True


@celery_app.task(
    name="worker.tasks.retry_s3_migration",
    bind=True,
    max_retries=5,
    default_retry_delay=300,
)
def retry_s3_migration(self, session_id: int, request_id: str | None = None):
    structlog.contextvars.bind_contextvars(request_id=request_id, session_id=session_id)
    db = SessionLocal()
    try:
        session = db.query(RecordSession).filter(RecordSession.id == session_id).first()
        if not session:
            celery_step("s3_migration_retry_skipped", task_name=TASK_NAME, level="warning", session_id=session_id, reason="SESSION_NOT_FOUND")
            return

        if session.status not in MIGRATION_RECOVERY_STATUSES:
            celery_step("s3_migration_retry_skipped", task_name=TASK_NAME, session_id=session_id, session_status=session.status, reason="SESSION_STATUS_NOT_RECOVERABLE")
            return

        if not _session_dir_exists(session_id):
            celery_step("s3_migration_retry_skipped", task_name=TASK_NAME, session_id=session_id, session_status=session.status, reason="NO_NFS_SESSION_DIR")
            return

        celery_step("s3_migration_retry_start", task_name=TASK_NAME, session_id=session_id, request_id=request_id, session_status=session.status, retry_count=self.request.retries)
        _update_session_finish_audit(session_id, "s3_migration_retry", "processing", request_id=request_id, pipeline_status="retry_processing", retry_count=self.request.retries)
        result = migrate_session_to_s3(db, session_id)
        celery_step("s3_migration_retry_complete", task_name=TASK_NAME, session_id=session_id, request_id=request_id, result=result)

        if result["failed_count"] > 0:
            raise RuntimeError(f"s3 migration still has failures: {result['failed_items']}")

        _update_session_finish_audit(session_id, "s3_migration_retry", "success", request_id=request_id, pipeline_status="success", pipeline_result="success", result=result, retry_count=self.request.retries)
        return result
    except Exception as ex:
        retry_count = getattr(self.request, "retries", 0)
        if retry_count >= self.max_retries:
            celery_step("s3_migration_retry_exhausted", task_name=TASK_NAME, level="error", session_id=session_id, request_id=request_id, retry_count=retry_count, error_type=ex.__class__.__name__, error_message=str(ex))
            _update_session_finish_audit(session_id, "s3_migration_retry", "failed", request_id=request_id, pipeline_status="failed", pipeline_result="failed", retry_count=retry_count, exception={"type": ex.__class__.__name__, "message": str(ex)})
            return

        countdown = min(300 * (2 ** retry_count), 3600)
        celery_step("s3_migration_retry_rescheduled", task_name=TASK_NAME, level="warning", session_id=session_id, request_id=request_id, retry_count=retry_count, countdown_sec=countdown, error_type=ex.__class__.__name__, error_message=str(ex))
        _update_session_finish_audit(session_id, "s3_migration_retry", "retry_scheduled", request_id=request_id, pipeline_status="retry_scheduled", retry_count=retry_count, countdown_sec=countdown, exception={"type": ex.__class__.__name__, "message": str(ex)})
        raise self.retry(exc=ex, countdown=countdown)
    finally:
        db.close()
        structlog.contextvars.unbind_contextvars("request_id", "session_id")


@celery_app.task(name="worker.tasks.recover_stuck_s3_migrations")
def recover_stuck_s3_migrations():
    db = SessionLocal()
    try:
        sessions = (
            db.query(RecordSession)
            .filter(RecordSession.status.in_(MIGRATION_RECOVERY_STATUSES))
            .all()
        )
        candidate_ids = [session.id for session in sessions if _session_dir_exists(session.id)]
        if not candidate_ids:
            celery_step("stuck_s3_migration_scan_complete", task_name=TASK_NAME, candidate_count=0)
            return {"candidate_count": 0, "candidate_ids": []}

        for session_id in candidate_ids:
            celery_app.send_task("worker.tasks.retry_s3_migration", args=[session_id])

        celery_step("stuck_s3_migration_scan_complete", task_name=TASK_NAME, candidate_count=len(candidate_ids), candidate_ids=candidate_ids)
        return {"candidate_count": len(candidate_ids), "candidate_ids": candidate_ids}
    finally:
        db.close()
