import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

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

from fast_api.api.v1.endpoints.audit import get_audit_logs
from fast_api.api.v1.endpoints.assignments.patient_assignment import assign_patient
from packages.core.auth_user import AuthUser
from packages.core.audit.log_helper import access_log
from packages.schemas.assignments.patient_assignment import PatientAssignmentRequest


DOCTOR_USER = AuthUser(sub="doctor-keycloak-uuid", username="doctor", email="doctor@example.com", roles=["doctor"], client_id="oceansbio-windows")


# assign_patient 엔드포인트가 공통 access_log 데코레이터를 사용하는 테스트
def test_assignment_create_uses_common_access_log():
    doctor = SimpleNamespace(id=3, name="doctor-name")
    patient = SimpleNamespace(id=12, name="patient-name", doctor_id=None)
    assigned = SimpleNamespace(id=12, name="patient-name")
    assigned_at = datetime(2026, 5, 12, tzinfo=timezone.utc)

    with patch("packages.core.audit.audit_log.insert_audit_log") as mock_audit, patch("fast_api.api.v1.endpoints.assignments.patient_assignment.get_doctor_by_keycloak_id", return_value=doctor), patch("fast_api.api.v1.endpoints.assignments.patient_assignment.get_patient", return_value=patient), patch("fast_api.api.v1.endpoints.assignments.patient_assignment.assign_patient_to_doctor", return_value=(assigned, assigned_at)):
        response = assign_patient(body=PatientAssignmentRequest(patient_id=12), current_user=DOCTOR_USER, db=MagicMock())

    assert response.status == "success"
    assert mock_audit.call_count == 1
    assert mock_audit.call_args.kwargs["task_name"] == "assignment.create"
    assert mock_audit.call_args.kwargs["keycloak_id"] == DOCTOR_USER.sub


# audit 조회 엔드포인트가 공통 access_log 데코레이터를 사용하는 테스트
def test_audit_list_uses_common_access_log():
    query = MagicMock()
    query.filter.return_value = query
    query.order_by.return_value.offset.return_value.limit.return_value.all.return_value = []
    query.count.return_value = 0
    audit_db = MagicMock()
    audit_db.query.return_value = query
    request = SimpleNamespace(client=SimpleNamespace(host="127.0.0.1"))

    with patch("packages.core.audit.audit_log.insert_audit_log") as mock_audit:
        response = get_audit_logs(request=request, keycloak_id=None, session_id=None, task_name=None, service_name=None, result=None, from_dt=None, to_dt=None, skip=0, limit=50, audit_db=audit_db)

    assert response["total"] == 0
    assert mock_audit.call_count == 1
    assert mock_audit.call_args.kwargs["task_name"] == "audit.list"


# Audit DB insert 실패 시 API 응답에 영향 없는 테스트
def test_access_log_does_not_fail_request_when_audit_db_insert_fails():
    @access_log(task_name="test.audit_down")
    def endpoint():
        return {"status": "success"}

    with patch("packages.core.audit.audit_log.insert_audit_log", side_effect=RuntimeError("audit db down")):
        response = endpoint()

    assert response == {"status": "success"}


# access_log가 request 객체를 input에서 제외하는 테스트
def test_access_log_excludes_request_object_from_input():
    class User:
        sub = "user-1"

    @access_log(task_name="test.request")
    def endpoint(request, session_id: int, db=None, current_user=None):
        return {"ok": True}

    with patch("packages.core.audit.audit_log.insert_audit_log") as mock_audit:
        endpoint(request=object(), session_id=123, db=object(), current_user=User())

    content = mock_audit.call_args.kwargs["content"]
    assert "request" not in content["input"]
    assert content["input"]["session_id"] == 123
    assert mock_audit.call_args.kwargs["session_id"] == 123


# success_to_audit=False 설정 시 성공 audit을 건너뛰고 실패 audit만 기록하는 테스트
def test_access_log_can_skip_success_audit_but_keep_failure_audit():
    @access_log(task_name="test.skip_success", success_to_audit=False)
    def success_endpoint():
        return {"ok": True}

    @access_log(task_name="test.skip_success", success_to_audit=False)
    def failure_endpoint():
        raise RuntimeError("boom")

    with patch("packages.core.audit.audit_log.insert_audit_log") as mock_audit:
        assert success_endpoint() == {"ok": True}
    mock_audit.assert_not_called()

    with patch("packages.core.audit.audit_log.insert_audit_log") as mock_audit:
        try:
            failure_endpoint()
        except RuntimeError:
            pass
    mock_audit.assert_called_once()
    assert mock_audit.call_args.kwargs["result"] == "failed"
