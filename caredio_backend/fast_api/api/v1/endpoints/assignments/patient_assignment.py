import structlog
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from starlette import status

from fast_api.api.dependencies import require_doctor
from packages.core.audit.log_helper import access_log, access_step
from packages.core.auth_user import AuthUser
from packages.db.session import get_db
from packages.db.crud.assignments.patient_assignment import (
    get_doctor_by_keycloak_id,
    get_patient,
    get_patient_by_id,
    assign_patient_to_doctor,
    unassign_patient_from_doctor,
    count_patients_assigned_to_doctor,
    list_patients_assigned_to_doctor,
    count_unassigned_patients,
    list_unassigned_patients,
)
from packages.schemas.assignments.patient_assignment import (
    PatientAssignmentRequest,
    PatientAssignmentResponse,
    PatientAssignmentData,
    AssignedPatientItem,
    AssignedPatientListData,
    AssignedPatientListResponse,
    AssignedPatientDetailData,
    AssignedPatientDetailResponse,
    PatientUnassignResponse,
    UnassignedPatientItem,
    UnassignedPatientListData,
    UnassignedPatientListResponse,
)

router = APIRouter()

MSG_ASSIGN_SUCCESS = "환자 배정 완료"
MSG_QUERY_SUCCESS = "조회 성공"
MSG_UNASSIGN_SUCCESS = "배정 해제 완료"

MSG_ASSIGN_FAILED = "환자 배정에 실패했습니다."
MSG_LIST_FAILED = "환자 목록 조회에 실패했습니다."
MSG_UNASSIGNED_LIST_FAILED = "미배정 환자 목록 조회에 실패했습니다."
MSG_DETAIL_FAILED = "환자 상세 조회에 실패했습니다."
MSG_UNASSIGN_FAILED = "환자 배정 해제에 실패했습니다."

MSG_VIEW_OWN_PATIENT_ONLY = "본인의 담당 환자만 조회할 수 있습니다."
MSG_UNASSIGN_OWN_PATIENT_ONLY = "본인의 담당 환자만 해제할 수 있습니다."


def _get_current_doctor(db: Session, current_user: AuthUser, task_name: str):
    doctor = get_doctor_by_keycloak_id(db, current_user.sub)
    if not doctor:
        access_step("assignment_doctor_lookup", step="validation_failed", task_name=task_name, level="warning", reason="doctor_not_found", keycloak_id=current_user.sub)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "DOCTOR_NOT_FOUND", "message": "Doctor not found."},
        )
    return doctor


def _get_existing_patient(db: Session, patient_id: int, task_name: str):
    patient = get_patient_by_id(db, patient_id)
    if not patient:
        access_step("assignment_patient_lookup", step="validation_failed", task_name=task_name, level="warning", reason="patient_not_found", patient_id=patient_id)
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "PATIENT_NOT_FOUND", "message": "Patient not found."},
        )
    return patient


