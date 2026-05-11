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

# ── 프로젝트 경로 / 환경 변수 ─────────────────────────────────────────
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
from packages.db.session import get_db

# ── 상수 ──────────────────────────────────────────────────────────────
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

# session.py에서 import한 이름 기준 패치 경로
_SESSION_MOD = "fast_api.api.v1.endpoints.session"
# s3_migration.py에서 import한 이름 기준 패치 경로
_S3_MOD = "packages.db.crud.s3_migration"


# ── 공용 헬퍼 ────────────────────────────────────────────────────────

def _make_mock_db():
    db = MagicMock()
    db.__enter__ = lambda s: s
    db.__exit__ = MagicMock(return_value=False)
    # default: no duplicate signals (send_record duplicate check returns None)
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
        patch(f"{_SESSION_MOD}.create_session", return_value=mock_session),
        patch(f"{_SESSION_MOD}.update_session", return_value=mock_session),
        patch(f"{_SESSION_MOD}.create_batch", return_value=mock_batch),
        patch(f"{_SESSION_MOD}.create_preprocessing"),
    ]


# ═══════════════════════════════════════════════════════════════════════
# [1] 정상 요청 audit 1건 기록 확인
# ═══════════════════════════════════════════════════════════════════════

class TestNormalRequestAudit:
    """정상 요청 시 Audit DB에 정확히 1건 INSERT 확인."""

    def test_session_start_creates_exactly_one_audit_row(self, client):
        """POST /session/start 성공 → insert_audit_log 정확히 1번 호출."""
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

    def test_session_start_audit_action_is_success(self, client):
        """session.start.success action + task_name + service_name 기록."""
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

    def test_session_finish_audit_action_is_success(self, client):
        """POST /session/finish 성공 → session.finish.success 기록."""
        mock_session = MagicMock()
        mock_session.id = SESSION_ID
        mock_session.patient_id = PATIENT_ID
        mock_session.status = "RECORDING"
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


# ═══════════════════════════════════════════════════════════════════════
# [2] 에러/예외 audit 기록 확인
# ═══════════════════════════════════════════════════════════════════════

class TestErrorAudit:
    """에러 발생 시 action=*.failed + content.exception 기록 확인."""

    def test_session_start_error_creates_failed_audit_row(self, client):
        """create_session이 HTTPException(500) → session.start.failed audit 생성."""
        err = HTTPException(status_code=500, detail="DB error for test")
        mock_patient = MagicMock()
        mock_patient.id = PATIENT_ID

        with patch("packages.core.audit.audit_log.insert_audit_log") as mock_audit, \
             patch(f"{_SESSION_MOD}.get_patient_by_keycloak_id", return_value=mock_patient), \
             patch(f"{_SESSION_MOD}.create_session", side_effect=err):

            resp = client.post("/api/v1/session/start", json={"fs": 250})

        assert resp.status_code == 500
        assert mock_audit.call_count == 1
        kwargs = mock_audit.call_args.kwargs
        assert kwargs["action"] == "session.start.failed"
        assert "exception" in kwargs["content"]

    def test_failed_audit_content_is_flat(self, client):
        """실패 audit row content는 nested input/output 없는 flat 구조."""
        err = HTTPException(status_code=500, detail="flat test error")
        mock_patient = MagicMock()
        mock_patient.id = PATIENT_ID

        with patch("packages.core.audit.audit_log.insert_audit_log") as mock_audit, \
             patch(f"{_SESSION_MOD}.get_patient_by_keycloak_id", return_value=mock_patient), \
             patch(f"{_SESSION_MOD}.create_session", side_effect=err):

            client.post("/api/v1/session/start", json={"fs": 250})

        content = mock_audit.call_args.kwargs["content"]
        assert "input" not in content,   "content에 nested 'input' 키가 있으면 안 됨"
        assert "output" not in content,  "content에 nested 'output' 키가 있으면 안 됨"
        assert "exception" in content,   "exception이 top-level에 있어야 함"
        assert "time_diff_ms" in content, "time_diff_ms가 top-level에 있어야 함"

    def test_failed_audit_keycloak_id_preserved(self, client):
        """실패 시에도 keycloak_id는 로그인한 사용자 sub로 기록."""
        err = HTTPException(status_code=500, detail="any error")
        mock_patient = MagicMock()
        mock_patient.id = PATIENT_ID

        with patch("packages.core.audit.audit_log.insert_audit_log") as mock_audit, \
             patch(f"{_SESSION_MOD}.get_patient_by_keycloak_id", return_value=mock_patient), \
             patch(f"{_SESSION_MOD}.create_session", side_effect=err):

            client.post("/api/v1/session/start", json={"fs": 250})

        assert mock_audit.call_args.kwargs["keycloak_id"] == PATIENT.sub


# ═══════════════════════════════════════════════════════════════════════
# [3] Hash mismatch audit 기록 확인 (S3 migration step audit)
# ═══════════════════════════════════════════════════════════════════════

