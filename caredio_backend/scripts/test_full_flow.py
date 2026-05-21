# scripts/test_full_flow.py
# 실행 전:
#   1. testfiles/ 폴더에 0.csv ~ N.csv 준비
#   2. DOCTOR_TOKEN에 Keycloak doctor 토큰 입력

import requests
import hashlib
import time
from pathlib import Path
import json

BASE_URL = "http://localhost:8000/api/v1"
CHUNK_DIR = "testfiles"
PATIENT_ID = 1

DOCTOR_TOKEN = ""  # Keycloak에서 발급받은 doctor JWT 토큰


def auth_header():
    if not DOCTOR_TOKEN:
        raise RuntimeError("DOCTOR_TOKEN을 입력하세요")
    return {"Authorization": f"Bearer {DOCTOR_TOKEN}"}


# ── 1. 세션 시작 ───────────────────────────────────────────────
resp = requests.post(f"{BASE_URL}/session/start", json={
    "patient_id": PATIENT_ID,
    "fs": 250,
    "upload_type": "stream",
    "batch_duration": 120,
})
assert resp.status_code == 200, f"session/start 실패: {resp.text}"
session_id = resp.json()["session_id"]
print(f"✅ 세션 시작: session_id={session_id}")


# ── 2. CSV 파일 전송 ───────────────────────────────────────────
chunk_files = sorted(
    Path(CHUNK_DIR).glob("*.csv"),
    key=lambda f: int(f.stem)
)
assert chunk_files, f"testfiles/ 에 CSV 파일이 없습니다"

for seq_no, csv_file in enumerate(chunk_files):
    raw = csv_file.read_bytes()
    hash_value = hashlib.sha256(raw).hexdigest()
    start_at = f"2026-05-06T00:00:{seq_no:02d}Z"

    resp = requests.post(
        f"{BASE_URL}/session/send",
        data={
            "session_id": session_id,
            "seq_no": seq_no,
            "start_at": start_at,
            "duration": 1,
            "hash": hash_value,
        },
        files={"file": (csv_file.name, raw, "text/csv")},
    )
    print(f"  seq_no={seq_no} ({csv_file.name}): {resp.status_code} {resp.json()}")
    time.sleep(0.3)

print(f"\n✅ {len(chunk_files)}개 전송 완료")


# ── 3. 세션 종료 ───────────────────────────────────────────────
resp = requests.post(f"{BASE_URL}/session/finish", json={"session_id": session_id})
print(f"\n세션 종료: {resp.status_code} {resp.json()}")


# ── 4. Celery 분석 대기 ────────────────────────────────────────
print("\nCelery 분석 대기 중... (20초)")
time.sleep(20)


# ── 5. 결과 목록 조회 ─────────────────────────────────────────
resp = requests.get(
    f"{BASE_URL}/results",
    params={"patient_id": PATIENT_ID},
    headers=auth_header(),
)
print(f"\n결과 목록 조회: {resp.status_code}")
print(json.dumps(resp.json(), indent=2, ensure_ascii=False))


# ── 6. 상세 결과 조회 ─────────────────────────────────────────
resp = requests.get(
    f"{BASE_URL}/results/{session_id}",
    headers=auth_header(),
)
print(f"\n상세 결과 조회: {resp.status_code}")
data = resp.json()
print(json.dumps(data, indent=2, ensure_ascii=False, default=str))

# 데이터 확인
if resp.status_code == 200:
    d = data["data"]
    print(f"\n--- 요약 ---")
    print(f"  feature 포인트 수  : {len(d.get('features', []))}")
    print(f"  predict 포인트 수  : {len(d.get('predicts', []))}")
    print(f"  signal segment 수  : {len(d.get('signal_segments', []))}")
    if d.get("features"):
        print(f"  feature 컬럼       : {list(d['features'][0].keys())}")
