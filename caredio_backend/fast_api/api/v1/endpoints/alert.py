# fast_api/api/v1/endpoints/alert.py

import asyncio
import json
from datetime import datetime, timezone

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from fast_api.api.dependencies import require_role
from packages.core.audit.log_helper import access_log, access_step
from packages.core.auth_user import AuthUser
from packages.core.datetime_utils import utc_isoformat
from packages.core.realtime_events import publish_doctor_event, get_doctor_channel
from packages.core.redis_client import get_redis
from packages.core.security import claims_to_auth_user, verify_token
from packages.db.session import get_db
from packages.db.models.user import Doctor, Patient
from packages.db.crud.caredio import get_alerts_by_doctor, mark_alert_read, create_alert, get_active_sessions_by_doctor

log = structlog.get_logger("alert")

router = APIRouter()


def _get_doctor(db: Session, current_user: AuthUser, task_name: str) -> Doctor:
    doctor = db.query(Doctor).filter(Doctor.keycloak_id == current_user.sub).first()
    if not doctor:
        access_step("doctor not found", step="validation_failed", task_name=task_name, level="warning", reason="doctor_not_found", keycloak_id=current_user.sub)
        raise HTTPException(status_code=404, detail="Doctor not found")
    return doctor


def _alert_dict(alert) -> dict:
    return {
        "alert_id": alert.id,
        "alert_type": alert.alert_type,
        "alert_level": alert.alert_level,
        "title": alert.title,
        "message": alert.message,
        "status": alert.status,
        "patient_id": alert.patient_id,
        "triggered_at": utc_isoformat(alert.triggered_at),
        "read_at": utc_isoformat(alert.read_at),
    }


async def _get_ws_doctor(websocket: WebSocket, doctor_id: int, db: Session) -> Doctor | None:
    client_ip = websocket.client.host if websocket.client else None
    token = websocket.query_params.get("token")
    authorization = websocket.headers.get("authorization")

    if not token and authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1]

    if not token:
        access_step("ws token missing", step="ws_auth_failed", task_name="alert.ws", level="warning", doctor_id=doctor_id, client_ip=client_ip, reason="token_missing")
        await websocket.send_text(json.dumps({
            "status": "error",
            "event_type": "UNAUTHORIZED",
            "data": {"reason": "token_missing"},
        }))
        await websocket.close(code=1008)
        return None

    try:
        current_user = claims_to_auth_user(await verify_token(token))
    except HTTPException as exc:
        access_step("ws token invalid", step="ws_auth_failed", task_name="alert.ws", level="warning", doctor_id=doctor_id, client_ip=client_ip, reason="token_invalid")
        await websocket.send_text(json.dumps({
            "status": "error",
            "event_type": "UNAUTHORIZED",
            "data": {"detail": exc.detail},
        }))
        await websocket.close(code=1008)
        return None

    if "doctor" not in current_user.roles:
        access_step("ws role forbidden", step="ws_auth_failed", task_name="alert.ws", level="warning", doctor_id=doctor_id, client_ip=client_ip, keycloak_id=current_user.sub, reason="doctor_role_required")
        await websocket.send_text(json.dumps({
            "status": "error",
            "event_type": "FORBIDDEN",
            "data": {"reason": "doctor_role_required"},
        }))
        await websocket.close(code=1008)
        return None

    doctor = db.query(Doctor).filter(Doctor.keycloak_id == current_user.sub).first()
    if not doctor:
        access_step("ws doctor not found", step="ws_doctor_not_found", task_name="alert.ws", level="warning", doctor_id=doctor_id, client_ip=client_ip, keycloak_id=current_user.sub)
        await websocket.send_text(json.dumps({
            "status": "error",
            "event_type": "DOCTOR_NOT_FOUND",
            "data": {"doctor_id": doctor_id},
        }))
        await websocket.close(code=1008)
        return None

    if doctor.id != doctor_id:
        access_step("ws doctor mismatch", step="ws_auth_failed", task_name="alert.ws", level="warning", doctor_id=doctor_id, authenticated_doctor_id=doctor.id, client_ip=client_ip, keycloak_id=current_user.sub, reason="doctor_id_mismatch")
        await websocket.send_text(json.dumps({
            "status": "error",
            "event_type": "FORBIDDEN",
            "data": {"reason": "doctor_id_mismatch"},
        }))
        await websocket.close(code=1008)
        return None

    return doctor


@router.get("")
@access_log(task_name="alert.list")
def list_alerts(
    status: str | None = Query(None, description="CREATED | READ (없으면 전체)"),
    current_user: AuthUser = Depends(require_role("doctor")),
    db: Session = Depends(get_db),
):
    """
    의사 본인의 알림 목록 조회.
    status=CREATED 로 필터하면 읽지 않은 알림만 반환.
    """
    doctor = _get_doctor(db, current_user, task_name="alert.list")
    alerts = get_alerts_by_doctor(db, doctor.id, status=status)
    access_step("alert list query result", step="query_result", task_name="alert.list", doctor_id=doctor.id, status_filter=status, returned=len(alerts))
    return {
        "status": "success",
        "data": {"alerts": [_alert_dict(a) for a in alerts]},
    }


