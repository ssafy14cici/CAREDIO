# worker/tasks/analyze_segment.py
"""
분석 트리거: check_new_signals 가 window 완성 시점에 호출.

흐름:
1. Redis_signals 에서 window 의 처음 N(=redis_signals_max_count) 개 회수
2. ECG bytes 통합 → Neurokit2 ecg_clean 전처리
3. hash 계산 + NFS 저장 + Preprocessing DB UPDATE (QUEUED)
4. ECGPipeline 으로 HRV feature 추출 → Feature DB INSERT (QUEUED)
5. Preprocessing → DONE, signals → DONE, window trim, finalize_analysis 트리거
"""

from __future__ import annotations

import pickle
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import structlog

from packages.core.config import settings
from packages.core.hash_util import compute_sha256_from_file
from packages.db.session import SessionLocal
from packages.db.models.recording import RecordSession
from packages.db.crud.caredio import (
    get_or_create_preprocessing,
    update_preprocessing,
    create_feature,
)

from worker.celery_app import celery_app
from worker.task_common import get_config, redis_signal, BATCH_WINDOW_KEY_PREFIX
from packages.core.audit.log_helper import task_audit_log
from worker.pipeline.feature import push_feature
from worker.ai.processing.ecg.pipeline import ECGPipeline
from worker.ai.processing.ecg.base import NK2Detector

log = structlog.get_logger("worker.tasks.analyze_segment")


# ── NFS 저장 ──────────────────────────────────────────────────────

def _save_cleaned_to_nfs(session_id: str, batch_id: int, cleaned: np.ndarray) -> str:
    """cleaned signal 을 NFS(=ECG_PREPROCESS_DIR) 에 .npy 로 저장하고 경로 반환."""
    base = Path(settings.ECG_PREPROCESS_DIR) / str(session_id)
    log.info(
        "save_cleaned_to_nfs_start",
        session_id=session_id,
        batch_id=batch_id,
        base_dir=str(base),
        cleaned_shape=cleaned.shape,
    )
    base.mkdir(parents=True, exist_ok=True)
    file_path = base / f"{batch_id}.npy"
    np.save(file_path, cleaned)
    log.info(
        "save_cleaned_to_nfs_complete",
        session_id=session_id,
        batch_id=batch_id,
        file_path=str(file_path),
        file_exists=file_path.exists(),
        size=file_path.stat().st_size if file_path.exists() else None,
    )
    return str(file_path)


# ── Celery 태스크 ─────────────────────────────────────────────────

