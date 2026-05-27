# Locust 기반 서버 부하 테스트 문서

## 1. 문서 목적

본 문서는 Caredio / OceansBio ECG 분석 서버의 부하 테스트 절차와 검증 항목을 정리한다.

테스트의 목적은 단순 API 호출 성공 여부가 아니라, 실제 환자 단말이 ECG 신호를 전송하는 상황을 Locust로 재현하고 다음 항목을 확인하는 것이다.

- 다중 환자 세션 동시 시작
- 10초 단위 ECG signal 전송
- `seq_no` 기반 순서 검증
- 중복 / 유실 / 순서 뒤바뀜 / 지연 전송 대응
- Hash 기반 데이터 무결성 검증
- Redis / Celery 기반 비동기 처리 안정성
- Timeout 및 finish 미호출 상황 대응
- Nginx, API Server, DB, Celery, Redis 관측 지표 확인

- 정합성을 위해 세션이 DB connection pool(최대 40개)을 유지하는 방식이기 때문에 그에 맞게 테스트 인원수를 적게 유지하여 테스트를 진행하였습니다.
- 추후 서버 증설이 진행된다면 Users, Spawn rate, Run time 등의 조건을 점진적으로 상향 조정하여 시스템의 최대 처리량 및 응답 시간을 재평가할 필요가 있습니다.
---

## 2. 테스트 범위

### 2.1 포함 범위

| 구분 | 내용 |
|---|---|
| Session 시작 | 환자 토큰 기반 `/api/v1/session/start` 호출 |
| ECG 전송 | `/api/v1/session/send` multipart CSV 업로드 |
| Session 종료 | `/api/v1/session/finish` 호출 |
| 인증 | Bearer Access Token 기반 인증 |
| 다중 사용자 | Locust virtual user로 다중 환자 단말 시뮬레이션 |
| 순서 이상 | out-of-order, duplicate, skip 시나리오 |
| 무결성 이상 | hash mismatch 시나리오 |
| 지연 전송 | `send_time` lag 시나리오 |
| Timeout 유도 | `finish-on-stop=false`로 finish 미호출 |
| 관측 | Locust, Grafana, Loki, PostgreSQL, Redis, Celery 로그 확인 |

### 2.2 제외 범위

| 구분 | 제외 사유 |
|---|---|
| 실제 Flutter UI 성능 | Locust는 API 부하 도구이며 UI 렌더링 성능을 측정하지 않음 |
| 의료 분석 정확도 | 테스트 목적은 서버 처리 안정성 검증이며 AI 모델 정확도 검증이 아님 |
| 장비 센서 품질 | 실제 센서가 아닌 CSV 기반 시뮬레이션 |
| 운영 규모 성능 보장 | 본 테스트는 MVP 검증 목적이며 운영급 한계 산정은 별도 필요 |

---

## 3. 테스트 환경

### 3.1 대상 서버

| 항목 | 값 |
|---|---|
| API Host | `https://api.ssafywte.site` |
| Protocol | HTTPS |
| Proxy | Nginx |
| API Server | FastAPI |
| Worker | Celery |
| Queue / Buffer | Redis |
| DB | PostgreSQL |
| 인증 | Keycloak OIDC / JWT |

### 3.2 테스트 클라이언트

| 항목 | 값 |
|---|---|
| Tool | Locust |
| 실행 위치 | 개발 PC 또는 테스트 서버 |
| OS | Windows Git Bash 기준 |
| Python | venv 환경 |
| 테스트 코드 위치 | `caredio_backend/locust_test/locustfile.py` |
| 토큰 파일 | `patient_tokens.txt` |
| ECG 원본 데이터 | `./test_data/*.csv` |

---

## 4. 테스트 데이터 구성

### 4.1 토큰 파일

`patient_tokens.txt`

```txt
# One bearer token per line
eyJhbGciOi...<patient_token_1>
eyJhbGciOi...<patient_token_2>
eyJhbGciOi...<patient_token_3>
```

주의사항:

- 한 줄에 하나의 patient access token만 입력한다.
- `Bearer` 접두사는 파일에 넣지 않는다.
- Locust 코드에서 `Authorization: Bearer <token>` 형식으로 자동 구성한다.
- 가능하면 Locust 사용자 수보다 token 수가 같거나 많아야 한다.
- token 수보다 Locust users가 많으면 같은 환자 토큰이 재사용되어 active session 중복 충돌이 발생할 수 있다.

