import enum
from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Float, ForeignKey, DateTime
from sqlalchemy.dialects.postgresql import JSONB

from ..session import Base


# class FeatureStatusEnum(str, enum.Enum):
#     QUEUED = "QUEUED"
#     DONE = "DONE"
#     DROPPED = "DROPPED"


# class PredictResultStatusEnum(str, enum.Enum):
#     WAITING = "WAITING"
#     DONE = "DONE"
#     FAILED = "FAILED"


class AIModel(Base):
    __tablename__ = "model"

    id = Column(Integer, primary_key=True, autoincrement=True)
    model_name = Column(String(100), nullable=True)
    model_version = Column(String(10), nullable=True)
    system_name = Column(String(100), nullable=True)
    system_version = Column(String(10), nullable=True)
    indication = Column(String(100), nullable=True)
    description = Column(String(500), nullable=True)
    limitation = Column(String(500), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class Feature(Base):
    """batch 와 1:1 (shared PK)."""
    __tablename__ = "feature"

    id = Column(Integer, ForeignKey("batch.id"), primary_key=True)
    features = Column(JSONB, nullable=False)
    status = Column(String(50), nullable=False, default="QUEUED")
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class PredictResult(Base):
    __tablename__ = "predict_result"

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(Integer, ForeignKey("session.id"), nullable=False)
    model_id = Column(Integer, ForeignKey("model.id"), nullable=False)
    score = Column(Float, nullable=True)
    processing_duration = Column(Float, nullable=True)
    status = Column(String(50), nullable=True)
    measured_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class PredictFeature(Base):
    """predict_result ↔ feature 다대다 중간 테이블."""
    __tablename__ = "predict_feature"

    predict_result_id = Column(Integer, ForeignKey("predict_result.id"), primary_key=True)
    feature_id = Column(Integer, ForeignKey("feature.id"), primary_key=True)
    feature_seq_no = Column(Integer, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
