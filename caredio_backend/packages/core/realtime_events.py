import json
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from packages.core.datetime_utils import utc_isoformat
from packages.core.redis_client import get_redis
from packages.db.crud.caredio import get_active_recording_session_by_patient


def get_patient_channel(patient_id: int) -> str:
    return f"patient:{patient_id}"


def get_doctor_channel(doctor_id: int) -> str:
    return f"doctor:{doctor_id}"


def publish_doctor_event(doctor_id: int, event_type: str, data: dict[str, Any]) -> None:
    message = {
        "status": "success",
        "event_type": event_type,
        "data": {
            "doctor_id": doctor_id,
            **data,
            "occurred_at": datetime.now(timezone.utc).isoformat(),
        },
    }
    get_redis().publish(get_doctor_channel(doctor_id), json.dumps(message))


def build_active_session_payload(db: Session, patient_id: int) -> dict[str, Any] | None:
    active_session = get_active_recording_session_by_patient(db, patient_id)
    if not active_session:
        return None

    return {
        "session_id": active_session.id,
        "status": active_session.status,
        "start_at": utc_isoformat(active_session.start_at),
    }


def publish_patient_event(patient_id: int, event_type: str, data: dict[str, Any]) -> None:
    message = {
        "status": "success",
        "event_type": event_type,
        "data": {
            "patient_id": patient_id,
            **data,
            "occurred_at": datetime.now(timezone.utc).isoformat(),
        },
    }
    get_redis().publish(get_patient_channel(patient_id), json.dumps(message))


def publish_active_session_changed(db: Session, patient_id: int, reason: str) -> None:
    publish_patient_event(
        patient_id=patient_id,
        event_type="ACTIVE_SESSION_CHANGED",
        data={
            "active_session": build_active_session_payload(db, patient_id),
            "reason": reason,
        },
    )
