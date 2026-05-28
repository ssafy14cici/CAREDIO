# worker/tasks/auto_recovery.py
#
# Worker 재시작 시 Redis에서 소실된 미처리 신호를 DB 기반으로 복원한다.
# Celery worker_ready 시그널에 연결되어 worker 기동 시 1회 실행된다.

import pickle
import numpy as np
from datetime import datetime, timezone
from pathlib import Path
from celery.signals import worker_ready

from worker.celery_app import celery_app
from worker.pipeline.buffer import push_segment
from worker.pipeline.signal import push_to_window
from worker.pipeline.feature import push_feature
from worker.task_common import redis_buffer, redis_signal, redis_feature
from packages.core.audit.log_helper import celery_step
from packages.core.config import settings
from packages.core.datetime_utils import utc_isoformat
from packages.db.session import SessionLocal
from packages.db.models.recording import Batch, RecordSession, RecordSessionStatusEnum, Signal
from packages.db.models.analysis import Feature

ACTIVE_STATUSES = {
    RecordSessionStatusEnum.RECORDING.value,
    RecordSessionStatusEnum.TIMEOUT.value,
    RecordSessionStatusEnum.TIMEOUT_PROCESSING.value,
}
COMPLETING_STATUSES = {
    RecordSessionStatusEnum.COMPLETING.value,
    RecordSessionStatusEnum.COMPLETING_WITH_TIMEOUT.value,
    RecordSessionStatusEnum.SUPERSEDING.value,
}
STUCK_STATUSES = {
    RecordSessionStatusEnum.COMPLETED.value,
    RecordSessionStatusEnum.COMPLETED_WITH_GAP.value,
    RecordSessionStatusEnum.COMPLETED_WITH_TIMEOUT.value,
    RecordSessionStatusEnum.TERMINATED_BY_TIMEOUT.value,
    RecordSessionStatusEnum.COMPLETED_AS_SUPERSEDED.value,
}
RECOVERY_STATUSES   = ACTIVE_STATUSES | COMPLETING_STATUSES
TASK_NAME = "celery.auto_recovery"


def _signal_seen_at(signal: Signal):
    return signal.received_at or signal.send_at


@worker_ready.connect
def on_worker_ready(sender, **kwargs):
    celery_step("worker_recovery_start", task_name=TASK_NAME)
    redis_buffer.flushdb()
    redis_signal.flushdb()
    redis_feature.flushdb()
    db = SessionLocal()
    try:
        sessions = (
            db.query(RecordSession)
            .filter(RecordSession.status.in_(RECOVERY_STATUSES))
            .all()
        )
        for session in sessions:
            _recover_session(db, session)

        _recover_stuck_migrations(db)

        celery_step("worker_recovery_done", task_name=TASK_NAME, session_count=len(sessions))
    finally:
        db.close()


