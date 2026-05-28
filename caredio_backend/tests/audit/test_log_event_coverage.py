import ast
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
import structlog
from fastapi import HTTPException

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

os.environ.setdefault("APP_ENV", "dev")
os.environ.setdefault("LOG_FORMAT", "dev")
os.environ.setdefault("DB_HOST", "localhost")
os.environ.setdefault("DB_PORT", "5432")
os.environ.setdefault("DB_USER", "test")
os.environ.setdefault("DB_PASSWORD", "test")
os.environ.setdefault("APP_DB_NAME", "test")
os.environ.setdefault("AUDIT_DB_NAME", "test")
os.environ.setdefault("REDIS_HOST", "localhost")
os.environ.setdefault("REDIS_PORT", "6379")
os.environ.setdefault("ECG_SEGMENT_DIR", "test")
os.environ.setdefault("ECG_PREPROCESS_DIR", "test")
os.environ.setdefault("ECG_MERGE_DIR", "test")
os.environ.setdefault("AWS_ACCESS_KEY_ID", "test")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "test")
os.environ.setdefault("S3_BUCKET_NAME", "test")
os.environ.setdefault("KEYCLOAK_ISSUER_URL", "http://127.0.0.1:8080/realms/oceansbio")
os.environ.setdefault("KEYCLOAK_JWKS_URL", "http://127.0.0.1:8080/realms/oceansbio/protocol/openid-connect/certs")
os.environ.setdefault("KEYCLOAK_AUDIENCE", "oceansbio-backend")

from packages.core.audit.audit_log import record_celery_task_failure, update_audit_content_celery
from packages.core.audit.constants import AuditResult
from packages.core.audit.log_helper import access_log, access_step, celery_step, task_audit_log


LOG_SOURCE_ROOTS = [
    PROJECT_ROOT / "fast_api",
    PROJECT_ROOT / "worker",
    PROJECT_ROOT / "packages" / "db" / "crud",
]
LOG_SNAPSHOT_PATH = Path(__file__).with_name("test_log_event_coverage.txt")