@router.post("", response_model=PatientAssignmentResponse, status_code=status.HTTP_201_CREATED)
@access_log(task_name="assignment.create")
def assign_patient(
    body: PatientAssignmentRequest,
    current_user: AuthUser = Depends(require_doctor),
    db: Session = Depends(get_db),
):
    structlog.contextvars.bind_contextvars(patient_id=body.patient_id)
    try:
        doctor = _get_current_doctor(db, current_user, task_name="assignment.create")

        patient = get_patient(db, body.patient_id)
        if not patient:
            access_step("assignment_create", step="validation_failed", task_name="assignment.create", level="warning", reason="patient_not_found", patient_id=body.patient_id, doctor_id=doctor.id)
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail={"code": "PATIENT_NOT_FOUND", "message": "Patient not found."},
            )

        if patient.doctor_id is not None:
            if patient.doctor_id == doctor.id:
                access_step("assignment_create", step="already_assigned_to_self", task_name="assignment.create", patient_id=patient.id, doctor_id=doctor.id)
                assigned_at = patient.updated_at or patient.created_at
                return PatientAssignmentResponse(
                    status="success",
                    message=MSG_ASSIGN_SUCCESS,
                    data=PatientAssignmentData(
                        patient_id=patient.id,
                        patient_name=patient.name,
                        doctor_id=doctor.id,
                        doctor_name=doctor.name,
                        assigned_at=assigned_at,
                    ),
                )

            access_step("assignment_create", step="validation_failed", task_name="assignment.create", level="warning", reason="patient_already_assigned", patient_id=patient.id, doctor_id=doctor.id, assigned_doctor_id=patient.doctor_id)
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "PATIENT_ALREADY_ASSIGNED",
                    "message": "Patient is already assigned.",
                },
            )

        updated, assigned_at = assign_patient_to_doctor(db, doctor.id, body.patient_id)
        access_step("assignment_create", step="patient_assigned", task_name="assignment.create", doctor_id=doctor.id, patient_id=body.patient_id)

        return PatientAssignmentResponse(
            status="success",
            message=MSG_ASSIGN_SUCCESS,
            data=PatientAssignmentData(
                patient_id=updated.id,
                patient_name=updated.name,
                doctor_id=doctor.id,
                doctor_name=doctor.name,
                assigned_at=assigned_at,
            ),
        )

    except HTTPException:
        raise
    except Exception as ex:
        access_step("assignment_create", step="system_error", task_name="assignment.create", level="exception", patient_id=body.patient_id, error_type=ex.__class__.__name__, error_message=str(ex))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=MSG_ASSIGN_FAILED,
        )
    finally:
        structlog.contextvars.clear_contextvars()


@router.get("", response_model=AssignedPatientListResponse)
@access_log(task_name="assignment.list")
def list_assigned_patients(
    page: int = Query(1, ge=1, description="페이지 번호"),
    size: int = Query(20, ge=1, le=100, description="페이지당 항목 수"),
    current_user: AuthUser = Depends(require_doctor),
    db: Session = Depends(get_db),
):
    try:
        doctor = _get_current_doctor(db, current_user, task_name="assignment.list")

        total = count_patients_assigned_to_doctor(db, doctor.id)
        patients = list_patients_assigned_to_doctor(
            db,
            doctor.id,
            offset=(page - 1) * size,
            limit=size,
        )

        items = [
            AssignedPatientItem(
                patient_id=p.id,
                name=p.name,
                created_at=p.created_at,
            )
            for p in patients
        ]

        access_step("assignment_list", step="query_result", task_name="assignment.list", doctor_id=doctor.id, total=total, page=page, size=size, returned=len(items))

        return AssignedPatientListResponse(
            status="success",
            message=MSG_QUERY_SUCCESS,
            data=AssignedPatientListData(
                total=total,
                page=page,
                size=size,
                items=items,
            ),
        )

    except HTTPException:
        raise
    except Exception as ex:
        access_step("assignment_list", step="system_error", task_name="assignment.list", level="exception", error_type=ex.__class__.__name__, error_message=str(ex))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=MSG_LIST_FAILED,
        )


@router.get("/unassigned-patients", response_model=UnassignedPatientListResponse)
@access_log(task_name="assignment.unassigned_list")
def list_unassigned_patient_candidates(
    page: int = Query(1, ge=1, description="페이지 번호"),
    size: int = Query(20, ge=1, le=100, description="페이지당 항목 수"),
    current_user: AuthUser = Depends(require_doctor),
    db: Session = Depends(get_db),
):
    try:
        _get_current_doctor(db, current_user, task_name="assignment.unassigned_list")

        total = count_unassigned_patients(db)
        patients = list_unassigned_patients(
            db,
            offset=(page - 1) * size,
            limit=size,
        )

        items = [
            UnassignedPatientItem(
                patient_id=p.id,
                name=p.name,
                created_at=p.created_at,
            )
            for p in patients
        ]

        access_step("assignment_unassigned_list", step="query_result", task_name="assignment.unassigned_list", total=total, page=page, size=size, returned=len(items))

        return UnassignedPatientListResponse(
            status="success",
            message=MSG_QUERY_SUCCESS,
            data=UnassignedPatientListData(
                total=total,
                page=page,
                size=size,
                items=items,
            ),
        )

    except HTTPException:
        raise
    except Exception as ex:
        access_step("assignment_unassigned_list", step="system_error", task_name="assignment.unassigned_list", level="exception", error_type=ex.__class__.__name__, error_message=str(ex))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=MSG_UNASSIGNED_LIST_FAILED,
        )