class TestHashMismatchAudit:
    """S3 이관 중 hash 불일치 → HASH_VERIFY failed audit row 확인."""

    def test_hash_mismatch_creates_hash_verify_failed_row(self):
        """hash 불일치 → action=s3.hash_verify.failed 1건."""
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

    def test_hash_mismatch_workflow_id_matches(self):
        """HASH_VERIFY failed row의 task_id = 전달한 workflow_id."""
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

    def test_successful_migration_creates_three_step_rows(self):
        """정상 이관 시 3 step (HASH_VERIFY, S3_UPLOAD, LOCAL_DELETE) audit 기록.

        DB_UPDATE 단계는 migrate_session_to_s3 호출자가 db.commit() 후 별도 기록.
        """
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

    def test_all_steps_share_same_workflow_id(self):
        """정상 이관 시 모든 step이 동일 workflow_id(task_id) 공유."""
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

    def test_s3_upload_failure_creates_upload_failed_row(self):
        """S3 업로드 실패 → s3.upload.failed + reason 기록."""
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

    def test_step_content_structure_is_flat(self):
        """step audit row의 content는 flat (nested 없음): step, target_type, target_id, elapsed_ms."""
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
            # nested 구조 없어야 함
            for v in content.values():
                assert not isinstance(v, dict), f"중첩 dict 발견: {content}"


# ═══════════════════════════════════════════════════════════════════════
# [4] seq_no 중복 structlog 기록 확인
# ═══════════════════════════════════════════════════════════════════════

class TestSeqNoDuplicateLog:
    """seq_no 중복 수신 시 validation_failed / DUPLICATE_SEQ_NO structlog 기록.

    /session/send는 @access_log 없음(flooding 방지).
    structlog 파일 로그로 session_id + seq_no 추적 가능.
    """

    def test_duplicate_seq_no_logs_validation_failed(self, client):
        """중복 seq_no → structlog validation_failed + DUPLICATE_SEQ_NO."""
        mock_session_obj = MagicMock()
        mock_session_obj.id = SESSION_ID
        mock_session_obj.patient_id = PATIENT_ID
        mock_session_obj.status = "RECORDING"
        mock_session_obj.end_at = None
        mock_patient = MagicMock()
        mock_patient.id = PATIENT_ID

        mock_existing_signal = MagicMock()
        mock_existing_signal.id = 99

        # Signal 중복 쿼리가 기존 신호를 반환하도록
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

    def test_duplicate_seq_no_does_not_create_audit_db_row(self, client):
        """중복 seq_no는 audit DB에는 저장되지 않음 (send_record에 @access_log 없음)."""
        mock_session_obj = MagicMock()
        mock_session_obj.id = SESSION_ID
        mock_session_obj.status = "RECORDING"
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


# ═══════════════════════════════════════════════════════════════════════
# [5] LOST/DROPPED 상태 변경 로그 확인
# ═══════════════════════════════════════════════════════════════════════

class TestLostDroppedLog:
    """check_new_signals의 LOST/DROPPED 이벤트 structlog 기록 확인."""

    def test_signal_lost_event_logged(self):
        """_handle_lost 호출 시 signal_lost 로그 + dropped_signal_ids 포함."""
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

    def test_signal_dropped_calls_bulk_update(self):
        """_handle_lost는 window의 기존 신호 ID 전체를 DROPPED으로 업데이트."""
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

    def test_signal_delayed_event_logged(self):
        """_handle_delayed 호출 시 signal_delayed 로그: session_id + signal_id + seq_no."""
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


# ═══════════════════════════════════════════════════════════════════════
# [6] Auto-Recovery 시작 로그 확인 (gap 감지)
# ═══════════════════════════════════════════════════════════════════════

class TestAutoRecoveryStart:
    """순서 불일치(gap) 감지 시 seq_gap_detected 로그 확인."""

    def test_gap_detection_logs_seq_gap_detected(self):
        """seq_no 불연속 수신 → seq_gap_detected: session_id, expected, got."""
        from worker.tasks.check_new_signals import _process_session

        config = MagicMock()
        config.redis_signals_max_count = 30

        # last_seq=3 상태에서 seq_no=5 도착 → expected=4, got=5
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

    def test_gap_wait_logged_each_tick(self):
        """gap 대기 중(아직 타임아웃 전) gap_waiting 로그 기록."""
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


# ═══════════════════════════════════════════════════════════════════════
# [7] Auto-Recovery 완료 로그 확인 (gap 복구)
# ═══════════════════════════════════════════════════════════════════════

class TestAutoRecoveryComplete:
    """기다리던 신호 도착 시 gap 해소 + 정상 처리 확인."""

    def test_gap_resolved_no_waiting_log(self):
        """기다리던 seq_no 도착 → gap_waiting 없고 segment_to_window 기록."""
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

    def test_gap_timeout_triggers_signal_lost(self):
        """gap 타임아웃(2초 초과) → signal_lost 처리."""
        import time
        from worker.tasks.check_new_signals import _process_session, GAP_TIMEOUT_SEC

        config = MagicMock()
        config.redis_signals_max_count = 30

        # wait_since를 충분히 과거로 설정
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


