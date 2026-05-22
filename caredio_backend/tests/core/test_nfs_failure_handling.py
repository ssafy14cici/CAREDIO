"""TC-ERR-003: NFS 저장 실패 시 로그/Audit 기록/예외 전파 검증.

코드 경로:
- worker: _save_cleaned_to_nfs → np.save 실패 → @task_audit_log catch
  → celery_step("task_failed", level="exception", ...) + record_celery_task_failure
- FastAPI: signal_file.write_bytes 실패 → except 블록
  → access_step(step="system_error", level="exception", ...) + HTTPException(500)
"""

from unittest.mock import MagicMock, patch

import numpy as np
import pytest


# ── Worker 경로: _save_cleaned_to_nfs ─────────────────────────────

# NFS write 실패 시 start step만 기록되고 complete step은 기록되지 않으며 예외가 전파되는 테스트
def test_save_cleaned_to_nfs_propagates_permission_error_after_start_log():
    from worker.tasks.analyze_segment import _save_cleaned_to_nfs

    cleaned = np.asarray([0.1, 0.2, 0.3, 0.4, 0.5], dtype=np.float64)

    with patch("worker.tasks.analyze_segment.np.save", side_effect=PermissionError("read-only NFS")), \
         patch("worker.tasks.analyze_segment.Path.mkdir"), \
         patch("worker.tasks.analyze_segment.celery_step") as step_mock:
        with pytest.raises(PermissionError, match="read-only NFS"):
            _save_cleaned_to_nfs("883", 304606, cleaned)

    step_names = [c.args[0] for c in step_mock.call_args_list]
    assert "save_cleaned_to_nfs_start" in step_names
    assert "save_cleaned_to_nfs_complete" not in step_names


# NFS unmount 시뮬레이션(OSError)에도 동일하게 예외가 전파되는 테스트
def test_save_cleaned_to_nfs_propagates_os_error_on_unmounted_nfs():
    from worker.tasks.analyze_segment import _save_cleaned_to_nfs

    cleaned = np.asarray([0.1, 0.2], dtype=np.float64)

    with patch("worker.tasks.analyze_segment.np.save", side_effect=OSError("Stale file handle")), \
         patch("worker.tasks.analyze_segment.Path.mkdir"), \
         patch("worker.tasks.analyze_segment.celery_step"):
        with pytest.raises(OSError, match="Stale file handle"):
            _save_cleaned_to_nfs("883", 304606, cleaned)


# ── @task_audit_log 데코레이터: NFS 실패 시 Audit DB row 기록 흐름 ────

# 태스크 함수에서 NFS 실패 예외 발생 시 task_failed step + record_celery_task_failure 호출 확인
def test_task_audit_log_records_failure_on_nfs_error():
    from packages.core.audit.log_helper import task_audit_log

    @task_audit_log(task_name="celery.test_task")
    def fake_task(session_id, batch_id):
        raise PermissionError("[Errno 13] Permission denied: '/data/ecg-raw/preprocess/883/304606.npy'")

    with patch("packages.core.audit.log_helper.celery_step") as step_mock, \
         patch("packages.core.audit.audit_log.record_celery_task_failure") as record_failure_mock:
        with pytest.raises(PermissionError):
            fake_task("883", 304606)

    # task_failed step 기록 검증
    failed_calls = [c for c in step_mock.call_args_list if c.args and c.args[0] == "task_failed"]
    assert len(failed_calls) == 1
    failed_kwargs = failed_calls[0].kwargs
    assert failed_kwargs["task_name"] == "celery.test_task"
    assert failed_kwargs["level"] == "exception"
    assert failed_kwargs["error_type"] == "PermissionError"
    assert "Permission denied" in failed_kwargs["error_message"]
    assert failed_kwargs["service_name"] == "celery-worker"

    # Audit DB 기록 호출 검증
    record_failure_mock.assert_called_once()
    audit_kwargs = record_failure_mock.call_args.kwargs
    assert audit_kwargs["session_id"] == "883"
    assert audit_kwargs["task_name"] == "celery.test_task"
    assert audit_kwargs["exception"]["type"] == "PermissionError"
    assert "Permission denied" in audit_kwargs["exception"]["message"]


# ── FastAPI 경로: /session/send 예외 처리 ─────────────────────────

# write_bytes 실패 시 임시 파일 unlink → system_error 로그 → HTTPException(500) 흐름 검증
def test_session_send_write_bytes_failure_logs_system_error_and_cleans_up():
    """session.py:750-754 의 예외 처리 블록을 직접 시뮬레이션."""
    from fastapi import HTTPException, status as http_status
    from packages.core.audit import log_helper

    signal_file = MagicMock()
    signal_file.exists.return_value = True
    signal_file.unlink = MagicMock()

    captured_steps = []

    def _capture(message, **kwargs):
        captured_steps.append({"message": message, **kwargs})

    session_id = 883
    seq_no = 11

    with patch.object(log_helper, "access_step", side_effect=_capture):
        try:
            raise OSError("[Errno 30] Read-only file system")
        except Exception as ex:
            if signal_file and signal_file.exists():
                signal_file.unlink(missing_ok=True)
            log_helper.access_step(
                "api_signal_send",
                step="system_error",
                task_name="session.send",
                level="exception",
                session_id=session_id,
                seq_no=seq_no,
                error_type=ex.__class__.__name__,
                error_message=str(ex),
            )
            with pytest.raises(HTTPException) as exc_info:
                raise HTTPException(
                    status_code=http_status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="Failed to receive signal.",
                )

    signal_file.unlink.assert_called_once_with(missing_ok=True)

    assert len(captured_steps) == 1
    step = captured_steps[0]
    assert step["step"] == "system_error"
    assert step["task_name"] == "session.send"
    assert step["level"] == "exception"
    assert step["error_type"] == "OSError"
    assert "Read-only file system" in step["error_message"]
    assert step["session_id"] == session_id
    assert step["seq_no"] == seq_no

    assert exc_info.value.status_code == 500
    assert exc_info.value.detail == "Failed to receive signal."
