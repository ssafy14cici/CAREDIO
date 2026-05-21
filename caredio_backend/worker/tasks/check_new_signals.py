# worker/tasks/check_new_signals.py
#
# FastAPI에서 Redis buffer에 push하는 segment payload 형식 (pickle):
# {
#     "signal_id" : int,   # DB Signal.id (FastAPI가 생성)
#     "batch_id"  : int,   # DB Batch.id (FastAPI가 signal과 1:1로 생성)
#     "seq_no"    : int,
#     "data"      : bytes, # numpy array (250Hz * 10s = 2500 samples)
#     "start_at"  : str,   # ISO 8601
# }

import time
import pickle
from worker.celery_app import celery_app
from worker.task_common import get_config, redis_buffer, redis_signal, SEGMENT_SECONDS, BATCH_WINDOW_KEY_PREFIX
from worker.pipeline.buffer import get_active_sessions, pop_segment, push_segment_front
from worker.pipeline.signal import push_to_window, pop_from_window, get_window, clear_window
from worker.pipeline.feature import clear_features
from packages.core.audit.audit_log import record_celery_task_failure
from packages.core.audit.log_helper import celery_step
from packages.db.session import SessionLocal
from packages.db.models.recording import Batch, BatchSignal, Signal
from sqlalchemy import text
from packages.db.crud.caredio import (
    bulk_create_lost_signals,
    update_signal_status, bulk_update_signal_status,
)

TASK_NAME           = "celery.check_new_signals"
LOCK_KEY            = "processing_lock"
LOCK_TTL            = 5      # 최대 태스크 수행 시간(초) — 초과 시 락 자동 해제
LAST_SEQ_PREFIX     = "last_seq:"
GAP_WAIT_PREFIX     = "gap_wait:"
GAP_TIMEOUT_SEC     = 2.0   # gap 발생 후 대기 시간(초)
TIMEOUT_TASK_PREFIX      = "timeout_task:"
MARK_TIMEOUT_TASK_PREFIX = "mark_timeout_task:"
SESSION_TIMEOUT_SEC      = 3600  # 신호 무수신 시 세션 강제 종료 기준(초)
SESSION_MARK_TIMEOUT_SEC = 60    # 신호 무수신 시 TIMEOUT 마킹 기준(초)


# ── Redis 헬퍼 ────────────────────────────────────────────────────

def _last_seq_key(session_id: str) -> str:
    return f"{LAST_SEQ_PREFIX}{session_id}"

def _gap_wait_key(session_id: str) -> str:
    return f"{GAP_WAIT_PREFIX}{session_id}"

def _get_last_seq(session_id: str) -> int | None:
    val = redis_buffer.get(_last_seq_key(session_id))
    return int(val) if val is not None else None

def _set_last_seq(session_id: str, seq_no: int) -> None:
    redis_buffer.set(_last_seq_key(session_id), seq_no)


# ── 유실 처리 ─────────────────────────────────────────────────────

def _handle_lost(session_id: str, missing_seq_no: int, pending_raw: bytes | None = None) -> None:
    """순서 유실: window/features 초기화, LOST placeholder 일괄 생성, pending segment 복원.

    pending_raw가 있으면 그 seq_no까지의 모든 누락 구간을 한 번에 처리한다.
    2초 대기는 첫 gap에서 1회만 하고, 이후 연속 누락은 즉시 일괄 LOST 처리.
    """
    window_signal_ids = [
        pickle.loads(raw)["signal_id"]
        for raw in get_window(session_id)
    ]

    clear_window(session_id)
    clear_features(session_id)
    redis_buffer.delete(_gap_wait_key(session_id))

    # pending_raw가 있으면 해당 seq_no 직전까지 전부 LOST
    pending_seq = None
    if pending_raw:
        pending_seq = pickle.loads(pending_raw)["seq_no"]

    lost_end = pending_seq if pending_seq is not None else missing_seq_no + 1

    db = SessionLocal()
    try:
        batch = (
            db.query(Batch)
            .filter(Batch.session_id == int(session_id))
            .order_by(Batch.id.desc())
            .first()
        )
        if batch:
            bulk_create_lost_signals(db, batch.id, list(range(missing_seq_no, lost_end)), session_id=int(session_id))
        bulk_update_signal_status(db, window_signal_ids, "DROPPED")
    finally:
        db.close()

    last_lost_seq = lost_end - 1
    _set_last_seq(session_id, last_lost_seq)

    if pending_raw:
        push_segment_front(session_id, pending_raw)

    celery_step("signal_lost", task_name=TASK_NAME, level="warning", session_id=session_id, missing_seq_no_range=f"{missing_seq_no}~{last_lost_seq}", lost_count=lost_end - missing_seq_no, dropped_signal_ids=window_signal_ids)


