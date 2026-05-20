from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

import structlog

from packages.db.session import AuditSessionLocal
from packages.db.models.system import Audit
from packages.core.audit.constants import AuditResult
from packages.core.datetime_utils import ensure_aware_utc


def _today_celery_log_filename() -> str:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return f"celery-{today}.log"

log = structlog.get_logger()


def insert_audit_log(
    keycloak_id: str | None,
    task_id: str,
    task_name: str,
    result: str,
    content: dict[str, Any] | None,
    access_log_path: str | None,
    created_at: datetime,
    request_id: str | None = None,
    session_id: int | None = None,
    completed_at: datetime | None = None,
    service_name: str = "fastapi-server",
) -> None:
    """
    Audit DB에 요청/작업 1건의 최종 결과를 저장한다.

    - keycloak_id는 인증 실패 또는 시스템 작업이면 NULL 가능
    - result는 success / failed
    - content에는 input, output, exception, http_status, elapsed_ms 등을 저장
    """
    created_at = ensure_aware_utc(created_at, field_name="created_at")
    if completed_at is not None:
        completed_at = ensure_aware_utc(completed_at, field_name="completed_at")

    audit_db = AuditSessionLocal()
    try:
        audit = Audit(
            keycloak_id=keycloak_id,
            task_id=task_id,
            request_id=request_id,
            session_id=session_id,
            task_name=task_name,
            service_name=service_name,
            result=result,
            content=content,
            access_log_path=access_log_path,
            created_at=created_at,
            completed_at=completed_at or datetime.now(timezone.utc),
        )
        audit_db.add(audit)
        audit_db.commit()

    except Exception as ex:
        audit_db.rollback()
        log.error(
            "audit_insert_failed",
            error=str(ex),
            task_id=task_id,
            request_id=request_id,
            task_name=task_name,
            result=result,
        )
    finally:
        audit_db.close()


def update_audit_content_celery(
    *,
    task_key: str,
    celery_content: dict[str, Any],
    content_updates: dict[str, Any] | None = None,
    request_id: str | None = None,
    session_id: int | None = None,
    task_name: str = "session.finish",
    result: str | None = None,
) -> bool:
    """Append a Celery audit event without mutating existing audit rows."""
    if result is not None and result not in {AuditResult.SUCCESS, AuditResult.FAILED}:
        raise ValueError("audit result must be 'success' or 'failed'")

    now = datetime.now(timezone.utc)
    status = celery_content.get("status")
    event_result = result or (AuditResult.FAILED if status == "failed" else AuditResult.SUCCESS)
    content = {
        "event_type": "celery_audit_event",
        "parent_task_name": task_name,
        "celery_task_key": task_key,
        "celery": {
            task_key: celery_content,
        },
    }
    if content_updates:
        content.update(content_updates)

    audit_db = AuditSessionLocal()
    try:
        audit_db.add(
            Audit(
                keycloak_id=None,
                task_id=str(uuid4()),
                request_id=request_id,
                session_id=session_id,
                task_name=f"{task_name}.{task_key}",
                service_name="celery-worker",
                result=event_result,
                content=content,
                access_log_path=_today_celery_log_filename(),
                created_at=now,
                completed_at=now,
            )
        )
        audit_db.commit()
        return True

    except Exception as ex:
        audit_db.rollback()
        log.exception(
            "audit_celery_event_insert_failed",
            error_type=ex.__class__.__name__,
            error_message=str(ex),
            request_id=request_id,
            session_id=session_id,
            task_name=task_name,
            celery_task_key=task_key,
        )
        return False
    finally:
        audit_db.close()


def record_celery_task_failure(
    *,
    session_id: int | str | None,
    task_name: str,
    exception: dict[str, Any],
    task_input: dict[str, Any] | None = None,
    celery_task_id: str | None = None,
    request_id: str | None = None,
) -> bool:
    if session_id is None:
        return False

    try:
        parsed_session_id = int(session_id)
    except (TypeError, ValueError):
        return False

    now = datetime.now(timezone.utc)
    audit_db = AuditSessionLocal()
    try:
        failure = {
            "task_name": task_name,
            "task_id": celery_task_id,
            "request_id": request_id,
            "input": task_input or {},
            "exception": exception,
            "failed_at": now.isoformat(),
        }
        audit_db.add(
            Audit(
                keycloak_id=None,
                task_id=str(uuid4()),
                request_id=request_id,
                session_id=parsed_session_id,
                task_name="session.pipeline.failed",
                service_name="celery-worker",
                result=AuditResult.FAILED,
                content={
                    "event_type": "celery_task_failure",
                    "pipeline_status": "failed",
                    "pipeline_result": "failed",
                    "exception": exception,
                    "failed_task": task_name,
                    "celery_failures": [failure],
                },
                access_log_path=_today_celery_log_filename(),
                created_at=now,
                completed_at=now,
            )
        )
        audit_db.commit()
        return True
    except Exception as ex:
        audit_db.rollback()
        log.exception(
            "audit_celery_failure_record_failed",
            error_type=ex.__class__.__name__,
            error_message=str(ex),
            session_id=parsed_session_id,
            task_name=task_name,
        )
        return False
    finally:
        audit_db.close()
