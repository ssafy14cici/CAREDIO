from pathlib import Path
import os
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from packages.db.session import SessionLocal, engine, Base
from packages.db.models.user import Doctor, Patient


DEFAULT_DOCTOR_KEYCLOAK_ID = "2d356182-08d2-4dbc-84ef-e142d5be93e6"
DEFAULT_PATIENT_KEYCLOAK_ID = "0bc374f8-4e2c-40a6-b721-41fa7a49264b"


def ensure_tables():
    Base.metadata.create_all(bind=engine)


def seed():
    db = SessionLocal()

    try:
        doctor_kc_id = os.getenv("AUTH_SEED_DOCTOR_KEYCLOAK_ID", DEFAULT_DOCTOR_KEYCLOAK_ID)
        patient_kc_id = os.getenv("AUTH_SEED_PATIENT_KEYCLOAK_ID", DEFAULT_PATIENT_KEYCLOAK_ID)
        doctor_name = os.getenv("AUTH_SEED_DOCTOR_NAME", "doctor_test_001")
        patient_name = os.getenv("AUTH_SEED_PATIENT_NAME", "patient_test_001")

        doctor = db.query(Doctor).filter_by(keycloak_id=doctor_kc_id).first()

        if not doctor:
            doctor = db.query(Doctor).filter_by(name=doctor_name).first()

            if doctor:
                print(f"[UPDATE] doctor id={doctor.id} keycloak_id={doctor_kc_id}")
                doctor.keycloak_id = doctor_kc_id
            else:
                doctor = Doctor(
                    name=doctor_name,
                    keycloak_id=doctor_kc_id,
                )
                db.add(doctor)
                db.flush()
                print(f"[CREATE] doctor id={doctor.id}")
        else:
            print(f"[SKIP] doctor exists id={doctor.id}")

        patient = db.query(Patient).filter_by(keycloak_id=patient_kc_id).first()

        if not patient:
            patient = db.query(Patient).filter_by(name=patient_name).first()

            if patient:
                print(f"[UPDATE] patient id={patient.id} keycloak_id={patient_kc_id}")
                patient.keycloak_id = patient_kc_id
            else:
                patient = Patient(
                    name=patient_name,
                    keycloak_id=patient_kc_id,
                    doctor_id=doctor.id,
                    phone_number="010-0000-0000",
                )
                db.add(patient)
                print(f"[CREATE] patient doctor_id={doctor.id}")
        else:
            print(f"[SKIP] patient exists id={patient.id}")

        db.commit()

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    ensure_tables()
    seed()
