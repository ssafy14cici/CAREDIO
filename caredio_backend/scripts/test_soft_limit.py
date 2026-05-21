"""
soft_time_limit 연속 초과 로직 테스트.

Celery signal(SIGUSR1)은 Windows에서 동작하지 않으므로,
카운터 증가 → 3회째 alert 생성 로직을 직접 검증한다.

실행:
    python -m scripts.test_soft_limit --session-id <id>
"""

import argparse
import sys

from packages.db.session import SessionLocal
from packages.db.models.alert import Alert
from packages.db.crud.caredio import get_patient_by_session
from worker.task_common import (
    redis_buffer,
    increment_soft_limit_fail,
    reset_soft_limit_fail,
    SOFT_LIMIT_FAIL_PREFIX,
    SOFT_LIMIT_MAX_CONSECUTIVE,
)
from worker.tasks.analyze_segment import _handle_soft_limit


def _current_count(session_id: str) -> int:
    val = redis_buffer.get(f"{SOFT_LIMIT_FAIL_PREFIX}{session_id}")
    return int(val) if val else 0


def _latest_system_alert(session_id: int):
    db = SessionLocal()
    try:
        patient = get_patient_by_session(db, session_id)
        if not patient:
            return None
        return (
            db.query(Alert)
            .filter(Alert.patient_id == patient.id, Alert.alert_type == "SYSTEM")
            .order_by(Alert.created_at.desc())
            .first()
        )
    finally:
        db.close()


def run(session_id: int):
    sid = str(session_id)

    # 초기화
    reset_soft_limit_fail(sid)
    print(f"[초기화] soft_limit_fail 카운터 리셋. session_id={session_id}")

    # 1~2회: 알림 없어야 함
    for i in range(1, SOFT_LIMIT_MAX_CONSECUTIVE):
        _handle_soft_limit(sid, "analyze_segment")
        count = _current_count(sid)
        print(f"[{i}회] 카운터={count} (알림 미발생 기대)")
        assert count == i, f"카운터 불일치: expected={i}, got={count}"

    # 3회: 알림 발생 + 카운터 리셋
    before_alert = _latest_system_alert(session_id)
    _handle_soft_limit(sid, "analyze_segment")
    count_after = _current_count(sid)
    after_alert = _latest_system_alert(session_id)

    print(f"[3회] 카운터={count_after} (0으로 리셋 기대)")
    assert count_after == 0, f"카운터 리셋 실패: got={count_after}"

    if after_alert and (before_alert is None or after_alert.id != before_alert.id):
        print(f"[3회] SYSTEM alert 생성 확인: id={after_alert.id}, title={after_alert.title}, level={after_alert.alert_level}")
    else:
        print("[3회] SYSTEM alert 미생성 — patient/doctor 연결 확인 필요")

    # 리셋 후 카운터 재시작 확인
    increment_soft_limit_fail(sid)
    count = _current_count(sid)
    print(f"[리셋 후 1회] 카운터={count} (1 기대)")
    assert count == 1, f"리셋 후 카운터 불일치: got={count}"

    reset_soft_limit_fail(sid)
    print("\n테스트 완료.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--session-id", type=int, required=True)
    args = parser.parse_args()
    run(args.session_id)
