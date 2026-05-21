from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Boolean, ForeignKey, DateTime, Text
from sqlalchemy.dialects.postgresql import JSONB

from ..session import Base, AuditBase


class EnumCodeGroup(Base):
    __tablename__ = "enum_code_group"

    group_code = Column(String(50),  primary_key=True)
    group_name = Column(String(100), nullable=False)
    is_use     = Column(Boolean,     nullable=False, default=True)


class EnumCodeDetail(Base):
    __tablename__ = "enum_code_detail"

    group_code        = Column(String(50),  ForeignKey("enum_code_group.group_code"), primary_key=True)
    group_code_detail = Column(String(50),  primary_key=True)
    code_name         = Column(String(100), nullable=False)


class Config(Base):
    __tablename__ = "config"

    id = Column(Integer, primary_key=True, autoincrement=True)
    model_id = Column(Integer, ForeignKey("model.id"), nullable=False)
    redis_signals_max_count = Column(Integer, nullable=True)
    redis_features_max_count = Column(Integer, nullable=True)
    soft_time_limit_sec = Column(Integer, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=True)


class Audit(AuditBase):
    __tablename__ = "audit"
    id = Column(Integer, primary_key=True, autoincrement=True)
    keycloak_id = Column(String(36), nullable=True)
    task_id = Column(Text, nullable=False)
    request_id = Column(Text, nullable=True)
    session_id = Column(Integer, nullable=True)
    task_name = Column(String(100), nullable=False)
    service_name = Column(String(50), nullable=False)
    result = Column(String(20), nullable=False)
    content = Column(JSONB, nullable=True)
    access_log_path = Column(String(255), nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    completed_at = Column(DateTime(timezone=True), nullable=True)
