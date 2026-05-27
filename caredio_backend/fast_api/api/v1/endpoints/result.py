# fast_api/api/v1/endpoints/result.py

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from fast_api.api.dependencies import require_role
from packages.core.auth_user import AuthUser
from packages.core.audit.log_helper import access_log, access_step
from packages.core.datetime_utils import utc_isoformat
from packages.db.session import get_db
from packages.db.models.recording import Batch, Preprocessing, RecordSession, RecordSessionStatusEnum, Signal
from packages.db.models.analysis import Feature, PredictResult
from packages.db.models.user import Doctor, Patient

router = APIRouter()

FINAL_SESSION_STATUSES = {
    RecordSessionStatusEnum.COMPLETED.value,
    RecordSessionStatusEnum.COMPLETED_WITH_GAP.value,
    RecordSessionStatusEnum.COMPLETED_WITH_TIMEOUT.value,
    RecordSessionStatusEnum.TERMINATED_BY_TIMEOUT.value,
    RecordSessionStatusEnum.COMPLETED_AS_SUPERSEDED.value,
    RecordSessionStatusEnum.FAILED.value,
}


def _build_session_result_data(
    db: Session,
    session: RecordSession,
) -> dict:
    features = db.query(Feature, Preprocessing).join(
        Batch, Feature.id == Batch.id
    ).outerjoin(
        Preprocessing, Preprocessing.id == Batch.id
    ).filter(
        Batch.session_id == session.id,
    ).order_by(Feature.id).all()

    return {
        "session_id": session.id,
        "patient_id": session.patient_id,
        "start_at": utc_isoformat(session.start_at),
        "end_at": utc_isoformat(session.end_at),
        "status": session.status,
        "features": [
            {
                "measured_at": utc_isoformat(prep.measured_at) if prep else None,
                **(feat.features or {}),
            }
            for feat, prep in features
        ],
    }

# Status counter helpers for polling responses.
def _count_by_status(db: Session, model, *filters) -> dict[str, int]:
    rows = (
        db.query(model.status, func.count())
        .filter(*filters)
        .group_by(model.status)
        .all()
    )
    return {str(status or "UNKNOWN"): int(count) for status, count in rows}


def _count_feature_by_status(db: Session, session_id: int) -> dict[str, int]:
    rows = (
        db.query(Feature.status, func.count())
        .join(Batch, Feature.id == Batch.id)
        .filter(Batch.session_id == session_id)
        .group_by(Feature.status)
        .all()
    )
    return {str(status or "UNKNOWN"): int(count) for status, count in rows}


def _count_preprocessing_by_status(db: Session, session_id: int) -> dict[str, int]:
    rows = (
        db.query(Preprocessing.status, func.count())
        .join(Batch, Preprocessing.id == Batch.id)
        .filter(Batch.session_id == session_id)
        .group_by(Preprocessing.status)
        .all()
    )
    return {str(status or "UNKNOWN"): int(count) for status, count in rows}


