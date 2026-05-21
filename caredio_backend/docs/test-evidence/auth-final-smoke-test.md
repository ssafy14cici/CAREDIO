# AUTH 최종 Smoke Test 결과

## 1. 목적

AUTH 관련 남은 Jira 항목을 서버 기준으로 최종 검증한다.

대상 Jira:

| Jira | 항목 | 검증 방식 |
|---|---|---|
| S14P31S304-185 | Keycloak 비정상 접근 이벤트 핸들링 | 401/403 실패 응답 및 Audit DB 기록 확인 |
| S14P31S304-184 | 에러 응답에 식별자(Context) 포함 | 응답 code/message 및 audit content context 확인 |
| S14P31S304-278 | 단위/통합 테스트 | 로컬 자동 테스트 + 서버 smoke test 결과 정리 |
| S14P31S304-247 | 프론트 실제 앱 연동 확인 | 프론트 앱에서 별도 확인 예정 |

---

## 2. 로컬 자동 테스트 결과

| 구분 | 명령 | 결과 | 비고 |
|---|---|---|---|
| 문법 확인 | `python -m py_compile ...` | PASS | AUTH 관련 파일 문법 확인 |
| Core 보안 테스트 | `python -m pytest -q tests/core/test_security.py` | 20 passed | issuer/audience/azp/client/role/audit helper 검증 |
| Auth route 테스트 | `python -m pytest -q tests/auth/test_auth_routes.py` | 7 passed, 2 warnings | `/auth/me`, `/doctor-only`, `/patient-only` 확인 |
| Warning | medication_diary.py Pydantic warning | 기존 warning | AUTH 변경과 직접 관련 없음 |

---

## 3. 서버 AUTH Smoke Test 체크리스트

| No | 테스트                                         | 결과                                 | 판정   |
| -: | ------------------------------------------- | ---------------------------------- | ---- |
|  1 | 토큰 없이 `/api/v1/auth/me`                     | 401 `AUTHORIZATION_HEADER_MISSING` | PASS |
|  2 | Basic scheme으로 `/api/v1/auth/me`            | 401 `INVALID_AUTH_SCHEME`          | PASS |
|  3 | invalid Bearer token으로 `/api/v1/auth/me`    | 401 `INVALID_TOKEN`                | PASS |
|  4 | doctor token으로 `/api/v1/auth/me`            | 200 `doctor_test`                  | PASS |
|  5 | doctor token으로 `/api/v1/auth/doctor-only`   | 200                                | PASS |
|  6 | doctor token으로 `/api/v1/auth/patient-only`  | 403 `INSUFFICIENT_ROLE`            | PASS |
|  7 | patient token으로 `/api/v1/auth/me`           | 200 `patient_test`                 | PASS |
|  8 | patient token으로 `/api/v1/auth/patient-only` | 200                                | PASS |
|  9 | patient token으로 `/api/v1/auth/doctor-only`  | 403 `INSUFFICIENT_ROLE`            | PASS |
| 10 | 실패 요청 Audit DB 기록 확인                        | 5 rows 정상 기록                       | PASS |
| 11 | 정상 요청 실패 audit 미기록 확인                       | 0 rows                             | PASS |
| 12 | 민감정보 미저장 확인                                 | 0 rows                             | PASS |


---

## 4. 서버 테스트 명령

### 4.1 공통 변수

`BASE_URL`은 서버 환경에 맞게 설정한다.

예시:

`BASE_URL=https://api.ssafywte.site`

### 4.2 인증 실패 테스트

| 테스트 | 명령 |
|---|---|
| 토큰 없음 | `curl -i "$BASE_URL/api/v1/auth/me" -H "User-Agent: server-auth-missing-header"` |
| Basic scheme | `curl -i "$BASE_URL/api/v1/auth/me" -H "Authorization: Basic abc" -H "User-Agent: server-auth-invalid-scheme"` |
| invalid Bearer | `curl -i "$BASE_URL/api/v1/auth/me" -H "Authorization: Bearer abc.def.ghi" -H "User-Agent: server-auth-invalid-token"` |

### 4.3 정상/권한 테스트