# ═══════════════════════════════════════════════════════════════════════
# [8] access log 일자별 파일 저장 확인
# ═══════════════════════════════════════════════════════════════════════

class TestAccessLogFile:
    """access log가 access-YYYY-MM-DD.log 형식으로 일자별 파일에 저장됨."""

    def test_log_filename_format(self):
        """get_today_log_filename() → 'access-YYYY-MM-DD.log' 형식."""
        filename = get_today_log_filename()
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        assert filename == f"access-{today}.log"

    def test_log_filename_changes_by_utc_date(self):
        """파일명의 날짜가 UTC 기준임을 확인 (strftime 호출 결과와 일치)."""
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

    def test_access_log_file_created_in_log_dir(self):
        """configure_logging() 후 지정 디렉터리에 오늘 날짜 파일 생성."""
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

    def test_access_log_content_is_valid_json_per_line(self):
        """로그 파일의 각 줄이 유효한 JSON (LOG_FORMAT=json 기준)."""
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


# ═══════════════════════════════════════════════════════════════════════
# [9] access log 필수 필드 확인
# ═══════════════════════════════════════════════════════════════════════

class TestAccessLogRequiredFields:
    """access log entry에 필수 필드 포함 확인."""

    def test_success_log_has_all_required_fields(self, client):
        """session.start.success 로그: keycloak_id, task_id, task_name, event, input, time_diff_ms."""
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

    def test_keycloak_id_matches_logged_in_user(self, client):
        """access log의 keycloak_id == 로그인 사용자의 Keycloak sub."""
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

    def test_task_id_is_uuid_format(self, client):
        """access log의 task_id가 UUID 형식."""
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


# ═══════════════════════════════════════════════════════════════════════
# [10] audit.access_log_path 저장 확인
# ═══════════════════════════════════════════════════════════════════════

class TestAuditAccessLogPath:
    """Audit DB row의 access_log_path가 오늘 날짜 파일명으로 저장됨."""

    def test_audit_row_has_today_access_log_path(self, client):
        """insert_audit_log 호출 시 access_log_path = 'access-YYYY-MM-DD.log'."""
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

    def test_celery_task_audit_also_stores_access_log_path(self):
        """task_audit_log 데코레이터 audit row에도 access_log_path 저장."""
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

    def test_s3_step_audit_also_stores_access_log_path(self):
        """S3 migration step audit row에도 access_log_path 저장."""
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


# ═══════════════════════════════════════════════════════════════════════
# [11] signal.hash + seq_no 기반 개별 신호 추적 가능 여부 확인
# ═══════════════════════════════════════════════════════════════════════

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
        s.status = "RECORDING"
        s.end_at = None
        return s

    def test_signal_stored_with_correct_sha256_hash(self, client):
        """send_record 성공 시 create_signal이 올바른 SHA-256 hash로 호출됨."""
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

    def test_signal_upload_creates_sliding_batch(self, client):
        """send_record success creates a new batch candidate for the incoming signal."""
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

    def test_signal_upload_access_log_contains_identifiers(self, client):
        """send_record 성공 시 structlog에 session_id, seq_no, signal_id 포함."""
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

    def test_hash_mismatch_log_contains_signal_context(self, client):
        """hash 불일치 시 validation_failed에 session_id + seq_no 포함."""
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

    def test_signal_unique_by_session_and_seq_no(self, client, mock_db):
        """session_id + seq_no 중복 → 422 (고유성 보장)."""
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

    def test_s3_migration_audit_records_signal_hash(self):
        """S3 이관 audit row에 신호 hash(sha256 앞 16자리) 기록 → 추적 가능."""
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

    def test_end_to_end_signal_traceability_scenario(self, client):
        """
        전체 추적 시나리오:
          1. 신호 업로드 → create_signal(hash_value=SHA256(file)) 호출됨
          2. structlog signal_received에 session_id + seq_no + signal_id 기록
          3. hash 재계산으로 무결성 재확인 가능
        """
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

        # [1] 업로드 성공
        assert resp.status_code == 200, resp.text

        # [2] DB에 올바른 hash 저장
        assert stored.get("hash_value") == expected_hash, "DB hash 불일치"

        # [3] structlog에 식별자 포함
        received = next((l for l in logs if l.get("event") == "signal_received"), None)
        assert received is not None, "signal_received 로그 없음"
        assert received["session_id"] == SESSION_ID
        assert received["seq_no"] == seq_no
        assert received["signal_id"] == signal_id

        # [4] hash 재계산 일치 확인 (파일 내용 → SHA256 → DB값과 동일)
        recalculated = hashlib.sha256(CSV_DATA).hexdigest()
        assert recalculated == stored["hash_value"], \
            "파일 재계산 hash ≠ DB 저장값 → 추적 불가"
