"""
DELAYED 처리 로직 테스트 스크립트.

시나리오:
  1. seq 0,1,2 정상 push
  2. seq 3 건너뜀 (gap 유발)
  3. seq 4 push → worker가 gap 감지 (expected=3, got=4)
  4. 3초 대기 → GAP_TIMEOUT(2s) 초과 → seq 3 LOST 확정, last_seq=3, seq 4 복원
  5. seq 3을 뒤늦게 buffer에 push → seq_no(3) <= last_seq(3) → DELAYED

실행:
    python -m scripts.test_delayed_handling
    python -m scripts.test_delayed_handling --session-id 5
"""

import argparse
import pickle
import time
from datetime import datetime, timezone

import numpy as np

from packages.core.config import settings
from packages.db.session import SessionLocal
from packages.db.models.user import Patient
from packages.db.models.recording import RecordSession, Batch, BatchSignal, Signal
from worker.task_common import redis_buffer, BUFFER_KEY_PREFIX, SEGMENT_SECONDS

GAP_TIMEOUT_SEC = 2.0
WORKER_TICK_SEC = 0.2
WAIT_AFTER_LOST = GAP_TIMEOUT_SEC + 1.5
WAIT_AFTER_DELAYED = 1.5


def _make_ecg_payload(signal_id: int, batch_id: int, seq_no: int) -> bytes:
    import neurokit2 as nk
    data = nk.ecg_simulate(duration=SEGMENT_SECONDS, sampling_rate=settings.TARGET_FS).astype(np.float64).tobytes()
    return pickle.dumps({
        "signal_id": signal_id,
        "batch_id": batch_id,
        "seq_no": seq_no,
        "data": data,
        "start_at": datetime.now(timezone.utc).isoformat(),
    })


def _create_signal(db, session_id: int, seq_no: int) -> tuple:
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
    return signal, batch.id


def _push(session_id: int, signal_id: int, batch_id: int, seq_no: int) -> None:
    payload = _make_ecg_payload(signal_id, batch_id, seq_no)
    redis_buffer.rpush(f"{BUFFER_KEY_PREFIX}{session_id}", payload)
    print(f"  push  seq={seq_no}, signal_id={signal_id}")


def _verify(db, session_id: int, pushed_signal_ids: list[int], lost_seq: int, delayed_signal_id: int):
    print("\n──── 검증 결과 ────────────────────────────────")
    db.expire_all()

    # 직접 push한 신호들은 ID로 조회
    pushed_signals = (
        db.query(Signal)
        .filter(Signal.id.in_(pushed_signal_ids))
        .order_by(Signal.seq_no)
        .all()
    )

    # LOST 신호는 worker가 생성 (BatchSignal 경유로 session 범위 한정)
    lost_signals = (
        db.query(Signal)
        .join(BatchSignal, Signal.id == BatchSignal.signal_id)
        .join(Batch, BatchSignal.batch_id == Batch.id)
        .filter(Batch.session_id == session_id, Signal.status == "LOST")
        .all()
    )

    all_signals = sorted(pushed_signals + lost_signals, key=lambda s: s.seq_no)
    for s in all_signals:
        print(f"  seq={s.seq_no:3d}  id={s.id:4d}  status={s.status}")

    delayed_signals = [s for s in all_signals if s.status == "DELAYED"]
    remaining_lost  = [s for s in all_signals if s.status == "LOST"]

    print()
    if any(s.id == delayed_signal_id for s in delayed_signals):
        print(f"[PASS] signal_id={delayed_signal_id} → DELAYED 처리됨")
    else:
        current = next((s.status for s in all_signals if s.id == delayed_signal_id), "없음")
        print(f"[FAIL] signal_id={delayed_signal_id} → DELAYED 미처리 (현재: {current})")

    if any(s.seq_no == lost_seq for s in remaining_lost):
        print(f"[FAIL] seq {lost_seq} LOST placeholder가 삭제되지 않음")
    else:
        print(f"[PASS] seq {lost_seq} LOST placeholder → 삭제됨 (DELAYED로 대체)")


def run(session_id: int | None):
    db = SessionLocal()
    try:
        if session_id is not None:
            session = db.query(RecordSession).filter(RecordSession.id == session_id).first()
            if not session:
                print(f"[ERROR] session_id={session_id} 없음")
                return
            print(f"[OK] 기존 session 재사용: id={session_id}")
        else:
            patient = db.query(Patient).first()
            if not patient:
                print("[ERROR] patient 테이블이 비어있습니다.")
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
            print(f"[OK] session 생성: id={session_id}")

        # _handle_lost가 LOST placeholder를 BatchSignal로 연결할 batch 필요
        batch = Batch(
            session_id=session_id,
            batch_duration=0,
            created_at=datetime.now(timezone.utc),
        )
        db.add(batch)
        db.commit()
        db.refresh(batch)

        pushed_signal_ids = []

        # 1. seq 0,1,2 정상 생성 + push
        print("\n[step 1] seq 0,1,2 정상 push")
        for seq in range(3):
            sig, batch_id = _create_signal(db, session_id, seq)
            pushed_signal_ids.append(sig.id)
            _push(session_id, sig.id, batch_id, seq)

        # 2. seq 3 건너뜀, seq 4 push → gap 유발
        print("\n[step 2] seq 3 skip → seq 4 push (gap 유발)")
        sig4, batch_id4 = _create_signal(db, session_id, 4)
        pushed_signal_ids.append(sig4.id)
        _push(session_id, sig4.id, batch_id4, 4)

        # 3. GAP_TIMEOUT 초과 대기
        print(f"\n[step 3] gap timeout({GAP_TIMEOUT_SEC}s) 대기 중... ({WAIT_AFTER_LOST:.1f}s)")
        time.sleep(WAIT_AFTER_LOST)
        print("  → seq 3 LOST 확정, last_seq=3, seq 4 buffer 복원됨")

        # 4. seq 3을 뒤늦게 생성 + push → DELAYED 기대
        print("\n[step 4] seq 3 뒤늦게 push (DELAYED 기대)")
        sig3_late, batch_id3 = _create_signal(db, session_id, 3)
        pushed_signal_ids.append(sig3_late.id)
        _push(session_id, sig3_late.id, batch_id3, 3)

        print(f"\nworker 처리 대기 중... ({WAIT_AFTER_DELAYED:.1f}s)")
        time.sleep(WAIT_AFTER_DELAYED)

        _verify(db, session_id, pushed_signal_ids, lost_seq=3, delayed_signal_id=sig3_late.id)

    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--session-id", type=int, default=None)
    args = parser.parse_args()
    run(args.session_id)
