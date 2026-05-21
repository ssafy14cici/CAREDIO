import enum
from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Float, Text, ForeignKey, Index, UniqueConstraint, DateTime

from ..session import Base


# ── 참고: signal ↔ batch 관계는 슬라이딩 윈도우 도입으로 1:N → M:N 으로 바뀌었고,
#         batch_signal junction 테이블이 그 매핑을 담당한다. (한 signal 이 여러 window 에 속함)


class RecordSessionStatusEnum(str, enum.Enum):
    RECORDING = "RECORDING"
    TIMEOUT = "TIMEOUT"
    TIMEOUT_PROCESSING = "TIMEOUT_PROCESSING"
    COMPLETING = "COMPLETING"
    COMPLETING_WITH_TIMEOUT = "COMPLETING_WITH_TIMEOUT"
    SUPERSEDING = "SUPERSEDING"
    COMPLETED = "COMPLETED"
    COMPLETED_WITH_GAP = "COMPLETED_WITH_GAP"
    COMPLETED_WITH_TIMEOUT = "COMPLETED_WITH_TIMEOUT"
    COMPLETED_AS_SUPERSEDED = "COMPLETED_AS_SUPERSEDED"
    TERMINATED_BY_TIMEOUT = "TERMINATED_BY_TIMEOUT"
    FAILED = "FAILED"


# class SignalStatusEnum(str, enum.Enum):
#     WAITING = "WAITING"
#     BUFFERED = "BUFFERED"
#     QUEUED = "QUEUED"
#     DONE = "DONE"
#     DELAYED = "DELAYED"
#     POOR = "POOR"
#     UNRELIABLE = "UNRELIABLE"
#     LOST = "LOST"
#     DROPPED = "DROPPED"


# class PreprocessingStatusEnum(str, enum.Enum):
#     WAITING = "WAITING"
#     DONE = "DONE"
#     POOR = "POOR"


class RecordSession(Base):
    __tablename__ = "session"

    id = Column(Integer, primary_key=True, autoincrement=True)
    patient_id = Column(Integer, ForeignKey("patient.id"), nullable=False)
    start_at = Column(DateTime(timezone=True), nullable=True)
    end_at = Column(DateTime(timezone=True), nullable=True)
    upload_type = Column(String(50), default="stream", nullable=True)
    fs = Column(Integer, nullable=True)
    final_seq_no = Column(Integer, nullable=True)
    file_path = Column(String(200), nullable=False, default="")
    status = Column(String(50), nullable=False, default=RecordSessionStatusEnum.RECORDING.value)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class Batch(Base):
    __tablename__ = "batch"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(Integer, ForeignKey("session.id"), nullable=False, index=True)
    batch_duration = Column(Integer, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=True)


class Preprocessing(Base):
    """batch 와 1:1 (shared PK)."""
    __tablename__ = "preprocessing"

    id = Column(Integer, ForeignKey("batch.id"), primary_key=True)
    processing_duration = Column(Float, nullable=True)
    measured_at = Column(DateTime(timezone=True), nullable=True)
    hash = Column(Text, nullable=False, default="")
    file_path = Column(Text, nullable=False, default="")
    status = Column(String(50), nullable=True, default="WAITING")
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class Signal(Base):
    """원본 신호 1건. batch 와는 batch_signal junction 으로 M:N."""
    __tablename__ = "signal"
    __table_args__ = (
        Index("ix_signal_session_seq", "session_id", "seq_no"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(Integer, ForeignKey("session.id"), nullable=False)
    seq_no = Column(Integer, nullable=False)
    start_at = Column(DateTime(timezone=True), nullable=True)
    end_at = Column(DateTime(timezone=True), nullable=True)
    duration = Column(Integer, nullable=False)
    file_path = Column(Text, nullable=True)
    hash = Column(Text, nullable=True)
    status = Column(String(50), nullable=True, default="WAITING")
    send_at = Column(DateTime(timezone=True), nullable=True)
    received_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class BatchSignal(Base):
    """batch ↔ signal 다대다 junction (sliding window).

    같은 signal 이 여러 window(batch) 에 속할 수 있고,
    batch 안에서의 순서는 seq_no 로 유지한다.
    """
    __tablename__ = "batch_signal"
    __table_args__ = (
        UniqueConstraint("batch_id", "seq_no", name="uq_batch_signal_batch_seq"),
        Index("ix_batch_signal_batch_seq", "batch_id", "seq_no"),
    )

    signal_id = Column(Integer, ForeignKey("signal.id"), primary_key=True)
    batch_id = Column(Integer, ForeignKey("batch.id"), primary_key=True)
    seq_no = Column(Integer, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
