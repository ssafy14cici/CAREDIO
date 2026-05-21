from pydantic import BaseModel, Field


class StartRecordRequest(BaseModel):
    fs: int = Field(..., gt=0, description="Sampling frequency in Hz")


class StartRecordResponse(BaseModel):
    session_id: int
    status: str
    message: str


class SendRecordResponse(BaseModel):
    session_id: int
    seq_no: int
    signal_id: int
    status: str
    message: str


class FinishRecordRequest(BaseModel):
    session_id: int = Field(..., gt=0)
    final_seq_no: int = Field(..., ge=0)


class FinishRecordResponse(BaseModel):
    session_id: int
    final_seq_no: int
    status: str
    message: str
