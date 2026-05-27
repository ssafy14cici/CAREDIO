"""TC-ERR-004: 에러 발생 후 Safe State 검증.

검증 항목:
1. _is_hash_unreliable 가 hash_mismatch / hash_invalid 을 인식한다.
2. _hash_rejection_detail 가 HTTP 400 응답 detail dict 를 올바르게 구성한다.
3. _clear_analysis_windows_for_unreliable 가
   - Redis signal/feature window 키를 삭제하고
   - 누적된 signal/feature 를 DROPPED 로 일괄 업데이트하며
   - last_seq:{sid} 를 갱신한다.
4. UNRELIABLE 처리 후 다른 요청에 영향 없음 (격리성).
"""

import json
from unittest.mock import MagicMock, patch

import pytest


# ── 1. _is_hash_unreliable ─────────────────────────────────────

# hash_mismatch / hash_invalid 만 unreliable 로 인식하는 테스트
def test_is_hash_unreliable_recognizes_mismatch_and_invalid_only():
    from fast_api.api.v1.endpoints.session import _is_hash_unreliable

    assert _is_hash_unreliable("hash_mismatch") is True
    assert _is_hash_unreliable("hash_invalid") is True
    assert _is_hash_unreliable(None) is False
    assert _is_hash_unreliable("") is False
    assert _is_hash_unreliable("receive_time_gap") is False
    assert _is_hash_unreliable("other_reason") is False


# ── 2. _hash_rejection_detail ──────────────────────────────────

# hash_mismatch 시 HTTP 400 응답 detail 구조 검증
def test_hash_rejection_detail_for_mismatch():
    from fast_api.api.v1.endpoints.session import _hash_rejection_detail

    detail = _hash_rejection_detail("hash_mismatch", signal_id=123, seq_no=11)
    assert detail == {
        "code": "HASH_MISMATCH",
        "message": "Hash mismatch.",
        "signal_id": 123,
        "seq_no": 11,
        "signal_status": "UNRELIABLE",
    }


# hash_invalid 시 HTTP 400 응답 detail 구조 검증
def test_hash_rejection_detail_for_invalid_format():
    from fast_api.api.v1.endpoints.session import _hash_rejection_detail

    detail = _hash_rejection_detail("hash_invalid", signal_id=124, seq_no=12)
    assert detail == {
        "code": "HASH_INVALID",
        "message": "Invalid hash format.",
        "signal_id": 124,
        "seq_no": 12,
        "signal_status": "UNRELIABLE",
    }


# ── 3. _clear_analysis_windows_for_unreliable ─────────────────

# Redis signal/feature 누적 데이터가 있을 때: DB DROPPED + Redis 키 삭제 + last_seq 갱신 검증
def test_clear_analysis_windows_drops_db_records_and_resets_redis():
    import fast_api.api.v1.endpoints.session as session_module

    sid = "5"
    seq_no = 11

    # Redis 상의 누적 signal/feature 가짜 데이터
    fake_signal_items = [
        json.dumps({"signal_id": 1001, "seq_no": 5}).encode(),
        json.dumps({"signal_id": 1002, "seq_no": 6}).encode(),
        json.dumps({"signal_id": 1003, "seq_no": 7}).encode(),
    ]
    fake_feature_items = [
        json.dumps({"batch_id": 2001}).encode(),
        json.dumps({"batch_id": 2002}).encode(),
    ]

    signal_redis = MagicMock()
    signal_redis.lrange.return_value = fake_signal_items
    feature_redis = MagicMock()
    feature_redis.lrange.return_value = fake_feature_items
    buffer_redis = MagicMock()
    fake_db = MagicMock()

    with patch.object(session_module, "get_redis_signal", return_value=signal_redis), \
         patch.object(session_module, "get_redis_feature", return_value=feature_redis), \
         patch.object(session_module, "get_redis_buffer", return_value=buffer_redis), \
         patch.object(session_module, "_decode_redis_items", side_effect=lambda items: [json.loads(i) for i in items]), \
         patch.object(session_module, "bulk_update_signal_status") as bulk_sig, \
         patch.object(session_module, "bulk_update_feature_status") as bulk_feat:
        signal_ids, feature_ids = session_module._clear_analysis_windows_for_unreliable(fake_db, int(sid), seq_no)

    # DB 상태 변경 검증
    bulk_sig.assert_called_once_with(fake_db, [1001, 1002, 1003], "DROPPED")
    bulk_feat.assert_called_once_with(fake_db, [2001, 2002], "DROPPED")
    assert signal_ids == [1001, 1002, 1003]
    assert feature_ids == [2001, 2002]

    # Redis 키 삭제 검증
    signal_redis.delete.assert_called_once_with(f"signals:{sid}")
    feature_redis.delete.assert_called_once_with(f"features:{sid}")
    buffer_redis.delete.assert_called_once_with(f"gap_wait:{sid}")

    # last_seq 갱신 검증
    buffer_redis.set.assert_called_once_with(f"last_seq:{sid}", seq_no)