@router.get("/{patient_id}", response_model=AssignedPatientDetailResponse)
@access_log(task_name="assignment.detail")
def get_assigned_patient_detail(
    patient_id: int,
    current_user: AuthUser = Depends(require_doctor),
    db: Session = Depends(get_db),
):
    structlog.contextvars.bind_contextvars(patient_id=patient_id)
    try:
        doctor = _get_current_doctor(db, current_user, task_name="assignment.detail")
        patient = _get_existing_patient(db, patient_id, task_name="assignment.detail")

        if patient.doctor_id != doctor.id:
            access_step("assignment_detail", step="validation_failed", task_name="assignment.detail", level="warning", reason="patient_not_assigned_to_doctor", patient_id=patient_id, doctor_id=doctor.id)
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "PATIENT_NOT_ASSIGNED_TO_DOCTOR",
                    "message": MSG_VIEW_OWN_PATIENT_ONLY,
                },
            )

        access_step("assignment_detail", step="query_result", task_name="assignment.detail", patient_id=patient_id, doctor_id=doctor.id)

        return AssignedPatientDetailResponse(
            status="success",
            message=MSG_QUERY_SUCCESS,
            data=AssignedPatientDetailData(
                patient_id=patient.id,
                name=patient.name,
                doctor_id=doctor.id,
                doctor_name=doctor.name,
                created_at=patient.created_at,
            ),
        )

    except HTTPException:
        raise
    except Exception as ex:
        access_step("assignment_detail", step="system_error", task_name="assignment.detail", level="exception", patient_id=patient_id, error_type=ex.__class__.__name__, error_message=str(ex))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=MSG_DETAIL_FAILED,
        )
    finally:
        structlog.contextvars.clear_contextvars()


@router.delete("/{patient_id}", response_model=PatientUnassignResponse)
@access_log(task_name="assignment.delete")
def unassign_patient(
    patient_id: int,
    current_user: AuthUser = Depends(require_doctor),
    db: Session = Depends(get_db),
):
    structlog.contextvars.bind_contextvars(patient_id=patient_id)
    try:
        doctor = _get_current_doctor(db, current_user, task_name="assignment.delete")
        patient = _get_existing_patient(db, patient_id, task_name="assignment.delete")

        if patient.doctor_id != doctor.id:
            access_step("assignment_delete", step="validation_failed", task_name="assignment.delete", level="warning", reason="patient_not_assigned_to_doctor", patient_id=patient_id, doctor_id=doctor.id)
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "code": "PATIENT_NOT_ASSIGNED_TO_DOCTOR",
                    "message": MSG_UNASSIGN_OWN_PATIENT_ONLY,
                },
            )

        unassign_patient_from_doctor(db, patient=patient)
        access_step("assignment_delete", step="patient_unassigned", task_name="assignment.delete", doctor_id=doctor.id, patient_id=patient_id)

        return PatientUnassignResponse(status="success", message=MSG_UNASSIGN_SUCCESS)

    except HTTPException:
        raise
    except Exception as ex:
        access_step("assignment_delete", step="system_error", task_name="assignment.delete", level="exception", patient_id=patient_id, error_type=ex.__class__.__name__, error_message=str(ex))
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=MSG_UNASSIGN_FAILED,
        )
    finally:
        structlog.contextvars.clear_contextvars()
