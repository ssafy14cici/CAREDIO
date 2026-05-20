"""
tests/audit/test_audit_logging.py

Audit Log / Access Log 추적성 테스트 스위트

Checklist:
  [1]  정상 요청 audit 1건 기록 확인
  [2]  에러/예외 audit 기록 확인
  [3]  Hash mismatch audit 기록 확인 (S3 migration step)
  [4]  seq_no 중복 structlog 기록 확인
  [5]  LOST/DROPPED 상태 변경 로그 확인
  [6]  Auto-Recovery 시작 로그 확인 (gap 감지)
  [7]  Auto-Recovery 완료 로그 확인 (gap 복구)
  [8]  access log 일자별 파일 저장 확인
  [9]  access log 필수 필드 확인
  [10] audit.access_log_path 저장 확인
  [11] signal.hash + seq_no 기반 개별 신호 추적 가능 여부 확인

patch 규칙:
  - FastAPI 엔드포인트 내 함수는 "사용되는 모듈" 기준으로 패치
    e.g. fast_api.api.v1.endpoints.session.create_session  (NOT packages.db.crud.caredio.create_session)
  - s3_migration.py 내 storage 함수도 동일
    e.g. packages.db.crud.s3_migration.upload_to_s3         (NOT packages.core.storage.upload_to_s3)
"""

import hashlib
import logging
import os
import pickle
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import ANY, MagicMock, call, patch

import pytest
import structlog
import structlog.testing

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
os.environ.setdefault("ECG_SEGMENT_DIR", "/tmp/test_ecg_seg")
os.environ.setdefault("ECG_PREPROCESS_DIR", "/tmp/test_ecg_pre")
os.environ.setdefault("ECG_MERGE_DIR", "/tmp/test_ecg_merge")
os.environ.setdefault("AWS_ACCESS_KEY_ID", "test_key")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "test_secret")
os.environ.setdefault("S3_BUCKET_NAME", "test-bucket")
os.environ.setdefault("S3_ENDPOINT_URL", "https://s3.example.com")
os.environ.setdefault("S3_PREFIX_RAW", "ecg/raw")
os.environ.setdefault("S3_PREFIX_PREPROCESSED", "ecg/preprocessed")
os.environ.setdefault("S3_PREFIX_MERGED", "ecg/merged")
os.environ.setdefault("KEYCLOAK_ISSUER_URL", "http://localhost:8080/realms/test")
os.environ.setdefault("KEYCLOAK_JWKS_URL", "http://localhost:8080/realms/test/protocol/openid-connect/certs")
os.environ.setdefault("KEYCLOAK_AUDIENCE", "test-backend")
os.environ.setdefault("KEYCLOAK_WINDOWS_CLIENT_ID", "test-windows")
os.environ.setdefault("KEYCLOAK_ANDROID_CLIENT_ID", "test-android")

from fastapi import HTTPException
from fastapi.testclient import TestClient

from fast_api.api.dependencies import get_current_user
from fast_api.main import app
from packages.core.auth_user import AuthUser
from packages.core.audit.log_helper import get_today_log_filename
from packages.db.models.recording import RecordSessionStatusEnum
from packages.db.session import get_db

DOCTOR = AuthUser(
    sub="doctor-keycloak-uuid-0001",
    username="doctor_test",
    email="doctor@test.com",
    roles=["doctor"],
    client_id="test-windows",
)
PATIENT_ID = 105
PATIENT = AuthUser(
    sub="patient-keycloak-uuid-0001",
    username="patient_test",
    email="patient@test.com",
    roles=["patient"],
    client_id="test-android",
)
SESSION_ID = 42
CSV_DATA = b"0.12,0.34\n0.56,0.78\n0.90,1.12"
CSV_HASH = hashlib.sha256(CSV_DATA).hexdigest()

_SESSION_MOD = "fast_api.api.v1.endpoints.session"
_S3_MOD = "packages.db.crud.s3_migration"



def _make_mock_db():
    db = MagicMock()
    db.__enter__ = lambda s: s
    db.__exit__ = MagicMock(return_value=False)
    db.query.return_value.filter.return_value.first.return_value = None
    return db


@pytest.fixture
def mock_db():
    return _make_mock_db()


@pytest.fixture
def client(mock_db):
    """인증 + DB를 mock으로 대체한 TestClient."""
    async def _auth():
        return PATIENT

    def _db():
        yield mock_db

    app.dependency_overrides[get_current_user] = _auth
    app.dependency_overrides[get_db] = _db

    with TestClient(app) as c:
        yield c

    app.dependency_overrides.clear()


def _session_start_patches():
    """session.start 엔드포인트 DB 의존성 일괄 패치 (context manager stack 반환)."""
    mock_session = MagicMock()
    mock_session.id = SESSION_ID
    mock_patient = MagicMock()
    mock_patient.id = PATIENT_ID
    mock_batch = MagicMock()
    mock_batch.id = 1
    return mock_session, mock_batch, [
        patch(f"{_SESSION_MOD}.get_patient_by_keycloak_id", return_value=mock_patient),
        patch(f"{_SESSION_MOD}._acquire_session_start_lock", return_value="test-lock"),
        patch(f"{_SESSION_MOD}._release_session_start_lock"),
        patch(f"{_SESSION_MOD}.get_session_blocking_start_by_patient", return_value=None),
        patch(f"{_SESSION_MOD}.create_session", return_value=mock_session),
        patch(f"{_SESSION_MOD}.update_session", return_value=mock_session),
        patch(f"{_SESSION_MOD}.create_batch", return_value=mock_batch),
        patch(f"{_SESSION_MOD}.create_preprocessing"),
    ]