# ── 지연 수신 처리 ───────────────────────────────────────────────────

def _handle_delayed(session_id: str, signal_id: int, seq_no: int) -> None:
    """LOST 확정 후 뒤늦게 도착한 신호 → DELAYED 처리, window 미포함.

    LOST placeholder(데이터 없음)를 삭제하고 실제 신호(signal_id)를 DELAYED로 마킹.
    """
    db = SessionLocal()
    try:
        lost = (
            db.query(Signal)
            .filter(
                Signal.session_id == int(session_id),
                Signal.seq_no == seq_no,
                Signal.status == "LOST",
            )
            .first()
        )
        if lost:
            db.query(BatchSignal).filter(BatchSignal.signal_id == lost.id).delete()
            db.delete(lost)

        update_signal_status(db, signal_id, "DELAYED")
    finally:
        db.close()

    celery_step("signal_delayed", task_name=TASK_NAME, level="warning", session_id=session_id, signal_id=signal_id, seq_no=seq_no)



# ── window push ───────────────────────────────────────────────────

def _handle_unreliable(
    session_id: str,
    signal_id: int,
    seq_no: int,
    receive_delay_sec: float | None = None,
    unreliable_reasons: list[str] | None = None,
) -> None:
    """UNRELIABLE signal: reset analysis windows and advance seq continuity."""
    window_signal_ids = [
        pickle.loads(raw)["signal_id"]
        for raw in get_window(session_id)
    ]

    clear_window(session_id)
    clear_features(session_id)
    redis_buffer.delete(_gap_wait_key(session_id))

    db = SessionLocal()
    try:
        update_signal_status(db, signal_id, "UNRELIABLE")
        if window_signal_ids:
            bulk_update_signal_status(db, window_signal_ids, "DROPPED")
    finally:
        db.close()

    _set_last_seq(session_id, seq_no)

    celery_step("signal_unreliable", task_name=TASK_NAME, level="warning", session_id=session_id, signal_id=signal_id, seq_no=seq_no, receive_delay_sec=receive_delay_sec, unreliable_reasons=unreliable_reasons or [], dropped_signal_ids=window_signal_ids)


def _push_to_signals(session_id: str, signal_id: int, seq_no: int, segment_raw: bytes, config) -> None:
    N = config.redis_signals_max_count
    current_len = push_to_window(session_id, segment_raw)
    _set_last_seq(session_id, seq_no)

    batch_id = None
    window_snapshot = None
    window_signal_ids = []

    db = SessionLocal()
    try:
        update_signal_status(db, signal_id, "QUEUED")
        celery_step("signal_queued", task_name=TASK_NAME, session_id=session_id, signal_id=signal_id, seq_no=seq_no)

        if current_len == N:
            window_raw = get_window(session_id)
            segments = [pickle.loads(raw) for raw in window_raw]
            window_signal_ids = [segment["signal_id"] for segment in segments]
            window_seq_nos = [segment["seq_no"] for segment in segments]
            window_snapshot = window_raw
            request_id = segments[-1].get("request_id")
            trigger_seq_no = window_seq_nos[-1] if window_seq_nos else None
            window_start_seq_no = window_seq_nos[0] if window_seq_nos else None
            window_end_seq_no = window_seq_nos[-1] if window_seq_nos else None

            # SP: BatchSignal + Preprocessing 원자적 생성
            newest_batch_id = segments[-1]["batch_id"]
            db.execute(text("CALL create_window_result(:session_id, :batch_id, :window_size)"), {
                "session_id":  int(session_id),
                "batch_id":    newest_batch_id,
                "window_size": N,
            })
            db.commit()
            batch_id = newest_batch_id

            # 분석 트리거 후 가장 오래된 신호 pop → DONE (feature 1개 = DONE 1개)
            popped_raw = pop_from_window(session_id)
            if popped_raw:
                popped_signal_id = pickle.loads(popped_raw)["signal_id"]
                update_signal_status(db, popped_signal_id, "DONE")
                celery_step("signal_done", task_name=TASK_NAME, session_id=session_id, signal_id=popped_signal_id, batch_id=batch_id)
    finally:
        db.close()

    if batch_id is not None:
        # analyze_segment가 async 실행될 때 window가 이미 밀려있을 수 있으므로 스냅샷 보관
        redis_signal.set(
            f"{BATCH_WINDOW_KEY_PREFIX}{batch_id}",
            pickle.dumps(window_snapshot),
            ex=3600,
        )
        celery_app.send_task("worker.tasks.analyze_segment", args=[session_id, batch_id], kwargs={"request_id": request_id, "trigger_seq_no": trigger_seq_no, "window_start_seq_no": window_start_seq_no, "window_end_seq_no": window_end_seq_no},
                             soft_time_limit=config.soft_time_limit_sec)
        celery_step("analyze_triggered", task_name=TASK_NAME, session_id=session_id, batch_id=batch_id, request_id=request_id, trigger_seq_no=trigger_seq_no, window_start_seq_no=window_start_seq_no, window_end_seq_no=window_end_seq_no, window_len=len(window_snapshot) if window_snapshot else None, signal_ids=window_signal_ids)


