from datetime import datetime, timezone
import os
from unittest.mock import MagicMock

import pytest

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
os.environ.setdefault(
    "KEYCLOAK_JWKS_URL",
    "http://127.0.0.1:8080/realms/oceansbio/protocol/openid-connect/certs",
)

from packages.db.crud.caredio import create_signal_with_batch
from packages.db.models.recording import Batch, Signal


def test_create_signal_with_batch_uses_single_commit():
    db = MagicMock()

    signal, batch = create_signal_with_batch(
        db,
        session_id=42,
        seq_no=0,
        duration=10,
        batch_duration=120,
        start_at=datetime(2026, 5, 7, 12, 0, tzinfo=timezone.utc),
        end_at=datetime(2026, 5, 7, 12, 0, 10, tzinfo=timezone.utc),
        file_path="storage/42/0.csv",
        hash_value="abc123",
        send_at=datetime(2026, 5, 7, 12, 0, 1, tzinfo=timezone.utc),
    )

    assert isinstance(signal, Signal)
    assert isinstance(batch, Batch)
    assert db.add.call_count == 2
    db.commit.assert_called_once()
    assert db.rollback.call_count == 0


def test_create_signal_with_batch_rolls_back_on_commit_failure():
    db = MagicMock()
    db.commit.side_effect = RuntimeError("commit failed")

    with pytest.raises(RuntimeError, match="commit failed"):
        create_signal_with_batch(
            db,
            session_id=42,
            seq_no=0,
            duration=10,
            batch_duration=120,
        )

    db.rollback.assert_called_once()