class TestNormalRequestAudit:
    """정상 요청 시 Audit DB에 정확히 1건 INSERT 확인."""

    # session.start 성공 시 Audit DB에 row가 정확히 1건 생성되는 테스트
    def test_session_start_creates_exactly_one_audit_row(self, client):
        mock_session, mock_batch, patches = _session_start_patches()

        with patch("packages.core.audit.audit_log.insert_audit_log") as mock_audit:
            for p in patches:
                p.start()
            try:
                resp = client.post("/api/v1/session/start", json={"fs": 250})
            finally:
                for p in patches:
                    p.stop()

        assert resp.status_code == 200, resp.text
        assert mock_audit.call_count == 1, \
            f"audit row가 1건이어야 하는데 {mock_audit.call_count}건"

    # session.start 성공 시 action이 session.start.success로 기록되는 테스트
    def test_session_start_audit_action_is_success(self, client):
        mock_session, mock_batch, patches = _session_start_patches()

        with patch("packages.core.audit.audit_log.insert_audit_log") as mock_audit:
            for p in patches:
                p.start()
            try:
                client.post("/api/v1/session/start", json={"fs": 250})
            finally:
                for p in patches:
                    p.stop()

        kwargs = mock_audit.call_args.kwargs
        assert kwargs["action"] == "session.start.success"
        assert kwargs["task_name"] == "session.start"
        assert kwargs["service_name"] == "fastapi-server"

    # session.finish 성공 시 action이 session.finish.success로 기록되는 테스트
    def test_session_finish_audit_action_is_success(self, client):
        mock_session = MagicMock()
        mock_session.id = SESSION_ID
        mock_session.patient_id = PATIENT_ID
        mock_session.status = RecordSessionStatusEnum.RECORDING.value
        mock_patient = MagicMock()
        mock_patient.id = PATIENT_ID

        with patch("packages.core.audit.audit_log.insert_audit_log") as mock_audit, \
             patch(f"{_SESSION_MOD}.get_patient_by_keycloak_id", return_value=mock_patient), \
             patch(f"{_SESSION_MOD}.get_session", return_value=mock_session), \
             patch(f"{_SESSION_MOD}.get_last_signal", return_value=None), \
             patch(f"{_SESSION_MOD}.update_session", return_value=mock_session), \
             patch(f"{_SESSION_MOD}.complete_session"):

            resp = client.post("/api/v1/session/finish",
                               json={"session_id": SESSION_ID, "final_seq_no": 9})

        assert resp.status_code == 200, resp.text
        assert mock_audit.call_count == 1
        assert mock_audit.call_args.kwargs["action"] == "session.finish.success"



class TestErrorAudit:
    """에러 발생 시 action=*.failed + content.exception 기록 확인."""

    # session.start 실패 시 failed audit row가 생성되는 테스트
    def test_session_start_error_creates_failed_audit_row(self, client):
        err = HTTPException(status_code=500, detail="DB error for test")
        mock_patient = MagicMock()
        mock_patient.id = PATIENT_ID

        with patch("packages.core.audit.audit_log.insert_audit_log") as mock_audit, \
             patch(f"{_SESSION_MOD}.get_patient_by_keycloak_id", return_value=mock_patient), \
             patch(f"{_SESSION_MOD}._acquire_session_start_lock", return_value="test-lock"), \
             patch(f"{_SESSION_MOD}._release_session_start_lock"), \
             patch(f"{_SESSION_MOD}.get_session_blocking_start_by_patient", return_value=None), \
             patch(f"{_SESSION_MOD}.create_session", side_effect=err):

            resp = client.post("/api/v1/session/start", json={"fs": 250})

        assert resp.status_code == 500
        assert mock_audit.call_count == 1
        kwargs = mock_audit.call_args.kwargs
        assert kwargs["action"] == "session.start.failed"
        assert "exception" in kwargs["content"]

    # 실패 audit content가 중첩 없는 flat 구조인 테스트
    def test_failed_audit_content_is_flat(self, client):
        err = HTTPException(status_code=500, detail="flat test error")
        mock_patient = MagicMock()
        mock_patient.id = PATIENT_ID

        with patch("packages.core.audit.audit_log.insert_audit_log") as mock_audit, \
             patch(f"{_SESSION_MOD}.get_patient_by_keycloak_id", return_value=mock_patient), \
             patch(f"{_SESSION_MOD}._acquire_session_start_lock", return_value="test-lock"), \
             patch(f"{_SESSION_MOD}._release_session_start_lock"), \
             patch(f"{_SESSION_MOD}.get_session_blocking_start_by_patient", return_value=None), \
             patch(f"{_SESSION_MOD}.create_session", side_effect=err):

            client.post("/api/v1/session/start", json={"fs": 250})

        content = mock_audit.call_args.kwargs["content"]
        assert "input" not in content,   "content에 nested 'input' 키가 있으면 안 됨"
        assert "output" not in content,  "content에 nested 'output' 키가 있으면 안 됨"
        assert "exception" in content,   "exception이 top-level에 있어야 함"
        assert "time_diff_ms" in content, "time_diff_ms가 top-level에 있어야 함"

    # 실패 시에도 keycloak_id가 로그인 사용자의 sub로 기록되는 테스트
    def test_failed_audit_keycloak_id_preserved(self, client):
        err = HTTPException(status_code=500, detail="any error")
        mock_patient = MagicMock()
        mock_patient.id = PATIENT_ID

        with patch("packages.core.audit.audit_log.insert_audit_log") as mock_audit, \
             patch(f"{_SESSION_MOD}.get_patient_by_keycloak_id", return_value=mock_patient), \
             patch(f"{_SESSION_MOD}._acquire_session_start_lock", return_value="test-lock"), \
             patch(f"{_SESSION_MOD}._release_session_start_lock"), \
             patch(f"{_SESSION_MOD}.get_session_blocking_start_by_patient", return_value=None), \
             patch(f"{_SESSION_MOD}.create_session", side_effect=err):

            client.post("/api/v1/session/start", json={"fs": 250})

        assert mock_audit.call_args.kwargs["keycloak_id"] == PATIENT.sub



