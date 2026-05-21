# worker/pipeline/feature.py

from worker.task_common import redis_feature, FEATURE_KEY_PREFIX


def feature_key(session_id: str) -> str:
    return f"{FEATURE_KEY_PREFIX}{session_id}"


def push_feature(session_id: str, feature: bytes) -> int:
    """HRV feature를 feature store에 추가. returns length."""
    return redis_feature.rpush(feature_key(session_id), feature)

def get_features(session_id: str) -> list[bytes]:
    """session의 feature 전체 반환."""
    return redis_feature.lrange(feature_key(session_id), 0, -1)

def feature_length(session_id: str) -> int:
    return redis_feature.llen(feature_key(session_id))

def pop_feature(session_id: str) -> bytes | None:
    """슬라이딩: 가장 오래된 feature 1개 제거."""
    return redis_feature.lpop(feature_key(session_id))

def clear_features(session_id: str) -> None:
    redis_feature.delete(feature_key(session_id))