@celery_app.task(name="worker.tasks.analyze_segment")
@task_audit_log(task_name="celery.analyze_segment")
def analyze_segment(session_id: str, batch_id: int):
    config = get_config()
    max_count = config.redis_signals_max_count
    log.info(
        "analyze_segment_start",
        session_id=session_id,
        batch_id=batch_id,
        window_max=max_count,
        preprocess_dir=settings.ECG_PREPROCESS_DIR,
    )

    # 1. check_new_signals이 저장한 window 스냅샷 로드 (prefork 환경에서 window가 밀려도 안전)
    snapshot_key = f"{BATCH_WINDOW_KEY_PREFIX}{batch_id}"
    snapshot_bytes = redis_signal.get(snapshot_key)
    if not snapshot_bytes:
        log.warning("batch_window_missing", session_id=session_id, batch_id=batch_id)
        return
    window_raw = pickle.loads(snapshot_bytes)
    redis_signal.delete(snapshot_key)

    if len(window_raw) < max_count:
        log.warning("window_not_full", session_id=session_id, batch_id=batch_id, window_len=len(window_raw))
        return

    segments = [pickle.loads(raw) for raw in window_raw]
    signal_ids = [s["signal_id"] for s in segments]

    # 2. ECG bytes → numpy float64 array, 순서대로 concat
    arrays = [np.frombuffer(s["data"], dtype=np.float64) for s in segments]
    merged = np.concatenate(arrays)

    log.info(
        "analyze_window_loaded",
        session_id=session_id,
        n_segments=len(segments),
        merged_samples=int(merged.size),
    )

    db = SessionLocal()
    try:
        import neurokit2 as nk

        # 3. fs ≠ TARGET_FS 인 경우 리샘플링 (병합 후, 전처리 전)
        # signal이 존재하면 session은 FK 무결성상 반드시 존재해야 함.
        # 누락 = DB 손상 → silent fallback 시 잘못된 fs로 분석되어 결과 신뢰 불가
        record_session = db.query(RecordSession).filter(RecordSession.id == int(session_id)).first()
        if not record_session:
            log.error(
                "analyze_session_missing",
                session_id=session_id,
                signal_id=signal_ids[0],
                batch_id=batch_id,
            )
            return

        source_fs = record_session.fs
        if source_fs != settings.TARGET_FS:
            merged = np.asarray(
                nk.signal_resample(
                    merged,
                    sampling_rate=source_fs,
                    desired_sampling_rate=settings.TARGET_FS,
                    method="interpolation",
                ),
                dtype=np.float64,
            )
            log.info(
                "analyze_resampled",
                session_id=session_id,
                source_fs=source_fs,
                target_fs=settings.TARGET_FS,
                resampled_samples=int(merged.size),
            )

        # 4. NK2 전처리 (기본 method = "neurokit")
        t0 = time.perf_counter()
        cleaned = np.asarray(
            nk.ecg_clean(merged, sampling_rate=settings.TARGET_FS, method="neurokit"),
            dtype=np.float64,
        )

        # 4. 해시 + NFS 저장 + Preprocessing 'WAITING' (SDS-3.3.3)
        file_path = _save_cleaned_to_nfs(session_id, batch_id, cleaned)
        file_hash = compute_sha256_from_file(file_path)

        get_or_create_preprocessing(db, batch_id)
        update_preprocessing(
            db, batch_id,
            file_path=file_path,
            hash=file_hash,
            processing_duration=round(time.perf_counter() - t0, 3),
            measured_at=datetime.now(timezone.utc),
            status="WAITING",
        )
        log.info(
            "analyze_preprocessed",
            session_id=session_id, batch_id=batch_id,
            file_path=file_path, hash=file_hash[:12],
        )

        # 5. HRV 추출 — cleaned signal 그대로 ECGPipeline 에 투입
        pipeline = ECGPipeline(detector=NK2Detector("neurokit"), cleanup="neurokit")
        result = pipeline.run(cleaned, sampling_rate=settings.TARGET_FS, compute_hrv=True)

        if result.error:
            log.warning(
                "analyze_hrv_partial",
                session_id=session_id, batch_id=batch_id, error=result.error,
            )

        # Feature 'QUEUED' 저장 (SDS-3.3.4) — DONE 전이는 Redis_features 밀려나갈 때
        create_feature(db, batch_id, features=result.hrv, status="QUEUED")

        # 6. HRV 완료 → Preprocessing 'DONE' (SDS-3.3.4)
        update_preprocessing(db, batch_id, status="DONE")

        # 7. Redis_features push
        feature_len = push_feature(session_id, pickle.dumps({
            "batch_id": batch_id,
            "features": result.hrv,
            "n_peaks": result.n_cleaned,
        }))

        log.info(
            "analyze_complete",
            session_id=session_id, batch_id=batch_id,
            n_signals=len(signal_ids), n_peaks=result.n_cleaned,
            hrv_keys=list(result.hrv.keys()),
        )
    finally:
        db.close()

    # 신호 상태(DONE)는 check_new_signals에서 pop 시점에 관리
    # window trim/재트리거도 check_new_signals의 슬라이딩 pop이 담당

    # finalize_analysis 트리거 (redis_features가 max_count 이상일 때만)
    if feature_len >= config.redis_features_max_count:
        celery_app.send_task("worker.tasks.finalize_analysis", args=[session_id])
        log.info("finalize_triggered", session_id=session_id)
