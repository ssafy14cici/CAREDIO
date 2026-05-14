from datetime import datetime, timezone
from typing import Optional, Any

from sqlalchemy.orm import Session
from sqlalchemy.dialects.postgresql import insert as pg_insert

from ..models.recording import RecordSession, Batch, Preprocessing, Signal, BatchSignal
from ..models.analysis import Feature, PredictResult, PredictFeature
from ..models.alert import Alert
from ..models.user import Patient
from ...core.datetime_utils import ensure_aware_utc


def _commit(db: Session, obj):
    """add → commit → refresh 공통 처리. 실패 시 rollback."""
    try:
        db.add(obj)
        db.commit()
        db.refresh(obj)
        return obj
    except Exception:
        db.rollback()
        raise


def create_session(
    db: Session,
    patient_id: int,
    fs: int,
    upload_type: str = "stream",
) -> RecordSession:
    obj = RecordSession(
        patient_id=patient_id,
        fs=fs,
        upload_type=upload_type,
        start_at=datetime.now(timezone.utc),
        status="RECORDING",
        file_path="",
    )
    return _commit(db, obj)


def get_session(db: Session, session_id: int) -> Optional[RecordSession]:
    return db.query(RecordSession).filter(RecordSession.id == session_id).first()


def get_active_session_by_patient(db: Session, patient_id: int) -> Optional[RecordSession]:
    latest_session = (
        db.query(RecordSession)
        .filter(RecordSession.patient_id == patient_id)
        .order_by(RecordSession.created_at.desc())
        .first()
    )

    if latest_session is None:
        return None

    if latest_session.status in ("RECORDING", "TIMEOUT", "TIMEOUT_PROCESSING"):
        return latest_session

    return None


def update_session(db: Session, session_id: int, **kwargs) -> Optional[RecordSession]:
    obj = get_session(db, session_id)
    if not obj:
        return None
    datetime_fields = {"start_at", "end_at", "created_at"}
    for key, value in kwargs.items():
        if key in datetime_fields and value is not None:
            value = ensure_aware_utc(value, field_name=key)
        setattr(obj, key, value)
    try:
        db.commit()
        db.refresh(obj)
    except Exception:
        db.rollback()
        raise
    return obj


def get_batch(db: Session, batch_id: int) -> Optional[Batch]:
    return db.query(Batch).filter(Batch.id == batch_id).first()


def create_batch(db: Session, session_id: int, batch_duration: int) -> Batch:
    obj = Batch(
        session_id=session_id,
        batch_duration=batch_duration,
        created_at=datetime.now(timezone.utc),
    )
    return _commit(db, obj)


def create_preprocessing(db: Session, batch_id: int) -> Preprocessing:
    # preprocessing.id = batch.id (shared PK, 1:1)
    obj = Preprocessing(id=batch_id)
    return _commit(db, obj)


def get_or_create_preprocessing(db: Session, batch_id: int) -> Preprocessing:
    obj = db.query(Preprocessing).filter(Preprocessing.id == batch_id).first()
    if obj:
        return obj
    return create_preprocessing(db, batch_id)


def get_preprocessing(db: Session, batch_id: int) -> Optional[Preprocessing]:
    return db.query(Preprocessing).filter(Preprocessing.id == batch_id).first()


def get_feature(db: Session, batch_id: int) -> Optional[Feature]:
    return db.query(Feature).filter(Feature.id == batch_id).first()


def get_preprocessing_by_session(db: Session, session_id: int) -> Optional[Preprocessing]:
    """세션의 현재 활성 batch 의 preprocessing 을 반환."""
    batch = (
        db.query(Batch)
        .filter(Batch.session_id == session_id)
        .order_by(Batch.id.desc())
        .first()
    )
    if not batch:
        return None
    return db.query(Preprocessing).filter(Preprocessing.id == batch.id).first()


def get_last_signal(db: Session, session_id: int) -> Optional[Signal]:
    """seq_no 연속성 검증용: 해당 세션의 마지막 signal 반환."""
    return (
        db.query(Signal)
        .filter(Signal.session_id == session_id)
        .order_by(Signal.seq_no.desc())
        .first()
    )


def update_preprocessing(db: Session, batch_id: int, **kwargs) -> None:
    try:
        db.query(Preprocessing).filter(Preprocessing.id == batch_id).update(kwargs)
        db.commit()
    except Exception:
        db.rollback()
        raise


def create_feature(
    db: Session,
    batch_id: int,
    features: dict[str, Any],
    status: str = "QUEUED",
) -> Feature:
    """feature.id = batch.id (shared PK, 1:1). 재시도 안전을 위해 UPSERT."""
    stmt = (
        pg_insert(Feature)
        .values(id=batch_id, features=features, status=status)
        .on_conflict_do_update(
            index_elements=[Feature.id],
            set_={"features": features, "status": status},
        )
    )
    try:
        db.execute(stmt)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return db.query(Feature).filter(Feature.id == batch_id).first()