### 4.2 ECG 테스트 데이터

`./test_data` 디렉터리에 CSV 원본 파일을 둔다.

```txt
locust_test/
  locustfile.py
  patient_tokens.txt
  test_data/
    sample_1.csv
    sample_2.csv
    sample_3.csv
    sample_4.csv
```

주의사항:

- 원문 CSV 전체를 한 요청에 보내면 Nginx `413 Request Entity Too Large`가 발생할 수 있다.
- Locust는 CSV 원본을 `fs × duration` 행 단위로 잘라 10초 segment만 전송해야 한다.
- 기본 기준은 `250Hz × 10초 = 2500 rows`이다.
- CSV에 header가 있다면 segment slicing 시 header 제외 여부를 코드에서 명확히 처리해야 한다.

---

## 5. Locust 주요 옵션

| 옵션 | 기본값 | 설명 |
|---|---:|---|
| `--host` | 필수 | API 서버 주소 |
| `--tokens-file` | `patient_tokens.txt` | patient token 목록 파일 |
| `--test-data-dir` | `./test_data` | ECG CSV 원본 디렉터리 |
| `--session-fs` | `250` | sampling frequency |
| `--signal-duration-sec` | `10` | signal duration |
| `--send-interval-ms` | `1000` | virtual phone별 signal 전송 간격 |
| `--poll-interval-ms` | `2000` | `/auth/me` polling 간격 |
| `--out-of-order-rate` | `0.0` | 미래 seq를 먼저 보내는 확률 |
| `--duplicate-rate` | `0.0` | 직전 seq를 중복 전송하는 확률 |
| `--skip-rate` | `0.0` | 특정 seq를 건너뛰는 확률 |
| `--hash-mismatch-rate` | `0.0` | 잘못된 hash를 보내는 확률 |
| `--send-time-lag-sec` | `10` | 지연 전송 시 send_time을 과거로 미는 초 |
| `--send-time-lag-rate` | `0.0` | send_time 지연 적용 확률 |
| `--finish-on-stop` | `true` | Locust 종료 시 session finish 호출 여부 |

---

## 6. 실행 방법

### 6.1 기본 실행

```bash
locust -f locustfile.py \
  --host https://api.ssafywte.site \
  --tokens-file patient_tokens.txt \
  --test-data-dir ./test_data \
  --send-interval-ms 1000 \
  --out-of-order-rate 0 \
  --duplicate-rate 0 \
  --skip-rate 0
```

실행 후 브라우저에서 Locust Web UI 접속:

```txt
http://localhost:8089
```

### 6.2 CLI headless 실행 예시

```bash
locust -f locustfile.py \
  --headless \
  --host https://api.ssafywte.site \
  --users 5 \
  --spawn-rate 1 \
  --run-time 3m \
  --tokens-file patient_tokens.txt \
  --test-data-dir ./test_data \
  --send-interval-ms 1000
```

---

## 7. 테스트 시나리오

## TC-LOAD-001. 정상 단일 환자 전송

| 항목 | 값 |
|---|---|
| Users | 1 |
| Spawn rate | 1 |
| Signal 개수 | 최소 12개 이상 |
| 전송 간격 | 1000ms |
| 이상 옵션 | 모두 0 |
| finish | 호출 |

목적:

- session 시작, signal 전송, finish 호출 기본 흐름 검증
- 12개 signal 전송으로 2분 window 생성 가능 여부 확인

확인 항목:

- `/session/start` 200
- `/session/send` 200
- `/session/finish` 정상 호출
- signal row 저장
- preprocessing / feature 생성 여부
- 서버 5xx 없음

---

## TC-LOAD-002. 정상 다중 환자 전송

| 항목 | 값 |
|---|---|
| Users | 5 |
| Spawn rate | 1 |
| 전송 간격 | 1000ms |
| 이상 옵션 | 모두 0 |
| finish | 호출 |

목적:

- 여러 환자 단말이 동시에 ECG를 전송하는 기본 상황 재현

확인 항목:

- 환자별 session 분리
- signal이 다른 session에 섞이지 않음
- API 실패율 0%에 근접
- Celery backlog 과도 증가 없음

---

## TC-LOAD-003. Ramp-up 부하

| 항목 | 값 |
|---|---|
| Users | 10 |
| Spawn rate | 2 |
| 전송 간격 | 500ms |
| 지속 시간 | 10분 |

목적:

