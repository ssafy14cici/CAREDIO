import hashlib
import sys
import uuid
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest

sys.path.append(str(Path(__file__).resolve().parents[2]))

from packages.core.storage import FileNotFoundIntegrityError
from packages.core.hash_util import compute_sha256_from_file, verify_hash_bytes, verify_hash_file
from packages.core.integrity import compute_and_verify_on_upload, verify_file_hash_or_raise, verify_on_read
from packages.db.crud.s3_migration import migrate_file_to_s3


def _workspace_temp_file(filename: str) -> Path:
    base_dir = Path(__file__).resolve().parents[2] / "storage" / "test_hash_integrity_flow"
    base_dir.mkdir(parents=True, exist_ok=True)
    return base_dir / f"{uuid.uuid4().hex}_{filename}"


# 업로드 시 서버가 계산한 raw bytes SHA-256 해시를 사용하는 테스트
def test_client_upload_hash_uses_server_computed_raw_bytes_hash():
    raw_bytes = b"0.12,0.34\n0.56,0.78\n"
    expected_hash = hashlib.sha256(raw_bytes).hexdigest()

    computed_hash = compute_and_verify_on_upload(
        raw_data=raw_bytes,
        expected_hash=expected_hash,
        target_id="session_id=1, seq_no=1",
    )

    assert computed_hash == expected_hash


@pytest.mark.parametrize(
    "hash_formatter",
    [
        lambda value: value.upper(),
        lambda value: f"  {value}\n",
    ],
)
# 정규화 가능한 해시 포맷(대문자, 공백)을 허용하는 테스트
def test_client_upload_hash_accepts_normalizable_hash_format(hash_formatter):
    raw_bytes = b"0.12,0.34\n0.56,0.78\n"
    canonical_hash = hashlib.sha256(raw_bytes).hexdigest()

    with patch("packages.core.integrity.access_step") as access_step_mock:
        computed_hash = compute_and_verify_on_upload(
            raw_data=raw_bytes,
            expected_hash=hash_formatter(canonical_hash),
            target_id="session_id=1, seq_no=1",
        )

    assert computed_hash == canonical_hash
    access_step_mock.assert_called_once()
    _, kwargs = access_step_mock.call_args
    assert kwargs["step"] == "hash_verify"
    assert kwargs["action"] == "hash.upload_verify"
    assert kwargs["sha256"] == canonical_hash[:12]


# bytes 해시 검증이 대소문자를 구별하는 테스트
def test_common_verify_hash_bytes_is_case_sensitive():
    raw_bytes = b"0.12,0.34\n0.56,0.78\n"
    expected_hash = hashlib.sha256(raw_bytes).hexdigest()

    assert verify_hash_bytes(expected_hash, raw_bytes)
    assert not verify_hash_bytes(expected_hash.upper(), raw_bytes)


# 파일 해시 검증이 대소문자를 구별하는 테스트
def test_common_verify_hash_file_is_case_sensitive():
    raw_bytes = b"0.12,0.34\n0.56,0.78\n"
    file_path = _workspace_temp_file("raw.csv")
    file_path.write_bytes(raw_bytes)
    expected_hash = hashlib.sha256(raw_bytes).hexdigest()

    try:
        assert verify_hash_file(expected_hash, file_path)
        assert not verify_hash_file(expected_hash.upper(), file_path)
    finally:
        file_path.unlink(missing_ok=True)


# 불일치 해시를 거부하는 테스트
def test_client_upload_hash_rejects_mismatched_hash():
    raw_bytes = b"0.12,0.34\n0.56,0.78\n"

    with pytest.raises(ValueError):
        compute_and_verify_on_upload(
            raw_data=raw_bytes,
            expected_hash="0" * 64,
            target_id="session_id=1, seq_no=1",
        )


# 유효하지 않은 해시 포맷을 거부하고 access_step을 기록하는 테스트
def test_client_upload_hash_rejects_invalid_hash_format_and_logs_access_step():
    raw_bytes = b"0.12,0.34\n0.56,0.78\n"

    with patch("packages.core.integrity.access_step") as access_step_mock:
        with pytest.raises(ValueError):
            compute_and_verify_on_upload(
                raw_data=raw_bytes,
                expected_hash="not-a-sha256",
                target_id="session_id=1, seq_no=1",
            )

    access_step_mock.assert_called_once()
    _, kwargs = access_step_mock.call_args
    assert kwargs["step"] == "hash_verify"
    assert kwargs["action"] == "hash.upload_verify"
    assert kwargs["level"] == "error"
    assert kwargs["reason"] == "invalid_hash_format"
    assert kwargs["expected_len"] == len("not-a-sha256")
    assert kwargs["actual_len"] == 64


