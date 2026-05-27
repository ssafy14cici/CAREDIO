# packages/core/audit/log_helper.py

import time
import uuid
import functools
import asyncio
import inspect
from datetime import datetime, timezone
from typing import Any, Callable

import structlog
from fastapi import HTTPException, Request as StarletteRequest, UploadFile

from packages.core.audit.constants import AuditResult

log = structlog.get_logger()


def get_today_log_filename() -> str:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return f"access-{today}.log"


def get_today_celery_log_filename() -> str:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return f"celery-{today}.log"


def access_step(
    message: str,
    *,
    step: str,
    task_name: str,
    level: str = "info",
    **fields,
) -> None:
    payload = {
        "step": step,
        "task_name": task_name,
        **fields,
    }
    payload = _normalize_reason_code_fields(payload)

    if level == "warning":
        log.warning(message, **payload)
    elif level == "error":
        log.error(message, **payload)
    elif level == "exception":
        log.exception(message, **payload)
    elif level == "debug":
        log.debug(message, **payload)
    else:
        log.info(message, **payload)


# ── FastAPI 엔드포인트용 ────────────────────────────────────────
def celery_step(
    step: str,
    *,
    task_name: str,
    level: str = "info",
    message: str | None = None,
    **fields,
) -> None:
    access_step(
        message or task_name.replace(".", "_"),
        step=step,
        task_name=task_name,
        level=level,
        **fields,
    )


def access_log(
    task_name: str,
    action_success: str | None = None,
    action_failure: str | None = None,
    success_to_audit: bool = True,
):
    """
    FastAPI endpoint 감사 로그 데코레이터.

    역할:
    - Audit DB에 요청 1건당 1 row insert
    - 성공 시 파일 로그는 찍지 않음
      endpoint 내부 access_step()과 middleware http_access가 담당
    - 실패 시 request_failed 파일 로그를 보조로 남김
    """
    success_message = action_success or f"{task_name}.success"
    failure_message = action_failure or f"{task_name}.failed"

    def decorator(func: Callable) -> Callable:

        if asyncio.iscoroutinefunction(func):
            @functools.wraps(func)
            async def async_wrapper(*args, **kwargs) -> Any:
                from packages.core.audit.audit_log import insert_audit_log

                input_data = _extract_input(kwargs)
                keycloak_id = _extract_keycloak_id(kwargs)
                session_id = _extract_session_id(kwargs, input_data)

                task_id = _get_context_value("task_id") or str(uuid.uuid4())
                request_id = _get_context_value("request_id")
                method = _get_context_value("method")
                path = _get_context_value("path")

                start_time = time.perf_counter()
                created_at = datetime.now(timezone.utc)

                try:
                    result = await func(*args, **kwargs)
                    if success_to_audit:
                        _insert_success_audit(
                            task_name=task_name,
                            result=result,
                            input_data=input_data,
                            keycloak_id=keycloak_id,
                            session_id=session_id,
                            task_id=task_id,
                            request_id=request_id,
                            method=method,
                            path=path,
                            start_time=start_time,
                            created_at=created_at,
                            insert_audit_log=insert_audit_log,
                        )
                    else:
                        structlog.contextvars.unbind_contextvars("audit_content_extra")
                    return result

                except Exception as ex:
                    _log_failure_and_insert_audit(
                        message=failure_message,
                        task_name=task_name,
                        ex=ex,
                        input_data=input_data,
                        keycloak_id=keycloak_id,
                        session_id=session_id,
                        task_id=task_id,
                        request_id=request_id,
                        method=method,
                        path=path,
                        start_time=start_time,
                        created_at=created_at,
                        insert_audit_log=insert_audit_log,
                    )
                    raise

            return async_wrapper

        @functools.wraps(func)
        def sync_wrapper(*args, **kwargs) -> Any:
            from packages.core.audit.audit_log import insert_audit_log

            input_data = _extract_input(kwargs)
            keycloak_id = _extract_keycloak_id(kwargs)
            session_id = _extract_session_id(kwargs, input_data)

            task_id = _get_context_value("task_id") or str(uuid.uuid4())
            request_id = _get_context_value("request_id")
            method = _get_context_value("method")
            path = _get_context_value("path")

            start_time = time.perf_counter()
            created_at = datetime.now(timezone.utc)

            try:
                result = func(*args, **kwargs)
                if success_to_audit:
                    _insert_success_audit(
                        task_name=task_name,
                        result=result,
                        input_data=input_data,
                        keycloak_id=keycloak_id,
                        session_id=session_id,
                        task_id=task_id,
                        request_id=request_id,
                        method=method,
                        path=path,
                        start_time=start_time,
                        created_at=created_at,
                        insert_audit_log=insert_audit_log,
                    )
                else:
                    structlog.contextvars.unbind_contextvars("audit_content_extra")
                return result

            except Exception as ex:
                _log_failure_and_insert_audit(
                    message=failure_message,
                    task_name=task_name,
                    ex=ex,
                    input_data=input_data,
                    keycloak_id=keycloak_id,
                    session_id=session_id,
                    task_id=task_id,
                    request_id=request_id,
                    method=method,
                    path=path,
                    start_time=start_time,
                    created_at=created_at,
                    insert_audit_log=insert_audit_log,
                )
                raise

        return sync_wrapper

    return decorator


