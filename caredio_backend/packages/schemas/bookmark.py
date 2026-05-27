from datetime import datetime, timezone
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, ConfigDict
from packages.core.datetime_utils import ensure_aware_utc

HRV_METRIC = Literal[
    "MeanNN", "SDNN", "RMSSD", "pNN20", "pNN50",
    "LF", "HF", "LFHF",
    "SD1", "SD2", "SD1SD2",
    "ApEn", "SampEn", "DFA1", "CorrDim", "MSE",
]


class HrvBookmarkCreate(BaseModel):
    session_id: int
    start_at: datetime = Field(..., description="구간 시작 (UTC)")
    end_at: datetime   = Field(..., description="구간 끝 (UTC)")
    note: Optional[str] = Field(None, max_length=1000)
    hrv_metric: Optional[HRV_METRIC] = Field(None, description="HRV 지표")

    @field_validator("start_at", "end_at")
    @classmethod
    def validate_tz(cls, v: datetime) -> datetime:
        return ensure_aware_utc(v, field_name="datetime")

    @field_validator("end_at")
    @classmethod
    def validate_end_after_start(cls, v: datetime, info) -> datetime:
        start = info.data.get("start_at")
        if start and v <= start:
            raise ValueError("end_at은 start_at 이후여야 합니다.")
        return v


class HrvBookmarkUpdate(BaseModel):
    note: Optional[str] = Field(None, max_length=1000)


class HrvBookmarkResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: int
    doctor_id: int
    start_at: datetime
    end_at: datetime
    note: Optional[str]
    hrv_metric: Optional[str]
    created_at: datetime