def _build_session_poll_data(db: Session, session: RecordSession) -> dict:
    signal_filters = (Signal.session_id == session.id,)
    batch_session_filter = (Batch.session_id == session.id,)
    feature_session_filters = (Batch.session_id == session.id,)

    signals_total = db.query(func.count(Signal.id)).filter(*signal_filters).scalar() or 0
    features_total = db.query(func.count(Feature.id)).join(Batch, Feature.id == Batch.id).filter(*feature_session_filters).scalar() or 0
    preprocessings_total = db.query(func.count(Preprocessing.id)).join(Batch, Preprocessing.id == Batch.id).filter(*batch_session_filter).scalar() or 0
    predicts_total = db.query(func.count(PredictResult.id)).filter(PredictResult.session_id == session.id).scalar() or 0

    latest_signal = (
        db.query(Signal)
        .filter(*signal_filters)
        .order_by(Signal.received_at.desc().nullslast(), Signal.send_at.desc().nullslast(), Signal.seq_no.desc())
        .first()
    )
    latest_feature = (
        db.query(Feature)
        .join(Batch, Feature.id == Batch.id)
        .filter(*feature_session_filters)
        .order_by(Feature.created_at.desc())
        .first()
    )
    latest_preprocessing = (
        db.query(Preprocessing, Batch)
        .join(Batch, Preprocessing.id == Batch.id)
        .filter(*batch_session_filter)
        .order_by(Preprocessing.measured_at.desc().nullslast(), Preprocessing.created_at.desc())
        .first()
    )
    latest_predict = (
        db.query(PredictResult)
        .filter(PredictResult.session_id == session.id)
        .order_by(PredictResult.measured_at.desc().nullslast(), PredictResult.created_at.desc())
        .first()
    )

    latest_preprocessing_payload = None
    if latest_preprocessing:
        prep, batch = latest_preprocessing
        latest_preprocessing_payload = {"batch_id": batch.id, "status": prep.status, "measured_at": utc_isoformat(prep.measured_at), "created_at": utc_isoformat(prep.created_at)}

    return {
        "session_id": session.id,
        "patient_id": session.patient_id,
        "session_status": session.status,
        "is_final": session.status in FINAL_SESSION_STATUSES,
        "start_at": utc_isoformat(session.start_at),
        "end_at": utc_isoformat(session.end_at),
        "created_at": utc_isoformat(session.created_at),
        "last_signal": None if latest_signal is None else {"signal_id": latest_signal.id, "seq_no": latest_signal.seq_no, "status": latest_signal.status, "send_at": utc_isoformat(latest_signal.send_at), "received_at": utc_isoformat(latest_signal.received_at), "created_at": utc_isoformat(latest_signal.created_at)},
        "latest_feature": None if latest_feature is None else {"feature_id": latest_feature.id, "status": latest_feature.status, "created_at": utc_isoformat(latest_feature.created_at)},
        "latest_preprocessing": latest_preprocessing_payload,
        "latest_predict": None if latest_predict is None else {"predict_result_id": latest_predict.id, "score": latest_predict.score, "status": latest_predict.status, "measured_at": utc_isoformat(latest_predict.measured_at), "created_at": utc_isoformat(latest_predict.created_at)},
        "counts": {
            "signals_total": int(signals_total),
            "signal_statuses": _count_by_status(db, Signal, *signal_filters),
            "features_total": int(features_total),
            "feature_statuses": _count_feature_by_status(db, session.id),
            "preprocessings_total": int(preprocessings_total),
            "preprocessing_statuses": _count_preprocessing_by_status(db, session.id),
            "predicts_total": int(predicts_total),
            "predict_statuses": _count_by_status(db, PredictResult, PredictResult.session_id == session.id),
        },
        "poll_after_sec": 5 if session.status in FINAL_SESSION_STATUSES else 2,
        "updated_at": datetime.now(timezone.utc).isoformat(),
    }


# 커서 기반 증분 결과 조회 응답 생성
def _build_session_update_data(db: Session, session: RecordSession, after_feature_id: int | None, limit: int) -> dict:
    feature_query = db.query(Feature, Preprocessing).join(Batch, Feature.id == Batch.id).outerjoin(Preprocessing, Preprocessing.id == Batch.id).filter(Batch.session_id == session.id)
    if after_feature_id is not None:
        feature_query = feature_query.filter(Feature.id > after_feature_id)
    features = feature_query.order_by(Feature.id).limit(limit).all()

    next_cursor = {
        "after_feature_id": max([feat.id for feat, _ in features], default=after_feature_id),
    }

    return {
        "session_status": session.status,
        "is_final": session.status in FINAL_SESSION_STATUSES,
        "has_updates": bool(features),
        "features": [
            {
                "feature_id": feat.id,
                "measured_at": utc_isoformat(prep.measured_at) if prep else None,
                **(feat.features or {}),
            }
            for feat, prep in features
        ],
        "next_cursor": next_cursor,
        "poll_after_sec": 5 if session.status in FINAL_SESSION_STATUSES else 2,
    }


