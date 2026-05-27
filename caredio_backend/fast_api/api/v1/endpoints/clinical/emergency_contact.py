from urllib.parse import urlencode
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from starlette import status

from fast_api.api.dependencies import require_patient
from fast_api.celery_client import send_sms as send_sms_task
from packages.core.auth_user import AuthUser
from packages.core.config import settings
from packages.core.datetime_utils import ensure_aware_utc, utc_isoformat
from packages.db.crud.clinical.emergency_contact import (
    create_emergency_contact,
    get_emergency_contact,
    get_patient_by_keycloak_id,
    list_emergency_contacts,
    soft_delete_emergency_contact,
    update_emergency_contact,
)
from packages.db.crud.sms import create_sms_message, set_sms_message_task_id
from packages.db.session import get_db
from packages.schemas.clinical.emergency_contact import (
    EmergencyContactCreate,
    EmergencyContactCreateEnvelope,
    EmergencyContactDeleteData,
    EmergencyContactDeleteEnvelope,
    EmergencyContactDetailEnvelope,
    EmergencyContactListData,
    EmergencyContactListEnvelope,
    EmergencyContactNotifyData,
    EmergencyContactNotifyEnvelope,
    EmergencyContactNotifyRequest,
    EmergencyContactResponse,
    EmergencyContactUpdate,
    EmergencyContactUpdateEnvelope,
)

router = APIRouter()


def _build_alert_page_url(body: EmergencyContactNotifyRequest) -> tuple[str, str]:
    occurred_at = ensure_aware_utc(body.occurred_at, field_name="occurred_at")
    base_url = settings.ALERT_PAGE_BASE_URL.strip().rstrip("/")
    parsed = urlparse(base_url)
    if not base_url or parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "ALERT_PAGE_BASE_URL_NOT_CONFIGURED",
                "message": "Alert page base URL is not configured.",
            },
        )
    query = urlencode(
        {
            "lat": f"{body.latitude:.6f}",
            "lng": f"{body.longitude:.6f}",
            "time": utc_isoformat(occurred_at),
        }
    )
    separator = "" if base_url.endswith(("?", "&")) else "&" if parsed.query else "?"
    return f"{base_url}{separator}{query}", utc_isoformat(occurred_at) or ""


def _build_sms_text(patient_name: str, alert_page_url: str) -> str:
    name = patient_name.strip() if patient_name else "환자"
    message = f"{name}님의 응급 상황이 감지되었습니다. 위치와 시간을 확인해주세요."
    return f"{message}\n위치/시간 확인: {alert_page_url}"


def _get_patient_or_404(db: Session, keycloak_id: str):
    patient = get_patient_by_keycloak_id(db, keycloak_id)
    if not patient:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "PATIENT_NOT_FOUND", "message": "Patient was not found."},
        )
    return patient


def _get_contact_or_404(db: Session, contact_id: int):
    contact = get_emergency_contact(db, contact_id)
    if not contact:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "EMERGENCY_CONTACT_NOT_FOUND", "message": "Emergency contact was not found."},
        )
    return contact


def _check_ownership(contact, patient_id: int):
    if contact.patient_id != patient_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={"code": "FORBIDDEN", "message": "This emergency contact belongs to another patient."},
        )


@router.post("", response_model=EmergencyContactCreateEnvelope, status_code=status.HTTP_201_CREATED)
async def create_contact(
    body: EmergencyContactCreate,
    current_user: AuthUser = Depends(require_patient),
    db: Session = Depends(get_db),
):
    patient = _get_patient_or_404(db, current_user.sub)
    contact = create_emergency_contact(
        db,
        patient_id=patient.id,
        contact_name=body.contact_name,
        phone_number=body.phone_number,
        relationship=body.relationship,
    )
    return EmergencyContactCreateEnvelope(
        status="success",
        message="Emergency contact created.",
        data=EmergencyContactResponse.model_validate(contact),
    )


@router.get("", response_model=EmergencyContactListEnvelope)
async def list_contacts(
    current_user: AuthUser = Depends(require_patient),
    db: Session = Depends(get_db),
):
    patient = _get_patient_or_404(db, current_user.sub)
    contacts = list_emergency_contacts(db, patient_id=patient.id)
    return EmergencyContactListEnvelope(
        status="success",
        message="Emergency contacts fetched.",
        data=EmergencyContactListData(
            items=[EmergencyContactResponse.model_validate(contact) for contact in contacts],
        ),
    )


