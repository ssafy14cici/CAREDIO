"""
테스트용 스크립트: DB에 session/batch/signal 레코드 생성 후 Redis buffer에 push.

실행:
    python -m scripts.seed_test_signals                               # 신규 세션, 12개 (1 window)
    python -m scripts.seed_test_signals --count 24                    # 신규 세션, 24개 (2 window)
    python -m scripts.seed_test_signals --session-id 5                # 기존 세션 재사용, 12개
    python -m scripts.seed_test_signals --session-id 5 --repeat 30   # 30번 반복 → finalize_analysis 트리거
"""

import argparse
import pickle
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from sqlalchemy import func

from packages.core.config import settings
from packages.db.session import SessionLocal
from packages.db.models.user import Patient
from packages.db.models.recording import RecordSession, BatchSignal, Batch, Signal
from worker.task_common import redis_buffer, BUFFER_KEY_PREFIX, SEGMENT_SECONDS

SAMPLES = settings.TARGET_FS * SEGMENT_SECONDS  # 250 * 10 = 2500
BATCH_WAIT_SEC = 3  # worker 처리 대기 시간


def _get_last_seq(db, session_id: int) -> int | None:
    return db.query(func.max(Signal.seq_no)).filter(Signal.session_id == session_id).scalar()


def seed_once(db, session_id: int, count: int) -> int:
    """count개 signal을 buffer에 push. start_seq를 반환."""
    last_seq = _get_last_seq(db, session_id)
    start_seq = (last_seq + 1) if last_seq is not None else 0

    for seq_no in range(start_seq, start_seq + count):
        batch = Batch(
            session_id=session_id,
            batch_duration=SEGMENT_SECONDS,
            created_at=datetime.now(timezone.utc),
        )
        db.add(batch)
        db.flush()

        signal = Signal(
            session_id=session_id,
            seq_no=seq_no,
            duration=SEGMENT_SECONDS,
            start_at=datetime.now(timezone.utc),
            status="BUFFERED",
        )
        db.add(signal)
        db.commit()
        db.refresh(signal)

        import neurokit2 as nk
        ecg_arr = nk.ecg_simulate(duration=SEGMENT_SECONDS, sampling_rate=settings.TARGET_FS).astype(np.float64)

        segment_dir = Path(settings.ECG_SEGMENT_DIR) / str(session_id)
        segment_dir.mkdir(parents=True, exist_ok=True)
        signal_file = segment_dir / f"{seq_no}.csv"
        np.savetxt(str(signal_file), ecg_arr, delimiter=",")

        signal.file_path = str(signal_file)
        db.commit()

        data = ecg_arr.tobytes()
        payload = pickle.dumps({
            "signal_id": signal.id,
            "batch_id":  batch.id,
            "seq_no":    seq_no,
            "data":      data,
            "start_at":  datetime.now(timezone.utc).isoformat(),
        })
        redis_buffer.rpush(f"{BUFFER_KEY_PREFIX}{session_id}", payload)

    print(f"  [push] seq {start_seq}~{start_seq + count - 1} → buffer")
    return start_seq


def seed(count: int, session_id: int | None, repeat: int, patient_id: int | None = None) -> None:
    db = SessionLocal()
    try:
        if session_id is not None:
            session = db.query(RecordSession).filter(RecordSession.id == session_id).first()
            if not session:
                print(f"[ERROR] session_id={session_id} 를 찾을 수 없습니다.")
                return
            print(f"[OK] 기존 session 재사용: id={session_id}, patient_id={session.patient_id}")
        else:
            query = db.query(Patient)
            if patient_id is not None:
                query = query.filter(Patient.id == patient_id)
            patient = query.first()
            if not patient:
                print("[ERROR] patient 테이블이 비어있습니다. 먼저 patient 레코드를 추가하세요.")
                return
            session = RecordSession(
                patient_id=patient.id,
                fs=settings.TARGET_FS,
                upload_type="STREAM",
                start_at=datetime.now(timezone.utc),
                status="RECORDING",
                file_path="",
            )
            db.add(session)
            db.commit()
            db.refresh(session)
            session_id = session.id
            print(f"[OK] session created: id={session_id}, patient_id={patient.id}")

        for i in range(repeat):
            print(f"\n[{i + 1}/{repeat}] window push 시작")
            seed_once(db, session_id, count)
            if i < repeat - 1:
                print(f"  worker 처리 대기 중... ({BATCH_WAIT_SEC}초)")
                time.sleep(BATCH_WAIT_SEC)

        print(f"\n[완료] session_id={session_id}, {repeat}회 × {count}개 = {repeat * count}개 push 완료.")

    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=12, help="1회당 push할 signal 수 (기본 12)")
    parser.add_argument("--session-id", type=int, default=None, help="재사용할 session_id (없으면 신규 생성)")
    parser.add_argument("--repeat", type=int, default=1, help="반복 횟수 (기본 1)")
    parser.add_argument("--patient-id", type=int, default=2, help="사용할 patient_id (기본 2)")
    args = parser.parse_args()
    seed(args.count, args.session_id, args.repeat, args.patient_id)