class _TestAlertBody(BaseModel):
    patient_id: int
    score: float = Field(..., ge=0.0, le=1.0, description="예측 score (0.5 이상이어야 알림 발생)")


@router.post("/test")
@access_log(task_name="alert.test")
def test_alert(
    body: _TestAlertBody,
    current_user: AuthUser = Depends(require_role("doctor")),
    db: Session = Depends(get_db),
):
    """테스트용: score를 직접 지정해 alert DB INSERT + WS push까지 전체 흐름 확인."""
    doctor = _get_doctor(db, current_user, task_name="alert.test")

    patient = db.query(Patient).filter(Patient.id == body.patient_id, Patient.doctor_id == doctor.id).first()
    if not patient:
        access_step("patient not found", step="validation_failed", task_name="alert.test", level="warning", reason="patient_not_found", patient_id=body.patient_id, doctor_id=doctor.id)
        raise HTTPException(status_code=404, detail="Patient not found")

    level = "CRITICAL" if body.score >= 0.8 else "WARNING"
    alert = create_alert(db, doctor.id, patient.id, body.score, level=level)
    publish_doctor_event(
        doctor_id=doctor.id,
        event_type="ALERT_CREATED",
        data={
            "alert_id": alert.id,
            "alert_level": level,
            "title": alert.title,
            "message": alert.message,
            "patient_id": patient.id,
            "session_id": None,
            "score": body.score,
        },
    )
    access_step("test alert created", step="alert_created", task_name="alert.test", doctor_id=doctor.id, patient_id=patient.id, alert_id=alert.id, alert_level=level, score=body.score)
    return {"status": "success", "message": "테스트 알림 발송 완료", "data": _alert_dict(alert)}


@router.websocket("/ws/doctors/{doctor_id}")
async def realtime_doctor(
    websocket: WebSocket,
    doctor_id: int,
    db: Session = Depends(get_db),
):
    """의사 단위 실시간 알림 스트리밍. 연결 시 활성 세션 snapshot 전송 후 ALERT_CREATED 수신."""
    await websocket.accept()

    now = datetime.now(timezone.utc)
    client_ip = websocket.client.host if websocket.client else None

    doctor = await _get_ws_doctor(websocket, doctor_id, db)
    if not doctor:
        return

    active_sessions = get_active_sessions_by_doctor(db, doctor_id)
    access_step("ws doctor connected", step="ws_connected", task_name="alert.ws", doctor_id=doctor_id, client_ip=client_ip, active_sessions_count=len(active_sessions))
    await websocket.send_text(json.dumps({
        "status": "success",
        "event_type": "DOCTOR_SNAPSHOT",
        "data": {
            "doctor_id": doctor_id,
            "active_sessions": [
                {
                    "session_id": s.id,
                    "patient_id": s.patient_id,
                    "status": s.status,
                    "start_at": utc_isoformat(s.start_at),
                }
                for s in active_sessions
            ],
            "occurred_at": now.isoformat(),
        },
    }))

    redis = get_redis()
    pubsub = redis.pubsub()
    pubsub.subscribe(get_doctor_channel(doctor_id))

    try:
        while True:
            message = await asyncio.to_thread(
                pubsub.get_message,
                ignore_subscribe_messages=True,
                timeout=30.0,
            )
            if message and message.get("data"):
                data = message["data"]
                if isinstance(data, bytes):
                    data = data.decode()
                await websocket.send_text(data)

    except WebSocketDisconnect:
        access_step("ws doctor disconnected", step="ws_disconnected", task_name="alert.ws", level="debug", doctor_id=doctor_id, client_ip=client_ip)

    except Exception as ex:
        access_step("ws doctor error", step="ws_error", task_name="alert.ws", level="exception", doctor_id=doctor_id, client_ip=client_ip, error_type=ex.__class__.__name__, error_message=str(ex))

    finally:
        pubsub.unsubscribe(get_doctor_channel(doctor_id))
        pubsub.close()


@router.patch("/{alert_id}/read")
@access_log(task_name="alert.read")
def read_alert(
    alert_id: int,
    current_user: AuthUser = Depends(require_role("doctor")),
    db: Session = Depends(get_db),
):
    """알림 읽음 처리."""
    doctor = _get_doctor(db, current_user, task_name="alert.read")
    alert = mark_alert_read(db, alert_id, doctor.id)
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    access_step("alert marked read", step="alert_marked_read", task_name="alert.read", alert_id=alert_id, doctor_id=doctor.id, read_at=utc_isoformat(alert.read_at))
    return {
        "status": "success",
        "data": _alert_dict(alert),
    }
