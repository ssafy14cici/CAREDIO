# S3 이관 서비스

import structlog
import shutil
from datetime import datetime, timezone
from pathlib import Path
from sqlalchemy import or_
from sqlalchemy.orm import Session

from packages.core.config import settings
from packages.core.hash_util import compute_sha256_from_file
from packages.core.integrity import verify_file_hash_or_raise
from packages.core.storage import upload_to_s3, delete_local_file
from packages.db.models.recording import Signal, Preprocessing, Batch, RecordSession

log = structlog.get_logger("s3_migration")


CATEGORY_PREFIX = {
    "raw": settings.S3_PREFIX_RAW,
    "preprocessed": settings.S3_PREFIX_PREPROCESSED,
    "merged": settings.S3_PREFIX_MERGED,
}


def _build_s3_key(category: str, session_id: int, filename: str) -> str:
    if category not in CATEGORY_PREFIX:
        raise ValueError(f"Unknown category: {category}")

    prefix = CATEGORY_PREFIX[category].rstrip("/")
    today = datetime.now(timezone.utc)
    date_path = today.strftime("%Y/%m/%d")

    return f"{prefix}/{date_path}/session_{session_id}/{filename}"


def _is_s3_path(file_path: str | None, prefix: str) -> bool:
    return bool(file_path) and file_path.startswith(prefix)


def _is_s3_preprocessed_path(file_path: str | None) -> bool:
    return _is_s3_path(file_path, settings.S3_PREFIX_PREPROCESSED)


def _is_missing_preprocessed_marker(path: Path) -> bool:
    filename = path.name.lower()
    return filename == "no.txt" or (
        filename.startswith("no_preprocessed_file") and path.suffix.lower() == ".txt"
    )


def _delete_session_dir(root_dir: str, session_id: int) -> None:
    root = Path(root_dir).resolve()
    session_dir = (root / str(session_id)).resolve()

    if session_dir == root or root not in session_dir.parents:
        log.error(
            "session_dir_delete_skipped",
            reason="PATH_OUTSIDE_ROOT",
            root_dir=str(root),
            session_dir=str(session_dir),
        )
        return

    if not session_dir.exists():
        log.info("session_dir_delete_skipped", reason="DIR_NOT_EXIST", session_dir=str(session_dir))
        return

    shutil.rmtree(session_dir)
    log.info("session_dir_deleted", session_dir=str(session_dir))


def _cleanup_session_dirs(session_id: int) -> None:
    for root_dir in (
        settings.ECG_SEGMENT_DIR,
        settings.ECG_PREPROCESS_DIR,
        settings.ECG_MERGE_DIR,
    ):
        _delete_session_dir(root_dir, session_id)


def _resolve_existing_path(path_value: str | None) -> Path | None:
    """
    DB에 저장된 경로가 상대경로/절대경로 어느 쪽이든 실제 파일을 찾아본다.
    """
    if not path_value:
        return None

    path = Path(path_value)

    if path.exists():
        return path

    # 상대경로가 실행 위치 문제로 깨지는 경우를 대비
    project_relative = Path.cwd() / path_value
    if project_relative.exists():
        return project_relative

    return None


def _select_preprocessed_local_file(prep: Preprocessing, session_id: int) -> str | None:
    """
    실제 전처리 파일 선택.
    1. DB file_path가 로컬 파일이면 우선 사용
    2. DB file_path가 없거나 잘못되어도 예상 경로를 확인
       settings.ECG_PREPROCESS_DIR/{session_id}/{prep.id}.npy
    3. 실제 파일이 하나라도 있으면 placeholder를 만들지 않는다.
    """
    candidate_paths: list[Path] = []

    if prep.file_path and not _is_s3_preprocessed_path(prep.file_path):
        candidate_paths.append(Path(prep.file_path))

    expected_path = Path(settings.ECG_PREPROCESS_DIR) / str(session_id) / f"{prep.id}.npy"
    candidate_paths.append(expected_path)

    log.info(
        "preprocessed_candidate_paths",
        session_id=session_id,
        preprocessing_id=prep.id,
        db_file_path=prep.file_path,
        expected_path=str(expected_path),
        candidate_paths=[str(path) for path in candidate_paths],
        exists=[path.exists() for path in candidate_paths],
    )

    for path in candidate_paths:
        resolved = _resolve_existing_path(str(path))
        if resolved:
            log.info(
                "preprocessed_existing_file_selected",
                session_id=session_id,
                preprocessing_id=prep.id,
                local_path=str(resolved),
            )
            return str(resolved)

    return None