- 사용자가 점진적으로 증가할 때 서버 안정성 확인

확인 항목:

- API latency P95
- 실패율
- Nginx 4xx / 5xx
- DB connection pool 부족 여부
- Redis memory 증가
- Celery queue backlog

---

## TC-LOAD-004. Spike 부하

| 항목 | 값 |
|---|---|
| Users | 10 |
| Spawn rate | 5 |
| 전송 간격 | 500ms |

목적:

- 갑작스러운 동시 접속 / 동시 세션 시작 상황 재현

확인 항목:

- `/session/start` 병목
- JWT 검증 병목
- DB insert 지연
- Nginx 502 / 504 발생 여부
- API server restart 여부

---

## TC-LOAD-005. Burst 전송

| 항목 | 값 |
|---|---|
| Users | 5 |
| 전송 간격 | 100ms |
| 이상 옵션 | 모두 0 |

목적:

- 클라이언트 로컬 버퍼가 복구 후 짧은 시간에 몰아서 재전송하는 상황 재현

확인 항목:

- API 서버가 요청을 빠르게 수신하는지
- Redis buffer 적재 정상
- Celery가 뒤에서 처리하는지
- DB insert 실패 없음
- 413 재발 여부 없음

---

## TC-LOAD-006. 순서 뒤바뀜 Out-of-order

실행 예시:

```bash
locust -f locustfile.py \
  --host https://api.ssafywte.site \
  --tokens-file patient_tokens.txt \
  --test-data-dir ./test_data \
  --out-of-order-rate 0.2 \
  --send-interval-ms 1000
```

목적:

- `seq_no`가 `1, 2, 4, 3, 5...`처럼 도착하는 상황 검증

확인 항목:

- 서버가 즉시 500을 발생시키지 않음
- Redis buffer / 순서 보정 로직 동작
- 늦게 도착한 signal 처리 정책 확인
- signal.status 확인
- audit 기록 확인

---

## TC-LOAD-007. 중복 seq_no

실행 예시:

```bash
locust -f locustfile.py \
  --host https://api.ssafywte.site \
  --tokens-file patient_tokens.txt \
  --duplicate-rate 0.1
```

목적:

- 동일 signal 재전송 또는 클라이언트 버그 상황 재현

확인 항목:

- 중복 seq_no 거부
- 409 Conflict 또는 정의된 에러 응답
- DB 중복 insert 방지
- audit 기록
- 이후 정상 signal 처리는 계속됨

---

## TC-LOAD-008. seq_no 유실

실행 예시:

```bash
locust -f locustfile.py \
  --host https://api.ssafywte.site \
  --tokens-file patient_tokens.txt \
  --skip-rate 0.1
```

목적:

- 중간 signal이 아예 오지 않는 상황 재현

확인 항목:

- 누락 seq_no LOST 처리
- 관련 window DROPPED 또는 gap 처리
- session 상태가 COMPLETED_WITH_GAP으로 이어지는지 확인
- audit 기록

---

## TC-LOAD-009. Hash 불일치

실행 예시:

```bash
locust -f locustfile.py \
  --host https://api.ssafywte.site \
  --tokens-file patient_tokens.txt \
  --hash-mismatch-rate 0.05
```

목적:

- ECG 파일이 전송 중 변조되었거나 hash가 맞지 않는 상황 재현

확인 항목:

- Hash mismatch 감지
- 서버가 400 또는 정의된 에러 응답 반환
- 해당 signal UNRELIABLE 또는 거부 처리
- audit 기록
- 정상 signal 처리는 계속됨

---

## TC-LOAD-010. send_time 지연

실행 예시:

```bash
locust -f locustfile.py \
  --host https://api.ssafywte.site \
  --tokens-file patient_tokens.txt \
  --send-time-lag-rate 0.1 \
  --send-time-lag-sec 10
```

목적:

- 네트워크 지연 또는 로컬 버퍼 재전송 상황 재현

확인 항목:

- 전송-수신 시간차 기준 지연 감지
- UNRELIABLE / DELAYED 처리
- Redis / 분석 제외 정책 확인
- audit 기록

---

## TC-LOAD-011. finish api 없이 중단

실행 예시:

```bash
locust -f locustfile.py \
  --host https://api.ssafywte.site \
  --tokens-file patient_tokens.txt \
  --finish-on-stop false
```

목적:

- 앱 강제 종료, 네트워크 단절 등으로 finish API가 호출되지 않는 상황 재현

