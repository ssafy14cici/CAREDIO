from packages.core.audit.log_helper import access_step
from packages.core.hash_util import compute_sha256_from_bytes, compute_sha256_from_file
from packages.core.storage import StorageType, read_file_bytes


def _is_sha256_hex(value: str) -> bool:
    """값이 64자리 소문자 SHA-256 hex 문자열인지 확인합니다."""
    return len(value) == 64 and all(char in "0123456789abcdef" for char in value)


def _normalize_sha256_hex(value: str) -> str:
    return value.strip().lower()


def _hash_log_fields(expected_hash: str, actual_hash: str) -> dict:
    """전체 해시를 남기지 않고 로그용 해시 요약 필드를 만듭니다."""
    return {
        "expected_prefix": expected_hash[:16],
        "expected_suffix": expected_hash[-8:],
        "expected_len": len(expected_hash),
        "actual_prefix": actual_hash[:16],
        "actual_suffix": actual_hash[-8:],
        "actual_len": len(actual_hash),
    }


def _hash_mismatch_error(target_id: str, expected_hash: str, actual_hash: str) -> ValueError:
    """두 SHA-256 해시가 일치하지 않을 때 사용할 ValueError를 만듭니다."""
    return ValueError(
        f"Hash mismatch for {target_id}: "
        f"expected={expected_hash[:16]}...{expected_hash[-8:]}, "
        f"actual={actual_hash[:16]}...{actual_hash[-8:]}"
    )


def compute_and_verify_on_upload(
    raw_data: bytes,
    expected_hash: str,
    target_id: str = "",
) -> str:
    computed_hash = compute_sha256_from_bytes(raw_data)
    expected_hash = _normalize_sha256_hex(expected_hash)

    if not _is_sha256_hex(expected_hash):
        access_step(
            "hash_invalid_on_upload",
            step="hash_verify",
            action="hash.upload_verify",
            task_name="integrity.upload_hash_verify",
            level="error",
            target=target_id,
            reason="invalid_hash_format",
            expected_len=len(expected_hash),
            actual_len=len(computed_hash),
        )
        raise ValueError(f"Invalid SHA-256 hash for {target_id}")

    if computed_hash != expected_hash:
        access_step(
            "hash_mismatch_on_upload",
            step="hash_verify",
            action="hash.upload_verify",
            task_name="integrity.upload_hash_verify",
            level="error",
            target=target_id,
            reason="hash_mismatch",
            **_hash_log_fields(expected_hash, computed_hash),
        )
        raise _hash_mismatch_error(target_id, expected_hash, computed_hash)

    access_step(
        "hash_verified_on_upload",
        step="hash_verify",
        action="hash.upload_verify",
        task_name="integrity.upload_hash_verify",
        target=target_id,
        sha256=computed_hash[:12],
    )
    return computed_hash


def verify_on_read(
    file_path: str,
    expected_hash: str,
    storage_type: StorageType = "LOCAL",
    target_id: str = "",
) -> bytes:
    file_bytes = read_file_bytes(file_path, storage_type)
    expected_hash = _normalize_sha256_hex(expected_hash)

    if not _is_sha256_hex(expected_hash):
        actual_hash = compute_sha256_from_bytes(file_bytes)
        access_step(
            "hash_invalid_on_read",
            step="hash_verify",
            action="hash.read_verify",
            task_name="integrity.read_hash_verify",
            level="error",
            target=target_id,
            file_path=file_path,
            storage_type=storage_type,
            reason="invalid_hash_format",
            expected_len=len(expected_hash),
            actual_len=len(actual_hash),
        )
        raise ValueError(f"Invalid SHA-256 hash for {target_id}")

    actual_hash = compute_sha256_from_bytes(file_bytes)
    if actual_hash != expected_hash:
        access_step(
            "hash_mismatch_on_read",
            step="hash_verify",
            action="hash.read_verify",
            task_name="integrity.read_hash_verify",
            level="error",
            target=target_id,
            file_path=file_path,
            storage_type=storage_type,
            reason="hash_mismatch",
            **_hash_log_fields(expected_hash, actual_hash),
        )
        raise _hash_mismatch_error(target_id, expected_hash, actual_hash)

    access_step(
        "hash_verified_on_read",
        step="hash_verify",
        action="hash.read_verify",
        task_name="integrity.read_hash_verify",
        target=target_id,
        file_path=file_path,
        storage_type=storage_type,
    )
    return file_bytes


def verify_file_hash_or_raise(
    file_path: str,
    expected_hash: str,
    target_id: str = "",
    task_name: str = "integrity.file_hash_verify",
    action: str = "hash.verify",
) -> str:
    actual_hash = compute_sha256_from_file(file_path)
    expected_hash = _normalize_sha256_hex(expected_hash)

    if not _is_sha256_hex(expected_hash):
        access_step(
            "hash_verify_failed",
            step="hash_verify",
            action=action,
            task_name=task_name,
            level="error",
            target=target_id,
            file_path=file_path,
            reason="invalid_hash_format",
            expected_len=len(expected_hash),
            actual_len=len(actual_hash),
        )
        raise ValueError(f"Invalid SHA-256 hash for {target_id}")

    if actual_hash != expected_hash:
        access_step(
            "hash_verify_failed",
            step="hash_verify",
            action=action,
            task_name=task_name,
            level="error",
            target=target_id,
            file_path=file_path,
            reason="hash_mismatch",
            **_hash_log_fields(expected_hash, actual_hash),
        )
        raise _hash_mismatch_error(target_id, expected_hash, actual_hash)

    access_step(
        "hash_verify_success",
        step="hash_verify",
        action=action,
        task_name=task_name,
        level="debug",
        target=target_id,
        file_path=file_path,
        sha256=actual_hash[:12],
    )
    return actual_hash
