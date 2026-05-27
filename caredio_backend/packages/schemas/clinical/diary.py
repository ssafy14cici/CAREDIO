from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class DiaryMedicineItem(BaseModel):
    medicineDiary_id: int = Field(..., examples=[1])
    medicine_name: str = Field(..., examples=["페니토인"])
    dosage: int | None = Field(None, examples=[3])
    taken_at: datetime = Field(..., examples=["2026-04-22T11:11:11Z"])
    unit: str | None = Field(None, examples=["mg"])


class DiarySeizureItem(BaseModel):
    seizureDiary_id: int = Field(..., examples=[1])
    start_at: datetime = Field(..., examples=["2026-04-25T14:30:00Z"])
    duration_sec: int = Field(..., examples=[120])
    category: str = Field(..., examples=["CONVULSIVE"])
    intensity: str = Field(..., examples=["MODERATE"])
    is_warning: bool = Field(..., examples=[False])
    trigger: str | None = Field(None, examples=["수면 부족"])


class DiarySearchData(BaseModel):
    medicines: list[DiaryMedicineItem]
    seizureDiaries: list[DiarySeizureItem]


class DiarySearchEnvelope(BaseModel):
    status: str = Field("success", examples=["success"])
    message: str = Field("일지 조회 완료", examples=["일지 조회 완료"])
    data: DiarySearchData


class DiaryMonthlyItem(BaseModel):
    diary_type: Literal["medicine", "seizure"] = Field(..., examples=["seizure"])
    diary_id: int = Field(..., examples=[1])
    occurred_at: datetime = Field(..., examples=["2026-05-01T09:00:00Z"])
    medicine: DiaryMedicineItem | None = None
    seizure: DiarySeizureItem | None = None


class DiaryMonthlyData(BaseModel):
    year: int = Field(..., examples=[2026])
    month: int = Field(..., examples=[5])
    total: int = Field(..., examples=[3])
    items: list[DiaryMonthlyItem]


class DiaryMonthlyEnvelope(BaseModel):
    status: str = Field("success", examples=["success"])
    message: str = Field("Monthly diary search completed.", examples=["Monthly diary search completed."])
    data: DiaryMonthlyData