class TestHashMismatchAudit:
    """S3 이관 중 hash 불일치 → HASH_VERIFY failed audit row 확인."""

    # 해시 불일치 시 HASH_VERIFY failed row가 1건 생성되는 테스트
    def test_hash_mismatch_creates_hash_verify_failed_row(self):
        from packages.db.crud.s3_migration import migrate_file_to_s3

        with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as f:
            f.write(CSV_DATA)
            local_path = f.name

        try:
            with patch("packages.core.audit.audit_log.insert_audit_log") as mock_audit:
                with pytest.raises(ValueError):
                    migrate_file_to_s3(
                        local_path=local_path,
                        s3_key="ecg/raw/test.csv",
                        expected_hash="a" * 64,
                        workflow_id=str(uuid.uuid4()),
                        session_id=SESSION_ID,
                        target_type="SIGNAL",
                        target_id="1",
                    )
        finally:
            Path(local_path).unlink(missing_ok=True)

        failed_rows = [
            c for c in mock_audit.call_args_list
            if c.kwargs.get("action") == "s3.hash_verify.failed"
        ]
        assert len(failed_rows) == 1

        content = failed_rows[0].kwargs["content"]
        assert content["step"] == "HASH_VERIFY"
        assert content["target_type"] == "SIGNAL"
        assert content["target_id"] == "1"
        assert content["reason"] == "hash_mismatch"
        assert "expected" in content
        assert "actual" in content

    # 해시 불일치 audit row의 task_id가 전달한 workflow_id와 일치하는 테스트
    def test_hash_mismatch_workflow_id_matches(self):
        from packages.db.crud.s3_migration import migrate_file_to_s3

        with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as f:
            f.write(CSV_DATA)
            local_path = f.name

        wf_id = str(uuid.uuid4())
        try:
            with patch("packages.core.audit.audit_log.insert_audit_log") as mock_audit:
                with pytest.raises(ValueError):
                    migrate_file_to_s3(
                        local_path=local_path,
                        s3_key="ecg/raw/test.csv",
                        expected_hash="wrong" * 10,
                        workflow_id=wf_id,
                        session_id=SESSION_ID,
                        target_type="SIGNAL",
                        target_id="1",
                    )
        finally:
            Path(local_path).unlink(missing_ok=True)

        assert mock_audit.call_args.kwargs["task_id"] == wf_id

    # 정상 S3 이관 시 HASH_VERIFY/S3_UPLOAD/LOCAL_DELETE 3개 step audit row가 생성되는 테스트
    def test_successful_migration_creates_three_step_rows(self):
        from packages.db.crud.s3_migration import migrate_file_to_s3

        with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as f:
            f.write(CSV_DATA)
            local_path = f.name

        try:
            with patch("packages.core.audit.audit_log.insert_audit_log") as mock_audit, \
                 patch(f"{_S3_MOD}.upload_to_s3"), \
                 patch(f"{_S3_MOD}.delete_local_file"):

                migrate_file_to_s3(
                    local_path=local_path,
                    s3_key="ecg/raw/test.csv",
                    expected_hash=CSV_HASH,
                    workflow_id=str(uuid.uuid4()),
                    session_id=SESSION_ID,
                    target_type="SIGNAL",
                    target_id="99",
                )
        finally:
            Path(local_path).unlink(missing_ok=True)

        assert mock_audit.call_count == 3, "migrate_file_to_s3 단독 호출은 3 step"
        actions = [c.kwargs["action"] for c in mock_audit.call_args_list]
        assert "s3.hash_verify.success" in actions
        assert "s3.upload.success" in actions
        assert "s3.local_delete.success" in actions

    # 정상 S3 이관 시 모든 step이 동일한 workflow_id를 공유하는 테스트
    def test_all_steps_share_same_workflow_id(self):
        from packages.db.crud.s3_migration import migrate_file_to_s3

        with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as f:
            f.write(CSV_DATA)
            local_path = f.name

        wf_id = str(uuid.uuid4())
        try:
            with patch("packages.core.audit.audit_log.insert_audit_log") as mock_audit, \
                 patch(f"{_S3_MOD}.upload_to_s3"), \
                 patch(f"{_S3_MOD}.delete_local_file"):

                migrate_file_to_s3(
                    local_path=local_path,
                    s3_key="ecg/raw/test.csv",
                    expected_hash=CSV_HASH,
                    workflow_id=wf_id,
                    session_id=SESSION_ID,
                    target_type="SIGNAL",
                    target_id="99",
                )
        finally:
            Path(local_path).unlink(missing_ok=True)

        task_ids = {c.kwargs["task_id"] for c in mock_audit.call_args_list}
        assert task_ids == {wf_id}, "모든 step은 동일 workflow_id를 공유해야 함"

    # S3 업로드 실패 시 upload.failed row와 reason이 기록되는 테스트
    def test_s3_upload_failure_creates_upload_failed_row(self):
        from packages.db.crud.s3_migration import migrate_file_to_s3

        with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as f:
            f.write(CSV_DATA)
            local_path = f.name

        try:
            with patch("packages.core.audit.audit_log.insert_audit_log") as mock_audit, \
                 patch(f"{_S3_MOD}.upload_to_s3",
                       side_effect=ConnectionError("S3 timeout")):

                with pytest.raises(ConnectionError):
                    migrate_file_to_s3(
                        local_path=local_path,
                        s3_key="ecg/raw/test.csv",
                        expected_hash=CSV_HASH,
                        workflow_id=str(uuid.uuid4()),
                        session_id=SESSION_ID,
                        target_type="SIGNAL",
                        target_id="1",
                    )
        finally:
            Path(local_path).unlink(missing_ok=True)

        failed_rows = [
            c for c in mock_audit.call_args_list
            if c.kwargs.get("action") == "s3.upload.failed"
        ]
        assert len(failed_rows) == 1
        content = failed_rows[0].kwargs["content"]
        assert content["step"] == "S3_UPLOAD"
        assert "S3 timeout" in content["reason"]

    # step audit row의 content가 중첩 없는 flat 구조인 테스트
    def test_step_content_structure_is_flat(self):
        from packages.db.crud.s3_migration import migrate_file_to_s3

        with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as f:
            f.write(CSV_DATA)
            local_path = f.name

        try:
            with patch("packages.core.audit.audit_log.insert_audit_log") as mock_audit, \
                 patch(f"{_S3_MOD}.upload_to_s3"), \
                 patch(f"{_S3_MOD}.delete_local_file"):

                migrate_file_to_s3(
                    local_path=local_path,
                    s3_key="ecg/raw/test.csv",
                    expected_hash=CSV_HASH,
                    workflow_id=str(uuid.uuid4()),
                    session_id=SESSION_ID,
                    target_type="PREPROCESSING",
                    target_id="7",
                )
        finally:
            Path(local_path).unlink(missing_ok=True)

        for c in mock_audit.call_args_list:
            content = c.kwargs["content"]
            assert "step" in content
            assert "target_type" in content
            assert "target_id" in content
            assert "elapsed_ms" in content
            assert isinstance(content["elapsed_ms"], float)
            for v in content.values():
                assert not isinstance(v, dict), f"중첩 dict 발견: {content}"



