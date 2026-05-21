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

import structlog
import numpy as np

from packages.core.config import settings
from packages.core.hash_util import compute_sha256_from_file
from packages.db.session import SessionLocal
from packages.db.models.recording import RecordSession
from celery.exceptions import SoftTimeLimitExceeded

from packages.db.crud.caredio import (
    get_or_create_preprocessing,
    update_preprocessing,
    create_feature,
    get_patient_by_session,
    create_system_alert,
)

from worker.celery_app import celery_app
from worker.task_common import (
    get_config, redis_signal, BATCH_WINDOW_KEY_PREFIX,
    increment_soft_limit_fail, reset_soft_limit_fail, SOFT_LIMIT_MAX_CONSECUTIVE,
)
from packages.core.audit.log_helper import celery_step, task_audit_log
from worker.pipeline.feature import push_feature
from worker.ai.processing.ecg.pipeline import ECGPipeline
from worker.ai.processing.ecg.base import NK2Detector

TASK_NAME = "celery.analyze_segment"


# ── NFS 저장 ──────────────────────────────────────────────────────

def _save_cleaned_to_nfs(session_id: str, batch_id: int, cleaned: np.ndarray) -> str:
    """cleaned signal 을 NFS(=ECG_PREPROCESS_DIR) 에 .npy 로 저장하고 경로 반환."""
    base = Path(settings.ECG_PREPROCESS_DIR) / str(session_id)
    celery_step("save_cleaned_to_nfs_start", task_name=TASK_NAME, session_id=session_id, batch_id=batch_id, base_dir=str(base), cleaned_shape=cleaned.shape)
    base.mkdir(parents=True, exist_ok=True)
    file_path = base / f"{batch_id}.npy"
    np.save(file_path, cleaned)
    celery_step("save_cleaned_to_nfs_complete", task_name=TASK_NAME, session_id=session_id, batch_id=batch_id, file_path=str(file_path), file_exists=file_path.exists(), size=file_path.stat().st_size if file_path.exists() else None)
    return str(file_path)


# ── Celery 태스크 ─────────────────────────────────────────────────

def _handle_soft_limit(session_id: str, task_name: str) -> None:
    count = increment_soft_limit_fail(session_id)
    celery_step("soft_time_limit_exceeded", task_name=task_name, level="error", session_id=session_id, consecutive=count)
    if count >= SOFT_LIMIT_MAX_CONSECUTIVE:
        reset_soft_limit_fail(session_id)
        db = SessionLocal()
        try:
            patient = get_patient_by_session(db, int(session_id))
            if patient and patient.doctor_id:
                create_system_alert(
                    db, patient.doctor_id, patient.id,
                    title="분석 타임아웃",
                    message=f"{task_name} SoftTimeLimitExceeded {SOFT_LIMIT_MAX_CONSECUTIVE}회 연속 발생",
                    level="CRITICAL",
                )
        finally:
            db.close()


