from datetime import datetime, timezone
import os
import sys
from pathlib import Path
from types import SimpleNamespace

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

from fast_api.api.v1.endpoints.result import _build_session_result_data


class QueryStub:
    def __init__(self, rows):
        self.rows = rows

    def join(self, *args, **kwargs):
        return self

    def outerjoin(self, *args, **kwargs):
        return self

    def filter(self, *args, **kwargs):
        return self

    def order_by(self, *args, **kwargs):
        return self

    def all(self):
        return self.rows


class DbStub:
    def __init__(self, rows):
        self.rows = rows

    def query(self, *args):
        return QueryStub(self.rows)


# feature payload가 None일 때 500 오류 없이 처리하는 테스트
def test_result_detail_handles_empty_feature_payload_without_500():
    session = SimpleNamespace(id=48, patient_id=2, start_at=datetime.now(timezone.utc), end_at=None, status="COMPLETED")
    feature = SimpleNamespace(id=1, features=None)
    preprocessing = SimpleNamespace(measured_at=datetime.now(timezone.utc))

    data = _build_session_result_data(DbStub([(feature, preprocessing)]), session)

    assert data["features"] == [{"measured_at": data["features"][0]["measured_at"]}]


# preprocessing row가 없어도 feature 데이터를 유지하는 테스트
def test_result_detail_keeps_feature_when_preprocessing_row_is_missing():
    session = SimpleNamespace(id=48, patient_id=2, start_at=datetime.now(timezone.utc), end_at=None, status="COMPLETED")
    feature = SimpleNamespace(id=1, features={"mean_hr": 72.5})

    data = _build_session_result_data(DbStub([(feature, None)]), session)

    assert data["features"] == [{"measured_at": None, "mean_hr": 72.5}]
