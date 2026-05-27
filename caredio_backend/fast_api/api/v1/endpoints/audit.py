# fast_api/api/v1/endpoints/audit.py

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query, Request, HTTPException
from starlette import status
from sqlalchemy import func
from sqlalchemy.orm import Session

# 인증 관련 import 삭제됨
from packages.db.session import get_audit_db
from packages.db.models.system import Audit
from packages.core.datetime_utils import ensure_aware_utc, utc_isoformat
from packages.core.audit.log_helper import access_log, access_step
from packages.core.audit.constants import AuditResult

router = APIRouter()


def _audit_row(r: Audit) -> dict:
    return {
        "id": r.id,
        "keycloak_id": r.keycloak_id,
        "task_id": r.task_id,
        "request_id": r.request_id,
        "session_id": r.session_id,
        "task_name": r.task_name,
        "service_name": r.service_name,
        "result": r.result,
        "content": r.content,
        "access_log_path": r.access_log_path,
        "created_at": utc_isoformat(r.created_at),
        "completed_at": utc_isoformat(r.completed_at),
    }


@router.get("")
@access_log(task_name="audit.list")
def get_audit_logs(
    request: Request,
    keycloak_id: str | None = Query(None),
    session_id: int | None = Query(None),
    task_name: str | None = Query(None),
    service_name: str | None = Query(None),
    result: str | None = Query(None, description="success | failed"),
    from_dt: datetime | None = Query(None, description="created_at 시작 (ISO 8601)"),
    to_dt: datetime | None = Query(None, description="created_at 종료 (ISO 8601)"),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=500),
    audit_db: Session = Depends(get_audit_db),
) -> dict[str, Any]:
    """
    감사 로그 전체 조회 (인증 없음 - 내부망/개발용)

    - 파라미터 없이 호출하면 최신순으로 50개 반환
    - skip/limit으로 페이지네이션 조절
    """
    if result is not None and result not in (AuditResult.SUCCESS, AuditResult.FAILED):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"result must be '{AuditResult.SUCCESS}' or '{AuditResult.FAILED}'")

    try:
        if from_dt is not None:
            from_dt = ensure_aware_utc(from_dt, field_name="from_dt")
        if to_dt is not None:
            to_dt = ensure_aware_utc(to_dt, field_name="to_dt")
    except ValueError as ex:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ex)) from ex

    access_step("audit_log filter applied", step="filter_applied", task_name="audit.list", client_ip=request.client.host, filters={"keycloak_id": keycloak_id, "session_id": session_id, "task_name": task_name, "service_name": service_name, "result": result, "from_dt": from_dt.isoformat() if from_dt else None, "to_dt": to_dt.isoformat() if to_dt else None}, skip=skip, limit=limit)

    query = audit_db.query(Audit)
    if keycloak_id:
        query = query.filter(Audit.keycloak_id == keycloak_id)
    if session_id is not None:
        query = query.filter(Audit.session_id == session_id)
    if task_name:
        query = query.filter(Audit.task_name == task_name)
    if service_name:
        query = query.filter(Audit.service_name == service_name)
    if result:
        query = query.filter(Audit.result == result)
    if from_dt:
        query = query.filter(Audit.created_at >= from_dt)
    if to_dt:
        query = query.filter(Audit.created_at <= to_dt)

    total = query.count()
    rows = query.order_by(Audit.created_at.desc()).offset(skip).limit(limit).all()

    access_step("audit_log query result", step="query_result", task_name="audit.list", total=total, returned=len(rows), skip=skip, limit=limit)

    return {
        "total": total,
        "skip": skip,
        "limit": limit,
        "items": [_audit_row(r) for r in rows],
    }


@router.get("/status")
@access_log(task_name="audit.status")
def get_audit_status(
    request: Request,
    task_name: str | None = Query(None),
    service_name: str | None = Query(None),
    from_dt: datetime | None = Query(None, description="created_at 시작 (ISO 8601)"),
    to_dt: datetime | None = Query(None, description="created_at 종료 (ISO 8601)"),
    audit_db: Session = Depends(get_audit_db),
) -> dict[str, Any]:
    """
    task_name별 성공/실패 건수 집계 (내부망/개발용)
    """
    try:
        if from_dt is not None:
            from_dt = ensure_aware_utc(from_dt, field_name="from_dt")
        if to_dt is not None:
            to_dt = ensure_aware_utc(to_dt, field_name="to_dt")
    except ValueError as ex:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ex)) from ex

    access_step("audit_status filter applied", step="filter_applied", task_name="audit.status", client_ip=request.client.host, filters={"task_name": task_name, "service_name": service_name, "from_dt": from_dt.isoformat() if from_dt else None, "to_dt": to_dt.isoformat() if to_dt else None})

    query = audit_db.query(Audit.task_name, Audit.result, func.count().label("count")).group_by(Audit.task_name, Audit.result)
    if task_name:
        query = query.filter(Audit.task_name == task_name)
    if service_name:
        query = query.filter(Audit.service_name == service_name)
    if from_dt:
        query = query.filter(Audit.created_at >= from_dt)
    if to_dt:
        query = query.filter(Audit.created_at <= to_dt)

    rows = query.order_by(Audit.task_name).all()

    aggregated: dict[str, dict] = {}
    for t_name, result, count in rows:
        if t_name not in aggregated:
            aggregated[t_name] = {AuditResult.SUCCESS: 0, AuditResult.FAILED: 0}
        aggregated[t_name][result] = count

    access_step("audit_status query result", step="query_result", task_name="audit.status", task_name_count=len(aggregated))

    return {
        "status": [
            {"task_name": t, AuditResult.SUCCESS: v[AuditResult.SUCCESS], AuditResult.FAILED: v[AuditResult.FAILED]}
            for t, v in aggregated.items()
        ]
    }


@router.get("/{audit_id}")
@access_log(task_name="audit.detail")
def get_audit_log(
    request: Request,
    audit_id: int,
    audit_db: Session = Depends(get_audit_db),
) -> dict[str, Any]:
    """감사 로그 단건 상세 조회 (content JSON 전체 확인용)"""
    row = audit_db.query(Audit).filter(Audit.id == audit_id).first()
    if not row:
        access_step("audit_log not found", step="validation_failed", task_name="audit.detail", level="warning", reason="audit_not_found", audit_id=audit_id, client_ip=request.client.host)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Audit log not found")

    access_step("audit_log detail success", step="audit_detail_success", task_name="audit.detail", audit_id=audit_id, client_ip=request.client.host)
    return _audit_row(row)
