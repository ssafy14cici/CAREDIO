import ast
from pathlib import Path
from unittest.mock import patch


PROJECT_ROOT = Path(__file__).resolve().parents[2]
CELERY_LOG_FILES = [
    *sorted((PROJECT_ROOT / "worker" / "tasks").glob("*.py")),
    PROJECT_ROOT / "worker" / "ai" / "main.py",
    PROJECT_ROOT / "packages" / "db" / "crud" / "s3_migration.py",
]


def _parse(path: Path) -> ast.AST:
    return ast.parse(path.read_text(encoding="utf-8"), filename=str(path))


# Celery 태스크가 직접 log 호출 없이 celery_step만 사용하는 테스트
def test_celery_logging_does_not_use_direct_log_calls():
    offenders = []
    for path in CELERY_LOG_FILES:
        tree = _parse(path)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and isinstance(node.func.value, ast.Name) and node.func.value.id == "log" and node.func.attr in {"debug", "info", "warning", "error", "exception"}:
                offenders.append(f"{path.relative_to(PROJECT_ROOT)}:{node.lineno}")

    assert offenders == []


# celery_step 호출이 모두 한 줄로 작성된 테스트
def test_celery_step_calls_are_one_line():
    offenders = []
    for path in CELERY_LOG_FILES:
        tree = _parse(path)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "celery_step" and node.end_lineno != node.lineno:
                offenders.append(f"{path.relative_to(PROJECT_ROOT)}:{node.lineno}")

    assert offenders == []


# Celery 태스크 실패 시 Audit DB에 기록하는 테스트
def test_task_audit_log_records_celery_failure_in_audit_db():
    from packages.core.audit.log_helper import task_audit_log

    @task_audit_log(task_name="celery.example")
    def failing_task(session_id: int):
        raise RuntimeError("boom")

    with patch("packages.core.audit.audit_log.record_celery_task_failure") as mock_record:
        try:
            failing_task(session_id=123)
        except RuntimeError:
            pass

    mock_record.assert_called_once()
    assert mock_record.call_args.kwargs["session_id"] == 123
    assert mock_record.call_args.kwargs["task_name"] == "celery.example"
    assert mock_record.call_args.kwargs["exception"]["type"] == "RuntimeError"