@router.get("")
@access_log(task_name="result.list")
def get_result_list(
    patient_id: int,
    current_user: AuthUser = Depends(require_role("doctor")),
    db: Session = Depends(get_db),
):
    """
    의료진이 특정 환자의 완료된 Recording 목록을 조회합니다.

    - doctor role만 접근할 수 있습니다.
    - 완료된 세션만 반환합니다. (COMPLETED, COMPLETED_WITH_GAP, COMPLETED_WITH_TIMEOUT, TERMINATED_BY_TIMEOUT)
    """
    doctor = db.query(Doctor).filter(
        Doctor.keycloak_id == current_user.sub
    ).first()

    if not doctor:
        access_step(
            "api_result_list",
            step="validation_failed",
            task_name="result.list",
            reason="doctor_not_found",
            keycloak_id=current_user.sub,
        )
        raise HTTPException(status_code=404, detail="Doctor not found")

    patient = db.query(Patient).filter(
        Patient.id == patient_id,
        Patient.doctor_id == doctor.id,
    ).first()

    if not patient:
        access_step(
            "api_result_list",
            step="validation_failed",
            task_name="result.list",
            reason="patient_access_denied",
            patient_id=patient_id,
            doctor_id=doctor.id,
        )
        raise HTTPException(
            status_code=403,
            detail="해당 환자에 대한 접근 권한이 없습니다.",
        )

    sessions = db.query(RecordSession).filter(
        RecordSession.patient_id == patient_id,
        RecordSession.status.in_([
            RecordSessionStatusEnum.COMPLETED.value,
            RecordSessionStatusEnum.COMPLETED_WITH_GAP.value,
            RecordSessionStatusEnum.COMPLETED_WITH_TIMEOUT.value,
            RecordSessionStatusEnum.TERMINATED_BY_TIMEOUT.value,
            RecordSessionStatusEnum.COMPLETED_AS_SUPERSEDED.value,
        ])
    ).order_by(RecordSession.created_at.desc()).all()

    access_step("api_result_list", step="result_list_success", task_name="result.list", patient_id=patient_id, doctor_id=doctor.id, session_count=len(sessions))

    return {
        "status": "success",
        "data": [
            {
                "session_id": s.id,
                "start_at": utc_isoformat(s.start_at),
                "end_at": utc_isoformat(s.end_at),
                "status": s.status,
                "created_at": utc_isoformat(s.created_at),
            }
            for s in sessions
        ],
    }


# 현재 세션 처리 상태 조회
@router.get("/{session_id}/status")
@access_log(task_name="result.status")
def get_result_status(
    session_id: int,
    current_user: AuthUser = Depends(require_role("doctor")),
    db: Session = Depends(get_db),
):
    """현재 세션의 분석 진행 상태를 가볍게 조회합니다."""
    session = db.query(RecordSession).filter(RecordSession.id == session_id).first()

    if not session:
        access_step("api_result_detail", step="validation_failed", task_name="result.status", level="warning", reason="session_not_found", session_id=session_id)
        raise HTTPException(status_code=404, detail="Recording not found")

    doctor = db.query(Doctor).filter(Doctor.keycloak_id == current_user.sub).first()
    if not doctor:
        access_step("api_result_detail", step="validation_failed", task_name="result.status", level="warning", reason="doctor_not_found", keycloak_id=current_user.sub, session_id=session_id)
        raise HTTPException(status_code=404, detail="Doctor not found")

    patient = db.query(Patient).filter(Patient.id == session.patient_id, Patient.doctor_id == doctor.id).first()
    if not patient:
        access_step("api_result_detail", step="validation_failed", task_name="result.status", level="warning", reason="patient_access_denied", session_id=session_id, patient_id=session.patient_id, doctor_id=doctor.id)
        raise HTTPException(status_code=403, detail="해당 Recording에 대한 접근 권한이 없습니다.")

    data = _build_session_poll_data(db, session)
    access_step("result status success", step="result_status_success", task_name="result.status", session_id=session_id, doctor_id=doctor.id, session_status=data["session_status"], is_final=data["is_final"])
    return {
        "status": "success",
        "data": data,
    }