# ── 세션별 처리 ───────────────────────────────────────────────────

def _process_session(session_id: str, config) -> None:
    # gap 대기 중인지 확인
    gap_raw = redis_buffer.get(_gap_wait_key(session_id))
    if gap_raw:
        gap_info     = pickle.loads(gap_raw)
        expected_seq = gap_info["expected_seq"]
        wait_since   = gap_info["wait_since"]

        # 타임아웃 먼저 확인 → 초과 시 pop 없이 즉시 LOST 처리
        if time.time() - wait_since > GAP_TIMEOUT_SEC:
            _handle_lost(session_id, expected_seq, gap_info.get("pending_raw"))
            return

        segment_raw = pop_segment(session_id)
        if segment_raw is not None:
            segment = pickle.loads(segment_raw)
            if segment["seq_no"] == expected_seq:
                # 기다리던 segment 도착
                redis_buffer.delete(_gap_wait_key(session_id))
                if segment.get("status") == "UNRELIABLE":
                    _handle_unreliable(
                        session_id,
                        segment["signal_id"],
                        expected_seq,
                        segment.get("receive_delay_sec"),
                        segment.get("unreliable_reasons"),
                    )
                else:
                    _push_to_signals(session_id, segment["signal_id"], expected_seq, segment_raw, config)

                # 보관해둔 out-of-order segment를 buffer 앞에 되돌려 다음 틱에서 처리
                pending_raw = gap_info.get("pending_raw")
                if pending_raw:
                    push_segment_front(session_id, pending_raw)
                return
            else:
                # 여전히 기대하는 seq_no가 아님 — 되돌리기
                push_segment_front(session_id, segment_raw)

        return

    # 일반 처리
    segment_raw = pop_segment(session_id)
    if segment_raw is None:
        return

    segment   = pickle.loads(segment_raw)
    seq_no    = segment["seq_no"]
    signal_id = segment["signal_id"]

    # seq_no 순차 검증
    last_seq = _get_last_seq(session_id)
    if last_seq is not None:
        if seq_no <= last_seq:
            # LOST 확정 후 뒤늦게 도착한 신호 → DELAYED, window 미포함
            _handle_delayed(session_id, signal_id, seq_no)
            return
        if seq_no != last_seq + 1:
            # 순서 불일치 → gap 대기
            gap_info = pickle.dumps({
                "expected_seq": last_seq + 1,
                "wait_since":   time.time(),
                "pending_raw":  segment_raw,
            })
            redis_buffer.set(_gap_wait_key(session_id), gap_info)
            return

    if segment.get("status") == "UNRELIABLE":
        _handle_unreliable(
            session_id,
            signal_id,
            seq_no,
            segment.get("receive_delay_sec"),
            segment.get("unreliable_reasons"),
        )
        return

    _push_to_signals(session_id, signal_id, seq_no, segment_raw, config)


# ── Celery 태스크 ─────────────────────────────────────────────────

@celery_app.task(name="worker.tasks.check_new_signals", bind=True)
def check_new_signals(self):
    acquired = redis_buffer.set(LOCK_KEY, self.request.id, nx=True, ex=LOCK_TTL)
    if not acquired:
        return

    current_session_id = None
    try:
        sessions = get_active_sessions()
        if not sessions:
            return

        config = get_config()
        for session_id in sessions:
            current_session_id = session_id
            _process_session(session_id, config)

    except Exception as ex:
        celery_step("check_new_signals_error", task_name=TASK_NAME, level="exception", error_type=ex.__class__.__name__, error_message=str(ex))
        record_celery_task_failure(session_id=current_session_id, task_name=TASK_NAME, exception={"type": ex.__class__.__name__, "reason": None, "message": str(ex)}, task_input={"session_id": current_session_id}, celery_task_id=getattr(self.request, "id", None))

    finally:
        redis_buffer.delete(LOCK_KEY)