확인 항목:

- 일정 시간 무신호 후 TIMEOUT 계열 상태 전환
- 수신된 signal 보존
- 이후 자동 종료 정책 동작
- audit 기록

---

## TC-LOAD-012. finish 이후 signal 전송

목적:

- 이미 종료된 session에 signal이 추가로 들어오는 상황 검증

확인 항목:

- 완료 session에 signal 추가 저장 금지
- 409 Conflict 또는 정의된 상태 불일치 응답
- audit 기록

비고:

- 현재 locustfile에 별도 시나리오 task가 없다면 추가 구현 필요

---

## TC-LOAD-013. Soak 테스트

| 항목 | 값 |
|---|---|
| Users | 5 |
| Run time | 6분, 12분, 25분 |
| 전송 간격 | 1000ms |
| 이상 옵션 | 일부 소량 적용 가능 |

목적:

- 장시간 실행 시 memory leak, Redis key 누적, Celery backlog 누적 확인

확인 항목:

- API server memory 지속 증가 여부
- Redis key 누적 여부
- Celery worker error / restart 여부
- DB connection 누수
- 로그 파일 과도 증가


## TC-LOAD-014. 활성 세션 존재 도중 새로운 세션 시작 테스트

| 항목 | 값 |
|---|---|
| Users | 1 |
| 조건 | 세션 시작 후 fastapi docs를 이용해 session/start api 호출 |

목적:

- 비정상 종료로 finish api를 호출하지 않아 세션 상태가 RECORDING, TIMEOUT, TIMEOUT_PROCESSING 상태일 때,
  기존 세션을 종료하고 새로운 세션이 정상적으로 시작되는지 확인

확인 항목:

- 기존 Session의 Status가 SUPERSEDING -> COMPLETED_AS_SUPERSEDED로 상태변경 되는지 확인
- 새로운 Session이 정상적으로 시작되는지 확인


## TC-LOAD-015. 정상 동작 가능 범위 탐색 테스트

| 항목 | 값 |
|---|---|
| Users | 5, 10, 15, 20 |
| Run time | 20분 |
| 전송 간격 | 200ms, 500ms, 1000ms |

목적:

- 서버가 정상적으로 동작할 수 있는 유저 범위 테스트



---

## 8. 관측 지표

### 8.1 Locust

| 지표 | 기준 |
|---|---|
| Requests | 총 요청 수 |
| Failures | 실패 수 |
| Failure rate | 실패율 |
| Average response time | 평균 응답시간 |
| Median response time | 중앙값 |
| P95 / P99 | 지연 percentile |
| RPS | 초당 요청 수 |
| Error response | 400, 401, 403, 409, 413, 422, 500 등 |

### 8.2 Nginx

| 지표 | 확인 내용 |
|---|---|
| 413 | Request body size 초과 |
| 499 | client closed request |
| 502 | upstream 오류 |
| 504 | upstream timeout |
| request time | proxy 지연 |
| upstream response time | API 서버 지연 |

### 8.3 API Server

| 지표 | 확인 내용 |
|---|---|
| 2xx | 정상 처리 |
| 4xx | 기대된 거부인지 확인 |
| 5xx | 서버 오류 |
| request latency | API 처리 시간 |
| auth failure | 토큰 문제 |
| hash mismatch | 무결성 실패 |
| seq conflict | 순서 / 중복 문제 |

### 8.4 Redis / Celery

| 지표 | 확인 내용 |
|---|---|
| Redis memory | buffer 누적 |
| Redis key count | key 삭제 정상 여부 |
| Celery queue length | backlog |
| Worker error | task 실패 |
| soft time limit | 전처리 지연 |
| retry count | 재시도 증가 |

### 8.5 PostgreSQL

| 테이블 | 확인 내용 |
|---|---|
| `session` | status, start_at, end_at, final_seq_no |
| `signal` | seq_no, status, hash, file_path |
| `preprocessing` | window 생성 여부 |
| `feature` | HRV feature 생성 여부 |
| `predict_result` | predict 생성 여부 |
| `audit` | 예외 / 오류 / 상태 변경 기록 |

---

## 9. DB 확인 쿼리 예시

### 9.1 특정 session 확인

```sql
SELECT id, patient_id, status, start_at, end_at, final_seq_no, created_at
FROM session
WHERE id = <session_id>;
```

### 9.2 signal 순서 및 상태 확인