@router.post("/notify", response_model=EmergencyContactNotifyEnvelope, status_code=status.HTTP_202_ACCEPTED)
async def notify_contacts(
    body: EmergencyContactNotifyRequest,
    current_user: AuthUser = Depends(require_patient),
    db: Session = Depends(get_db),
):
    if not settings.SMS_ENABLED:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"code": "SMS_DISABLED", "message": "SMS sending is disabled."},
        )

    patient = _get_patient_or_404(db, current_user.sub)
    contacts = [
        contact
        for contact in list_emergency_contacts(db, patient_id=patient.id)
        if contact.phone_number
    ]
    if not contacts:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "EMERGENCY_CONTACT_PHONE_NOT_FOUND", "message": "No emergency contact phone number was found."},
        )

    alert_page_url, occurred_at_text = _build_alert_page_url(body)
    sms_text = _build_sms_text(patient.name, alert_page_url)
    occurred_at = ensure_aware_utc(body.occurred_at, field_name="occurred_at")
    sms_message_ids: list[int] = []

    for contact in contacts:
        sms_message = create_sms_message(
            db,
            patient_id=patient.id,
            emergency_contact_id=contact.id,
            to_number=contact.phone_number,
            message=sms_text,
            alert_page_url=alert_page_url,
            latitude=body.latitude,
            longitude=body.longitude,
            occurred_at=occurred_at,
            provider=settings.SMS_PROVIDER,
        )
        result = send_sms_task.apply_async(
            kwargs={
                "to_number": contact.phone_number,
                "text": sms_text,
                "sms_message_id": sms_message.id,
                "metadata": {
                    "patient_id": patient.id,
                    "contact_id": contact.id,
                    "sms_message_id": sms_message.id,
                    "latitude": body.latitude,
                    "longitude": body.longitude,
                    "occurred_at": occurred_at_text,
                },
            },
        )
        set_sms_message_task_id(db, sms_message.id, result.id)
        sms_message_ids.append(sms_message.id)

    return EmergencyContactNotifyEnvelope(
        status="success",
        message="Emergency contact SMS queued.",
        data=EmergencyContactNotifyData(
            queued_count=len(contacts),
            contact_ids=[contact.id for contact in contacts],
            sms_message_ids=sms_message_ids,
            alert_page_url=alert_page_url,
        ),
    )


@router.get("/{contact_id}", response_model=EmergencyContactDetailEnvelope)
async def get_contact(
    contact_id: int,
    current_user: AuthUser = Depends(require_patient),
    db: Session = Depends(get_db),
):
    patient = _get_patient_or_404(db, current_user.sub)
    contact = _get_contact_or_404(db, contact_id)
    _check_ownership(contact, patient.id)
    return EmergencyContactDetailEnvelope(
        status="success",
        message="Emergency contact fetched.",
        data=EmergencyContactResponse.model_validate(contact),
    )


@router.patch("/{contact_id}", response_model=EmergencyContactUpdateEnvelope)
async def update_contact(
    contact_id: int,
    body: EmergencyContactUpdate,
    current_user: AuthUser = Depends(require_patient),
    db: Session = Depends(get_db),
):
    patient = _get_patient_or_404(db, current_user.sub)
    contact = _get_contact_or_404(db, contact_id)
    _check_ownership(contact, patient.id)
    updates = body.model_dump(exclude_unset=True)
    if updates:
        update_emergency_contact(db, contact, **updates)
    return EmergencyContactUpdateEnvelope(
        status="success",
        message="Emergency contact updated.",
        data=EmergencyContactResponse.model_validate(contact),
    )


@router.delete("/{contact_id}", response_model=EmergencyContactDeleteEnvelope)
async def delete_contact(
    contact_id: int,
    current_user: AuthUser = Depends(require_patient),
    db: Session = Depends(get_db),
):
    patient = _get_patient_or_404(db, current_user.sub)
    contact = _get_contact_or_404(db, contact_id)
    _check_ownership(contact, patient.id)
    soft_delete_emergency_contact(db, contact)
    return EmergencyContactDeleteEnvelope(
        status="success",
        message="Emergency contact deleted.",
        data=EmergencyContactDeleteData(
            id=str(contact.id),
            deleted_at=utc_isoformat(contact.deleted_at) or "",
        ),
    )
