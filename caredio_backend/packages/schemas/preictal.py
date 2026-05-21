
# packages/schemas/preictal.py

import uuid
from datetime import datetime
from fastapi import UploadFile, File, Form
from pydantic import BaseModel, Field
from typing import Dict, Any, Optional, List


# from ..db.models.enum import JobStatusEnum
from ..db.models.preictal import Predict



# =============================================================================================
# Recording: Input / Ontput 관련

'''

# Start Recording
class RecordingCreate(BaseModel):
    subject_id: str = Field(...)
    upload_type: str = Field(...)
    fs: int = Field(...)
    start_time: datetime



class RecordingResponse(BaseModel):
    subject_id: str = Field(...)
    recording_id: int = Field(...)
    status: JobStatusEnum = Field(...)
    message: str



# --------------------------------------------------------------
# Stop Recording

class RecordingStopResponse(BaseModel):
    recording_id: int = Field(...)
    final_seq_no: int = Field(...)
    status: JobStatusEnum = Field(...)
    message: str



# --------------------------------------------------------------
# Segment 관련
class SegmentCreate(BaseModel):
    seq_no: int = Field(...)
    start_time: datetime = Field(...)   # UTC
    duration: int = Field(...)
    fs: int = Field(...)
    data: Dict[str, Any]  # signal 뿐 아니라, accel, temp 등 확장성 고려



class SegmentResponse(BaseModel):
    recording_id: int
    seq_no: int
    status: str
    message: str



class HRVSchema(BaseModel):
    id: Optional[int] = None # id: int | None = None (Python 3.10+)
    recording_id: int
    start_seq_no: int
    end_seq_no: int
    features: Dict[str, Any]  # hrv features
    measured_at: datetime
    processing_time: Optional[float] = None



class PredictSchema(BaseModel):
    id: Optional[int] = None # id: int | None = None (Python 3.10+)
    recording_id: int
    start_hrv_id: int
    end_hrv_id: int
    model_type: str
    score: float
    measured_at: datetime
    processing_time: Optional[float] = None



# --------------------------------------------------------------
# Request Result
class ResultRequest(BaseModel):
    recording_id: int = Field(...)
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None



# timestamp별 result값
class SegmentResult(BaseModel):
    timestamp: datetime = Field(...)                    # UTC
    hrv_features: Dict[str, Any]
    model_type: str
    predict_score: float
    # state: StateEnum
    # model_config = ConfigDict(from_attributes=True, extra='ignore')    # 입력 데이터(dict)에 정의되지 않은 필드가 있어도 무시하고 에러를 내지 않음



class ResultResponse(BaseModel):
    recording_id: int
    results: Optional[List[SegmentResult]] | None
    ictal_list: Optional[List] | None
    status: JobStatusEnum
    message: str



'''

