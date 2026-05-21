from datetime import datetime

from pydantic import BaseModel, Field


class PatientAssignmentRequest(BaseModel):
    patient_id: int = Field(..., gt=0, examples=[12], description="\ubc30\uc815\ud560 \ud658\uc790 ID")


class PatientAssignmentData(BaseModel):
    patient_id: int = Field(..., examples=[12])
    patient_name: str = Field(..., examples=["\ud64d\uae38\ub3d9"])
    doctor_id: int = Field(..., examples=[3])
    doctor_name: str = Field(..., examples=["\uae40\uc758\uc0ac"])
    assigned_at: datetime = Field(..., examples=["2026-04-26T09:00:00Z"])


class PatientAssignmentResponse(BaseModel):
    status: str = Field(..., examples=["success"])
    message: str = Field(..., examples=["\ud658\uc790 \ubc30\uc815 \uc644\ub8cc"])
    data: PatientAssignmentData


class AssignedPatientItem(BaseModel):
    patient_id: int = Field(..., examples=[12])
    name: str = Field(..., examples=["\ud64d\uae38\ub3d9"])
    created_at: datetime = Field(..., examples=["2026-04-20T10:00:00Z"])


class AssignedPatientListData(BaseModel):
    total: int = Field(..., examples=[15])
    page: int = Field(..., examples=[1])
    size: int = Field(..., examples=[20])
    items: list[AssignedPatientItem]


class AssignedPatientListResponse(BaseModel):
    status: str = Field(..., examples=["success"])
    message: str = Field(..., examples=["\uc870\ud68c \uc131\uacf5"])
    data: AssignedPatientListData


class AssignedPatientDetailData(BaseModel):
    patient_id: int = Field(..., examples=[12])
    name: str = Field(..., examples=["\ud64d\uae38\ub3d9"])
    doctor_id: int = Field(..., examples=[3])
    doctor_name: str = Field(..., examples=["\uae40\uc758\uc0ac"])
    created_at: datetime = Field(..., examples=["2026-04-20T10:00:00Z"])


class AssignedPatientDetailResponse(BaseModel):
    status: str = Field(..., examples=["success"])
    message: str = Field(..., examples=["\uc870\ud68c \uc131\uacf5"])
    data: AssignedPatientDetailData


class PatientUnassignResponse(BaseModel):
    status: str = Field(..., examples=["success"])
    message: str = Field(..., examples=["\ubc30\uc815 \ud574\uc81c \uc644\ub8cc"])


class UnassignedPatientItem(BaseModel):
    patient_id: int = Field(..., examples=[8])
    name: str = Field(..., examples=["\uae40\ud658\uc790"])
    created_at: datetime = Field(..., examples=["2026-04-15T08:00:00Z"])


class UnassignedPatientListData(BaseModel):
    total: int = Field(..., examples=[5])
    page: int = Field(..., examples=[1])
    size: int = Field(..., examples=[20])
    items: list[UnassignedPatientItem]


class UnassignedPatientListResponse(BaseModel):
    status: str = Field(..., examples=["success"])
    message: str = Field(..., examples=["\uc870\ud68c \uc131\uacf5"])
    data: UnassignedPatientListData