| 테스트 | 명령 |
|---|---|
| doctor `/auth/me` | `curl -i "$BASE_URL/api/v1/auth/me" -H "Authorization: Bearer $DOCTOR_ACCESS_TOKEN" -H "User-Agent: server-doctor-me"` |
| doctor `/doctor-only` | `curl -i "$BASE_URL/api/v1/auth/doctor-only" -H "Authorization: Bearer $DOCTOR_ACCESS_TOKEN" -H "User-Agent: server-doctor-doctor-only"` |
| doctor `/patient-only` | `curl -i "$BASE_URL/api/v1/auth/patient-only" -H "Authorization: Bearer $DOCTOR_ACCESS_TOKEN" -H "User-Agent: server-doctor-patient-only"` |
| patient `/auth/me` | `curl -i "$BASE_URL/api/v1/auth/me" -H "Authorization: Bearer $PATIENT_ACCESS_TOKEN" -H "User-Agent: server-patient-me"` |
| patient `/patient-only` | `curl -i "$BASE_URL/api/v1/auth/patient-only" -H "Authorization: Bearer $PATIENT_ACCESS_TOKEN" -H "User-Agent: server-patient-patient-only"` |
| patient `/doctor-only` | `curl -i "$BASE_URL/api/v1/auth/doctor-only" -H "Authorization: Bearer $PATIENT_ACCESS_TOKEN" -H "User-Agent: server-patient-doctor-only"` |

---

## 5. Audit DB 확인 쿼리

### 5.1 실패 audit 조회

```sql
select
    id,
    keycloak_id,
    action,
    content ->> 'code' as code,
    content ->> 'path' as path,
    content ->> 'required_role' as required_role,
    content -> 'roles' as roles,
    content ->> 'user_agent' as user_agent,
    created_at
from audit
where content ->> 'user_agent' in (
    'server-auth-missing-header',
    'server-auth-invalid-scheme',
    'server-auth-invalid-token',
    'server-doctor-patient-only',
    'server-patient-doctor-only'
)
order by id desc;

기대 결과:

| user_agent | action | code |
|---|---|---|
| server-auth-missing-header | AUTH_FAILED | AUTHORIZATION_HEADER_MISSING |
| server-auth-invalid-scheme | AUTH_FAILED | INVALID_AUTH_SCHEME |
| server-auth-invalid-token | AUTH_FAILED | INVALID_TOKEN 또는 TOKEN_VERIFICATION_FAILED |
| server-doctor-patient-only | AUTH_FORBIDDEN | INSUFFICIENT_ROLE |
| server-patient-doctor-only | AUTH_FORBIDDEN | INSUFFICIENT_ROLE |

### 5.2 정상 요청 실패 audit 미기록 확인

```sql
select
    id,
    action,
    content ->> 'code' as code,
    content ->> 'user_agent' as user_agent,
    created_at
from audit
where action in ('AUTH_FAILED', 'AUTH_FORBIDDEN')
  and content ->> 'user_agent' in (
    'server-doctor-me',
    'server-doctor-doctor-only',
    'server-patient-me',
    'server-patient-patient-only'
  )
order by id desc;

기대 결과:

`0 rows`

---

### 5.3 민감정보 미저장 확인

아래 항목이 Audit content에 저장되지 않았는지 확인한다.

* Authorization header
* access_token
* refresh_token
* password
* client_secret
* JWT 원문

조회 쿼리:

```
select
    id,
    action,
    content,
    created_at
from audit
where action in ('AUTH_FAILED', 'AUTH_FORBIDDEN')
  and (
    content::text ilike '%Authorization:%'
    or content::text ilike '%"authorization"%'
    or content::text ilike '%refresh_token%'
    or content::text ilike '%access_token%'
    or content::text ilike '%password%'
    or content::text ilike '%client_secret%'
    or content::text ilike '%eyJ%'
  )
order by created_at desc
limit 20;
```

기대 결과:

`0 rows`

---

## 6. 완료 판단

| Jira           | 완료 판단                                                                                    |
| -------------- | ---------------------------------------------------------------------------------------- |
| S14P31S304-185 | 401/403 비정상 접근 이벤트가 Audit DB에 기록되면 완료                                                    |
| S14P31S304-184 | 응답 `code/message` 및 Audit content의 `request_id/path/method/client_ip/user_agent` 확인 시 완료 |
| S14P31S304-278 | 로컬 자동 테스트 + 서버 smoke test 결과 정리 시 완료                                                     |
| S14P31S304-247 | 프론트 앱에서 doctor/patient 로그인 후 `/auth/me` 200 확인 시 완료                                      |

---

## 7. 최종 결과

| 항목            | 결과    |
| ------------- | ----- |
| 로컬 자동 테스트     | 완료    |
| 로컬 수동 테스트     | 완료    |
| 서버 smoke test | 완료 |
| Audit DB 확인   | 완료 |
| 프론트 실제 앱 연동   | 진행 예정 |
