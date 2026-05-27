# worker/pipeline/buffer.py

from worker.task_common import redis_buffer, BUFFER_KEY_PREFIX


def buffer_key(session_id: str) -> str:
    return f"{BUFFER_KEY_PREFIX}{session_id}"


def push_segment(session_id: str, segment: bytes) -> int:
    """10초 ECG segment를 buffer에 추가. returns buffer length."""
    return redis_buffer.rpush(buffer_key(session_id), segment)

def pop_segment(session_id: str) -> bytes | None:
    """buffer에서 segment 하나 꺼내기."""
    return redis_buffer.lpop(buffer_key(session_id))

def push_segment_front(session_id: str, segment: bytes) -> int:
    """gap 발생 시 꺼낸 segment를 buffer 앞에 되돌리기."""
    return redis_buffer.lpush(buffer_key(session_id), segment)

def buffer_length(session_id: str) -> int:
    return redis_buffer.llen(buffer_key(session_id))

def get_active_sessions() -> list[str]:
    """buffer에 데이터가 있거나 gap_wait 중인 session_id 목록."""
    buffer_keys   = redis_buffer.keys(f"{BUFFER_KEY_PREFIX}*")
    gap_wait_keys = redis_buffer.keys("gap_wait:*")
    buffer_sids   = {k.decode().removeprefix(BUFFER_KEY_PREFIX) for k in buffer_keys}
    gap_wait_sids = {k.decode().removeprefix("gap_wait:") for k in gap_wait_keys}
    return list(buffer_sids | gap_wait_sids)
