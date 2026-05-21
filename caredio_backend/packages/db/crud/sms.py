from datetime import datetime, timezone

from sqlalchemy.orm import Session

from ..models.sms import SmsMessage, SmsStatusEnum


def _commit(db: Session, obj: SmsMessage) -> SmsMessage:
    try:
        db.add(obj)
        db.commit()
        db.refresh(obj)
        return obj
    except Exception:
        db.rollback()
        raise


def create_sms_message(
    db: Session,
    *,
    patient_id: int,
    emergency_contact_id: int | None,
    to_number: str,
    message: str,
    alert_page_url: str,
    latitude: float,
    longitude: float,
    occurred_at,
    provider: str = "solapi",
) -> SmsMessage:
    obj = SmsMessage(
        patient_id=patient_id,
        emergency_contact_id=emergency_contact_id,
        to_number=to_number,
        message=message,
        alert_page_url=alert_page_url,
        latitude=latitude,
        longitude=longitude,
        occurred_at=occurred_at,
        provider=provider,
        status=SmsStatusEnum.QUEUED.value,
    )
    return _commit(db, obj)


def set_sms_message_task_id(db: Session, sms_message_id: int, task_id: str | None) -> SmsMessage | None:
    obj = db.query(SmsMessage).filter(SmsMessage.id == sms_message_id).first()
    if not obj:
        return None
    obj.task_id = task_id
    obj.updated_at = datetime.now(timezone.utc)
    return _commit(db, obj)


def mark_sms_message_sent(db: Session, sms_message_id: int, provider_response: str | None = None) -> SmsMessage | None:
    obj = db.query(SmsMessage).filter(SmsMessage.id == sms_message_id).first()
    if not obj:
        return None
    now = datetime.now(timezone.utc)
    obj.status = SmsStatusEnum.SENT.value
    obj.sent_at = now
    obj.updated_at = now
    obj.provider_response = provider_response
    obj.error_message = None
    return _commit(db, obj)


def mark_sms_message_failed(db: Session, sms_message_id: int, error_message: str) -> SmsMessage | None:
    obj = db.query(SmsMessage).filter(SmsMessage.id == sms_message_id).first()
    if not obj:
        return None
    obj.status = SmsStatusEnum.FAILED.value
    obj.error_message = error_message
    obj.updated_at = datetime.now(timezone.utc)
    return _commit(db, obj)