# ── Celery 워커용 ──────────────────────────────────────────────
def task_audit_log(
    task_name: str,
    action_success: str | None = None,
    action_failure: str | None = None,
):
    """
    Celery 태스크 audit 데코레이터.
    현재는 기존 흐름을 새 audit 테이블 구조에 맞춘 최소 버전.
    """
    # Celery tasks do not create Audit DB rows. FastAPI owns the single request
    # audit row; request-linked Celery results update that parent row separately.
    success_message = action_success or f"{task_name}.success"
    failure_message = action_failure or f"{task_name}.failed"

    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs) -> Any:
            celery_self = args[0] if args else None
            task_id = getattr(getattr(celery_self, "request", None), "id", None) or str(uuid.uuid4())
            start_time = time.perf_counter()

            named = _extract_task_input(func, args, kwargs)

            try:
                result = func(*args, **kwargs)
                elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)

                celery_step("task_success", task_name=task_name, message=success_message, task_id=task_id, service_name="celery-worker", elapsed_ms=elapsed_ms, **named)
                return result

            except Exception as ex:
                try:
                    from celery.exceptions import Retry, SoftTimeLimitExceeded
                    if isinstance(ex, (Retry, SoftTimeLimitExceeded)):
                        raise
                except ImportError:
                    pass

                elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)
                exception_data = {
                    "type": ex.__class__.__name__,
                    "reason": _exception_reason(ex),
                    "message": str(ex),
                }

                celery_step("task_failed", task_name=task_name, level="exception", message=failure_message, task_id=task_id, service_name="celery-worker", reason=exception_data["reason"], error_type=exception_data["type"], error_message=exception_data["message"], elapsed_ms=elapsed_ms, **named)
                try:
                    from packages.core.audit.audit_log import record_celery_task_failure
                    record_celery_task_failure(session_id=named.get("session_id"), task_name=task_name, exception=exception_data, task_input=named, celery_task_id=task_id, request_id=named.get("request_id"))
                except Exception as audit_ex:
                    celery_step("celery_failure_audit_record_failed", task_name=task_name, level="warning", session_id=named.get("session_id"), request_id=named.get("request_id"), error_type=audit_ex.__class__.__name__, error_message=str(audit_ex))
                _mark_session_failed_on_task_error(named.get("session_id"), task_name)
                raise

        return wrapper

    return decorator


# ── 내부 헬퍼 ──────────────────────────────────────────────────────
def _mark_session_failed_on_task_error(session_id: Any, task_name: str) -> None:
    if session_id is None:
        return
    celery_step("session_task_failed_without_status_update", task_name=task_name, level="error", session_id=session_id, reason="task_exception")


def _get_context_value(key: str) -> Any:
    try:
        context = structlog.contextvars.get_contextvars()
        return context.get(key)
    except Exception:
        return None


def _extract_input(kwargs: dict) -> dict:
    """
    FastAPI endpoint kwargs에서 감사 DB input용 데이터를 만든다.

    db/current_user는 제외.
    Pydantic 모델은 model_dump().
    기본 타입은 가능한 한 원 타입을 유지한다.
    """
    raw: dict[str, Any] = {}

    for key, value in kwargs.items():
        if key in ("db", "current_user", "request"):
            continue
        if isinstance(value, StarletteRequest):
            continue

        if str(key).lower() in LARGE_KEYS:
            raw[key] = value
        elif hasattr(value, "model_dump"):
            raw[key] = value.model_dump()
        elif _is_json_scalar(value) or isinstance(value, (dict, list, tuple)):
            raw[key] = value
        else:
            raw[key] = str(value)

    return _sanitize(raw)


