import json
from datetime import datetime, timezone
from typing import Any

from packages.core.redis_client import get_redis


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
