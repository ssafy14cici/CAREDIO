import enum
from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Text, Boolean, ForeignKey, DateTime

from ..session import Base


# class SeizureCategoryEnum(str, enum.Enum):
#     CONVULSIVE = "CONVULSIVE"
#     NON_CONVULSIVE = "NON_CONVULSIVE"
#     UNKNOWN = "UNKNOWN"


# class SeizureIntensityEnum(str, enum.Enum):
#     MILD = "MILD"
#     MODERATE = "MODERATE"
#     SEVERE = "SEVERE"
#     UNCERTAIN = "UNCERTAIN"


class MedicationUnitEnum(str, enum.Enum):
    mg = "mg"
    ml = "ml"
    g = "g"


class SeizureDiary(Base):
    __tablename__ = "seizure_diary"

    id = Column(Integer, primary_key=True, autoincrement=True)
    patient_id = Column(Integer, ForeignKey("patient.id"), nullable=False, index=True)
    content = Column(String(1000), nullable=True)
    start_at = Column(DateTime(timezone=True), nullable=False)
    duration_sec = Column(Integer, nullable=False)
    category = Column(String(50), nullable=False)
    seizure_type = Column("type", String(50), nullable=False)
    intensity = Column(String(50), nullable=False)
    trigger = Column(String(150), nullable=True)
    note = Column(String(1000), nullable=True)
    location = Column(String(200), nullable=True)
    is_warning = Column(Boolean, nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    deleted_at = Column(DateTime(timezone=True), nullable=True)


class MedicationDiary(Base):
    __tablename__ = "medication_diary"

    id = Column(Integer, primary_key=True, autoincrement=True)
    patient_id = Column(Integer, ForeignKey("patient.id"), nullable=False)
    medicine_name = Column(String(100), nullable=False)
    dosage = Column(Integer, nullable=True)
    taken_at = Column(DateTime(timezone=True), nullable=False)
    unit = Column(String(10), nullable=True)
    note = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), nullable=True)
    deleted_at = Column(DateTime(timezone=True), nullable=True)


class HrvBookmark(Base):
    __tablename__ = "hrv_bookmark"

    id = Column(Integer, primary_key=True, autoincrement=True)
    doctor_id = Column(Integer, ForeignKey("doctor.id"), nullable=False)
    session_id = Column(Integer, ForeignKey("session.id"), nullable=False)
    start_at = Column(DateTime(timezone=True), nullable=False)
    end_at = Column(DateTime(timezone=True), nullable=False)
    note = Column(String(1000), nullable=True)
    hrv_metric = Column(String(50), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


class EmergencyContact(Base):
    __tablename__ = "emergency_contact"

    id = Column(Integer, primary_key=True, autoincrement=True)
    patient_id = Column(Integer, ForeignKey("patient.id"), nullable=False, index=True)
    phone_number = Column(String(20), nullable=True)
    relationship = Column(String(50), nullable=True)
    contact_name = Column(String(100), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), nullable=True)
    deleted_at = Column(DateTime(timezone=True), nullable=True)
