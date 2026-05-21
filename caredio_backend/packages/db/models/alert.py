import enum
from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, ForeignKey, DateTime

from ..session import Base


# class AlertLevelEnum(str, enum.Enum):
#     INFO = "INFO"
#     WARNING = "WARNING"
#     CRITICAL = "CRITICAL"


# class AlertStatusEnum(str, enum.Enum):
#     CREATED = "CREATED"
#     READ = "READ"
#     DELETED = "DELETED"


class Alert(Base):
    __tablename__ = "alert"

    id = Column(Integer, primary_key=True, autoincrement=True)
    doctor_id = Column(Integer, ForeignKey("doctor.id"), nullable=False)
    patient_id = Column(Integer, ForeignKey("patient.id"), nullable=False)
    alert_type = Column(String(50), nullable=False)
    alert_level = Column(String(50), nullable=True)
    title = Column(String(50), nullable=True)
    message = Column(String(200), nullable=False)
    triggered_at = Column(DateTime(timezone=True), nullable=True)
    read_at = Column(DateTime(timezone=True), nullable=True)
    status = Column(String(50), nullable=False, default="CREATED")
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    deleted_at = Column(DateTime(timezone=True), nullable=True)
