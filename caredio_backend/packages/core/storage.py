# packages/core/storage.py

import shutil
from pathlib import Path
from typing import Union, Literal

import structlog

from packages.core.s3_client import get_s3_client
from packages.core.config import settings
from packages.core.exceptions import StorageTypeError, FileNotFoundIntegrityError


log = structlog.get_logger("storage")

StorageType = Literal["LOCAL", "S3"]


def _use_local_s3_storage() -> bool:
    return settings.APP_ENV == "dev"


def _local_s3_path(s3_key: str) -> Path:
    return Path(settings.S3_LOCAL_DIR) / s3_key


# ── 파일 읽기 ─────────────────────────────────────────────────

def read_file_bytes(file_path: str, storage_type: StorageType) -> bytes:
    """storage_type에 따라 파일을 읽어 바이트 반환"""
    if storage_type == "LOCAL":
        return _read_local(file_path)
    elif storage_type == "S3":
        return _read_s3(file_path)
    else:
        log.error("file_read_failed", reason="UNKNOWN_STORAGE_TYPE", storage_type=storage_type)
        raise StorageTypeError(f"Unknown storage_type: {storage_type}")


def _read_local(file_path: str) -> bytes:
    path = Path(file_path)
    if not path.exists():
        log.error("file_read_failed", reason="LOCAL_FILE_NOT_FOUND", file_path=file_path)
        raise FileNotFoundIntegrityError(f"Local file not found: {file_path}")
    try:
        data = path.read_bytes()
    except OSError as ex:
        log.exception("file_read_failed", reason="LOCAL_READ_ERROR", file_path=file_path, error=str(ex))
        raise
    log.info("file_read_success", storage_type="LOCAL", file_path=file_path, size=len(data))
    return data


def _read_s3(s3_key: str) -> bytes:
    """S3에서 파일 읽기"""
    if _use_local_s3_storage():
        path = _local_s3_path(s3_key)
        if not path.exists():
            log.error("file_read_failed", reason="LOCAL_S3_FILE_NOT_FOUND", s3_key=s3_key, file_path=str(path))
            raise FileNotFoundIntegrityError(f"Local S3 file not found: {s3_key}")
        try:
            data = path.read_bytes()
        except OSError as ex:
            log.exception("file_read_failed", reason="LOCAL_S3_READ_ERROR", s3_key=s3_key, file_path=str(path), error=str(ex))
            raise

        log.info("file_read_success", storage_type="S3_LOCAL", s3_key=s3_key, file_path=str(path), size=len(data))
        return data

    s3 = get_s3_client()
    try:
        response = s3.get_object(
            Bucket=settings.S3_BUCKET_NAME,  # 단일 버킷
            Key=s3_key,
        )
        data = response["Body"].read()
    except s3.exceptions.NoSuchKey:
        log.error("file_read_failed", reason="S3_NO_SUCH_KEY", s3_key=s3_key)
        raise FileNotFoundIntegrityError(f"S3 file not found: {s3_key}")
    except Exception as ex:
        log.exception("file_read_failed", reason="S3_READ_ERROR", s3_key=s3_key, error=str(ex))
        raise

    log.info("file_read_success", storage_type="S3", s3_key=s3_key, size=len(data))
    return data


# ── 파일 업로드 ───────────────────────────────────────────────

def upload_to_s3(local_path: str, s3_key: str) -> str:
    """
    로컬 파일을 S3에 업로드

    Args:
        local_path: 업로드할 로컬 파일 경로
        s3_key: S3 키 (prefix 포함, 예: ecg/raw/2026/05/02/123.csv)

    Returns:
        업로드된 S3 키
    """
    local = Path(local_path)
    log.info(
        "s3_upload_prepare",
        bucket=settings.S3_BUCKET_NAME,
        key=s3_key,
        local_path=local_path,
        local_exists=local.exists(),
    )
    if not local.exists():
        log.error(
            "s3_upload_failed",
            reason="LOCAL_FILE_NOT_FOUND",
            bucket=settings.S3_BUCKET_NAME,
            key=s3_key,
            local_path=local_path,
            local_exists=False,
        )
        raise FileNotFoundIntegrityError(f"Local file not found: {local_path}")

    if _use_local_s3_storage():
        target = _local_s3_path(s3_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            shutil.copy2(local, target)
        except OSError as ex:
            log.exception(
                "s3_upload_failed",
                reason="LOCAL_S3_COPY_ERROR",
                key=s3_key,
                local_path=local_path,
                target_path=str(target),
                error=str(ex),
            )
            raise

        log.info(
            "s3_upload_success",
            storage_type="S3_LOCAL",
            key=s3_key,
            local_path=local_path,
            target_path=str(target),
            size=target.stat().st_size,
        )
        return s3_key

    s3 = get_s3_client()

    try:
        log.info(
            "s3_upload_file_call_start",
            bucket=settings.S3_BUCKET_NAME,
            key=s3_key,
            local_path=str(local),
            size=local.stat().st_size,
        )
        s3.upload_file(
            Filename=str(local),
            Bucket=settings.S3_BUCKET_NAME,  # 단일 버킷
            Key=s3_key,
        )
    except Exception as ex:
        log.exception(
            "s3_upload_failed",
            reason="S3_UPLOAD_ERROR",
            bucket=settings.S3_BUCKET_NAME,
            key=s3_key,
            local_path=local_path,
            error=str(ex),
        )
        raise

    log.info(
        "s3_upload_success",
        bucket=settings.S3_BUCKET_NAME,
        key=s3_key,
        local_path=local_path,
        size=local.stat().st_size,
    )
    return s3_key


# ── 파일 삭제 ─────────────────────────────────────────────────

def delete_local_file(file_path: str) -> None:
    """로컬 파일 삭제"""
    path = Path(file_path)
    if not path.exists():
        # 이미 없는 파일 삭제 시도는 정상 동작으로 간주(idempotent)하되 흔적은 남김.
        log.info("local_file_delete_skipped", reason="FILE_NOT_EXIST", file_path=file_path)
        return
    try:
        path.unlink()
    except OSError as ex:
        log.exception("local_file_delete_failed", reason="OS_ERROR", file_path=file_path, error=str(ex))
        raise

    log.info("local_file_deleted", file_path=file_path)


def delete_s3_file(s3_key: str) -> None:
    """Delete a file from S3 or local S3 storage in dev."""
    if _use_local_s3_storage():
        path = _local_s3_path(s3_key)
        if not path.exists():
            log.info("s3_file_delete_skipped", storage_type="S3_LOCAL", reason="FILE_NOT_EXIST", s3_key=s3_key, file_path=str(path))
            return
        try:
            path.unlink()
        except OSError as ex:
            log.exception("s3_file_delete_failed", storage_type="S3_LOCAL", reason="OS_ERROR", s3_key=s3_key, file_path=str(path), error=str(ex))
            raise

        log.info("s3_file_deleted", storage_type="S3_LOCAL", s3_key=s3_key, file_path=str(path))
        return

    """S3 파일 삭제"""
    s3 = get_s3_client()
    try:
        s3.delete_object(
            Bucket=settings.S3_BUCKET_NAME,
            Key=s3_key,
        )
    except Exception as ex:
        log.exception("s3_file_delete_failed", reason="S3_DELETE_ERROR", s3_key=s3_key, error=str(ex))
        raise

    log.info("s3_file_deleted", s3_key=s3_key)
