import hashlib
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
from sqlalchemy import text

from packages.db.session import engine


API_BASE = "http://127.0.0.1:8000/api/v1"
PATIENT_ID = 1
FS = 250
CHUNK_DIR = Path(r"C:\Users\SSAFY\Desktop\새 폴더 (2)\55")
WINDOW_COUNT = 12


def ensure_config() -> tuple[int, int]:
    with engine.begin() as conn:
        row = conn.execute(
            text(
                "SELECT id, model_id "
                "FROM config "
                "WHERE redis_signals_max_count = :signals "
                "ORDER BY id DESC LIMIT 1"
            ),
            {"signals": WINDOW_COUNT},
        ).first()
        if row:
            return row.model_id, row.id

        model_id = conn.execute(
            text(
                "INSERT INTO model "
                "(model_name, model_version, system_name, system_version, indication, created_at) "
                "VALUES (:model_name, :model_version, :system_name, :system_version, :indication, NOW()) "
                "RETURNING id"
            ),
            {
                "model_name": "feature-window-test",
                "model_version": "0.1",
                "system_name": "caredio",
                "system_version": "test",
                "indication": "local feature extraction test",
            },
        ).scalar_one()
        config_id = conn.execute(
            text(
                "INSERT INTO config "
                "(model_id, redis_signals_max_count, redis_features_max_count, soft_time_limit_sec, created_at) "
                "VALUES (:model_id, :signals, :features, :soft_limit, NOW()) "
                "RETURNING id"
            ),
            {
                "model_id": model_id,
                "signals": WINDOW_COUNT,
                "features": 30,
                "soft_limit": 60,
            },
        ).scalar_one()
        return model_id, config_id


def start_session() -> int:
    response = httpx.post(
        f"{API_BASE}/session/start",
        json={"patient_id": PATIENT_ID, "fs": FS},
        timeout=10,
    )
    response.raise_for_status()
    return response.json()["session_id"]


def csv_for_seq(seq_no: int) -> Path:
    original_seq = seq_no if seq_no < 10 else seq_no - 10
    return CHUNK_DIR / f"{original_seq}.csv"


def send_chunks(session_id: int) -> None:
    base_time = datetime(2026, 5, 7, 0, 0, 0, tzinfo=timezone.utc)
    for seq_no in range(WINDOW_COUNT):
        csv_path = csv_for_seq(seq_no)
        raw = csv_path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        response = httpx.post(
            f"{API_BASE}/session/send",
            data={
                "session_id": str(session_id),
                "seq_no": str(seq_no),
                "start_at": (base_time + timedelta(seconds=seq_no * 10)).isoformat(),
                "duration": "10",
                "hash": digest,
            },
            files={"file": (f"{seq_no}.csv", raw, "text/csv")},
            timeout=15,
        )
        print(f"send seq={seq_no:02d} file={csv_path.name} status={response.status_code} body={response.text}")
        response.raise_for_status()
        time.sleep(0.15)


def fetch_summary(session_id: int) -> dict:
    with engine.begin() as conn:
        return {
            "session_id": session_id,
            "signals": conn.execute(
                text("SELECT COUNT(*) FROM signal WHERE session_id = :sid"),
                {"sid": session_id},
            ).scalar_one(),
            "queued_signals": conn.execute(
                text("SELECT COUNT(*) FROM signal WHERE session_id = :sid AND status = 'QUEUED'"),
                {"sid": session_id},
            ).scalar_one(),
            "batches": conn.execute(
                text("SELECT COUNT(*) FROM batch WHERE session_id = :sid"),
                {"sid": session_id},
            ).scalar_one(),
            "window_batches": conn.execute(
                text(
                    "SELECT COUNT(*) "
                    "FROM batch b "
                    "WHERE b.session_id = :sid "
                    "AND EXISTS (SELECT 1 FROM batch_signal bs WHERE bs.batch_id = b.id)"
                ),
                {"sid": session_id},
            ).scalar_one(),
            "batch_signals": conn.execute(
                text(
                    "SELECT COUNT(*) "
                    "FROM batch_signal bs "
                    "JOIN batch b ON b.id = bs.batch_id "
                    "WHERE b.session_id = :sid"
                ),
                {"sid": session_id},
            ).scalar_one(),
            "preprocessings_done": conn.execute(
                text(
                    "SELECT COUNT(*) "
                    "FROM preprocessing p "
                    "JOIN batch b ON b.id = p.id "
                    "WHERE b.session_id = :sid AND p.status = 'DONE'"
                ),
                {"sid": session_id},
            ).scalar_one(),
            "features": conn.execute(
                text(
                    "SELECT COUNT(*) "
                    "FROM feature f "
                    "JOIN batch b ON b.id = f.id "
                    "WHERE b.session_id = :sid"
                ),
                {"sid": session_id},
            ).scalar_one(),
        }


def main() -> None:
    model_id, config_id = ensure_config()
    print(f"using model_id={model_id}, config_id={config_id}, window={WINDOW_COUNT}")

    session_id = start_session()
    print(f"started session_id={session_id}")

    send_chunks(session_id)

    print("waiting for worker analysis...")
    for _ in range(30):
        summary = fetch_summary(session_id)
        print(summary)
        if summary["features"] >= 1 and summary["preprocessings_done"] >= 1:
            return
        time.sleep(1)

    raise RuntimeError("feature extraction did not complete within timeout")


if __name__ == "__main__":
    main()
