import os
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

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

from packages.core.auth_audit import AUTH_FAILED, record_auth_audit_event


# 인증 실패 audit content가 FastAPI 공통 형식을 따르는 테스트
def test_auth_audit_content_uses_common_fastapi_shape():
    request = SimpleNamespace(method="GET", url=SimpleNamespace(path="/api/v1/auth/me"), headers={"user-agent": "pytest", "X-Request-ID": "request-1"}, client=SimpleNamespace(host="127.0.0.1"), state=SimpleNamespace(request_id="request-1"))

    with patch("packages.core.auth_audit.insert_audit_log") as mock_insert:
        record_auth_audit_event(action=AUTH_FAILED, code="TOKEN_EXPIRED", message="Token has expired", request=request, token_claims={"sub": "user-1", "azp": "client-1", "exp": 123})

    content = mock_insert.call_args.kwargs["content"]
    assert content["method"] == "GET"
    assert content["path"] == "/api/v1/auth/me"
    assert content["output"] is None
    assert content["http_status"] == 401
    assert content["exception"] == {"type": "HTTPException", "reason": "token_expired", "message": "Token has expired"}
    assert content["input"]["code"] == "token_expired"
    assert content["input"]["token_exp"] == 123
