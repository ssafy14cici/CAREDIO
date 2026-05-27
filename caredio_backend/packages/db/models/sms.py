import enum
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Float, ForeignKey, Integer, String, Text

from ..session import Base


class SmsStatusEnum(str, enum.Enum):
    QUEUED = "QUEUED"
    SENT = "SENT"
    FAILED = "FAILED"


class SmsMessage(Base):
    __tablename__ = "sms_message"

    id = Column(Integer, primary_key=True, autoincrement=True)
    patient_id = Column(Integer, ForeignKey("patient.id"), nullable=False, index=True)
    emergency_contact_id = Column(Integer, ForeignKey("emergency_contact.id"), nullable=True, index=True)
    to_number = Column(String(20), nullable=False)
    message = Column(Text, nullable=False)
    alert_page_url = Column(Text, nullable=False)
    latitude = Column(Float, nullable=False)
    longitude = Column(Float, nullable=False)
    occurred_at = Column(DateTime(timezone=True), nullable=False)
    status = Column(String(50), nullable=False, default=SmsStatusEnum.QUEUED.value, index=True)
    provider = Column(String(50), nullable=False, default="solapi")
    task_id = Column(String(155), nullable=True)
    provider_response = Column(Text, nullable=True)
    error_message = Column(Text, nullable=True)
    sent_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), nullable=True)