def migrate_file_to_s3(
    local_path: str,
    s3_key: str,
    expected_hash: str,
    target_id: str = "",
) -> str:
    """
    단일 파일을 S3로 이관.
    업로드 성공 후에만 로컬 파일 삭제.
    """
    log.info(
        "migration_start",
        target=target_id,
        local_path=local_path,
        s3_key=s3_key,
    )

    if not expected_hash:
        raise ValueError(f"expected_hash is empty for {target_id}")

    verify_file_hash_or_raise(
        file_path=local_path,
        expected_hash=expected_hash,
        target_id=target_id,
        task_name="s3.migration",
        action="s3.hash_verify",
    )

    log.info(
        "s3_upload_call_start",
        target=target_id,
        local_path=local_path,
        s3_key=s3_key,
    )

    upload_to_s3(local_path=local_path, s3_key=s3_key)

    log.info(
        "s3_upload_success",
        target=target_id,
        s3_key=s3_key,
    )

    delete_local_file(local_path)

    log.info(
        "migration_complete",
        target=target_id,
        s3_key=s3_key,
    )

    return s3_key


def _create_merged_file(signals: list[Signal], session_id: int) -> tuple[str, str] | tuple[None, None]:
    """
    NFS에 남아있는 raw CSV들을 seq_no 순으로 하나의 merged.csv로 병합.
    raw 파일이 S3로 삭제되기 전에 반드시 호출되어야 한다.
    """
    local_signals = []

    for signal in signals:
        resolved = _resolve_existing_path(signal.file_path)
        if resolved:
            local_signals.append((signal, resolved))

    local_signals = sorted(local_signals, key=lambda item: item[0].seq_no)

    log.info(
        "raw_signal_local_exists_count",
        session_id=session_id,
        count=len(local_signals),
        total=len(signals),
    )

    if not local_signals:
        log.warning("merge_skipped_no_local_files", session_id=session_id)
        return None, None

    merge_dir = Path(settings.ECG_MERGE_DIR) / str(session_id)
    merge_dir.mkdir(parents=True, exist_ok=True)
    merged_path = merge_dir / "merged.csv"

    log.info(
        "merge_start",
        session_id=session_id,
        merged_path=str(merged_path),
        n_segments=len(local_signals),
    )

    with merged_path.open("wb") as out:
        for _, local_path in local_signals:
            out.write(local_path.read_bytes())

    file_hash = compute_sha256_from_file(str(merged_path))

    log.info(
        "merge_complete",
        session_id=session_id,
        n_segments=len(local_signals),
        merged_path=str(merged_path),
        hash=file_hash[:12],
    )

    return str(merged_path), file_hash


