import redis
from packages.core.config import settings

_client: redis.Redis | None = None
_buffer_client: redis.Redis | None = None
_signal_client: redis.Redis | None = None
_feature_client: redis.Redis | None = None


def get_redis() -> redis.Redis:
    global _client
    if _client is None:
        _client = redis.Redis(
            host=settings.REDIS_HOST,
            port=settings.REDIS_PORT,
            db=0,
            decode_responses=False,  # bytes 값 그대로 저장
        )
    return _client


def get_redis_buffer() -> redis.Redis:
    """ECG segment buffer 전용 클라이언트 (DB 2, worker의 redis_buffer와 동일)."""
    global _buffer_client
    if _buffer_client is None:
        _buffer_client = redis.Redis(
            host=settings.REDIS_HOST,
            port=settings.REDIS_PORT,
            db=2,
            decode_responses=False,
        )
    return _buffer_client


def get_redis_signal() -> redis.Redis:
    """ECG sliding signal window client (DB 3)."""
    global _signal_client
    if _signal_client is None:
        _signal_client = redis.Redis(
            host=settings.REDIS_HOST,
            port=settings.REDIS_PORT,
            db=3,
            decode_responses=False,
        )
    return _signal_client


def get_redis_feature() -> redis.Redis:
    """HRV feature window client (DB 4)."""
    global _feature_client
    if _feature_client is None:
        _feature_client = redis.Redis(
            host=settings.REDIS_HOST,
            port=settings.REDIS_PORT,
            db=4,
            decode_responses=False,
        )
    return _feature_client
