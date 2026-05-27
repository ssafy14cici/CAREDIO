import hashlib
import hmac
import json
import re
import uuid
from datetime import datetime, timezone
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from packages.core.config import settings


class SmsSendError(RuntimeError):
    def __init__(self, message: str, *, status_code: int | None = None, response_text: str | None = None):
        super().__init__(message)
        self.status_code = status_code
        self.response_text = response_text


def normalize_phone_number(phone_number: str) -> str:
    digits = re.sub(r"\D", "", phone_number or "")
    if not 10 <= len(digits) <= 15:
        raise ValueError("phone_number must contain 10 to 15 digits")
    return digits


def build_solapi_authorization_header(
    *,
    api_key: str,
    api_secret: str,
    now: datetime | None = None,
    salt: str | None = None,
) -> str:
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must include timezone offset")

    date = now.astimezone(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    salt = salt or uuid.uuid4().hex
    signature = hmac.new(
        api_secret.encode("utf-8"),
        f"{date}{salt}".encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return f"HMAC-SHA256 apiKey={api_key}, date={date}, salt={salt}, signature={signature}"


def _post_json(url: str, payload: dict[str, Any], headers: dict[str, str], *, timeout_sec: int) -> dict[str, Any]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = Request(url, data=data, headers=headers, method="POST")
    try:
        with urlopen(request, timeout=timeout_sec) as response:
            response_text = response.read().decode("utf-8")
            return json.loads(response_text) if response_text else {}
    except HTTPError as ex:
        response_text = ex.read().decode("utf-8", errors="replace")
        raise SmsSendError(
            "SOLAPI request failed",
            status_code=ex.code,
            response_text=response_text,
        ) from ex
    except URLError as ex:
        raise SmsSendError(f"SOLAPI request failed: {ex.reason}") from ex


def send_sms(to_number: str, text: str, *, timeout_sec: int = 10) -> dict[str, Any]:
    if not settings.SMS_ENABLED:
        raise SmsSendError("SMS sending is disabled")
    if settings.SMS_PROVIDER != "solapi":
        raise SmsSendError(f"Unsupported SMS provider: {settings.SMS_PROVIDER}")
    if not settings.SMS_API_KEY or not settings.SMS_API_SECRET or not settings.SMS_FROM_NUMBER:
        raise SmsSendError("SMS settings are incomplete")
    if not text or not text.strip():
        raise ValueError("text must not be blank")

    payload = {
        "messages": [
            {
                "from": normalize_phone_number(settings.SMS_FROM_NUMBER),
                "to": normalize_phone_number(to_number),
                "text": text,
            }
        ]
    }
    headers = {
        "Authorization": build_solapi_authorization_header(
            api_key=settings.SMS_API_KEY,
            api_secret=settings.SMS_API_SECRET,
        ),
        "Content-Type": "application/json; charset=utf-8",
    }
    return _post_json(
        f"{settings.SMS_SOLAPI_BASE_URL.rstrip('/')}/messages/v4/send-many/detail",
        payload,
        headers,
        timeout_sec=timeout_sec,
    )
