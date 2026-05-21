
from fastapi import APIRouter
from fast_api.api.v1 import auth
from .endpoints import preictal, session, result, audit, alert
from .endpoints.clinical import diary, emergency_contact, medication_diary, seizure_diary
from .endpoints.assignments import patient_assignment
from .endpoints.bookmark import hrv_bookmark

router_v1 = APIRouter()
router_v1.include_router(auth.router)
router_v1.include_router(preictal.router, prefix="/preictal", tags=["preictal"])
router_v1.include_router(session.router, prefix="/session", tags=["session"])
router_v1.include_router(result.router, prefix="/results", tags=["result"])
router_v1.include_router(medication_diary.router, prefix="/medication-diary", tags=["medication-diary"])
router_v1.include_router(seizure_diary.router, prefix="/seizure-diaries", tags=["seizure-diary"])
router_v1.include_router(emergency_contact.router, prefix="/emergency-contacts", tags=["emergency-contact"])
router_v1.include_router(diary.router, prefix="/diary", tags=["diary"])
router_v1.include_router(patient_assignment.router, prefix="/assignments", tags=["assignments"])
router_v1.include_router(audit.router, prefix="/audit-logs", tags=["audit"])
router_v1.include_router(hrv_bookmark.router, prefix="/bookmarks", tags=["bookmark"])
router_v1.include_router(alert.router, prefix="/alerts", tags=["alert"])