def update_feature_status(db: Session, feature_id: int, status: str) -> None:
    try:
        db.query(Feature).filter(Feature.id == feature_id).update({"status": status})
        db.commit()
    except Exception:
        db.rollback()
        raise


def create_predict_result(
    db: Session,
    session_id: int,
    model_id: int,
    score: float,
    processing_duration: float,
    measured_at: datetime,
    status: str = "DONE",
) -> PredictResult:
    obj = PredictResult(
        session_id=session_id,
        model_id=model_id,
        score=score,
        processing_duration=processing_duration,
        measured_at=measured_at,
        status=status,
        created_at=datetime.now(timezone.utc),
    )
    return _commit(db, obj)


def create_predict_features(
    db: Session,
    predict_result_id: int,
    feature_ids: list[int],
) -> None:
    """predict_result ↔ feature 30개 연결."""
    objs = [
        PredictFeature(
            predict_result_id=predict_result_id,
            feature_id=fid,
            feature_seq_no=seq,
            created_at=datetime.now(timezone.utc),
        )
        for seq, fid in enumerate(feature_ids, start=1)
    ]
    try:
        db.add_all(objs)
        db.commit()
    except Exception:
        db.rollback()
        raise


def get_patient_by_session(db: Session, session_id: int) -> Optional[Patient]:
    session = db.query(RecordSession).filter(RecordSession.id == session_id).first()
    if not session:
        return None
    return db.query(Patient).filter(Patient.id == session.patient_id).first()


def get_patient_by_keycloak_id(db: Session, keycloak_id: str) -> Optional[Patient]:
    return (
        db.query(Patient)
        .filter(Patient.keycloak_id == keycloak_id, Patient.deleted_at.is_(None))
        .first()
    )


def create_system_alert(
    db: Session,
    doctor_id: int,
    patient_id: int,
    title: str,
    message: str,
    level: str = "WARNING",
) -> Alert:
    obj = Alert(
        doctor_id=doctor_id,
        patient_id=patient_id,
        alert_type="SYSTEM",
        alert_level=level,
        title=title,
        message=message,
        triggered_at=datetime.now(timezone.utc),
        status="CREATED",
    )
    return _commit(db, obj)


def create_alert(
    db: Session,
    doctor_id: int,
    patient_id: int,
    score: float,
    level: str = "WARNING",
) -> Alert:
    obj = Alert(
        doctor_id=doctor_id,
        patient_id=patient_id,
        alert_type="PREICTAL",
        alert_level=level,
        title="발작 전조 감지",
        message=f"발작 전조 예측 점수 {score:.3f} — 즉시 확인이 필요합니다.",
        triggered_at=datetime.now(timezone.utc),
        status="CREATED",
    )
    return _commit(db, obj)


def get_active_sessions_by_doctor(db: Session, doctor_id: int) -> list[RecordSession]:
    return (
        db.query(RecordSession)
        .join(Patient, RecordSession.patient_id == Patient.id)
        .filter(
            Patient.doctor_id == doctor_id,
            RecordSession.status.in_(["RECORDING", "TIMEOUT", "TIMEOUT_PROCESSING"]),
        )
        .all()
    )


def get_alerts_by_doctor(db: Session, doctor_id: int, status: str | None = None) -> list[Alert]:
    q = db.query(Alert).filter(Alert.doctor_id == doctor_id, Alert.deleted_at.is_(None))
    if status:
        q = q.filter(Alert.status == status)
    return q.order_by(Alert.triggered_at.desc()).all()


def mark_alert_read(db: Session, alert_id: int, doctor_id: int) -> Alert | None:
    alert = db.query(Alert).filter(Alert.id == alert_id, Alert.doctor_id == doctor_id, Alert.deleted_at.is_(None)).first()
    if not alert:
        return None
    alert.status = "READ"
    alert.read_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(alert)
    return alert


def create_lost_signal(db: Session, batch_id: int, seq_no: int, session_id: int, segment_seconds: int = 10) -> Signal:
    """누락 seq_no에 대한 LOST placeholder Signal + BatchSignal 생성."""
    obj = Signal(session_id=session_id, seq_no=seq_no, duration=segment_seconds, status="LOST")
    try:
        db.add(obj)
        db.flush()  # obj.id 확보
        bs = BatchSignal(
            signal_id=obj.id,
            batch_id=batch_id,
            seq_no=seq_no,
            created_at=datetime.now(timezone.utc),
        )
        db.add(bs)
        db.commit()
        db.refresh(obj)
        return obj
    except Exception:
        db.rollback()
        raise


