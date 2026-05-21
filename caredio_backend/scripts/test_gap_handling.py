"""
gap 처리 로직 테스트 스크립트.

seq_no 순서 중 하나를 의도적으로 건너뛰어 gap을 유발하고,
worker가 2초 대기 후 LOST/DROPPED 처리하는지 검증.

실행:
    python -m scripts.test_gap_handling                        # 신규 세션, seq 0~11, seq 5 skip
    python -m scripts.test_gap_handling --session-id 5         # 기존 세션 재사용
    python -m scripts.test_gap_handling --count 8 --skip 3    # 8개 push, seq 3 skip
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

SAMPLES = settings.TARGET_FS * SEGMENT_SECONDS
WAIT_FOR_WORKER = 5  # gap timeout(2s) + worker 처리 여유


def _push_signal(db, session_id: int, seq_no: int) -> int:
    import neurokit2 as nk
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

    data = nk.ecg_simulate(duration=SEGMENT_SECONDS, sampling_rate=settings.TARGET_FS).astype(np.float64).tobytes()
    payload = pickle.dumps({
        "signal_id": signal.id,
        "batch_id": batch.id,
        "seq_no": seq_no,
        "data": data,
        "start_at": datetime.now(timezone.utc).isoformat(),
    })
    redis_buffer.rpush(f"{BUFFER_KEY_PREFIX}{session_id}", payload)
    return signal.id


def _verify(db, session_id: int, pushed_signal_ids: list[int], skip_seq: int):
    print("\n──── 검증 결과 ────────────────────────────────")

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

    lost    = [s for s in all_signals if s.status == "LOST"]
    dropped = [s for s in all_signals if s.status == "DROPPED"]
    queued  = [s for s in all_signals if s.status == "QUEUED"]
    done    = [s for s in all_signals if s.status == "DONE"]
    buffered = [s for s in all_signals if s.status == "BUFFERED"]

    print(f"LOST    ({len(lost)}):    {[s.seq_no for s in lost]}")
    print(f"DROPPED ({len(dropped)}): {[s.seq_no for s in dropped]}")
    print(f"QUEUED  ({len(queued)}):  {[s.seq_no for s in queued]}")
    print(f"DONE    ({len(done)}):    {[s.seq_no for s in done]}")
    print(f"BUFFERED({len(buffered)}): {[s.seq_no for s in buffered]}")

    ok = True
    if any(s.seq_no == skip_seq for s in lost):
        print(f"\n[PASS] seq {skip_seq} → LOST 처리됨")
    else:
        print(f"\n[FAIL] seq {skip_seq} → LOST 미처리")
        ok = False

    if dropped:
        print(f"[PASS] window 신호 {[s.seq_no for s in dropped]} → DROPPED 처리됨")
    else:
        print("[INFO] DROPPED 신호 없음 (window가 비어있었거나 아직 처리 중)")

    buf_len = redis_buffer.llen(f"{BUFFER_KEY_PREFIX}{session_id}")
    print(f"\nRedis buffer 잔여: {buf_len}개")

    return ok


def run(count: int, skip_seq_offset: int, session_id: int | None):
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

        skip_seq = skip_seq_offset
        print(f"\n[push] {count}개 push, seq {skip_seq} 건너뜀")

        pushed_signal_ids = []
        for i in range(count):
            seq_no = i
            if seq_no == skip_seq:
                print(f"  skip  seq={seq_no} ← gap 유발")
                continue
            signal_id = _push_signal(db, session_id, seq_no)
            pushed_signal_ids.append(signal_id)
            print(f"  push  seq={seq_no}, signal_id={signal_id}")

        print(f"\ngap timeout({2}s) + worker 처리 대기 중... ({WAIT_FOR_WORKER}s)")
        time.sleep(WAIT_FOR_WORKER)

        db.expire_all()
        _verify(db, session_id, pushed_signal_ids, skip_seq)

    finally:
        db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--count", type=int, default=12, help="push할 총 signal 수 (기본 12)")
    parser.add_argument("--skip", type=int, default=5, help="건너뛸 seq_no (기본 5)")
    parser.add_argument("--session-id", type=int, default=None)
    args = parser.parse_args()
    run(args.count, args.skip, args.session_id)