def migrate_session_to_s3(db: Session, session_id: int) -> dict:
    """
    세션 종료 후 NFS → S3 전체 이관.
    raw / preprocessed / merged를 이관한다.
    preprocessed 실제 파일이 없을 때만 placeholder를 업로드한다.
    """
    log.info("session_migration_start", session_id=session_id)

    success_count = 0
    failed_count = 0
    failed_items = []

    # 1. raw signal 목록 조회
    # 중요: raw 이관 기준은 BatchSignal이 아니라 Signal.session_id다.
    signals = (
        db.query(Signal)
        .filter(
            Signal.session_id == session_id,
            Signal.file_path.isnot(None),
            Signal.hash.isnot(None),
            Signal.file_path != "",
            ~Signal.file_path.like(f"{settings.S3_PREFIX_RAW}%"),
        )
        .order_by(Signal.seq_no.asc())
        .all()
    )

    log.info(
        "raw_signal_query_count",
        session_id=session_id,
        count=len(signals),
    )

    # 2. raw 삭제 전에 먼저 merged.csv 생성
    merged_local_path, merged_hash = _create_merged_file(signals, session_id)

    # 3. raw 개별 파일 S3 이관
    for signal in signals:
        try:
            local_path = _resolve_existing_path(signal.file_path)
            if not local_path:
                raise FileNotFoundError(f"Raw signal file not found: {signal.file_path}")

            s3_key = _build_s3_key("raw", session_id, local_path.name)

            log.info(
                "raw_upload_candidate",
                session_id=session_id,
                signal_id=signal.id,
                seq_no=signal.seq_no,
                local_path=str(local_path),
                s3_key=s3_key,
            )

            migrate_file_to_s3(
                local_path=str(local_path),
                s3_key=s3_key,
                expected_hash=signal.hash,
                target_id=f"signal_id={signal.id}",
            )

            signal.file_path = s3_key
            db.commit()

            log.info(
                "raw_db_update_complete",
                session_id=session_id,
                signal_id=signal.id,
                s3_key=s3_key,
            )

            success_count += 1

        except Exception as ex:
            db.rollback()
            failed_count += 1
            failed_items.append({"type": "signal", "id": signal.id, "error": str(ex)})
            log.error("signal_migration_failed", signal_id=signal.id, error=str(ex))

    # 4. preprocessed 파일 S3 이관
    # file_path NULL인 row도 placeholder 대상이므로 반드시 포함한다.
    preprocessings = (
        db.query(Preprocessing)
        .join(Batch, Preprocessing.id == Batch.id)
        .filter(
            Batch.session_id == session_id,
            or_(
                Preprocessing.file_path.is_(None),
                Preprocessing.file_path == "",
                ~Preprocessing.file_path.like(f"{settings.S3_PREFIX_PREPROCESSED}%"),
            ),
        )
        .all()
    )

    log.info(
        "preprocessed_query_count",
        session_id=session_id,
        count=len(preprocessings),
    )

    for prep in preprocessings:
        try:
            selected_path = _select_preprocessed_local_file(prep, session_id)
            is_placeholder = selected_path is None

            if is_placeholder:
                log.warning(
                    "preprocessed_file_missing_skip_s3_upload",
                    session_id=session_id,
                    preprocessing_id=prep.id,
                    db_file_path=prep.file_path,
                )
                continue

            else:
                # 실제 전처리 파일이 있으면 절대 placeholder로 대체하지 않는다.
                # DB hash가 비어 있거나 과거 계산 방식이 잘못되었을 수 있으므로
                # 실제 파일 기준 hash를 사용하고 DB도 갱신한다.
                selected_local_path = Path(selected_path)
                if _is_missing_preprocessed_marker(selected_local_path):
                    selected_local_path.unlink(missing_ok=True)
                    log.warning(
                        "preprocessed_missing_marker_deleted_skip_s3_upload",
                        session_id=session_id,
                        preprocessing_id=prep.id,
                        local_path=selected_path,
                    )
                    continue

                expected_hash = compute_sha256_from_file(selected_path)

                log.info(
                    "preprocessed_existing_file_hash_ready",
                    session_id=session_id,
                    preprocessing_id=prep.id,
                    local_path=selected_path,
                    hash=expected_hash[:12],
                    db_hash=(prep.hash[:12] if prep.hash else None),
                )

            s3_key = _build_s3_key("preprocessed", session_id, Path(selected_path).name)

            log.info(
                "preprocessed_upload_candidate",
                session_id=session_id,
                preprocessing_id=prep.id,
                local_path=selected_path,
                s3_key=s3_key,
            )

            migrate_file_to_s3(
                local_path=selected_path,
                s3_key=s3_key,
                expected_hash=expected_hash,
                target_id=f"preprocessing_id={prep.id}",
            )

            prep.file_path = s3_key
            prep.hash = expected_hash
            db.commit()

            log.info(
                "preprocessed_db_update_complete",
                session_id=session_id,
                preprocessing_id=prep.id,
                s3_key=s3_key,
            )

            success_count += 1

        except Exception as ex:
            db.rollback()
            failed_count += 1
            failed_items.append({"type": "preprocessing", "id": prep.id, "error": str(ex)})

            log.error(
                "preprocessing_migration_failed",
                session_id=session_id,
                preprocessing_id=prep.id,
                error=str(ex),
            )

    # 5. merged 파일 S3 이관
    if merged_local_path and merged_hash:
        try:
            s3_key = _build_s3_key("merged", session_id, "merged.csv")

            log.info(
                "merged_upload_candidate",
                session_id=session_id,
                local_path=merged_local_path,
                s3_key=s3_key,
                hash=merged_hash[:12],
            )

            migrate_file_to_s3(
                local_path=merged_local_path,
                s3_key=s3_key,
                expected_hash=merged_hash,
                target_id=f"session_id={session_id}_merged",
            )

            log.info(
                "merged_upload_success_before_db_update",
                session_id=session_id,
                s3_key=s3_key,
            )

            db.query(RecordSession).filter(RecordSession.id == session_id).update(
                {"file_path": s3_key}
            )
            db.commit()

            log.info(
                "merged_db_update_complete",
                session_id=session_id,
                s3_key=s3_key,
            )

            success_count += 1

        except Exception as ex:
            db.rollback()
            failed_count += 1
            failed_items.append({"type": "merged", "id": session_id, "error": str(ex)})
            log.error("merged_migration_failed", session_id=session_id, error=str(ex))

    if failed_count == 0:
        _cleanup_session_dirs(session_id)
    else:
        log.warning(
            "session_dir_cleanup_skipped",
            session_id=session_id,
            reason="MIGRATION_HAS_FAILURES",
            failed_count=failed_count,
        )

    log.info(
        "migration_result_summary",
        session_id=session_id,
        success=success_count,
        failed=failed_count,
        failed_items=failed_items,
    )

    return {
        "session_id": session_id,
        "success_count": success_count,
        "failed_count": failed_count,
        "failed_items": failed_items,
    }