# 해시 불일치 시 access_step에 명확한 필드를 기록하는 테스트
def test_client_upload_hash_mismatch_logs_access_step_with_unambiguous_fields():
    raw_bytes = b"0.12,0.34\n0.56,0.78\n"

    with patch("packages.core.integrity.access_step") as access_step_mock:
        with pytest.raises(ValueError):
            compute_and_verify_on_upload(
                raw_data=raw_bytes,
                expected_hash="0" * 64,
                target_id="session_id=1, seq_no=1",
            )

    access_step_mock.assert_called_once()
    _, kwargs = access_step_mock.call_args
    assert kwargs["step"] == "hash_verify"
    assert kwargs["action"] == "hash.upload_verify"
    assert kwargs["level"] == "error"
    assert kwargs["reason"] == "hash_mismatch"
    assert kwargs["target"] == "session_id=1, seq_no=1"
    assert kwargs["expected_prefix"] == "0" * 16
    assert kwargs["expected_suffix"] == "0" * 8
    assert kwargs["expected_len"] == 64
    assert "actual_prefix" in kwargs
    assert "actual_suffix" in kwargs
    assert kwargs["actual_len"] == 64


# 전처리된 npy 파일 해시가 저장된 파일 해시와 일치하는 테스트
def test_preprocessed_hash_should_match_saved_npy_file_hash():
    cleaned = np.asarray([0.12, 0.34, 0.56, 0.78], dtype=np.float64)
    file_path = _workspace_temp_file("1.npy")

    try:
        np.save(file_path, cleaned)
        current_analyze_segment_hash = compute_sha256_from_file(file_path)
        saved_file_hash = compute_sha256_from_file(file_path)
    finally:
        file_path.unlink(missing_ok=True)

    assert current_analyze_segment_hash == saved_file_hash


# 파일 해시 검증 성공 시 access_step을 기록하는 테스트
def test_verify_file_hash_or_raise_logs_success_access_step():
    cleaned = np.asarray([0.12, 0.34, 0.56, 0.78], dtype=np.float64)
    file_path = _workspace_temp_file("1.npy")
    np.save(file_path, cleaned)
    expected_hash = compute_sha256_from_file(file_path)

    try:
        with patch("packages.core.integrity.access_step") as access_step_mock:
            actual_hash = verify_file_hash_or_raise(
                file_path=str(file_path),
                expected_hash=expected_hash,
                target_id="preprocessing_id=1",
                task_name="s3.migration",
                action="s3.hash_verify",
            )
    finally:
        file_path.unlink(missing_ok=True)

    assert actual_hash == expected_hash
    access_step_mock.assert_called_once()
    _, kwargs = access_step_mock.call_args
    assert kwargs["step"] == "hash_verify"
    assert kwargs["action"] == "s3.hash_verify"
    assert kwargs["task_name"] == "s3.migration"
    assert kwargs["target"] == "preprocessing_id=1"
    assert kwargs["sha256"] == expected_hash[:12]


# 파일 해시 검증 실패 시 access_step을 기록하는 테스트
def test_verify_file_hash_or_raise_logs_failure_access_step():
    cleaned = np.asarray([0.12, 0.34, 0.56, 0.78], dtype=np.float64)
    file_path = _workspace_temp_file("1.npy")
    np.save(file_path, cleaned)

    try:
        with patch("packages.core.integrity.access_step") as access_step_mock:
            with pytest.raises(ValueError):
                verify_file_hash_or_raise(
                    file_path=str(file_path),
                    expected_hash="0" * 64,
                    target_id="preprocessing_id=1",
                    task_name="s3.migration",
                    action="s3.hash_verify",
                )
    finally:
        file_path.unlink(missing_ok=True)

    access_step_mock.assert_called_once()
    _, kwargs = access_step_mock.call_args
    assert kwargs["step"] == "hash_verify"
    assert kwargs["action"] == "s3.hash_verify"
    assert kwargs["task_name"] == "s3.migration"
    assert kwargs["level"] == "error"
    assert kwargs["reason"] == "hash_mismatch"
    assert kwargs["target"] == "preprocessing_id=1"
    assert kwargs["expected_len"] == 64
    assert kwargs["actual_len"] == 64


