from datetime import datetime, date, timezone
from typing import Optional

from pydantic import BaseModel, Field, field_validator, ConfigDict
from packages.core.datetime_utils import ensure_aware_utc

VALID_CATEGORY = {"CONVULSIVE", "NON_CONVULSIVE", "UNKNOWN"}
VALID_INTENSITY = {"MILD", "MODERATE", "SEVERE", "UNCERTAIN"}


class SeizureDiaryCreate(BaseModel):
    start_at: datetime = Field(..., description="발작 시작 시각 (UTC)")
    duration_sec: int = Field(..., description="지속 시간(초), 0 이상")
    category: str = Field(..., description="CONVULSIVE | NON_CONVULSIVE | UNKNOWN")
    seizure_type: str = Field(..., description="발작 유형 (자유 입력)")
    intensity: str = Field(..., description="MILD | MODERATE | SEVERE | UNCERTAIN")
    is_warning: bool = Field(..., description="경고 여부")
    trigger: Optional[str] = Field(None, max_length=150)
    location: Optional[str] = Field(None, max_length=200)
    content: Optional[str] = Field(None, max_length=1000)
    note: Optional[str] = Field(None, max_length=1000)

    @field_validator("start_at")
    @classmethod
    def validate_start_at(cls, v: datetime) -> datetime:
        v = ensure_aware_utc(v, field_name="start_at")
        if v > datetime.now(timezone.utc):
            raise ValueError("발작 시작 시각은 현재 이전이어야 합니다.")
        return v

    @field_validator("duration_sec")
    @classmethod
    def validate_duration_sec(cls, v: int) -> int:
        if v < 0:
            raise ValueError("지속 시간은 0 이상이어야 합니다.")
        return v

    @field_validator("category")
    @classmethod
    def validate_category(cls, v: str) -> str:
        if v not in VALID_CATEGORY:
            raise ValueError(f"category는 {sorted(VALID_CATEGORY)} 중 하나여야 합니다.")
        return v

    @field_validator("intensity")
    @classmethod
    def validate_intensity(cls, v: str) -> str:
        if v not in VALID_INTENSITY:
            raise ValueError(f"intensity는 {sorted(VALID_INTENSITY)} 중 하나여야 합니다.")
        return v


class SeizureDiaryUpdate(BaseModel):
    start_at: Optional[datetime] = None
    duration_sec: Optional[int] = None
    category: Optional[str] = None
    seizure_type: Optional[str] = None
    intensity: Optional[str] = None
    is_warning: Optional[bool] = None
    trigger: Optional[str] = Field(None, max_length=150)
    location: Optional[str] = Field(None, max_length=200)
    content: Optional[str] = Field(None, max_length=1000)
    note: Optional[str] = Field(None, max_length=1000)

    @field_validator("start_at")
    @classmethod
    def validate_start_at(cls, v: Optional[datetime]) -> Optional[datetime]:
        if v is None:
            return v
        v = ensure_aware_utc(v, field_name="start_at")
        if v > datetime.now(timezone.utc):
            raise ValueError("발작 시작 시각은 현재 이전이어야 합니다.")
        return v

    @field_validator("duration_sec")
    @classmethod
    def validate_duration_sec(cls, v: Optional[int]) -> Optional[int]:
        if v is not None and v < 0:
            raise ValueError("지속 시간은 0 이상이어야 합니다.")
        return v

    @field_validator("category")
    @classmethod
    def validate_category(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in VALID_CATEGORY:
            raise ValueError(f"category는 {sorted(VALID_CATEGORY)} 중 하나여야 합니다.")
        return v

    @field_validator("intensity")
    @classmethod
    def validate_intensity(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in VALID_INTENSITY:
            raise ValueError(f"intensity는 {sorted(VALID_INTENSITY)} 중 하나여야 합니다.")
        return v


class SeizureDiaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    patient_id: int
    start_at: datetime
    duration_sec: int
    category: str
    seizure_type: str
    intensity: str
    is_warning: bool
    trigger: Optional[str]
    location: Optional[str]
    content: Optional[str]
    note: Optional[str]
    created_at: datetime


class SeizureDiaryCreateEnvelope(BaseModel):
    status: str
    message: str
    data: SeizureDiaryResponse


class SeizureDiaryDetailEnvelope(BaseModel):
    status: str
    message: str
    data: SeizureDiaryResponse


class SeizureDiaryUpdateEnvelope(BaseModel):
    status: str
    message: str
    data: SeizureDiaryResponse


class SeizureDiaryDeleteData(BaseModel):
    id: str
    deleted_at: str


class SeizureDiaryDeleteEnvelope(BaseModel):
    status: str
    message: str
    data: SeizureDiaryDeleteData
