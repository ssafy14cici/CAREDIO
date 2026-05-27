import json
from typing import Any

from packages.core.sms_client import send_sms
from packages.db.crud.sms import mark_sms_message_failed, mark_sms_message_sent
from packages.db.session import SessionLocal
from worker.celery_app import celery_app


@celery_app.task(
    name="worker.tasks.send_sms",
    bind=True,
    max_retries=3,
    default_retry_delay=60,
)
def send_sms_task(
    self,
    to_number: str,
    text: str,
    sms_message_id: int | None = None,
    metadata: dict[str, Any] | None = None,
):
    metadata = metadata or {}
    try:
        result = send_sms(to_number, text)
        if sms_message_id is not None:
            _safe_mark_sms_sent(sms_message_id, result)
        return result
    except Exception as ex:
        retry_count = getattr(self.request, "retries", 0)
        if retry_count >= self.max_retries:
            if sms_message_id is not None:
                _safe_mark_sms_failed(sms_message_id, str(ex))
            return {"status": "failed", "error": str(ex)}
        raise self.retry(exc=ex)


def _safe_mark_sms_sent(sms_message_id: int, result: dict[str, Any]) -> None:
    db = SessionLocal()
    try:
        mark_sms_message_sent(
            db,
            sms_message_id,
            provider_response=json.dumps(result, ensure_ascii=False),
        )
    except Exception:
        pass
    finally:
        db.close()


def _safe_mark_sms_failed(sms_message_id: int, error_message: str) -> None:
    db = SessionLocal()
    try:
        mark_sms_message_failed(db, sms_message_id, error_message)
    except Exception:
        pass
    finally:
        db.close()