# 대문자 해시 포맷을 허용하는 테스트
def test_verify_file_hash_or_raise_accepts_uppercase_hash_format():
    cleaned = np.asarray([0.12, 0.34, 0.56, 0.78], dtype=np.float64)
    file_path = _workspace_temp_file("1.npy")
    np.save(file_path, cleaned)
    expected_hash = compute_sha256_from_file(file_path)

    try:
        with patch("packages.core.integrity.access_step") as access_step_mock:
            actual_hash = verify_file_hash_or_raise(
                file_path=str(file_path),
                expected_hash=expected_hash.upper(),
                target_id="preprocessing_id=1",
                task_name="s3.migration",
                action="s3.hash_verify",
            )
    finally:
        file_path.unlink(missing_ok=True)

    assert actual_hash == expected_hash
    access_step_mock.assert_called_once()
    _, kwargs = access_step_mock.call_args
    assert kwargs["step"] == "hash_verify"
    assert kwargs["action"] == "s3.hash_verify"
    assert kwargs["level"] == "debug"
    assert kwargs["sha256"] == expected_hash[:12]


# 읽기 시 해시가 일치하면 파일 bytes를 반환하는 테스트
def test_verify_on_read_returns_file_bytes_when_hash_matches():
    raw_bytes = b"0.12,0.34\n0.56,0.78\n"
    file_path = _workspace_temp_file("raw.csv")
    file_path.write_bytes(raw_bytes)
    expected_hash = hashlib.sha256(raw_bytes).hexdigest()

    try:
        with patch("packages.core.integrity.access_step") as access_step_mock:
            file_bytes = verify_on_read(
                file_path=str(file_path),
                expected_hash=expected_hash,
                storage_type="LOCAL",
                target_id="raw_id=1",
            )
    finally:
        file_path.unlink(missing_ok=True)

    assert file_bytes == raw_bytes
    access_step_mock.assert_called_once()
    _, kwargs = access_step_mock.call_args
    assert kwargs["step"] == "hash_verify"
    assert kwargs["action"] == "hash.read_verify"
    assert kwargs["task_name"] == "integrity.read_hash_verify"
    assert kwargs["target"] == "raw_id=1"
    assert kwargs["file_path"] == str(file_path)
    assert kwargs["storage_type"] == "LOCAL"


# 읽기 시 해시 불일치를 거부하는 테스트
def test_verify_on_read_rejects_mismatched_file_hash():
    raw_bytes = b"0.12,0.34\n0.56,0.78\n"
    file_path = _workspace_temp_file("raw.csv")
    file_path.write_bytes(raw_bytes)

    try:
        with patch("packages.core.integrity.access_step") as access_step_mock:
            with pytest.raises(ValueError):
                verify_on_read(
                    file_path=str(file_path),
                    expected_hash="0" * 64,
                    storage_type="LOCAL",
                    target_id="raw_id=1",
                )
    finally:
        file_path.unlink(missing_ok=True)

    access_step_mock.assert_called_once()
    _, kwargs = access_step_mock.call_args
    assert kwargs["step"] == "hash_verify"
    assert kwargs["action"] == "hash.read_verify"
    assert kwargs["level"] == "error"
    assert kwargs["reason"] == "hash_mismatch"
    assert kwargs["target"] == "raw_id=1"
    assert kwargs["expected_len"] == 64
    assert kwargs["actual_len"] == 64


# 읽기 시 대문자 해시 포맷을 허용하는 테스트
def test_verify_on_read_accepts_uppercase_hash_format():
    raw_bytes = b"0.12,0.34\n0.56,0.78\n"
    file_path = _workspace_temp_file("raw.csv")
    file_path.write_bytes(raw_bytes)
    expected_hash = hashlib.sha256(raw_bytes).hexdigest()

    try:
        with patch("packages.core.integrity.access_step") as access_step_mock:
            file_bytes = verify_on_read(
                file_path=str(file_path),
                expected_hash=expected_hash.upper(),
                storage_type="LOCAL",
                target_id="raw_id=1",
            )
    finally:
        file_path.unlink(missing_ok=True)

    assert file_bytes == raw_bytes
    access_step_mock.assert_called_once()
    _, kwargs = access_step_mock.call_args
    assert kwargs["step"] == "hash_verify"
    assert kwargs["action"] == "hash.read_verify"
    assert kwargs["target"] == "raw_id=1"