@router.get("/{session_id}/updates")
@access_log(task_name="result.updates")
def get_result_updates(
    session_id: int,
    after_feature_id: int | None = Query(default=None, ge=0),
    limit: int = Query(default=100, ge=1, le=500),
    current_user: AuthUser = Depends(require_role("doctor")),
    db: Session = Depends(get_db),
):
    """클라이언트 cursor 이후에 추가된 분석 데이터를 증분 조회합니다."""
    session = db.query(RecordSession).filter(RecordSession.id == session_id).first()

    if not session:
        access_step("api_result_detail", step="validation_failed", task_name="result.updates", level="warning", reason="session_not_found", session_id=session_id)
        raise HTTPException(status_code=404, detail="Recording not found")

    doctor = db.query(Doctor).filter(Doctor.keycloak_id == current_user.sub).first()
    if not doctor:
        access_step("api_result_detail", step="validation_failed", task_name="result.updates", level="warning", reason="doctor_not_found", keycloak_id=current_user.sub, session_id=session_id)
        raise HTTPException(status_code=404, detail="Doctor not found")

    patient = db.query(Patient).filter(Patient.id == session.patient_id, Patient.doctor_id == doctor.id).first()
    if not patient:
        access_step("api_result_detail", step="validation_failed", task_name="result.updates", level="warning", reason="patient_access_denied", session_id=session_id, patient_id=session.patient_id, doctor_id=doctor.id)
        raise HTTPException(status_code=403, detail="해당 Recording에 대한 접근 권한이 없습니다.")

    data = _build_session_update_data(db, session, after_feature_id, limit)
    access_step("result updates success", step="result_updates_success", task_name="result.updates", session_id=session_id, doctor_id=doctor.id, after_feature_id=after_feature_id, feature_count=len(data["features"]), is_final=data["is_final"])
    return {
        "status": "success",
        "data": data,
    }


@router.get("/{session_id}")
@access_log(task_name="result.detail")
def get_result_detail(
    session_id: int,
    current_user: AuthUser = Depends(require_role("doctor")),
    db: Session = Depends(get_db),
):
    """특정 Recording의 feature 시계열을 조회합니다."""
    session = db.query(RecordSession).filter(
        RecordSession.id == session_id
    ).first()

    if not session:
        access_step(
            "api_result_detail",
            step="validation_failed",
            task_name="result.detail",
            reason="session_not_found",
            session_id=session_id,
        )
        raise HTTPException(status_code=404, detail="Recording not found")

    doctor = db.query(Doctor).filter(
        Doctor.keycloak_id == current_user.sub
    ).first()

    if not doctor:
        access_step(
            "api_result_detail",
            step="validation_failed",
            task_name="result.detail",
            reason="doctor_not_found",
            keycloak_id=current_user.sub,
            session_id=session_id,
        )
        raise HTTPException(status_code=404, detail="Doctor not found")

    patient = db.query(Patient).filter(
        Patient.id == session.patient_id,
        Patient.doctor_id == doctor.id,
    ).first()

    if not patient:
        access_step(
            "api_result_detail",
            step="validation_failed",
            task_name="result.detail",
            reason="patient_access_denied",
            session_id=session_id,
            patient_id=session.patient_id,
            doctor_id=doctor.id,
        )
        raise HTTPException(
            status_code=403,
            detail="해당 Recording에 대한 접근 권한이 없습니다.",
        )

    if session.status == RecordSessionStatusEnum.RECORDING.value:
        access_step(
            "api_result_detail",
            step="validation_failed",
            task_name="result.detail",
            reason="session_still_recording",
            session_id=session_id,
            patient_id=session.patient_id,
            session_status=session.status,
        )
        raise HTTPException(
            status_code=409,
            detail="Recording이 아직 진행 중입니다.",
        )

    data = _build_session_result_data(db, session)

    access_step(
        "api_result_detail",
        step="result_detail_success",
        task_name="result.detail",
        session_id=session_id,
        patient_id=session.patient_id,
        session_status=session.status,
        feature_count=len(data["features"]),
    )

    return {
        "status": "success",
        "data": data,
    }


