"""Timeout 전이 시나리오 검증 스크립트 (verbose).

실행:
    .venv\\Scripts\\python.exe scripts\\test_timeout_flow.py

전제:
    - uvicorn 이 127.0.0.1:8000 에서 떠 있어야 함
    - patient(id=1) 가 시드돼 있어야 함

검증 흐름:
    [1] /start             → status=RECORDING
    [2] /send seq=0        → 200, signal 저장
    [3] backdating (-70s)  → 60초 갭 시뮬레이션
    [4] /send seq=1        → 200, RECORDING → TIMEOUT
    [5] /send seq=2        → 200, TIMEOUT → TIMEOUT_PROCESSING
"""

import hashlib
import sys
from datetime import datetime, timezone

import httpx
from sqlalchemy import text

sys.path.insert(0, ".")
from packages.db.session import engine

API_BASE = "http://127.0.0.1:8000/api/v1"
PATIENT_ID = 1


def _send(client: httpx.Client, session_id: int, seq_no: int, payload: bytes) -> httpx.Response:
    h = hashlib.sha256(payload).hexdigest()
    files = {"file": (f"{seq_no}.csv", payload, "text/csv")}
    data = {
        "session_id": str(session_id),
        "seq_no": str(seq_no),
        "start_at": datetime.now(timezone.utc).isoformat(),
        "duration": "10",
        "hash": h,
    }
    return client.post(f"{API_BASE}/session/send", data=data, files=files)


def _session_row(session_id: int) -> tuple:
    with engine.begin() as conn:
        return conn.execute(
            text("SELECT id, status, start_at, end_at FROM session WHERE id = :sid"),
            {"sid": session_id},
        ).first()


def _signals_for(session_id: int) -> list:
    with engine.begin() as conn:
        rows = conn.execute(
            text(
                "SELECT id, seq_no, status, send_at, "
                "EXTRACT(EPOCH FROM (NOW() - send_at))::INT AS age_sec "
                "FROM signal WHERE session_id = :sid ORDER BY seq_no"
            ),
            {"sid": session_id},
        ).all()
    return rows


def _backdate_signal(session_id: int, seq_no: int, seconds: int) -> None:
    with engine.begin() as conn:
        conn.execute(
            text(
                "UPDATE signal SET send_at = NOW() - (:sec * INTERVAL '1 second') "
                "WHERE session_id = :sid AND seq_no = :seq"
            ),
            {"sid": session_id, "seq": seq_no, "sec": seconds},
        )


def _show(label: str, session_id: int) -> None:
    s = _session_row(session_id)
    sigs = _signals_for(session_id)
    print(f"   ╭─ {label}")
    print(f"   │ session: id={s[0]}, status={s[1]}, end_at={s[3]}")
    if sigs:
        print(f"   │ signals (session_id={session_id}):")
        for sig in sigs:
            print(f"   │   - id={sig[0]}, seq_no={sig[1]}, status={sig[2]}, send_at_age={sig[4]}s")
    else:
        print(f"   │ signals: (none)")
    print(f"   ╰─")


def _check(passed: bool, label: str) -> None:
    icon = "✅" if passed else "❌"
    print(f"   {icon} {label}")


def run() -> None:
    print("━" * 64)
    print("  Timeout 전이 시나리오 검증")
    print("━" * 64)

    with httpx.Client(timeout=10.0) as client:
        # ───── [1] 세션 시작 ─────
        print("\n[1] POST /api/v1/session/start  (patient_id=1, fs=250)")
        r = client.post(f"{API_BASE}/session/start", json={"patient_id": PATIENT_ID, "fs": 250})
        r.raise_for_status()
        session_id = r.json()["session_id"]
        print(f"    ↳ HTTP {r.status_code}  body={r.json()}")
        _show("세션 생성 직후 DB 상태", session_id)
        _check(_session_row(session_id)[1] == "RECORDING", "session.status == RECORDING")

        # ───── [2] seq=0 정상 전송 ─────
        print("\n[2] POST /api/v1/session/send  seq_no=0")
        r = _send(client, session_id, 0, b"a,b\n1,2\n")
        body = r.json() if r.status_code == 200 else {"error": r.text}
        print(f"    ↳ HTTP {r.status_code}  body={body}")
        _show("seq=0 적재 후", session_id)
        _check(r.status_code == 200, "seq=0 → 200 OK")

        # ───── [3] backdating ─────
        print("\n[3] DB UPDATE: signal[seq_no=0].send_at  ←  NOW() - 70s")
        _backdate_signal(session_id, 0, 70)
        _show("backdating 결과", session_id)
        _check(_signals_for(session_id)[0][4] >= 60, "send_at 이 60초 이상 과거")

        # ───── [4] seq=1 (TIMEOUT 마킹 기대) ─────
        print("\n[4] POST /api/v1/session/send  seq_no=1   (60s 갭 → TIMEOUT 마킹 기대)")
        r = _send(client, session_id, 1, b"a,b\n3,4\n")
        body = r.json() if r.status_code == 200 else {"error": r.text}
        print(f"    ↳ HTTP {r.status_code}  body={body}")
        _show("seq=1 처리 후", session_id)
        status1 = _session_row(session_id)[1]
        _check(r.status_code == 200, "seq=1 → 200 OK (요청 자체는 정상 수신)")
        _check(status1 == "TIMEOUT", f"session.status: RECORDING → TIMEOUT  (실제: {status1})")

        # ───── [5] seq=2 (TIMEOUT_PROCESSING 전이 기대) ─────
        print("\n[5] POST /api/v1/session/send  seq_no=2   (TIMEOUT → TIMEOUT_PROCESSING 기대)")
        r = _send(client, session_id, 2, b"a,b\n5,6\n")
        body = r.json() if r.status_code == 200 else {"error": r.text}
        print(f"    ↳ HTTP {r.status_code}  body={body}")
        _show("seq=2 처리 후", session_id)
        status2 = _session_row(session_id)[1]
        _check(r.status_code == 200, "seq=2 → 200 OK (게이트 통과)")
        _check(status2 == "TIMEOUT_PROCESSING", f"session.status: TIMEOUT → TIMEOUT_PROCESSING  (실제: {status2})")

        print("\n" + "━" * 64)
        print(f"  최종 session_id={session_id}  status={status2}")
        print("━" * 64)


if __name__ == "__main__":
    run()