class TestSeqNoDuplicateLog:
    """seq_no 중복 수신 시 validation_failed / DUPLICATE_SEQ_NO structlog 기록.

    /session/send는 @access_log 없음(flooding 방지).
    structlog 파일 로그로 session_id + seq_no 추적 가능.
    """

    # 중복 seq_no 수신 시 structlog에 validation_failed를 기록하는 테스트
    def test_duplicate_seq_no_logs_validation_failed(self, client):
        mock_session_obj = MagicMock()
        mock_session_obj.id = SESSION_ID
        mock_session_obj.patient_id = PATIENT_ID
        mock_session_obj.status = RecordSessionStatusEnum.RECORDING.value
        mock_session_obj.end_at = None
        mock_patient = MagicMock()
        mock_patient.id = PATIENT_ID

        mock_existing_signal = MagicMock()
        mock_existing_signal.id = 99

        mock_db_inner = _make_mock_db()
        mock_db_inner.query.return_value.filter.return_value.first.return_value = mock_existing_signal

        def _db():
            yield mock_db_inner

        app.dependency_overrides[get_db] = _db

        with structlog.testing.capture_logs() as logs, \
             patch(f"{_SESSION_MOD}.get_session", return_value=mock_session_obj), \
             patch(f"{_SESSION_MOD}.get_patient_by_keycloak_id", return_value=mock_patient), \
             patch(f"{_SESSION_MOD}.get_last_signal", return_value=None), \
             patch(f"{_SESSION_MOD}.update_session"), \
             patch(f"{_SESSION_MOD}.compute_and_verify_on_upload", return_value=CSV_HASH):

            resp = client.post(
                "/api/v1/session/send",
                data={
                    "session_id": SESSION_ID,
                    "seq_no": 3,
                    "start_at": "2026-05-07T12:00:00Z",
                    "duration": 10,
                    "hash": CSV_HASH,
                },
                files={"file": ("3.csv", CSV_DATA, "text/csv")},
            )

        app.dependency_overrides[get_db] = lambda: iter([_make_mock_db()])

        assert resp.status_code == 422

        dup_logs = [
            l for l in logs
            if l.get("event") == "validation_failed"
            and l.get("reason") == "DUPLICATE_SEQ_NO"
        ]
        assert len(dup_logs) == 1, f"DUPLICATE_SEQ_NO 로그 1건이어야 하는데 {len(dup_logs)}건"
        assert dup_logs[0]["seq_no"] == 3
        assert dup_logs[0]["session_id"] == SESSION_ID

    # 중복 seq_no는 Audit DB에 저장되지 않는 테스트
    def test_duplicate_seq_no_does_not_create_audit_db_row(self, client):
        mock_session_obj = MagicMock()
        mock_session_obj.id = SESSION_ID
        mock_session_obj.status = RecordSessionStatusEnum.RECORDING.value
        mock_session_obj.end_at = None

        mock_existing_signal = MagicMock()
        mock_db_inner = _make_mock_db()
        mock_db_inner.query.return_value.filter.return_value.first.return_value = mock_existing_signal

        def _db():
            yield mock_db_inner

        app.dependency_overrides[get_db] = _db

        with patch("packages.core.audit.audit_log.insert_audit_log") as mock_audit, \
             patch(f"{_SESSION_MOD}.get_session", return_value=mock_session_obj), \
             patch(f"{_SESSION_MOD}.get_last_signal", return_value=None), \
             patch(f"{_SESSION_MOD}.update_session"), \
             patch(f"{_SESSION_MOD}.compute_and_verify_on_upload", return_value=CSV_HASH):

            client.post(
                "/api/v1/session/send",
                data={
                    "session_id": SESSION_ID,
                    "seq_no": 3,
                    "start_at": "2026-05-07T12:00:00Z",
                    "duration": 10,
                    "hash": CSV_HASH,
                },
                files={"file": ("3.csv", CSV_DATA, "text/csv")},
            )

        app.dependency_overrides[get_db] = lambda: iter([_make_mock_db()])

        assert mock_audit.call_count == 0, \
            "send_record에 @access_log 없으므로 audit DB write 없어야 함"



class TestLostDroppedLog:
    """check_new_signals의 LOST/DROPPED 이벤트 structlog 기록 확인."""

    # _handle_lost 호출 시 signal_lost 로그가 dropped_signal_ids와 함께 기록되는 테스트
    def test_signal_lost_event_logged(self):
        from worker.tasks.check_new_signals import _handle_lost

        dropped_ids = [77, 78]
        window_entries = [pickle.dumps({"signal_id": sid}) for sid in dropped_ids]

        mock_db = _make_mock_db()
        mock_batch = MagicMock()
        mock_batch.id = 1
        mock_db.query.return_value.filter.return_value.order_by.return_value.first.return_value = mock_batch

        with structlog.testing.capture_logs() as logs, \
             patch("worker.tasks.check_new_signals.SessionLocal", return_value=mock_db), \
             patch("worker.tasks.check_new_signals.get_window", return_value=window_entries), \
             patch("worker.tasks.check_new_signals.clear_window"), \
             patch("worker.tasks.check_new_signals.clear_features"), \
             patch("worker.tasks.check_new_signals.redis_buffer"), \
             patch("worker.tasks.check_new_signals.create_lost_signal"), \
             patch("worker.tasks.check_new_signals.bulk_update_signal_status"), \
             patch("worker.tasks.check_new_signals._set_last_seq"):

            _handle_lost(session_id="42", missing_seq_no=5)

        lost_logs = [l for l in logs if l.get("event") == "signal_lost"]
        assert len(lost_logs) == 1
        assert lost_logs[0]["session_id"] == "42"
        assert lost_logs[0]["missing_seq_no"] == 5
        assert set(dropped_ids) == set(lost_logs[0]["dropped_signal_ids"])

    # LOST 처리 시 window의 기존 신호 ID 전체를 DROPPED으로 업데이트하는 테스트
    def test_signal_dropped_calls_bulk_update(self):
        from worker.tasks.check_new_signals import _handle_lost

        signal_ids_in_window = [10, 11, 12]
        window_entries = [pickle.dumps({"signal_id": sid}) for sid in signal_ids_in_window]

        mock_db = _make_mock_db()
        mock_batch = MagicMock()
        mock_batch.id = 1
        mock_db.query.return_value.filter.return_value.order_by.return_value.first.return_value = mock_batch

        with structlog.testing.capture_logs(), \
             patch("worker.tasks.check_new_signals.SessionLocal", return_value=mock_db), \
             patch("worker.tasks.check_new_signals.get_window", return_value=window_entries), \
             patch("worker.tasks.check_new_signals.clear_window"), \
             patch("worker.tasks.check_new_signals.clear_features"), \
             patch("worker.tasks.check_new_signals.redis_buffer"), \
             patch("worker.tasks.check_new_signals.create_lost_signal"), \
             patch("worker.tasks.check_new_signals.bulk_update_signal_status") as mock_bulk, \
             patch("worker.tasks.check_new_signals._set_last_seq"):

            _handle_lost(session_id="42", missing_seq_no=7)

        mock_bulk.assert_called_once_with(mock_db, signal_ids_in_window, "DROPPED")

    # _handle_delayed 호출 시 signal_delayed 로그가 session_id, signal_id, seq_no와 함께 기록되는 테스트
    def test_signal_delayed_event_logged(self):
        from worker.tasks.check_new_signals import _handle_delayed

        mock_db = _make_mock_db()
        mock_db.query.return_value.join.return_value.join.return_value.filter.return_value.first.return_value = None

        with structlog.testing.capture_logs() as logs, \
             patch("worker.tasks.check_new_signals.SessionLocal", return_value=mock_db), \
             patch("worker.tasks.check_new_signals.update_signal_status"):

            _handle_delayed(session_id="42", signal_id=55, seq_no=3)

        delayed_logs = [l for l in logs if l.get("event") == "signal_delayed"]
        assert len(delayed_logs) == 1
        assert delayed_logs[0]["session_id"] == "42"
        assert delayed_logs[0]["signal_id"] == 55
        assert delayed_logs[0]["seq_no"] == 3