def _extract_task_input(func: Callable, args: tuple, kwargs: dict) -> dict:
    """
    Celery task args/kwargs를 이름 기반 dict로 변환.
    bind=True task의 self는 제외.
    """
    try:
        signature = inspect.signature(func)
        bound = signature.bind_partial(*args, **kwargs)
        bound.apply_defaults()

        data = dict(bound.arguments)
        data.pop("self", None)
        return _sanitize(data)

    except Exception:
        return _sanitize(
            {
                "args": list(args),
                "kwargs": kwargs,
            }
        )


def _extract_keycloak_id(kwargs: dict) -> str | None:
    current_user = kwargs.get("current_user")
    return getattr(current_user, "sub", None)


def _deep_get(data: Any, key: str) -> Any:
    if isinstance(data, dict):
        if key in data:
            return data[key]

        for value in data.values():
            found = _deep_get(value, key)
            if found is not None:
                return found

    if isinstance(data, list):
        for item in data:
            found = _deep_get(item, key)
            if found is not None:
                return found

    return None


def _extract_session_id(kwargs: dict, input_data: dict) -> int | None:
    """
    audit.session_id 컬럼용 대표 세션 ID만 추출.
    content 안에는 session_id를 공통으로 강제하지 않는다.
    """
    candidates = [
        kwargs.get("session_id"),
        input_data.get("session_id"),
        _deep_get(input_data, "session_id"),
        _deep_get(input_data, "recording_id"),
    ]

    for value in candidates:
        parsed = _to_int(value)
        if parsed is not None:
            return parsed

    return None


def _to_int(value: Any) -> int | None:
    try:
        return int(value) if value is not None else None
    except (ValueError, TypeError):
        return None


def _is_json_scalar(value: Any) -> bool:
    return value is None or isinstance(value, (str, int, float, bool))


SENSITIVE_KEYS = {
    "password",
    "token",
    "access_token",
    "refresh_token",
    "authorization",
    "aws_secret_access_key",
}

LARGE_KEYS = {
    "file",
    "raw_bytes",
    "data",
    "ecg",
}


def _sanitize(value: Any) -> Any:
    if isinstance(value, dict):
        result = {}
        for key, val in value.items():
            key_lower = str(key).lower()

            if key_lower in SENSITIVE_KEYS:
                result[key] = "***REDACTED***"
            elif key_lower in LARGE_KEYS:
                result[key] = _large_value_summary(key, val)
            elif key_lower == "hash" and isinstance(val, str):
                result[key] = val[:12]
            elif key_lower in {"reason", "code"}:
                result[key] = _normalize_reason_code_value(val)
            else:
                result[key] = _sanitize(val)

        return result

    if isinstance(value, tuple):
        value = list(value)

    if isinstance(value, list):
        if len(value) > 20:
            return {
                "type": "list",
                "length": len(value),
                "sample": [_sanitize(item) for item in value[:3]],
            }
        return [_sanitize(item) for item in value]

    return value


def _large_value_summary(key: Any, value: Any) -> dict[str, Any]:
    field = str(key)
    summary: dict[str, Any] = {
        "type": "summary",
        "field": field,
        "reason": "large_field",
        "value_type": value.__class__.__name__ if value is not None else None,
    }

    if isinstance(value, UploadFile):
        summary["filename"] = value.filename
        summary["content_type"] = value.content_type
        if value.size is not None:
            summary["size"] = value.size
        return summary

    filename = getattr(value, "filename", None)
    content_type = getattr(value, "content_type", None)
    size = getattr(value, "size", None)
    if filename is not None:
        summary["filename"] = filename
    if content_type is not None:
        summary["content_type"] = content_type
    if size is not None:
        summary["size"] = size
    if filename is not None or content_type is not None or size is not None:
        return summary

    if isinstance(value, (bytes, bytearray, memoryview)):
        summary["size_bytes"] = len(value)
        return summary

    if isinstance(value, str):
        summary["length"] = len(value)
        return summary

    if isinstance(value, (list, tuple, set)):
        summary["length"] = len(value)
        return summary

    if isinstance(value, dict):
        summary["keys"] = list(value.keys())[:20]
        summary["key_count"] = len(value)
        return summary

    return summary


def _serialize_output(result: Any) -> dict | str | None:
    if result is None:
        return None

    if hasattr(result, "model_dump"):
        return _sanitize(result.model_dump())

    if isinstance(result, dict):
        return _sanitize(result)

    if _is_json_scalar(result) or isinstance(result, (list, tuple)):
        return _sanitize(result)

    return str(result)


def _http_status_from_exception(ex: Exception) -> int:
    if isinstance(ex, HTTPException):
        return ex.status_code
    return 500


def _exception_reason(ex: Exception) -> str | None:
    return _normalize_reason_code_value(getattr(ex, "reason", None))


