from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field, field_validator

from ...db.models.clinical import MedicationUnitEnum
from ...core.datetime_utils import ensure_aware_utc


class MedicationDiaryCreateRequest(BaseModel):
    medicine_name: str = Field(..., max_length=100, description="약품명")
    dosage: Optional[int] = Field(default=None, description="1회 복용량")
    unit: Optional[MedicationUnitEnum] = Field(default=None, description="복용 단위 (mg / ml / l)")
    taken_at: datetime = Field(..., description="복약 시간 (UTC)")
    note: Optional[str] = Field(default=None, description="메모")

    @field_validator("taken_at")
    @classmethod
    def validate_taken_at(cls, v: datetime) -> datetime:
        return ensure_aware_utc(v, field_name="taken_at")


class MedicationDiaryUpdateRequest(BaseModel):
    medicine_name: Optional[str] = Field(default=None, max_length=100)
    dosage: Optional[int] = Field(default=None)
    unit: Optional[MedicationUnitEnum] = Field(default=None)
    taken_at: Optional[datetime] = Field(default=None)
    note: Optional[str] = Field(default=None)

    @field_validator("taken_at")
    @classmethod
    def validate_taken_at(cls, v: Optional[datetime]) -> Optional[datetime]:
        if v is None:
            return None
        return ensure_aware_utc(v, field_name="taken_at")

    class Config:
        from_attributes = True


class MedicationDiaryResponse(BaseModel):
    id: int
    patient_id: int
    medicine_name: str
    dosage: Optional[int]
    unit: Optional[MedicationUnitEnum]
    taken_at: datetime
    note: Optional[str]
    created_at: datetime
    updated_at: Optional[datetime]

    class Config:
        from_attributes = True


class MedicationDiaryListResponse(BaseModel):
    items: list[MedicationDiaryResponse]