class TestAutoRecoveryStart:
    """순서 불일치(gap) 감지 시 seq_gap_detected 로그 확인."""

    # seq_no 불연속 수신 시 seq_gap_detected를 기록하는 테스트
    def test_gap_detection_logs_seq_gap_detected(self):
        from worker.tasks.check_new_signals import _process_session

        config = MagicMock()
        config.redis_signals_max_count = 30

        segment = {"signal_id": 1, "seq_no": 5, "data": b"", "start_at": "2026-05-07T12:00:00Z"}
        segment_raw = pickle.dumps(segment)

        mock_redis = MagicMock()
        mock_redis.get.return_value = None   # gap_wait key 없음
        mock_redis.set = MagicMock()

        with structlog.testing.capture_logs() as logs, \
             patch("worker.tasks.check_new_signals.redis_buffer", mock_redis), \
             patch("worker.tasks.check_new_signals.pop_segment", return_value=segment_raw), \
             patch("worker.tasks.check_new_signals._get_last_seq", return_value=3), \
             patch("worker.tasks.check_new_signals._gap_wait_key", return_value="gap_wait:42"):

            _process_session("42", config)

        gap_logs = [l for l in logs if l.get("event") == "seq_gap_detected"]
        assert len(gap_logs) == 1
        assert gap_logs[0]["session_id"] == "42"
        assert gap_logs[0]["expected"] == 4
        assert gap_logs[0]["got"] == 5

    # gap 대기 중 매 tick마다 gap_waiting을 기록하는 테스트
    def test_gap_wait_logged_each_tick(self):
        import time
        from worker.tasks.check_new_signals import _process_session

        config = MagicMock()
        config.redis_signals_max_count = 30

        gap_info = pickle.dumps({
            "expected_seq": 4,
            "wait_since": time.time(),   # 방금 시작 → 아직 타임아웃 아님
            "pending_raw": None,
        })

        with structlog.testing.capture_logs() as logs, \
             patch("worker.tasks.check_new_signals.redis_buffer") as mock_redis, \
             patch("worker.tasks.check_new_signals.pop_segment", return_value=None), \
             patch("worker.tasks.check_new_signals._gap_wait_key", return_value="gap_wait:42"):

            mock_redis.get.return_value = gap_info

            _process_session("42", config)

        wait_logs = [l for l in logs if l.get("event") == "gap_waiting"]
        assert len(wait_logs) == 1
        assert wait_logs[0]["session_id"] == "42"
        assert wait_logs[0]["expected_seq"] == 4
        assert "elapsed_sec" in wait_logs[0]



class TestAutoRecoveryComplete:
    """기다리던 신호 도착 시 gap 해소 + 정상 처리 확인."""

    # gap이 해소되면 gap_waiting 없이 segment_to_window가 기록되는 테스트
    def test_gap_resolved_no_waiting_log(self):
        import time
        from worker.tasks.check_new_signals import _process_session

        config = MagicMock()
        config.redis_signals_max_count = 30

        expected_seq = 4
        arriving = {"signal_id": 10, "seq_no": expected_seq, "data": b"", "start_at": "2026-05-07T12:00:00Z"}

        gap_info = pickle.dumps({
            "expected_seq": expected_seq,
            "wait_since": time.time(),
            "pending_raw": None,
        })

        mock_db = _make_mock_db()
        mock_db.query.return_value.filter.return_value.order_by.return_value.first.return_value = MagicMock(id=1)

        with structlog.testing.capture_logs() as logs, \
             patch("worker.tasks.check_new_signals.redis_buffer") as mock_redis, \
             patch("worker.tasks.check_new_signals.pop_segment", return_value=pickle.dumps(arriving)), \
             patch("worker.tasks.check_new_signals._gap_wait_key", return_value="gap_wait:42"), \
             patch("worker.tasks.check_new_signals.SessionLocal", return_value=mock_db), \
             patch("worker.tasks.check_new_signals.push_to_window", return_value=5), \
             patch("worker.tasks.check_new_signals._set_last_seq"), \
             patch("worker.tasks.check_new_signals.get_window", return_value=[]), \
             patch("worker.tasks.check_new_signals.update_signal_status"), \
             patch("worker.tasks.check_new_signals.push_segment_front"):

            mock_redis.get.side_effect = lambda key: gap_info if key == "gap_wait:42" else None
            mock_redis.delete = MagicMock()

            _process_session("42", config)

        wait_logs = [l for l in logs if l.get("event") == "gap_waiting"]
        assert len(wait_logs) == 0, "gap 해소 후에는 gap_waiting 없어야 함"

        window_logs = [l for l in logs if l.get("event") == "segment_to_window"]
        assert len(window_logs) == 1
        assert window_logs[0]["session_id"] == "42"
        assert window_logs[0]["seq_no"] == expected_seq

    # gap 타임아웃 시 signal_lost 처리가 트리거되는 테스트
    def test_gap_timeout_triggers_signal_lost(self):
        import time
        from worker.tasks.check_new_signals import _process_session, GAP_TIMEOUT_SEC

        config = MagicMock()
        config.redis_signals_max_count = 30

        gap_info = pickle.dumps({
            "expected_seq": 4,
            "wait_since": time.time() - (GAP_TIMEOUT_SEC + 1),
            "pending_raw": None,
        })

        mock_db = _make_mock_db()
        mock_db.query.return_value.filter.return_value.order_by.return_value.first.return_value = MagicMock(id=1)

        with structlog.testing.capture_logs() as logs, \
             patch("worker.tasks.check_new_signals.redis_buffer") as mock_redis, \
             patch("worker.tasks.check_new_signals._gap_wait_key", return_value="gap_wait:42"), \
             patch("worker.tasks.check_new_signals.SessionLocal", return_value=mock_db), \
             patch("worker.tasks.check_new_signals.get_window", return_value=[]), \
             patch("worker.tasks.check_new_signals.clear_window"), \
             patch("worker.tasks.check_new_signals.clear_features"), \
             patch("worker.tasks.check_new_signals.create_lost_signal"), \
             patch("worker.tasks.check_new_signals.bulk_update_signal_status"), \
             patch("worker.tasks.check_new_signals._set_last_seq"):

            mock_redis.get.return_value = gap_info

            _process_session("42", config)

        lost_logs = [l for l in logs if l.get("event") == "signal_lost"]
        assert len(lost_logs) == 1
        assert lost_logs[0]["missing_seq_no"] == 4