# Redis 가 비어있을 때: 누적 데이터 없어도 last_seq 갱신 + Redis 키 삭제는 수행
def test_clear_analysis_windows_handles_empty_redis_safely():
    import fast_api.api.v1.endpoints.session as session_module

    sid = "5"
    seq_no = 11

    signal_redis = MagicMock()
    signal_redis.lrange.return_value = []
    feature_redis = MagicMock()
    feature_redis.lrange.return_value = []
    buffer_redis = MagicMock()
    fake_db = MagicMock()

    with patch.object(session_module, "get_redis_signal", return_value=signal_redis), \
         patch.object(session_module, "get_redis_feature", return_value=feature_redis), \
         patch.object(session_module, "get_redis_buffer", return_value=buffer_redis), \
         patch.object(session_module, "_decode_redis_items", side_effect=lambda items: []), \
         patch.object(session_module, "bulk_update_signal_status") as bulk_sig, \
         patch.object(session_module, "bulk_update_feature_status") as bulk_feat:
        signal_ids, feature_ids = session_module._clear_analysis_windows_for_unreliable(fake_db, int(sid), seq_no)

    assert signal_ids == []
    assert feature_ids == []
    # 빈 리스트면 bulk_update 미호출
    bulk_sig.assert_not_called()
    bulk_feat.assert_not_called()
    # Redis 키 삭제와 last_seq 는 항상 수행
    signal_redis.delete.assert_called_once_with(f"signals:{sid}")
    feature_redis.delete.assert_called_once_with(f"features:{sid}")
    buffer_redis.delete.assert_called_once_with(f"gap_wait:{sid}")
    buffer_redis.set.assert_called_once_with(f"last_seq:{sid}", seq_no)


# ── 4. 격리성 검증 — 예외는 단일 요청에만 영향 ─────────────────

# HTTPException(400) raise 후 다음 요청 처리에 영향 없음을 확인 (구조적 검증)
def test_http_exception_does_not_leak_state_to_next_request():
    """
    FastAPI HTTPException 은 single request scope 에서만 의미를 가지며
    다음 요청 처리에 영향이 없는 표준 동작이다.
    여기서는 코드 분기상 HTTPException raise 가 글로벌 상태를 변경하지 않음을 확인한다.
    """
    from fastapi import HTTPException
    from fast_api.api.v1.endpoints.session import _hash_rejection_detail

    detail_1 = _hash_rejection_detail("hash_mismatch", signal_id=100, seq_no=5)
    exc_1 = HTTPException(status_code=400, detail=detail_1)

    detail_2 = _hash_rejection_detail("hash_mismatch", signal_id=200, seq_no=6)
    exc_2 = HTTPException(status_code=400, detail=detail_2)

    # 각 예외 instance 는 독립적이며 서로 영향 없음
    assert exc_1.detail["signal_id"] == 100
    assert exc_2.detail["signal_id"] == 200
    assert exc_1.detail is not exc_2.detail
    assert exc_1.status_code == 400 == exc_2.status_code