def _literal(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _keyword_literal(call: ast.Call, name: str):
    for keyword in call.keywords:
        if keyword.arg == name:
            return _literal(keyword.value)
    return None


def _iter_python_files():
    for root in LOG_SOURCE_ROOTS:
        for path in sorted(root.rglob("*.py")):
            if "__pycache__" not in path.parts:
                yield path


def _collect_declared_common_log_events():
    events = []
    for path in _iter_python_files():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
                continue

            if node.func.id == "access_step":
                step = _keyword_literal(node, "step")
                if step:
                    events.append(
                        {
                            "kind": "fastapi",
                            "step": step,
                            "task_name": _keyword_literal(node, "task_name") or "test.dynamic",
                            "source": f"{path.relative_to(PROJECT_ROOT)}:{node.lineno}",
                        }
                    )

            if node.func.id == "celery_step":
                step = _literal(node.args[0]) if node.args else None
                if step:
                    events.append(
                        {
                            "kind": "celery",
                            "step": step,
                            "task_name": _keyword_literal(node, "task_name") or "celery.test_dynamic",
                            "source": f"{path.relative_to(PROJECT_ROOT)}:{node.lineno}",
                        }
                    )

    unique = {}
    for event in events:
        unique[(event["kind"], event["task_name"], event["step"])] = event
    return list(unique.values())


DECLARED_COMMON_LOG_EVENTS = _collect_declared_common_log_events()


def _write_log_snapshot(logs):
    lines = [
        "# Common Log Event Coverage Snapshot",
        f"generated_at={datetime.now(timezone.utc).isoformat()}",
        f"event_count={len(logs)}",
        "",
    ]
    for index, row in enumerate(logs, start=1):
        ordered = {
            "index": index,
            "level": row.get("log_level"),
            "message": row.get("event"),
            "step": row.get("step"),
            "task_name": row.get("task_name"),
            "request_id": row.get("request_id"),
            "session_id": row.get("session_id"),
            "seq_no": row.get("seq_no"),
            "source": row.get("source"),
        }
        lines.append(str(ordered))
    LOG_SNAPSHOT_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


# 선언된 모든 log event가 추적 필드와 함께 실행되는 테스트
def test_declared_common_log_events_are_exercised_with_trace_fields():
    assert DECLARED_COMMON_LOG_EVENTS, "No access_step/celery_step events were discovered."

    missing = []
    with structlog.testing.capture_logs() as logs:
        for index, event in enumerate(DECLARED_COMMON_LOG_EVENTS, start=1):
            fields = {
                "request_id": f"req-{index}",
                "session_id": 1000 + index,
                "seq_no": index,
                "source": event["source"],
            }
            if event["kind"] == "celery":
                celery_step(event["step"], task_name=event["task_name"], **fields)
            else:
                access_step("audit_event_probe", step=event["step"], task_name=event["task_name"], **fields)

    seen = {(row.get("task_name"), row.get("step")) for row in logs}
    for event in DECLARED_COMMON_LOG_EVENTS:
        if (event["task_name"], event["step"]) not in seen:
            missing.append(event)

    _write_log_snapshot(logs)

    assert missing == []
    for row in logs:
        assert row["step"]
        assert row["task_name"]
        assert row["request_id"]
        assert row["session_id"]
        assert row["seq_no"]


# access_log 성공 시 event_type이 포함된 audit content를 삽입하는 테스트
def test_access_log_success_inserts_audit_content_with_extra_event_type():
    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(
        task_id="api-task-1",
        request_id="request-send-1",
        method="POST",
        path="/api/v1/session/send",
        audit_content_extra={
            "session_timeout": {
                "event_type": "session_timeout",
                "reason": "no_signal_for_60_sec",
                "session_id": 42,
            }
        },
    )

    @access_log(task_name="session.send")
    def endpoint(session_id: int, seq_no: int, file: str, hash: str):
        return {"status": "success", "session_id": session_id, "seq_no": seq_no}

    with patch("packages.core.audit.audit_log.insert_audit_log") as mock_insert:
        response = endpoint(session_id=42, seq_no=7, file="0,1,2," * 50, hash="A" * 64)

    assert response["status"] == "success"
    audit = mock_insert.call_args.kwargs
    assert audit["task_name"] == "session.send"
    assert audit["service_name"] == "fastapi-server"
    assert audit["result"] == AuditResult.SUCCESS
    assert audit["request_id"] == "request-send-1"
    assert audit["session_id"] == 42
    assert audit["content"]["session_timeout"]["event_type"] == "session_timeout"
    assert audit["content"]["session_timeout"]["reason"] == "no_signal_for_60_sec"
    assert audit["content"]["input"]["file"]["type"] == "summary"
    assert audit["content"]["input"]["hash"] == "A" * 12
    structlog.contextvars.clear_contextvars()


# access_log 실패 시 exception reason을 정규화하고 audit row를 유지하는 테스트
def test_access_log_failure_normalizes_exception_reason_and_keeps_audit_row():
    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(task_id="api-task-2", request_id="request-fail-1", method="POST", path="/api/v1/session/finish")

    @access_log(task_name="session.finish")
    def endpoint(session_id: int):
        raise HTTPException(status_code=409, detail={"reason": "FINAL_SEQ_NO_MISMATCH", "code": "SESSION_ALREADY_ENDED"})

    with patch("packages.core.audit.audit_log.insert_audit_log") as mock_insert:
        with pytest.raises(HTTPException):
            endpoint(session_id=55)

    audit = mock_insert.call_args.kwargs
    assert audit["result"] == AuditResult.FAILED
    assert audit["request_id"] == "request-fail-1"
    assert audit["session_id"] == 55
    assert audit["content"]["http_status"] == 409
    assert "final_seq_no_mismatch" in audit["content"]["exception"]["message"]
    assert "session_already_ended" in audit["content"]["exception"]["message"]
    structlog.contextvars.clear_contextvars()


# task_audit_log가 성공/실패 시 로그를 기록하고 실패 audit을 생성하는 테스트
def test_task_audit_log_success_and_failure_emit_logs_and_failure_audit():
    task_self = SimpleNamespace(request=SimpleNamespace(id="celery-task-1"))

    @task_audit_log(task_name="celery.test_task")
    def success_task(self, session_id: int, request_id: str | None = None):
        return {"ok": True}

    @task_audit_log(task_name="celery.test_task")
    def fail_task(self, session_id: int, request_id: str | None = None):
        raise RuntimeError("boom")

    with structlog.testing.capture_logs() as logs:
        assert success_task(task_self, session_id=77, request_id="request-celery-1") == {"ok": True}

    assert any(row["step"] == "task_success" and row["task_name"] == "celery.test_task" and row["task_id"] == "celery-task-1" for row in logs)

    with patch("packages.core.audit.audit_log.record_celery_task_failure", return_value=True) as mock_failure_audit, patch("packages.core.audit.log_helper._mark_session_failed_on_task_error") as mock_status_update:
        with structlog.testing.capture_logs() as logs:
            with pytest.raises(RuntimeError):
                fail_task(task_self, session_id=77, request_id="request-celery-1")

    assert any(row["step"] == "task_failed" and row["task_name"] == "celery.test_task" and row["request_id"] == "request-celery-1" for row in logs)
    mock_failure_audit.assert_called_once()
    assert mock_failure_audit.call_args.kwargs["request_id"] == "request-celery-1"
    assert mock_failure_audit.call_args.kwargs["session_id"] == 77
    mock_status_update.assert_called_once_with(77, "celery.test_task")


# Celery audit 이벤트가 append-only insert row로 기록되는 테스트
def test_celery_audit_events_are_append_only_insert_rows():
    audit_db = MagicMock()
    with patch("packages.core.audit.audit_log.AuditSessionLocal", return_value=audit_db):
        assert update_audit_content_celery(task_key="s3_migration", request_id="request-finish-1", session_id=88, task_name="session.finish", celery_content={"status": "success", "uploaded": 3})
        assert record_celery_task_failure(session_id=88, task_name="celery.complete_session", celery_task_id="celery-task-3", request_id="request-finish-1", exception={"type": "RuntimeError", "reason": "task_exception", "message": "boom"})

    assert audit_db.add.call_count == 2
    rows = [call.args[0] for call in audit_db.add.call_args_list]
    assert [row.service_name for row in rows] == ["celery-worker", "celery-worker"]
    assert rows[0].task_name == "session.finish.s3_migration"
    assert rows[0].content["event_type"] == "celery_audit_event"
    assert rows[1].task_name == "session.pipeline.failed"
    assert rows[1].result == AuditResult.FAILED
    assert rows[1].content["event_type"] == "celery_task_failure"
    assert rows[1].content["pipeline_result"] == "failed"