class TestAccessLogFile:
    """access log가 access-YYYY-MM-DD.log 형식으로 일자별 파일에 저장됨."""

    # 로그 파일명이 access-YYYY-MM-DD.log 형식인 테스트
    def test_log_filename_format(self):
        filename = get_today_log_filename()
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        assert filename == f"access-{today}.log"

    # 로그 파일명의 날짜가 UTC 기준으로 생성되는 테스트
    def test_log_filename_changes_by_utc_date(self):
        with patch("packages.core.audit.log_helper.datetime") as mock_dt:
            mock_now = MagicMock()
            mock_now.strftime.return_value = "2026-05-07"
            mock_dt.now.return_value = mock_now

            filename = get_today_log_filename()

        assert filename == "access-2026-05-07.log"
        mock_dt.now.assert_called_with(timezone.utc)

    def _close_file_handlers(self):
        """Windows에서 tempdir 삭제 전 파일 핸들러를 명시적으로 닫음."""
        root = logging.getLogger()
        for h in list(root.handlers):
            try:
                h.flush()
                h.close()
                root.removeHandler(h)
            except Exception:
                pass

    # configure_logging 후 지정 디렉터리에 오늘 날짜 로그 파일이 생성되는 테스트
    def test_access_log_file_created_in_log_dir(self):
        from packages.core.logging_config import configure_logging

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as log_dir:
            with patch.dict(os.environ, {"ACCESS_LOG_DIR": log_dir}):
                configure_logging()

                logging.getLogger("test_file_creation").info("probe message")

                root = logging.getLogger()
                for h in root.handlers:
                    h.flush()

                today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
                expected = Path(log_dir) / f"access-{today}.log"
                assert expected.exists(), f"로그 파일이 없음: {expected}"

            self._close_file_handlers()

    # 로그 파일의 각 줄이 유효한 JSON인 테스트
    def test_access_log_content_is_valid_json_per_line(self):
        import json
        from packages.core.logging_config import configure_logging

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as log_dir:
            with patch.dict(os.environ, {"ACCESS_LOG_DIR": log_dir, "LOG_FORMAT": "json"}):
                configure_logging()

                logging.getLogger("test_json_line").info("json_probe")

                root = logging.getLogger()
                for h in root.handlers:
                    h.flush()

                today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
                log_file = Path(log_dir) / f"access-{today}.log"

                if not log_file.exists():
                    pytest.skip("로그 파일 미생성 (핸들러 설정 환경 의존)")

                for line in log_file.read_text(encoding="utf-8").splitlines():
                    if line.strip():
                        try:
                            parsed = json.loads(line)
                            assert isinstance(parsed, dict)
                        except Exception as e:
                            pytest.fail(f"유효하지 않은 JSON: {line}\n오류: {e}")

            self._close_file_handlers()



class TestAccessLogRequiredFields:
    """access log entry에 필수 필드 포함 확인."""

    # 성공 로그에 필수 필드가 모두 포함되는 테스트
    def test_success_log_has_all_required_fields(self, client):
        mock_session, mock_batch, patches = _session_start_patches()

        with structlog.testing.capture_logs() as logs, \
             patch("packages.core.audit.audit_log.insert_audit_log"):
            for p in patches:
                p.start()
            try:
                client.post("/api/v1/session/start", json={"fs": 250})
            finally:
                for p in patches:
                    p.stop()

        entries = [l for l in logs if l.get("event") == "session.start.success"]
        assert len(entries) >= 1, "session.start.success 로그가 없음"

        e = entries[0]
        assert "keycloak_id" in e,   "sub_id / keycloak_id 없음"
        assert "task_id" in e,       "task_id 없음"
        assert "task_name" in e,     "module명(task_name) 없음"
        assert "event" in e,         "action(event) 없음"
        assert "input" in e,         "input 요약 없음"
        assert "time_diff_ms" in e,  "처리 시간 없음"
        assert "service_name" in e,  "service_name 없음"

    # 로그의 keycloak_id가 로그인 사용자의 Keycloak sub와 일치하는 테스트
    def test_keycloak_id_matches_logged_in_user(self, client):
        mock_session, mock_batch, patches = _session_start_patches()

        with structlog.testing.capture_logs() as logs, \
             patch("packages.core.audit.audit_log.insert_audit_log"):
            for p in patches:
                p.start()
            try:
                client.post("/api/v1/session/start", json={"fs": 250})
            finally:
                for p in patches:
                    p.stop()

        entry = next((l for l in logs if l.get("event") == "session.start.success"), None)
        assert entry is not None
        assert entry["keycloak_id"] == PATIENT.sub

    # 로그의 task_id가 UUID 형식인 테스트
    def test_task_id_is_uuid_format(self, client):
        mock_session, mock_batch, patches = _session_start_patches()

        with structlog.testing.capture_logs() as logs, \
             patch("packages.core.audit.audit_log.insert_audit_log"):
            for p in patches:
                p.start()
            try:
                client.post("/api/v1/session/start", json={"fs": 250})
            finally:
                for p in patches:
                    p.stop()

        entry = next((l for l in logs if l.get("event") == "session.start.success"), None)
        assert entry is not None
        try:
            uuid.UUID(entry["task_id"])
        except ValueError:
            pytest.fail(f"task_id가 UUID 형식이 아님: {entry['task_id']}")



class TestAuditAccessLogPath:
    """Audit DB row의 access_log_path가 오늘 날짜 파일명으로 저장됨."""

    # Audit DB row에 오늘 날짜의 access_log_path가 저장되는 테스트
    def test_audit_row_has_today_access_log_path(self, client):
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        expected_path = f"access-{today}.log"

        mock_session, mock_batch, patches = _session_start_patches()

        with patch("packages.core.audit.audit_log.insert_audit_log") as mock_audit:
            for p in patches:
                p.start()
            try:
                client.post("/api/v1/session/start", json={"fs": 250})
            finally:
                for p in patches:
                    p.stop()

        assert mock_audit.call_args.kwargs["access_log_path"] == expected_path

    # Celery 태스크 audit row에도 access_log_path가 저장되는 테스트
    def test_celery_task_audit_also_stores_access_log_path(self):
        from packages.core.audit.log_helper import task_audit_log

        @task_audit_log(
            action_success="test.task.success",
            action_failure="test.task.failed",
            task_name="test.task",
        )
        def dummy_task(session_id: str):
            return "ok"

        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

        with patch("packages.core.audit.audit_log.insert_audit_log") as mock_audit:
            dummy_task("42")

        assert mock_audit.call_args.kwargs["access_log_path"] == f"access-{today}.log"

    # S3 이관 step audit row에도 access_log_path가 저장되는 테스트
    def test_s3_step_audit_also_stores_access_log_path(self):
        from packages.db.crud.s3_migration import migrate_file_to_s3

        with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as f:
            f.write(CSV_DATA)
            local_path = f.name

        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

        try:
            with patch("packages.core.audit.audit_log.insert_audit_log") as mock_audit, \
                 patch(f"{_S3_MOD}.upload_to_s3"), \
                 patch(f"{_S3_MOD}.delete_local_file"):

                migrate_file_to_s3(
                    local_path=local_path,
                    s3_key="ecg/raw/test.csv",
                    expected_hash=CSV_HASH,
                    workflow_id=str(uuid.uuid4()),
                    session_id=SESSION_ID,
                    target_type="SIGNAL",
                    target_id="1",
                )
        finally:
            Path(local_path).unlink(missing_ok=True)

        for c in mock_audit.call_args_list:
            assert c.kwargs["access_log_path"] == f"access-{today}.log"



