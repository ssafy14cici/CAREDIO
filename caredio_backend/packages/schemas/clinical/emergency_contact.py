from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class EmergencyContactCreate(BaseModel):
    contact_name: Optional[str] = Field(default=None, max_length=100)
    phone_number: Optional[str] = Field(default=None, max_length=20)
    relationship: Optional[str] = Field(default=None, max_length=50)

    @model_validator(mode="after")
    def require_contact_value(self):
        if not (self.contact_name or self.phone_number or self.relationship):
            raise ValueError("At least one contact field is required.")
        return self


class EmergencyContactUpdate(BaseModel):
    contact_name: Optional[str] = Field(default=None, max_length=100)
    phone_number: Optional[str] = Field(default=None, max_length=20)
    relationship: Optional[str] = Field(default=None, max_length=50)


class EmergencyContactResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    patient_id: int
    contact_name: Optional[str]
    phone_number: Optional[str]
    relationship: Optional[str]
    created_at: datetime
    updated_at: Optional[datetime]


class EmergencyContactListData(BaseModel):
    items: list[EmergencyContactResponse]


class EmergencyContactDeleteData(BaseModel):
    id: str
    deleted_at: str


class EmergencyContactNotifyRequest(BaseModel):
    message: Optional[str] = Field(default=None, min_length=1, max_length=1500)
    latitude: float = Field(..., ge=-90, le=90)
    longitude: float = Field(..., ge=-180, le=180)
    occurred_at: datetime

    @field_validator("occurred_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("occurred_at must include timezone offset.")
        return value


class EmergencyContactNotifyData(BaseModel):
    queued_count: int
    contact_ids: list[int]
    sms_message_ids: list[int]
    alert_page_url: str


class EmergencyContactCreateEnvelope(BaseModel):
    status: str
    message: str
    data: EmergencyContactResponse


class EmergencyContactListEnvelope(BaseModel):
    status: str
    message: str
    data: EmergencyContactListData


class EmergencyContactDetailEnvelope(BaseModel):
    status: str
    message: str
    data: EmergencyContactResponse


class EmergencyContactUpdateEnvelope(BaseModel):
    status: str
    message: str
    data: EmergencyContactResponse


class EmergencyContactDeleteEnvelope(BaseModel):
    status: str
    message: str
    data: EmergencyContactDeleteData


class EmergencyContactNotifyEnvelope(BaseModel):
    status: str
    message: str
    data: EmergencyContactNotifyData
