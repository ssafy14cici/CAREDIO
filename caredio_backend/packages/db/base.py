# packages/db/base.py
# 이 파일을 import 하면 모든 ORM 모델이 각자의 metadata에 등록된다.
# - Base.metadata     → APP_DB 모델 (세션, 환자, 분석, 알림 등)
# - AuditBase.metadata → AUDIT_DB 모델 (audit 테이블 단독)

from .session import Base, AuditBase
from .models.user import Doctor, Patient
from .models.recording import RecordSession, Batch, Preprocessing, Signal, BatchSignal
from .models.analysis import AIModel, Feature, PredictResult, PredictFeature
from .models.clinical import SeizureDiary, MedicationDiary, HrvBookmark, EmergencyContact
from .models.alert import Alert
from .models.sms import SmsMessage
from .models.system import Config, Audit, EnumCodeGroup, EnumCodeDetail

__all__ = [
    "Base", "AuditBase",
    "Doctor", "Patient",
    "RecordSession", "Batch", "Preprocessing", "Signal", "BatchSignal",
    "AIModel", "Feature", "PredictResult", "PredictFeature",
    "SeizureDiary", "MedicationDiary", "HrvBookmark", "EmergencyContact",
    "Alert", "SmsMessage",
    "Config", "Audit",
    "EnumCodeGroup", "EnumCodeDetail",
]