class TestSignalTraceability:
    """
    FDA 21 CFR Part 11 추적성 요건:
    - 모든 신호는 session_id + seq_no로 고유 식별 가능
    - 무결성은 SHA-256 hash로 검증 가능
    - 신호 수신 이벤트는 access log에 session_id, seq_no, signal_id 포함
    - Hash 불일치 시 거부 + structlog 기록
    """

    def _send_record(self, client, mock_session_obj, mock_signal, csv_data, seq_no):
        expected_hash = hashlib.sha256(csv_data).hexdigest()
        mock_patient = MagicMock()
        mock_patient.id = PATIENT_ID

        with patch(f"{_SESSION_MOD}.get_session", return_value=mock_session_obj), \
             patch(f"{_SESSION_MOD}.get_patient_by_keycloak_id", return_value=mock_patient), \
             patch(f"{_SESSION_MOD}.get_last_signal", return_value=None), \
             patch(f"{_SESSION_MOD}.update_session"), \
             patch(f"{_SESSION_MOD}.create_signal_with_batch") as mock_create_signal_with_batch, \
             patch(f"{_SESSION_MOD}.get_latest_config") as mock_get_config, \
             patch(f"{_SESSION_MOD}.get_redis_buffer") as mock_rb, \
             patch(f"{_SESSION_MOD}.compute_and_verify_on_upload", return_value=expected_hash):

            mock_batch = MagicMock()
            mock_batch.id = 99
            mock_create_signal_with_batch.return_value = (mock_signal, mock_batch)
            mock_get_config.return_value.redis_signals_max_count = 30
            mock_rb.return_value = MagicMock()
            resp = client.post(
                "/api/v1/session/send",
                data={
                    "session_id": SESSION_ID,
                    "seq_no": seq_no,
                    "start_at": "2026-05-07T12:00:00Z",
                    "duration": 10,
                    "hash": expected_hash,
                },
                files={"file": (f"{seq_no}.csv", csv_data, "text/csv")},
            )

        return resp, expected_hash

    def _make_recording_session(self):
        s = MagicMock()
        s.id = SESSION_ID
        s.patient_id = PATIENT_ID
        s.status = RecordSessionStatusEnum.RECORDING.value
        s.end_at = None
        return s

    # send_record 성공 시 신호가 올바른 SHA-256 해시와 함께 저장되는 테스트
    def test_signal_stored_with_correct_sha256_hash(self, client):
        mock_session_obj = self._make_recording_session()
        mock_signal = MagicMock()
        mock_signal.id = 1

        captured = {}

        def fake_create_signal_with_batch(db, **kwargs):
            captured["hash_value"] = kwargs.get("hash_value")
            mock_batch = MagicMock()
            mock_batch.id = 99
            return mock_signal, mock_batch

        expected_hash = CSV_HASH
        mock_patient = MagicMock()
        mock_patient.id = PATIENT_ID

        with patch(f"{_SESSION_MOD}.get_session", return_value=mock_session_obj), \
             patch(f"{_SESSION_MOD}.get_patient_by_keycloak_id", return_value=mock_patient), \
             patch(f"{_SESSION_MOD}.get_last_signal", return_value=None), \
             patch(f"{_SESSION_MOD}.update_session"), \
             patch(f"{_SESSION_MOD}.create_signal_with_batch", side_effect=fake_create_signal_with_batch), \
             patch(f"{_SESSION_MOD}.get_latest_config") as mock_get_config, \
             patch(f"{_SESSION_MOD}.get_redis_buffer") as mock_rb, \
             patch(f"{_SESSION_MOD}.compute_and_verify_on_upload", return_value=expected_hash):

            mock_get_config.return_value.redis_signals_max_count = 30
            mock_rb.return_value = MagicMock()
            resp = client.post(
                "/api/v1/session/send",
                data={
                    "session_id": SESSION_ID,
                    "seq_no": 0,
                    "start_at": "2026-05-07T12:00:00Z",
                    "duration": 10,
                    "hash": expected_hash,
                },
                files={"file": ("0.csv", CSV_DATA, "text/csv")},
            )

        assert resp.status_code == 200, resp.text
        assert captured.get("hash_value") == expected_hash, \
            "DB에 저장된 hash가 SHA-256(파일 내용)과 불일치"

    # send_record 성공 시 새 sliding batch가 생성되는 테스트
    def test_signal_upload_creates_sliding_batch(self, client):
        mock_session_obj = self._make_recording_session()
        mock_signal = MagicMock()
        mock_signal.id = 11
        mock_batch = MagicMock()
        mock_batch.id = 22
        mock_patient = MagicMock()
        mock_patient.id = PATIENT_ID

        with patch(f"{_SESSION_MOD}.get_session", return_value=mock_session_obj), \
             patch(f"{_SESSION_MOD}.get_patient_by_keycloak_id", return_value=mock_patient), \
             patch(f"{_SESSION_MOD}.get_last_signal", return_value=None), \
             patch(f"{_SESSION_MOD}.update_session"), \
             patch(f"{_SESSION_MOD}.create_signal_with_batch", return_value=(mock_signal, mock_batch)) as mock_create_signal_with_batch, \
             patch(f"{_SESSION_MOD}.get_latest_config") as mock_get_config, \
             patch(f"{_SESSION_MOD}.get_redis_buffer") as mock_rb, \
             patch(f"{_SESSION_MOD}.compute_and_verify_on_upload", return_value=CSV_HASH):

            mock_get_config.return_value.redis_signals_max_count = 30
            mock_rb.return_value = MagicMock()
            resp = client.post(
                "/api/v1/session/send",
                data={
                    "session_id": SESSION_ID,
                    "seq_no": 0,
                    "start_at": "2026-05-07T12:00:00Z",
                    "duration": 10,
                    "hash": CSV_HASH,
                },
                files={"file": ("0.csv", CSV_DATA, "text/csv")},
            )

        assert resp.status_code == 200, resp.text
        mock_create_signal_with_batch.assert_called_once_with(
            ANY,
            session_id=SESSION_ID,
            seq_no=0,
            duration=10,
            batch_duration=300,
            start_at=ANY,
            end_at=ANY,
            file_path=ANY,
            hash_value=CSV_HASH,
            send_at=ANY,
        )

    # send_record 성공 시 structlog에 session_id, seq_no, signal_id가 포함되는 테스트
    def test_signal_upload_access_log_contains_identifiers(self, client):
        mock_session_obj = self._make_recording_session()
        mock_signal = MagicMock()
        mock_signal.id = 7

        with structlog.testing.capture_logs() as logs:
            resp, _ = self._send_record(client, mock_session_obj, mock_signal, CSV_DATA, seq_no=0)

        assert resp.status_code == 200, resp.text

        received = [l for l in logs if l.get("event") == "signal_received"]
        assert len(received) == 1, "signal_received 로그 1건이어야 함"
        assert received[0]["session_id"] == SESSION_ID,    "session_id 없음"
        assert received[0]["seq_no"] == 0,                 "seq_no 없음"
        assert received[0]["signal_id"] == mock_signal.id, "signal_id 없음"

    # 해시 불일치 로그에 session_id, seq_no가 포함되는 테스트
    def test_hash_mismatch_log_contains_signal_context(self, client):
        mock_session_obj = self._make_recording_session()
        mock_patient = MagicMock()
        mock_patient.id = PATIENT_ID

        with structlog.testing.capture_logs() as logs, \
             patch(f"{_SESSION_MOD}.get_session", return_value=mock_session_obj), \
             patch(f"{_SESSION_MOD}.get_patient_by_keycloak_id", return_value=mock_patient), \
             patch(f"{_SESSION_MOD}.get_last_signal", return_value=None), \
             patch(f"{_SESSION_MOD}.update_session"), \
             patch(f"{_SESSION_MOD}.compute_and_verify_on_upload",
                   side_effect=ValueError("Hash mismatch for target")):

            resp = client.post(
                "/api/v1/session/send",
                data={
                    "session_id": SESSION_ID,
                    "seq_no": 2,
                    "start_at": "2026-05-07T12:00:00Z",
                    "duration": 10,
                    "hash": "wrong",
                },
                files={"file": ("2.csv", CSV_DATA, "text/csv")},
            )

        assert resp.status_code == 422
        mismatch = [
            l for l in logs
            if l.get("event") == "validation_failed" and l.get("reason") == "HASH_MISMATCH"
        ]
        assert len(mismatch) == 1
        assert mismatch[0]["session_id"] == SESSION_ID
        assert mismatch[0]["seq_no"] == 2

    # session_id + seq_no 중복 시 422를 반환하는 테스트
    def test_signal_unique_by_session_and_seq_no(self, client, mock_db):
        mock_session_obj = self._make_recording_session()
        mock_existing = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = mock_existing
        mock_patient = MagicMock()
        mock_patient.id = PATIENT_ID

        def _db():
            yield mock_db

        app.dependency_overrides[get_db] = _db

        with patch(f"{_SESSION_MOD}.get_session", return_value=mock_session_obj), \
             patch(f"{_SESSION_MOD}.get_patient_by_keycloak_id", return_value=mock_patient), \
             patch(f"{_SESSION_MOD}.get_last_signal", return_value=None), \
             patch(f"{_SESSION_MOD}.update_session"), \
             patch(f"{_SESSION_MOD}.compute_and_verify_on_upload", return_value=CSV_HASH):

            resp = client.post(
                "/api/v1/session/send",
                data={
                    "session_id": SESSION_ID,
                    "seq_no": 0,
                    "start_at": "2026-05-07T12:00:00Z",
                    "duration": 10,
                    "hash": CSV_HASH,
                },
                files={"file": ("0.csv", CSV_DATA, "text/csv")},
            )

        assert resp.status_code == 422
        assert "Duplicate seq_no" in resp.json()["detail"]

    # S3 이관 audit row에 신호 SHA-256 해시가 기록되는 테스트
    def test_s3_migration_audit_records_signal_hash(self):
        from packages.db.crud.s3_migration import migrate_file_to_s3

        with tempfile.NamedTemporaryFile(suffix=".csv", delete=False) as f:
            f.write(CSV_DATA)
            local_path = f.name

        signal_id = 42
        try:
            with patch("packages.core.audit.audit_log.insert_audit_log") as mock_audit, \
                 patch(f"{_S3_MOD}.upload_to_s3"), \
                 patch(f"{_S3_MOD}.delete_local_file"):

                migrate_file_to_s3(
                    local_path=local_path,
                    s3_key="ecg/raw/42.csv",
                    expected_hash=CSV_HASH,
                    workflow_id=str(uuid.uuid4()),
                    session_id=SESSION_ID,
                    target_type="SIGNAL",
                    target_id=str(signal_id),
                )
        finally:
            Path(local_path).unlink(missing_ok=True)

        hash_verify_row = next(
            c for c in mock_audit.call_args_list
            if c.kwargs.get("action") == "s3.hash_verify.success"
        )
        content = hash_verify_row.kwargs["content"]
        assert "sha256" in content
        assert CSV_HASH.startswith(content["sha256"]), \
            "audit의 sha256이 실제 hash 앞부분과 불일치 → S3 이관 이후 추적 불가"
        assert content["target_id"] == str(signal_id)
        assert content["target_type"] == "SIGNAL"

    # 신호 업로드부터 DB 저장, structlog 기록까지 end-to-end 추적 가능한 테스트
    def test_end_to_end_signal_traceability_scenario(self, client):
        expected_hash = CSV_HASH
        seq_no = 5
        signal_id = 55

        mock_session_obj = self._make_recording_session()
        mock_signal = MagicMock()
        mock_signal.id = signal_id
        mock_patient = MagicMock()
        mock_patient.id = PATIENT_ID

        stored = {}

        def fake_create_with_batch(db, **kwargs):
            stored["hash_value"] = kwargs.get("hash_value")
            stored["seq_no"] = kwargs.get("seq_no")
            mock_batch = MagicMock()
            mock_batch.id = 99
            return mock_signal, mock_batch

        with structlog.testing.capture_logs() as logs, \
             patch(f"{_SESSION_MOD}.get_session", return_value=mock_session_obj), \
             patch(f"{_SESSION_MOD}.get_patient_by_keycloak_id", return_value=mock_patient), \
             patch(f"{_SESSION_MOD}.get_last_signal", return_value=None), \
             patch(f"{_SESSION_MOD}.update_session"), \
             patch(f"{_SESSION_MOD}.create_signal_with_batch", side_effect=fake_create_with_batch), \
             patch(f"{_SESSION_MOD}.get_latest_config") as mock_get_config, \
             patch(f"{_SESSION_MOD}.get_redis_buffer") as mock_rb, \
             patch(f"{_SESSION_MOD}.compute_and_verify_on_upload",
                   return_value=expected_hash):

            mock_get_config.return_value.redis_signals_max_count = 12
            mock_rb.return_value = MagicMock()
            resp = client.post(
                "/api/v1/session/send",
                data={
                    "session_id": SESSION_ID,
                    "seq_no": seq_no,
                    "start_at": "2026-05-07T12:00:00Z",
                    "duration": 10,
                    "hash": expected_hash,
                },
                files={"file": (f"{seq_no}.csv", CSV_DATA, "text/csv")},
            )

        assert resp.status_code == 200, resp.text

        assert stored.get("hash_value") == expected_hash, "DB hash 불일치"

        received = next((l for l in logs if l.get("event") == "signal_received"), None)
        assert received is not None, "signal_received 로그 없음"
        assert received["session_id"] == SESSION_ID
        assert received["seq_no"] == seq_no
        assert received["signal_id"] == signal_id

        recalculated = hashlib.sha256(CSV_DATA).hexdigest()
        assert recalculated == stored["hash_value"], \
            "파일 재계산 hash ≠ DB 저장값 → 추적 불가"