def bulk_create_lost_signals(
    db: Session, batch_id: int, seq_nos: list[int], session_id: int, segment_seconds: int = 10
) -> None:
    """누락 구간 전체를 단일 트랜잭션으로 LOST placeholder 일괄 생성."""
    if not seq_nos:
        return
    now = datetime.now(timezone.utc)
    signals = [
        Signal(session_id=session_id, seq_no=seq, duration=segment_seconds, status="LOST")
        for seq in seq_nos
    ]
    try:
        db.add_all(signals)
        db.flush()  # signal id 일괄 확보
        db.add_all([
            BatchSignal(signal_id=s.id, batch_id=batch_id, seq_no=s.seq_no, created_at=now)
            for s in signals
        ])
        db.commit()
    except Exception:
        db.rollback()
        raise



def bulk_create_batch_signals(db: Session, batch_id: int, signals: list[dict]) -> None:
    """슬라이딩 윈도우 완성 시 batch_signal 레코드 bulk INSERT.

    signals: [{"signal_id": int, "seq_no": int}, ...]
    """
    now = datetime.now(timezone.utc)
    try:
        db.add_all([
            BatchSignal(signal_id=s["signal_id"], batch_id=batch_id, seq_no=s["seq_no"], created_at=now)
            for s in signals
        ])
        db.commit()
    except Exception:
        db.rollback()
        raise


def update_signal_status(db: Session, signal_id: int, status: str) -> None:
    try:
        db.query(Signal).filter(Signal.id == signal_id).update({"status": status})
        db.commit()
    except Exception:
        db.rollback()
        raise


def bulk_update_signal_status(db: Session, signal_ids: list[int], status: str) -> None:
    if not signal_ids:
        return
    try:
        db.query(Signal).filter(Signal.id.in_(signal_ids)).update({"status": status}, synchronize_session=False)
        db.commit()
    except Exception:
        db.rollback()
        raise


def bulk_update_feature_status(db: Session, feature_ids: list[int], status: str) -> None:
    if not feature_ids:
        return
    try:
        db.query(Feature).filter(Feature.id.in_(feature_ids)).update({"status": status}, synchronize_session=False)
        db.commit()
    except Exception:
        db.rollback()
        raise


def create_signal_with_batch(
    db: Session,
    session_id: int,
    seq_no: int,
    duration: int,
    batch_duration: int,
    start_at: Optional[datetime] = None,
    end_at: Optional[datetime] = None,
    file_path: Optional[str] = None,
    hash_value: Optional[str] = None,
    send_at: Optional[datetime] = None,
    received_at: Optional[datetime] = None,
    status: str = "BUFFERED",
) -> tuple[Signal, Batch]:
    if start_at is not None:
        start_at = ensure_aware_utc(start_at, field_name="start_at")
    if end_at is not None:
        end_at = ensure_aware_utc(end_at, field_name="end_at")
    if send_at is not None:
        send_at = ensure_aware_utc(send_at, field_name="send_at")
    if received_at is not None:
        received_at = ensure_aware_utc(received_at, field_name="received_at")

    signal = Signal(
        session_id=session_id,
        seq_no=seq_no,
        duration=duration,
        start_at=start_at,
        end_at=end_at,
        file_path=file_path,
        hash=hash_value,
        send_at=send_at,
        received_at=received_at,
        status=status,
    )
    batch = Batch(
        session_id=session_id,
        batch_duration=batch_duration,
        created_at=datetime.now(timezone.utc),
    )
    try:
        db.add(signal)
        db.add(batch)
        db.commit()
        db.refresh(signal)
        db.refresh(batch)
        return signal, batch
    except Exception:
        db.rollback()
        raise


def create_signal(
    db: Session,
    session_id: int,
    seq_no: int,
    duration: int,
    start_at: Optional[datetime] = None,
    end_at: Optional[datetime] = None,
    file_path: Optional[str] = None,
    hash_value: Optional[str] = None,
    send_at: Optional[datetime] = None,
    received_at: Optional[datetime] = None,
) -> Signal:
    if start_at is not None:
        start_at = ensure_aware_utc(start_at, field_name="start_at")
    if end_at is not None:
        end_at = ensure_aware_utc(end_at, field_name="end_at")
    if send_at is not None:
        send_at = ensure_aware_utc(send_at, field_name="send_at")
    if received_at is not None:
        received_at = ensure_aware_utc(received_at, field_name="received_at")

    obj = Signal(
        session_id=session_id,
        seq_no=seq_no,
        duration=duration,
        start_at=start_at,
        end_at=end_at,
        file_path=file_path,
        hash=hash_value,
        send_at=send_at,
        received_at=received_at,
        status="BUFFERED",
    )
    return _commit(db, obj)