```sql
SELECT id, session_id, seq_no, status, start_at, end_at, hash, created_at
FROM signal
WHERE session_id = <session_id>
ORDER BY seq_no;
```

### 9.3 상태별 signal 수 확인

```sql
SELECT status, COUNT(*)
FROM signal
WHERE session_id = <session_id>
GROUP BY status
ORDER BY status;
```

### 9.4 preprocessing 생성 확인

```sql
SELECT id, session_id, window_duration, status, measured_at, hash, created_at
FROM preprocessing
WHERE session_id = <session_id>
ORDER BY id;
```

### 9.5 feature 생성 확인

```sql
SELECT id, status, created_at
FROM feature
WHERE id IN (
    SELECT id
    FROM preprocessing
    WHERE session_id = <session_id>
)
ORDER BY id;
```

### 9.6 audit 확인

```sql
SELECT action, task_name, service_name, content, created_at
FROM audit
WHERE session_id = <session_id>
ORDER BY created_at;
```

---

## 10. 주요 실패 케이스와 대응

### 10.1 413 Request Entity Too Large

증상:

```txt
POST session/send
413 Request Entity Too Large
nginx
```

원인:

- Locust가 10초 segment가 아니라 원문 CSV 전체를 전송함
- Nginx `client_max_body_size`보다 요청 body가 큼

대응:

1. Locust에서 CSV를 `fs × duration` 행 단위로 잘라 전송한다.
2. 기본 기준은 `250Hz × 10초 = 2500 rows`이다.
3. 대용량 업로드 테스트가 목적이라면 Nginx `client_max_body_size`를 별도 조정한다.

권장:

- 기본 부하 테스트에서는 Nginx 제한을 늘리는 것보다 Locust segment slicing을 적용하는 것이 맞다.

### 10.2 409 Conflict

가능 원인:

- 같은 patient token으로 active session 중복 생성
- duplicate seq_no 전송
- session 상태 불일치

판단:

- duplicate 시나리오에서 의도된 409면 성공으로 기록 가능
- 정상 시나리오에서 409가 발생하면 token 재사용 또는 session 정리 상태 확인 필요

### 10.3 400 Bad Request

가능 원인:

- Hash mismatch
- 요청 데이터 검증 실패

판단:

- `hash-mismatch-rate > 0`에서 발생하면 기대 결과일 수 있음
- 정상 시나리오에서 발생하면 hash 계산 기준 또는 form field 확인 필요

### 10.4 422 Unprocessable Entity

가능 원인:

- form field 이름 불일치
- 필수 필드 누락
- 타입 오류

대응:

- Swagger / FastAPI schema 기준으로 field명 확인
- `send_time` vs `send_at` vs `sent_time` 확인
- `session_id`, `seq_no`, `duration`, `fs`, `hash` 타입 확인

### 10.5 status code 0

가능 원인:

- 연결 reset
- 요청 전송 중 연결 종료
- TLS / 네트워크 문제
- 큰 요청으로 인해 Nginx가 연결을 끊음

대응:

- 413 동반 여부 확인
- Nginx access/error log 확인
- 요청 body 크기 확인

---

## 11. 테스트 결과 기록 양식

## 테스트 결과 요약

| 항목 | 값 |
|---|---|
| 테스트 일시 | YYYY-MM-DD HH:mm |
| 테스트 담당자 |  |
| 대상 서버 | `https://api.ssafywte.site` |
| Git branch / commit |  |
| Locust users |  |
| Spawn rate |  |
| Run time |  |
| 테스트 데이터 | `./test_data/*.csv` |
| Token 수 |  |
| 주요 옵션 |  |

## 결과 지표

| 지표 | 결과 |
|---|---:|
| 총 요청 수 |  |
| 실패 수 |  |
| 실패율 |  |
| 평균 응답시간 |  |
| P95 |  |
| P99 |  |
| 최대 응답시간 |  |
| RPS |  |

## API별 결과

| API | Requests | Failures | Avg | P95 | 주요 실패 코드 |
|---|---:|---:|---:|---:|---|
| `session/start` |  |  |  |  |  |
| `session/send` |  |  |  |  |  |
| `session/finish` |  |  |  |  |  |
| `auth/me` |  |  |  |  |  |

## 서버 관측 결과

| 항목 | 결과 |
|---|---|
| Nginx 5xx |  |
| Nginx 413 |  |
| API server error |  |
| Redis memory / key count |  |
| Celery backlog |  |
| Celery worker error |  |
| DB connection issue |  |
| audit 기록 여부 |  |

