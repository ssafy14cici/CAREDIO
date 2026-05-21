"""
테스트용 Doctor/Patient 시드 데이터 삽입.
프로젝트 루트에서 실행: python scripts/seed_test_data.py

생성 결과:
  doctor  id=1  keycloak_id=test-doctor-0001
  patient id=1  keycloak_id=test-patient-0001
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from datetime import date
from packages.db.session import SessionLocal
from packages.db.models.user import Doctor, Patient


def seed():
    db = SessionLocal()
    try:
        doctor = db.query(Doctor).filter_by(keycloak_id="test-doctor-0001").first()
        if not doctor:
            doctor = Doctor(name="테스트의사", keycloak_id="test-doctor-0001")
            db.add(doctor)
            db.flush()
            print(f"[CREATE] doctor id={doctor.id}")
        else:
            print(f"[SKIP]   doctor id={doctor.id} already exists")

        patient = db.query(Patient).filter_by(keycloak_id="test-patient-0001").first()
        if not patient:
            patient = Patient(
                name="테스트환자",
                keycloak_id="test-patient-0001",
                doctor_id=doctor.id,
                gender="F",
                birthday=date(2000, 1, 1),
                phone_number="010-0000-0000",
            )
            db.add(patient)
            db.flush()
            print(f"[CREATE] patient id={patient.id}")
        else:
            print(f"[SKIP]   patient id={patient.id} already exists")

        db.commit()
        print("\n테스트 데이터 준비 완료.")
        print(f"  → /session/start 에서 patient_id={patient.id} 사용하세요.")

    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed()
