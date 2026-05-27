# worker/task_common.py

import redis
from packages.core.config import settings
from packages.db.session import SessionLocal
from packages.db.crud.system import get_latest_config
from packages.db.models.system import Config

# ── Redis 연결 ──────────────────────────────────────────────────
# DB 0: Celery Broker
# DB 1: Celery Backend
# DB 2: Buffers  (10초 segment 임시 저장)
# DB 3: Signals  (2분 window 대상 signal)
# DB 4: Features (HRV feature)

def _conn(db: int) -> redis.Redis:
    return redis.Redis(
        host=settings.REDIS_HOST,
        port=settings.REDIS_PORT,
        db=db,
        decode_responses=False,
    )

redis_buffer  = _conn(2)
redis_signal  = _conn(3)
redis_feature = _conn(4)

# Key 패턴: {prefix}:{session_id}
BUFFER_KEY_PREFIX       = "buffers:"
SIGNAL_KEY_PREFIX       = "signals:"
FEATURE_KEY_PREFIX      = "features:"
BATCH_WINDOW_KEY_PREFIX = "batch_window:"

# ECG 수신 주기 고정값
SEGMENT_SECONDS = 10

# SoftTimeLimitExceeded 연속 실패 카운터
SOFT_LIMIT_FAIL_PREFIX  = "soft_limit_fail:"
SOFT_LIMIT_MAX_CONSECUTIVE = 3

def increment_soft_limit_fail(session_id: str) -> int:
    key = f"{SOFT_LIMIT_FAIL_PREFIX}{session_id}"
    count = redis_buffer.incr(key)
    redis_buffer.expire(key, 3600)
    return int(count)

def reset_soft_limit_fail(session_id: str) -> None:
    redis_buffer.delete(f"{SOFT_LIMIT_FAIL_PREFIX}{session_id}")

# ── 세션 완료 분산 락 ────────────────────────────────────────────
# complete_session과 terminate_session_by_timeout이 동시에 실행될 때
# 세션 상태를 중복 갱신하지 않도록 세션별 Redis 락을 사용한다.

SESSION_COMPLETE_LOCK_PREFIX = "session_complete_lock:"
SESSION_COMPLETE_LOCK_TTL    = 30  # 초


def acquire_session_complete_lock(session_id: int | str, holder: str) -> bool:
    key = f"{SESSION_COMPLETE_LOCK_PREFIX}{session_id}"
    return bool(redis_buffer.set(key, holder, nx=True, ex=SESSION_COMPLETE_LOCK_TTL))


def release_session_complete_lock(session_id: int | str) -> None:
    redis_buffer.delete(f"{SESSION_COMPLETE_LOCK_PREFIX}{session_id}")


# ── DB Config 로딩 (worker 시작 시 1회 캐싱) ────────────────────

_config_cache: Config | None = None

def get_config() -> Config:
    global _config_cache
    if _config_cache is None:
        db = SessionLocal()
        try:
            _config_cache = get_latest_config(db)
        finally:
            db.close()
    return _config_cache
