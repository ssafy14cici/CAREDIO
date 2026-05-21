import os
import sys
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

os.environ.setdefault("APP_ENV", "dev")
os.environ.setdefault("LOG_FORMAT", "dev")
os.environ.setdefault("DB_HOST", "localhost")
os.environ.setdefault("DB_PORT", "5432")
os.environ.setdefault("DB_USER", "test")
os.environ.setdefault("DB_PASSWORD", "test")
os.environ.setdefault("APP_DB_NAME", "test")
os.environ.setdefault("AUDIT_DB_NAME", "test")
os.environ.setdefault("REDIS_HOST", "localhost")
os.environ.setdefault("REDIS_PORT", "6379")
os.environ.setdefault("ECG_SEGMENT_DIR", "test")
os.environ.setdefault("ECG_PREPROCESS_DIR", "test")
os.environ.setdefault("ECG_MERGE_DIR", "test")
os.environ.setdefault("AWS_ACCESS_KEY_ID", "test")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "test")
os.environ.setdefault("S3_BUCKET_NAME", "test")
os.environ.setdefault("KEYCLOAK_ISSUER_URL", "http://127.0.0.1:8080/realms/oceansbio")
os.environ.setdefault(
    "KEYCLOAK_JWKS_URL",
    "http://127.0.0.1:8080/realms/oceansbio/protocol/openid-connect/certs",
)
os.environ.setdefault("KEYCLOAK_AUDIENCE", "oceansbio-backend")
os.environ.setdefault("KEYCLOAK_WINDOWS_CLIENT_ID", "oceansbio-windows")
os.environ.setdefault("KEYCLOAK_ANDROID_CLIENT_ID", "oceansbio-android")

from packages.core.auth_user import AuthUser
from packages.db.crud.auth_profile import (
    get_or_create_doctor_profile,
    get_or_create_patient_profile,
)
from packages.db.models.user import Doctor, Patient
from packages.db.session import Base


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine, tables=[Doctor.__table__, Patient.__table__])
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


def _patient_user(
    sub: str = "patient-sub-0001",
    username: str | None = "patient_user",
    name: str | None = None,
) -> AuthUser:
    claims = {"sub": sub}
    if name is not None:
        claims["name"] = name
    return AuthUser(
        sub=sub,
        username=username,
        roles=["patient"],
        client_id="oceansbio-windows",
        raw_claims=claims,
    )


def _doctor_user(
    sub: str = "doctor-sub-0001",
    username: str | None = "doctor_user",
    name: str | None = None,
) -> AuthUser:
    claims = {"sub": sub}
    if name is not None:
        claims["name"] = name
    return AuthUser(
        sub=sub,
        username=username,
        roles=["doctor"],
        client_id="oceansbio-windows",
        raw_claims=claims,
    )


def test_creates_patient_profile_for_new_keycloak_subject(db):
    user = _patient_user()

    patient = get_or_create_patient_profile(db, user)

    assert patient.keycloak_id == user.sub
    assert patient.name == user.username
    assert patient.doctor_id is None
    assert db.query(Patient).filter(Patient.keycloak_id == user.sub).count() == 1


def test_reuses_existing_patient_profile_without_duplicate(db):
    existing = Patient(name="existing", keycloak_id="patient-sub-0001", doctor_id=None)
    db.add(existing)
    db.commit()

    patient = get_or_create_patient_profile(db, _patient_user(username="changed"))

    assert patient.id == existing.id
    assert patient.name == "existing"
    assert db.query(Patient).filter(Patient.keycloak_id == "patient-sub-0001").count() == 1


def test_uses_name_claim_then_unknown_fallback(db):
    named = get_or_create_patient_profile(
        db,
        _patient_user(sub="patient-sub-0002", username=None, name="Claim Name"),
    )
    unknown = get_or_create_patient_profile(
        db,
        _patient_user(sub="patient-sub-0003", username=None),
    )

    assert named.name == "Claim Name"
    assert unknown.name == "unknown"


def test_repeated_calls_do_not_create_duplicate_patients(db):
    user = _patient_user()

    first = get_or_create_patient_profile(db, user)
    second = get_or_create_patient_profile(db, user)

    assert second.id == first.id
    assert db.query(Patient).filter(Patient.keycloak_id == user.sub).count() == 1


def test_integrity_error_reloads_patient_created_by_concurrent_request():
    existing = Patient(id=7, name="existing", keycloak_id="patient-sub-0001", doctor_id=None)
    db = MagicMock()
    db.query.return_value.filter.return_value.first.side_effect = [None, existing]
    db.commit.side_effect = IntegrityError("insert", {}, Exception("duplicate"))

    patient = get_or_create_patient_profile(db, _patient_user())

    assert patient is existing
    db.rollback.assert_called_once()


def test_creates_doctor_profile_for_new_keycloak_subject(db):
    user = _doctor_user()

    doctor = get_or_create_doctor_profile(db, user)

    assert doctor.keycloak_id == user.sub
    assert doctor.name == user.username
    assert db.query(Doctor).filter(Doctor.keycloak_id == user.sub).count() == 1


def test_reuses_existing_doctor_profile_without_duplicate(db):
    existing = Doctor(name="existing", keycloak_id="doctor-sub-0001")
    db.add(existing)
    db.commit()

    doctor = get_or_create_doctor_profile(db, _doctor_user(username="changed"))

    assert doctor.id == existing.id
    assert doctor.name == "existing"
    assert db.query(Doctor).filter(Doctor.keycloak_id == "doctor-sub-0001").count() == 1


def test_doctor_profile_uses_name_claim_then_unknown_fallback(db):
    named = get_or_create_doctor_profile(
        db,
        _doctor_user(sub="doctor-sub-0002", username=None, name="Doctor Claim"),
    )
    unknown = get_or_create_doctor_profile(
        db,
        _doctor_user(sub="doctor-sub-0003", username=None),
    )

    assert named.name == "Doctor Claim"
    assert unknown.name == "unknown"


def test_integrity_error_reloads_doctor_created_by_concurrent_request():
    existing = Doctor(id=9, name="existing", keycloak_id="doctor-sub-0001")
    db = MagicMock()
    db.query.return_value.filter.return_value.first.side_effect = [None, existing]
    db.commit.side_effect = IntegrityError("insert", {}, Exception("duplicate"))

    doctor = get_or_create_doctor_profile(db, _doctor_user())

    assert doctor is existing
    db.rollback.assert_called_once()