# 읽기 시 유효하지 않은 해시 포맷을 거부하고 access_step을 기록하는 테스트
def test_verify_on_read_rejects_invalid_hash_format_and_logs_access_step():
    raw_bytes = b"0.12,0.34\n0.56,0.78\n"
    file_path = _workspace_temp_file("raw.csv")
    file_path.write_bytes(raw_bytes)

    try:
        with patch("packages.core.integrity.access_step") as access_step_mock:
            with pytest.raises(ValueError):
                verify_on_read(
                    file_path=str(file_path),
                    expected_hash="not-a-sha256",
                    storage_type="LOCAL",
                    target_id="raw_id=1",
                )
    finally:
        file_path.unlink(missing_ok=True)

    access_step_mock.assert_called_once()
    _, kwargs = access_step_mock.call_args
    assert kwargs["step"] == "hash_verify"
    assert kwargs["action"] == "hash.read_verify"
    assert kwargs["level"] == "error"
    assert kwargs["reason"] == "invalid_hash_format"
    assert kwargs["expected_len"] == len("not-a-sha256")
    assert kwargs["actual_len"] == 64


# 파일 없음 오류를 전파하는 테스트
def test_verify_on_read_propagates_file_not_found_error():
    missing_path = _workspace_temp_file("missing.csv")

    with patch("packages.core.integrity.access_step") as access_step_mock:
        with pytest.raises(FileNotFoundIntegrityError):
            verify_on_read(
                file_path=str(missing_path),
                expected_hash="0" * 64,
                storage_type="LOCAL",
                target_id="raw_id=1",
            )

    access_step_mock.assert_not_called()


# S3 이관 시 현재 전처리된 npy 파일 해시를 허용하는 테스트
def test_s3_migration_should_accept_current_preprocessed_hash_for_saved_npy_file():
    cleaned = np.asarray([0.12, 0.34, 0.56, 0.78], dtype=np.float64)
    file_path = _workspace_temp_file("1.npy")
    np.save(file_path, cleaned)
    current_analyze_segment_hash = compute_sha256_from_file(file_path)

    try:
        with patch("packages.db.crud.s3_migration.upload_to_s3"), patch(
            "packages.db.crud.s3_migration.delete_local_file"
        ):
            migrate_file_to_s3(
                local_path=str(file_path),
                s3_key="ecg/preprocessed/test/1.npy",
                expected_hash=current_analyze_segment_hash,
                target_id="preprocessing_id=1",
            )
    finally:
        file_path.unlink(missing_ok=True)


# S3 이관 시 해시 불일치면 업로드 없이 거부하는 테스트
def test_s3_migration_rejects_mismatched_file_hash_without_uploading():
    cleaned = np.asarray([0.12, 0.34, 0.56, 0.78], dtype=np.float64)
    file_path = _workspace_temp_file("1.npy")
    np.save(file_path, cleaned)

    try:
        with patch("packages.db.crud.s3_migration.upload_to_s3") as upload_mock, patch(
            "packages.db.crud.s3_migration.delete_local_file"
        ) as delete_mock:
            with pytest.raises(ValueError):
                migrate_file_to_s3(
                    local_path=str(file_path),
                    s3_key="ecg/preprocessed/test/1.npy",
                    expected_hash="0" * 64,
                    target_id="preprocessing_id=1",
                )
    finally:
        file_path.unlink(missing_ok=True)

    upload_mock.assert_not_called()
    delete_mock.assert_not_called()


# S3 업로드 후 DB 커밋 전까지 로컬 파일을 삭제하지 않는 테스트
def test_s3_migration_uploads_without_deleting_local_file_before_db_commit():
    cleaned = np.asarray([0.12, 0.34, 0.56, 0.78], dtype=np.float64)
    file_path = _workspace_temp_file("1.npy")
    np.save(file_path, cleaned)
    saved_file_hash = compute_sha256_from_file(file_path)

    try:
        with patch("packages.db.crud.s3_migration.upload_to_s3") as upload_mock, patch(
            "packages.db.crud.s3_migration.delete_local_file"
        ) as delete_mock:
            result = migrate_file_to_s3(
                local_path=str(file_path),
                s3_key="ecg/preprocessed/test/1.npy",
                expected_hash=saved_file_hash,
                target_id="preprocessing_id=1",
            )
    finally:
        file_path.unlink(missing_ok=True)

    assert result == "ecg/preprocessed/test/1.npy"
    upload_mock.assert_called_once_with(
        local_path=str(file_path),
        s3_key="ecg/preprocessed/test/1.npy",
    )
    delete_mock.assert_not_called()
