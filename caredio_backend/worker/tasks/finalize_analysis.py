# worker/tasks/finalize_analysis.py

import json
import pickle
from datetime import datetime, timezone

import structlog
from celery.exceptions import SoftTimeLimitExceeded

from worker.celery_app import celery_app
from worker.task_common import (
    get_config,
    increment_soft_limit_fail, reset_soft_limit_fail, SOFT_LIMIT_MAX_CONSECUTIVE,
)
from worker.pipeline.feature import get_features, pop_feature
from packages.db.session import SessionLocal
from packages.db.crud.caredio import (
    create_predict_result,
    create_predict_features,
    update_feature_status,
    get_patient_by_session,
    create_alert,
    create_system_alert,
)
from packages.core.audit.log_helper import celery_step, task_audit_log
from packages.core.realtime_events import publish_doctor_event
from packages.core.redis_client import get_redis
from worker.ai.preictal_hr_rule import score_hr_rise

ALERT_THRESHOLD = 0.5

def _handle_soft_limit(session_id: str) -> None:
    count = increment_soft_limit_fail(session_id)
    celery_step("soft_time_limit_exceeded", task_name="celery.finalize_analysis", level="error", session_id=session_id, consecutive=count)
    if count >= SOFT_LIMIT_MAX_CONSECUTIVE:
        reset_soft_limit_fail(session_id)
        db = SessionLocal()
        try:
            patient = get_patient_by_session(db, int(session_id))
            if patient and patient.doctor_id:
                create_system_alert(
                    db, patient.doctor_id, patient.id,
                    title="예측 타임아웃",
                    message=f"finalize_analysis SoftTimeLimitExceeded {SOFT_LIMIT_MAX_CONSECUTIVE}회 연속 발생",
                    level="CRITICAL",
                )
        finally:
            db.close()


@celery_app.task(name="worker.tasks.finalize_analysis")
@task_audit_log(task_name="celery.finalize_analysis")
def finalize_analysis(session_id: str, request_id: str | None = None, trigger_seq_no: int | None = None, window_start_seq_no: int | None = None, window_end_seq_no: int | None = None):
    structlog.contextvars.bind_contextvars(request_id=request_id, session_id=session_id, trigger_seq_no=trigger_seq_no, window_start_seq_no=window_start_seq_no, window_end_seq_no=window_end_seq_no)
    try:
        _finalize_analysis_inner(session_id, request_id=request_id, trigger_seq_no=trigger_seq_no, window_start_seq_no=window_start_seq_no, window_end_seq_no=window_end_seq_no)
    except SoftTimeLimitExceeded:
        _handle_soft_limit(session_id)
        raise
    finally:
        structlog.contextvars.unbind_contextvars("request_id", "session_id", "trigger_seq_no", "window_start_seq_no", "window_end_seq_no")


def _finalize_analysis_inner(session_id: str, request_id: str | None = None, trigger_seq_no: int | None = None, window_start_seq_no: int | None = None, window_end_seq_no: int | None = None):
    task_name = "celery.finalize_analysis"
    config = get_config()
    celery_step("finalize_analysis_start", task_name=task_name, session_id=session_id, request_id=request_id, trigger_seq_no=trigger_seq_no, window_start_seq_no=window_start_seq_no, window_end_seq_no=window_end_seq_no)

    # 1. redis_features에서 max_count개 읽기
    features_raw = get_features(session_id)
    if len(features_raw) < config.redis_features_max_count:
        celery_step("features_not_enough", task_name=task_name, level="warning", session_id=session_id, feature_len=len(features_raw), feature_max=config.redis_features_max_count)
        return

    window_raw = features_raw[:config.redis_features_max_count]
    feature_items = [pickle.loads(raw) for raw in window_raw]
    feature_ids = [item["batch_id"] for item in feature_items]  # Feature.id = batch_id

    # 2. Rule-based preictal score from HR rise estimated by MeanNN.
    hr_rise = score_hr_rise(feature_items)
    score = hr_rise.score
    processing_duration = hr_rise.processing_duration

    measured_at = datetime.now(timezone.utc)

    db = SessionLocal()
    try:
        # 3. PredictResult INSERT
        predict_result = create_predict_result(
            db,
            session_id=int(session_id),
            model_id=config.model_id,
            score=score,
            processing_duration=processing_duration,
            measured_at=measured_at,
        )

        # 4. PredictFeature INSERT (predict_result ↔ feature 연결)
        create_predict_features(db, predict_result.id, feature_ids)

        celery_step(
            "predict_result_saved",
            task_name=task_name,
            session_id=session_id,
            predict_result_id=predict_result.id,
            score=score,
            hr_rise=hr_rise.to_dict(),
        )
    finally:
        db.close()

    # 5. 프론트에 실시간 push (과거 조회 API와 동일한 구조)
    latest_features = feature_items[-1]["features"]
  
    get_redis().publish(
        f"session:{session_id}",
        json.dumps({
            "status": "success",
            "event_type": "ANALYSIS_UPDATE",  
            "data": {
                "measured_at": measured_at.isoformat(),
                "predict": {
                    "score": score,
                    "status": predict_result.status,
                    "rule": hr_rise.to_dict(),
                },
                "features": latest_features,
            }
        }),
    )
    celery_step(
        "analysis_update_published",
        task_name=task_name,
        session_id=session_id,
        score=score,
        predict_result_id=predict_result.id,
        hr_rise=hr_rise.to_dict(),
    )

    # 6. 슬라이딩: 가장 오래된 feature 1개 pop
    oldest_raw = pop_feature(session_id)

    # 7. pop된 feature 1개 DONE
    if oldest_raw:
        oldest = pickle.loads(oldest_raw)
        db = SessionLocal()
        try:
            update_feature_status(db, oldest["batch_id"], "DONE")
            celery_step("feature_marked_done", task_name=task_name, session_id=session_id, batch_id=oldest["batch_id"])
        finally:
            db.close()


    reset_soft_limit_fail(session_id)

    # score >= 0.5: WARNING / score >= 0.8: CRITICAL
    if score >= ALERT_THRESHOLD:
        db = SessionLocal()
        try:
            patient = get_patient_by_session(db, int(session_id))
            if patient and patient.doctor_id:
                level = "CRITICAL" if score >= 0.8 else "WARNING"
                alert = create_alert(db, patient.doctor_id, patient.id, score, level=level)
                publish_doctor_event(
                    doctor_id=patient.doctor_id,
                    event_type="ALERT_CREATED",
                    data={
                        "alert_id": alert.id,
                        "alert_level": level,
                        "title": alert.title,
                        "message": alert.message,
                        "patient_id": patient.id,
                        "session_id": int(session_id),
                        "score": score,
                    },
                )
                celery_step("alert_created", task_name=task_name, level="warning", session_id=session_id, score=score, alert_level=level)
            else:
                celery_step("alert_skipped_no_doctor", task_name=task_name, level="warning", session_id=session_id)
        finally:
            db.close()