def _normalize_reason_code_value(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    return value.strip().replace("-", "_").replace(" ", "_").lower()


def _normalize_reason_code_fields(value: dict[str, Any]) -> dict[str, Any]:
    result = dict(value)
    for key in ("reason", "code"):
        if key in result:
            result[key] = _normalize_reason_code_value(result[key])
    return result


def _exception_message(ex: Exception) -> str:
    if isinstance(ex, HTTPException):
        return str(_sanitize(ex.detail))
    return str(ex)


def _build_audit_content(
    *,
    method: str | None,
    path: str | None,
    input_data: dict,
    output: Any,
    exception: dict | None,
    http_status: int | None,
    elapsed_ms: float,
) -> dict:
    """
    Audit DB content 공통 구조.

    patient_id/session_id/seq_no 등 도메인 식별자는
    input 또는 output 안에 의미 있을 때만 들어간다.
    """
    content = {
        "method": method,
        "path": path,
        "input": input_data,
        "output": output,
        "exception": exception,
        "http_status": http_status,
        "elapsed_ms": elapsed_ms,
    }
    extra = _get_context_value("audit_content_extra")
    if isinstance(extra, dict):
        content.update(extra)
    return content


def _insert_success_audit(
    *,
    task_name: str,
    result: Any,
    input_data: dict,
    keycloak_id: str | None,
    session_id: int | None,
    task_id: str,
    request_id: str | None,
    method: str | None,
    path: str | None,
    start_time: float,
    created_at: datetime,
    insert_audit_log,
) -> None:
    elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)
    completed_at = datetime.now(timezone.utc)
    output_data = _serialize_output(result)

    content = _build_audit_content(
        method=method,
        path=path,
        input_data=input_data,
        output=output_data,
        exception=None,
        http_status=200,
        elapsed_ms=elapsed_ms,
    )

    try:
        insert_audit_log(
            keycloak_id=keycloak_id,
            task_id=task_id,
            request_id=request_id,
            session_id=session_id,
            task_name=task_name,
            result=AuditResult.SUCCESS,
            content=content,
            access_log_path=get_today_log_filename(),
            created_at=created_at,
            completed_at=completed_at,
            service_name="fastapi-server",
        )
    except Exception as audit_ex:
        log.warning("audit_db_insert_failed", step="audit_insert_failed", task_name=task_name, result=AuditResult.SUCCESS, error_type=audit_ex.__class__.__name__, error_message=str(audit_ex))
    finally:
        structlog.contextvars.unbind_contextvars("audit_content_extra")


def _log_failure_and_insert_audit(
    *,
    message: str,
    task_name: str,
    ex: Exception,
    input_data: dict,
    keycloak_id: str | None,
    session_id: int | None,
    task_id: str,
    request_id: str | None,
    method: str | None,
    path: str | None,
    start_time: float,
    created_at: datetime,
    insert_audit_log,
) -> None:
    elapsed_ms = round((time.perf_counter() - start_time) * 1000, 2)
    completed_at = datetime.now(timezone.utc)

    http_status = _http_status_from_exception(ex)
    exception_data = {
        "type": ex.__class__.__name__,
        "reason": _exception_reason(ex),
        "message": _exception_message(ex),
    }

    log_payload = {
        "step": "request_failed",
        "task_name": task_name,
        "keycloak_id": keycloak_id,
        "session_id": session_id,
        "task_id": task_id,
        "reason": exception_data["reason"],
        "error_type": exception_data["type"],
        "error_message": exception_data["message"],
        "http_status": http_status,
        "elapsed_ms": elapsed_ms,
    }

    if isinstance(ex, HTTPException):
        log.warning(message, **log_payload)
    else:
        log.exception(message, **log_payload)

    content = _build_audit_content(
        method=method,
        path=path,
        input_data=input_data,
        output=None,
        exception=exception_data,
        http_status=http_status,
        elapsed_ms=elapsed_ms,
    )

    try:
        insert_audit_log(
            keycloak_id=keycloak_id,
            task_id=task_id,
            request_id=request_id,
            session_id=session_id,
            task_name=task_name,
            result=AuditResult.FAILED,
            content=content,
            access_log_path=get_today_log_filename(),
            created_at=created_at,
            completed_at=completed_at,
            service_name="fastapi-server",
        )
    except Exception as audit_ex:
        log.warning("audit_db_insert_failed", step="audit_insert_failed", task_name=task_name, result=AuditResult.FAILED, error_type=audit_ex.__class__.__name__, error_message=str(audit_ex))
    finally:
        structlog.contextvars.unbind_contextvars("audit_content_extra")