## DB 검증 결과

| 항목 | 결과 |
|---|---|
| session 생성 | 정상 / 비정상 |
| signal 저장 | 정상 / 비정상 |
| signal.status |  |
| preprocessing 생성 | 정상 / 비정상 |
| feature 생성 | 정상 / 비정상 |
| timeout 상태 전환 | 정상 / 비정상 |
| audit 기록 | 정상 / 비정상 |

## 결론

```txt
예:
본 테스트에서는 Locust users 10명, spawn rate 1, send interval 1000ms 조건에서
총 N건의 요청을 수행하였다.
정상 전송 시나리오에서 API 실패율은 X%였고,
P95 응답시간은 Y ms로 목표 기준을 만족/미달하였다.

seq_no 중복 / 유실 / 순서 뒤바뀜 / hash mismatch 시나리오에서는
서버가 정의된 4xx 응답 또는 signal.status 변경으로 처리하였으며,
관련 audit 기록이 생성됨을 확인하였다.
```

---

## 12. 제출 문서에 넣을 요약 문구

```txt
Locust 기반 부하 테스트를 통해 다중 환자 단말이 동시에 ECG signal을 전송하는 상황을 재현하였다.
테스트는 정상 전송, Ramp-up, Spike, Burst, seq_no 순서 뒤바뀜, 중복, 유실, hash mismatch, send_time 지연, finish 미호출 Timeout 시나리오로 구성하였다.

ECG 데이터는 원본 CSV 전체를 전송하지 않고, sampling frequency와 duration 기준으로 10초 단위 segment로 분할하여 multipart file로 전송하였다.
이를 통해 실제 클라이언트의 10초 단위 ECG 송신 구조를 서버 부하 테스트에 반영하였다.

테스트 결과는 Locust의 응답시간/실패율 지표와 함께 Nginx, FastAPI, Redis, Celery, PostgreSQL, audit log를 기준으로 교차 검증하였다.
```

---

## 13. 체크리스트

### 테스트 전

- [ ] `patient_tokens.txt` 준비
- [ ] token 만료 여부 확인
- [ ] `./test_data/*.csv` 존재 확인
- [ ] CSV header 여부 확인
- [ ] Locust venv 활성화
- [ ] `--host` 실제 API 서버로 설정
- [ ] token 수와 Locust users 수 확인
- [ ] 기존 미완료 session 정리 여부 확인
- [ ] Grafana / Loki / DB 접속 준비

### 테스트 중

- [ ] Locust failure rate 확인
- [ ] 413 발생 여부 확인
- [ ] 5xx 발생 여부 확인
- [ ] 응답시간 급증 여부 확인
- [ ] Celery backlog 확인
- [ ] Redis key 누적 확인

### 테스트 후

- [ ] session.status 확인
- [ ] signal.status 확인
- [ ] preprocessing 생성 확인
- [ ] feature 생성 확인
- [ ] audit 기록 확인
- [ ] Locust 결과 export
- [ ] Grafana screenshot 저장
- [ ] 실패 원인 정리

---

## 14. S3 migration 시간 분석

12시간 Loki/Grafana 에러 로그 기준 S3 migration 시간 분석은 별도 문서에 정리한다.

- 문서: `s3_migration_time_analysis_2026-05-17.md`
- 전체 migration 완료 session: 148개
- 전체 migration 평균: 313.34초 (5분 13초)
- 전체 migration P95: 512.35초 (8분 32초)
- 전체 migration 최대: 1061.20초 (17분 41초)
- 장애 구간 outlier 제외 baseline 평균: 293.08초 (4분 53초)
- 장애 구간 outlier 제외 baseline P95: 498.24초 (8분 18초)
- 장애 구간 outlier 제외 baseline P99: 517.62초 (8분 38초)
- raw upload 평균: 173.58초 (2분 54초)
- raw upload 최대: 899.11초 (14분 59초)

10분 이상 걸린 session 4개는 모두 raw upload 실패를 포함했고, migration 도중 서버 issue가 발생한 incident outlier로 분리한다. 해당 시점에는 S3 `EndpointConnectionError`, Redis lost, nginx upstream timeout이 함께 발생했으므로, 단순 S3 path 오류보다 Celery/S3 upload 동시성, 서버 outbound 네트워크, Redis broker 연결, host resource 포화 가능성을 우선 확인한다.