@celery_app.task(name="worker.tasks.analyze_segment")
@task_audit_log(task_name=TASK_NAME)
def analyze_segment(session_id: str, batch_id: int, request_id: str | None = None, trigger_seq_no: int | None = None, window_start_seq_no: int | None = None, window_end_seq_no: int | None = None):
    structlog.contextvars.bind_contextvars(request_id=request_id, session_id=session_id, batch_id=batch_id, trigger_seq_no=trigger_seq_no, window_start_seq_no=window_start_seq_no, window_end_seq_no=window_end_seq_no)
    config = get_config()
    max_count = config.redis_signals_max_count
    celery_step("analyze_segment_start", task_name=TASK_NAME, session_id=session_id, batch_id=batch_id, request_id=request_id, trigger_seq_no=trigger_seq_no, window_start_seq_no=window_start_seq_no, window_end_seq_no=window_end_seq_no, window_max=max_count, preprocess_dir=settings.ECG_PREPROCESS_DIR)

    # 1. check_new_signals이 저장한 window 스냅샷 로드 (prefork 환경에서 window가 밀려도 안전)
    snapshot_key = f"{BATCH_WINDOW_KEY_PREFIX}{batch_id}"
    snapshot_bytes = redis_signal.get(snapshot_key)
    if not snapshot_bytes:
        celery_step("batch_window_missing", task_name=TASK_NAME, level="warning", session_id=session_id, batch_id=batch_id)
        structlog.contextvars.unbind_contextvars("request_id", "session_id", "batch_id", "trigger_seq_no", "window_start_seq_no", "window_end_seq_no")
        return
    window_raw = pickle.loads(snapshot_bytes)
    redis_signal.delete(snapshot_key)

    if len(window_raw) < max_count:
        celery_step("window_not_full", task_name=TASK_NAME, level="warning", session_id=session_id, batch_id=batch_id, window_len=len(window_raw))
        structlog.contextvars.unbind_contextvars("request_id", "session_id", "batch_id", "trigger_seq_no", "window_start_seq_no", "window_end_seq_no")
        return

    segments = [pickle.loads(raw) for raw in window_raw]
    signal_ids = [s["signal_id"] for s in segments]

    # 2. ECG bytes → numpy float64 array, 순서대로 concat
    arrays = [np.frombuffer(s["data"], dtype=np.float64) for s in segments]
    merged = np.concatenate(arrays)

    celery_step("analyze_window_loaded", task_name=TASK_NAME, session_id=session_id, batch_id=batch_id, request_id=request_id, trigger_seq_no=trigger_seq_no, window_start_seq_no=window_start_seq_no, window_end_seq_no=window_end_seq_no, n_segments=len(segments), merged_samples=int(merged.size))

    db = SessionLocal()
    try:
        import neurokit2 as nk


        # 3. fs ≠ TARGET_FS 인 경우 리샘플링 (병합 후, 전처리 전)
        # signal이 존재하면 session은 FK 무결성상 반드시 존재해야 함.
        # 누락 = DB 손상 → silent fallback 시 잘못된 fs로 분석되어 결과 신뢰 불가
        record_session = db.query(RecordSession).filter(RecordSession.id == int(session_id)).first()
        if not record_session:
            celery_step("analyze_session_missing", task_name=TASK_NAME, level="error", session_id=session_id, signal_id=signal_ids[0], batch_id=batch_id)
            structlog.contextvars.unbind_contextvars("request_id", "session_id", "batch_id", "trigger_seq_no", "window_start_seq_no", "window_end_seq_no")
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
            celery_step("analyze_resampled", task_name=TASK_NAME, session_id=session_id, source_fs=source_fs, target_fs=settings.TARGET_FS, resampled_samples=int(merged.size))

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
        celery_step("analyze_preprocessed", task_name=TASK_NAME, session_id=session_id, batch_id=batch_id, file_path=file_path, hash=file_hash[:12])

        # 5. HRV 추출 — cleaned signal 그대로 ECGPipeline 에 투입
        pipeline = ECGPipeline(detector=NK2Detector("neurokit"), cleanup="neurokit")
        result = pipeline.run(cleaned, sampling_rate=settings.TARGET_FS, compute_hrv=True)

        if result.error:
            celery_step("analyze_hrv_partial", task_name=TASK_NAME, level="warning", session_id=session_id, batch_id=batch_id, error=result.error)

        # Feature 'QUEUED' 저장 (SDS-3.3.4) — DONE 전이는 Redis_features 밀려나갈 때
        expected_hrv_features = list(pipeline._FEATURE_MAP.keys())
        null_hrv_features = [
            feature_name
            for feature_name, value in result.hrv.items()
            if value is None
        ]
        missing_hrv_features = [
            feature_name
            for feature_name in expected_hrv_features
            if feature_name not in result.hrv
        ]
        if null_hrv_features or missing_hrv_features:
            celery_step("analyze_hrv_feature_quality_issue", task_name=TASK_NAME, level="warning", session_id=session_id, batch_id=batch_id, n_signals=len(signal_ids), n_peaks_raw=result.n_raw, n_peaks_cleaned=result.n_cleaned, rr_count=max(result.n_cleaned - 1, 0), null_features=null_hrv_features, missing_features=missing_hrv_features, hrv_error=result.error or None)

        create_feature(db, batch_id, features=result.hrv, status="QUEUED")

        # 6. HRV 완료 → Preprocessing 'DONE' (SDS-3.3.4)
        update_preprocessing(db, batch_id, status="DONE")

        # 7. Redis_features push
        feature_len = push_feature(session_id, pickle.dumps({
            "batch_id": batch_id,
            "features": result.hrv,
            "n_peaks": result.n_cleaned,
            "request_id": request_id,
            "trigger_seq_no": trigger_seq_no,
            "window_start_seq_no": window_start_seq_no,
            "window_end_seq_no": window_end_seq_no,
        }))

        celery_step("analyze_complete", task_name=TASK_NAME, session_id=session_id, batch_id=batch_id, request_id=request_id, trigger_seq_no=trigger_seq_no, window_start_seq_no=window_start_seq_no, window_end_seq_no=window_end_seq_no, n_signals=len(signal_ids), n_peaks=result.n_cleaned, hrv_keys=list(result.hrv.keys()))
    except SoftTimeLimitExceeded:
        _handle_soft_limit(session_id, "analyze_segment")
        raise
    else:
        reset_soft_limit_fail(session_id)
    finally:
        db.close()

    # 신호 상태(DONE)는 check_new_signals에서 pop 시점에 관리
    # window trim/재트리거도 check_new_signals의 슬라이딩 pop이 담당

    # finalize_analysis 트리거 (redis_features가 max_count 이상일 때만)
    if feature_len >= config.redis_features_max_count:
        celery_app.send_task("worker.tasks.finalize_analysis", args=[session_id], kwargs={"request_id": request_id, "trigger_seq_no": trigger_seq_no, "window_start_seq_no": window_start_seq_no, "window_end_seq_no": window_end_seq_no},
                             soft_time_limit=config.soft_time_limit_sec)
        celery_step("finalize_triggered", task_name=TASK_NAME, session_id=session_id, request_id=request_id, trigger_seq_no=trigger_seq_no, window_start_seq_no=window_start_seq_no, window_end_seq_no=window_end_seq_no)
    structlog.contextvars.unbind_contextvars("request_id", "session_id", "batch_id", "trigger_seq_no", "window_start_seq_no", "window_end_seq_no")