def _recover_session(db, session) -> None:
    sid = str(session.id)

    # LOST placeholder를 제외한 실수신 신호 (id 순 = 생성 순)
    non_lost_signals = (
        db.query(Signal)
        .filter(Signal.session_id == session.id, Signal.status != "LOST")
        .order_by(Signal.id)
        .all()
    )

    signal_batches = (
        db.query(Batch)
        .filter(Batch.session_id == session.id)
        .order_by(Batch.id)
        .all()
    )

    # 생성 순서 1:1 매핑: non_lost_signals[i] ↔ signal_batches[i]
    signal_batch_map = {s.id: b.id for s, b in zip(non_lost_signals, signal_batches)}

    # QUEUED 신호 → redis_signal (슬라이딩 윈도우) 복원, seq_no 순
    queued = sorted(
        [s for s in non_lost_signals if s.status == "QUEUED"],
        key=lambda s: s.seq_no,
    )
    queued_pushed = 0
    for signal in queued:
        batch_id = signal_batch_map.get(signal.id)
        data = _read_ecg(signal.file_path)
        if batch_id is None or data is None:
            celery_step("recovery_signal_skip", task_name=TASK_NAME, level="warning", session_id=session.id, signal_id=signal.id, seq_no=signal.seq_no, reason="no_batch_id" if batch_id is None else "file_not_found", file_path=signal.file_path)
            continue
        push_to_window(sid, pickle.dumps({
            "signal_id": signal.id,
            "batch_id":  batch_id,
            "seq_no":    signal.seq_no,
            "data":      data,
            "start_at":  utc_isoformat(signal.start_at),
        }))
        queued_pushed += 1

    # BUFFERED 신호 → redis_buffer 복원, seq_no 순
    buffered = sorted(
        [s for s in non_lost_signals if s.status in {"WAITING", "BUFFERED"}],
        key=lambda s: s.seq_no,
    )
    buffered_pushed = 0
    for signal in buffered:
        batch_id = signal_batch_map.get(signal.id)
        data = _read_ecg(signal.file_path)
        if batch_id is None or data is None:
            celery_step("recovery_signal_skip", task_name=TASK_NAME, level="warning", session_id=session.id, signal_id=signal.id, seq_no=signal.seq_no, reason="no_batch_id" if batch_id is None else "file_not_found", file_path=signal.file_path)
            continue
        push_segment(sid, pickle.dumps({
            "signal_id": signal.id,
            "batch_id":  batch_id,
            "seq_no":    signal.seq_no,
            "data":      data,
            "start_at":  utc_isoformat(signal.start_at),
        }))
        buffered_pushed += 1

    # QUEUED feature → redis_feature (예측 슬라이딩 윈도우) 복원
    # Feature.id = batch_id, session 범위는 signal_batches의 id로 제한
    batch_ids = [b.id for b in signal_batches]
    queued_features = (
        db.query(Feature)
        .filter(Feature.id.in_(batch_ids), Feature.status == "QUEUED")
        .order_by(Feature.id)
        .all()
    )
    for feature in queued_features:
        push_feature(sid, pickle.dumps({
            "batch_id": feature.id,
            "features": feature.features,
            "n_peaks":  0,
        }))

    # last_seq 복원: check_new_signals seq_no 연속성 검증 기준점
    done_queued = [s for s in non_lost_signals if s.status in ("DONE", "QUEUED")]
    if done_queued:
        last_seq = max(s.seq_no for s in done_queued)
        redis_buffer.set(f"last_seq:{sid}", last_seq)

    # COMPLETING 세션: complete_session 재트리거
    if session.status in COMPLETING_STATUSES:
        celery_app.send_task("worker.tasks.complete_session", args=[session.id])

    # 신호 0개 RECORDING 세션: mark_session_timeout 재스케줄
    if session.status == RecordSessionStatusEnum.RECORDING.value and not non_lost_signals:
        celery_app.send_task("worker.tasks.mark_session_timeout", args=[session.id], countdown=60)

    # 활성 세션: terminate_session_by_timeout 재스케줄 (task 소멸 대비 안전망)
    if session.status in ACTIVE_STATUSES:
        last_active = max(
            (seen_at for s in non_lost_signals if (seen_at := _signal_seen_at(s)) is not None),
            default=session.start_at,
        )
        if last_active:
            elapsed = (datetime.now(timezone.utc) - last_active).total_seconds()
            remaining = max(int(3600 - elapsed), 60)
            celery_app.send_task(
                "worker.tasks.terminate_session_by_timeout",
                args=[session.id],
                countdown=remaining,
            )

    celery_step("session_recovered", task_name=TASK_NAME, session_id=session.id, session_status=session.status, queued_found=len(queued), queued_pushed=queued_pushed, buffered_found=len(buffered), buffered_pushed=buffered_pushed, feature_count=len(queued_features))


def _has_nfs_session_dir(session_id: int) -> bool:
    for root_dir in (settings.ECG_SEGMENT_DIR, settings.ECG_PREPROCESS_DIR, settings.ECG_MERGE_DIR):
        session_dir = Path(root_dir) / str(session_id)
        if session_dir.exists():
            return True
    return False


def _recover_stuck_migrations(db) -> None:
    """S3 이관 실패로 NFS에 파일이 남아있는 세션 재트리거"""
    stuck_sessions = (
        db.query(RecordSession)
        .filter(RecordSession.status.in_(STUCK_STATUSES))
        .all()
    )
    candidates = [s for s in stuck_sessions if _has_nfs_session_dir(s.id)]
    if not candidates:
        return

    celery_step("stuck_migration_recovery", task_name=TASK_NAME, candidate_ids=[s.id for s in candidates])
    for session in candidates:
        celery_app.send_task("worker.tasks.retry_s3_migration", args=[session.id])


def _read_ecg(file_path: str | None) -> bytes | None:
    if not file_path:
        return None
    path = Path(file_path)
    if not path.exists():
        return None
    arr = np.genfromtxt(path, delimiter=",")
    return arr.tobytes()
