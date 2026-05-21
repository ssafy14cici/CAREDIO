import sys
from datetime import datetime, timezone
from sqlalchemy import text

sys.path.insert(0, ".")

from packages.db.session import engine
from packages.db.models.user import Doctor, Patient
from sqlalchemy.orm import Session


def seed():
    with Session(engine) as s:
        s.merge(Doctor(
            id=1,
            name="테스트의사",
            keycloak_id="00000000-0000-0000-0000-000000000001",
            created_at=datetime.now(timezone.utc),
        ))
        s.merge(Patient(
            id=1,
            doctor_id=1,
            name="테스트환자",
            phone_number="010-0000-0000",
            keycloak_id="00000000-0000-0000-0000-000000000101",
            created_at=datetime.now(timezone.utc),
        ))
        s.execute(text("SELECT setval('doctor_id_seq',  (SELECT COALESCE(MAX(id), 1) FROM doctor))"))
        s.execute(text("SELECT setval('patient_id_seq', (SELECT COALESCE(MAX(id), 1) FROM patient))"))
        s.commit()

        row = s.execute(text("SELECT id, doctor_id, name, phone_number, keycloak_id FROM patient WHERE id = 1")).first()
        print("inserted patient:", row)


if __name__ == "__main__":
    seed()
