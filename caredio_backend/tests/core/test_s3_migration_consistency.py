import os
import sys
from datetime import datetime, timezone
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

from packages.core.hash_util import compute_sha256_from_file
from packages.db.crud import s3_migration


# S3 key가 이관 시각이 아닌 세션 시작 시각 기준으로 생성되는 테스트
def test_build_s3_key_uses_session_time_not_migration_time():
    key = s3_migration._build_s3_key("raw", 86, "97.csv", datetime(2026, 5, 11, 23, 30, tzinfo=timezone.utc))

    assert key.endswith("/2026/05/11/session_86/97.csv")


# merged 파일이 모든 raw CSV를 seq_no 순서대로 합치는 테스트
def test_create_merged_file_matches_all_raw_csvs_in_seq_order(tmp_path, monkeypatch):
    segment_dir = tmp_path / "segments" / "86"
    segment_dir.mkdir(parents=True)
    raw_98 = segment_dir / "98.csv"
    raw_96 = segment_dir / "96.csv"
    raw_97 = segment_dir / "97.csv"
    raw_98.write_bytes(b"raw-98\n")
    raw_96.write_bytes(b"raw-96\n")
    raw_97.write_bytes(b"raw-97\n")
    monkeypatch.setattr(s3_migration.settings, "ECG_MERGE_DIR", str(tmp_path / "merge"))

    signals = [
        SimpleNamespace(seq_no=98, file_path=str(raw_98)),
        SimpleNamespace(seq_no=96, file_path=str(raw_96)),
        SimpleNamespace(seq_no=97, file_path=str(raw_97)),
    ]

    merged_path, merged_hash = s3_migration._create_merged_file(signals, session_id=86)

    expected_bytes = raw_96.read_bytes() + raw_97.read_bytes() + raw_98.read_bytes()
    assert Path(merged_path).read_bytes() == expected_bytes
    assert merged_hash == compute_sha256_from_file(merged_path)


# S3 업로드 후 DB 커밋 전까지 로컬 파일을 유지하는 테스트
def test_migrate_file_to_s3_keeps_local_file_until_db_update_can_commit(tmp_path):
    local_file = tmp_path / "97.csv"
    local_file.write_text("raw-signal\n", encoding="utf-8")
    expected_hash = compute_sha256_from_file(str(local_file))

    with patch("packages.db.crud.s3_migration.upload_to_s3") as upload_mock, patch("packages.db.crud.s3_migration.delete_local_file") as delete_mock:
        result = s3_migration.migrate_file_to_s3(local_path=str(local_file), s3_key="ecg/raw/test/session_86/97.csv", expected_hash=expected_hash, target_id="signal_id=3929")

    assert result == "ecg/raw/test/session_86/97.csv"
    upload_mock.assert_called_once()
    delete_mock.assert_not_called()


# 일부 signal이 이미 S3에 이관된 경우 merged 파일을 생성하지 않는 테스트
def test_create_merged_file_rejects_partial_local_signal_set(tmp_path, monkeypatch):
    segment_file = tmp_path / "96.csv"
    segment_file.write_text("local-raw\n", encoding="utf-8")
    monkeypatch.setattr(s3_migration.settings, "ECG_MERGE_DIR", str(tmp_path / "merge"))

    local_signal = SimpleNamespace(seq_no=96, file_path=str(segment_file))
    already_migrated_signal = SimpleNamespace(seq_no=97, file_path="ecg/raw/2026/05/11/session_86/97.csv")

    merged_path, merged_hash = s3_migration._create_merged_file([local_signal, already_migrated_signal], session_id=86)

    assert merged_path is None
    assert merged_hash is None
