import argparse
from pathlib import Path

from packages.core.config import settings
from packages.core.logging_config import configure_logging
from packages.db.crud.s3_migration import migrate_session_to_s3
from packages.db.models.recording import Batch, Preprocessing
from packages.db.session import SessionLocal


def print_snapshot(db, session_id: int, label: str) -> None:
    print(f"\n== {label} ==")
    print("DATABASE_URL=", settings.DATABASE_URL)
    print("ECG_SEGMENT_DIR=", settings.ECG_SEGMENT_DIR)
    print("ECG_MERGE_DIR=", settings.ECG_MERGE_DIR)
    print("ECG_PREPROCESS_DIR=", settings.ECG_PREPROCESS_DIR)

    rows = (
        db.query(Batch.id, Preprocessing.file_path, Preprocessing.hash, Preprocessing.status)
        .join(Preprocessing, Preprocessing.id == Batch.id)
        .filter(Batch.session_id == session_id)
        .order_by(Batch.id)
        .all()
    )
    print("preprocessing rows:")
    for row in rows:
        print(" ", row)

    preprocess_dir = Path(settings.ECG_PREPROCESS_DIR) / str(session_id)
    print("preprocess_dir=", preprocess_dir, "exists=", preprocess_dir.exists())
    if preprocess_dir.exists():
        print("preprocess files:")
        for path in sorted(preprocess_dir.rglob("*")):
            print(" ", path, "file=", path.is_file(), "size=", path.stat().st_size if path.is_file() else "-")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("session_id", type=int)
    parser.add_argument("--migrate", action="store_true")
    args = parser.parse_args()

    configure_logging()
    db = SessionLocal()
    try:
        print_snapshot(db, args.session_id, "before")
        if args.migrate:
            result = migrate_session_to_s3(db, args.session_id)
            print("\nmigration result=", result)
            print_snapshot(db, args.session_id, "after")
    finally:
        db.close()


if __name__ == "__main__":
    main()
