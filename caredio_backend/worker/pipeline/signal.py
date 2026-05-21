# worker/pipeline/signal.py

from worker.task_common import redis_signal, SIGNAL_KEY_PREFIX


def signal_key(session_id: str) -> str:
    return f"{SIGNAL_KEY_PREFIX}{session_id}"


def push_to_window(session_id: str, segment: bytes) -> int:
    """segment를 2분 window에 적재. returns window length."""
    return redis_signal.rpush(signal_key(session_id), segment)

def get_window(session_id: str) -> list[bytes]:
    """현재 쌓인 window 전체 반환."""
    return redis_signal.lrange(signal_key(session_id), 0, -1)

def window_length(session_id: str) -> int:
    return redis_signal.llen(signal_key(session_id))

def pop_from_window(session_id: str) -> bytes | None:
    """슬라이딩: 가장 오래된 segment 1개 제거."""
    return redis_signal.lpop(signal_key(session_id))

def trim_window(session_id: str, count: int) -> None:
    """앞에서 count개 제거 (처리 완료된 segment만 삭제)."""
    redis_signal.ltrim(signal_key(session_id), count, -1)

def clear_window(session_id: str) -> None:
    redis_signal.delete(signal_key(session_id))
