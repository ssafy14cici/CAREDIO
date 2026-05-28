# API Specification

## 1. 문서 목적

본 문서는 OceansBio ECG 분석 솔루션 MVP의 API 명세를 정리한 문서이다.
FastAPI에서 생성한 OpenAPI 원본(`docs/API_OpenAPI.json`)을 기준으로 작성한다.

## 2. 기본 정보

| 항목 | 값 |
|---|---|
| API Title | OceansBio Preictal Prediction with SSAFY |
| API Description | OceansBio Preictal Prediction with SSAFY FastAPI 서버 |
| API Version | 1.0 |
| OpenAPI Version | 3.1.0 |
| Base URL | `https://api.ssafywte.site` |
| 인증 방식 | HTTP Bearer Token |
| 주요 Content-Type | `application/json`, `multipart/form-data` |

## 3. 산출물

| 파일 | 설명 |
|---|---|
| `docs/API_OpenAPI.json` | FastAPI `/openapi.json` 원본 |
| `docs/API_Endpoint_Inventory.md` | Endpoint 목록 자동 요약 |
| `docs/API_Specification.md` | 제출용 API 명세서 |

## 4. Endpoint 그룹 요약

총 Endpoint 수: **43개**

| Tag | Endpoint Count |
|---|---:|
| auth | 3 |
| session | 4 |
| result | 4 |
| medication-diary | 5 |
| seizure-diary | 4 |
| emergency-contact | 6 |
| diary | 2 |
| assignments | 5 |
| audit | 3 |
| bookmark | 4 |
| alert | 3 |

## 5. Endpoint 목록

### 5.1 auth

| Method | Endpoint | Summary | Auth |
|---|---|---|---|
| `GET` | `/api/v1/auth/me` | Get Me | Required |
| `GET` | `/api/v1/auth/doctor-only` | Doctor Only | Required |
| `GET` | `/api/v1/auth/patient-only` | Patient Only | Required |

### 5.2 session

| Method | Endpoint | Summary | Auth |
|---|---|---|---|
| `GET` | `/api/v1/session/active` | Get Active Session | Required |
| `POST` | `/api/v1/session/start` | Start Record | Required |
| `POST` | `/api/v1/session/send` | Send Record | Required |
| `POST` | `/api/v1/session/finish` | Finish Record | Required |

### 5.3 result

| Method | Endpoint | Summary | Auth |
|---|---|---|---|
| `GET` | `/api/v1/results` | Get Result List | Required |
| `GET` | `/api/v1/results/{session_id}/status` | Get Result Status | Required |
| `GET` | `/api/v1/results/{session_id}/updates` | Get Result Updates | Required |
| `GET` | `/api/v1/results/{session_id}` | Get Result Detail | Required |

### 5.4 medication-diary

| Method | Endpoint | Summary | Auth |
|---|---|---|---|
| `GET` | `/api/v1/medication-diary/` | List Diaries | Required |
| `POST` | `/api/v1/medication-diary/` | Create Diary | Required |
| `GET` | `/api/v1/medication-diary/{diary_id}` | Get Diary | Required |
| `PATCH` | `/api/v1/medication-diary/{diary_id}` | Update Diary | Required |
| `DELETE` | `/api/v1/medication-diary/{diary_id}` | Delete Diary | Required |

### 5.5 seizure-diary

| Method | Endpoint | Summary | Auth |
|---|---|---|---|
| `POST` | `/api/v1/seizure-diaries` | Create Diary | Required |
| `GET` | `/api/v1/seizure-diaries/{diary_id}` | Get Diary | Required |
| `PATCH` | `/api/v1/seizure-diaries/{diary_id}` | Update Diary | Required |
| `DELETE` | `/api/v1/seizure-diaries/{diary_id}` | Delete Diary | Required |

### 5.6 emergency-contact

| Method | Endpoint | Summary | Auth |
|---|---|---|---|
| `GET` | `/api/v1/emergency-contacts` | List Contacts | Required |
| `POST` | `/api/v1/emergency-contacts` | Create Contact | Required |
| `POST` | `/api/v1/emergency-contacts/notify` | Notify Contacts | Required |
| `GET` | `/api/v1/emergency-contacts/{contact_id}` | Get Contact | Required |
| `PATCH` | `/api/v1/emergency-contacts/{contact_id}` | Update Contact | Required |
| `DELETE` | `/api/v1/emergency-contacts/{contact_id}` | Delete Contact | Required |

### 5.7 diary

| Method | Endpoint | Summary | Auth |
|---|---|---|---|
| `GET` | `/api/v1/diary/search/monthly` | Search Monthly Diaries | Required |
| `GET` | `/api/v1/diary/search` | Search Diaries | Required |

### 5.8 assignments

| Method | Endpoint | Summary | Auth |
|---|---|---|---|
| `GET` | `/api/v1/assignments` | List Assigned Patients | Required |
| `POST` | `/api/v1/assignments` | Assign Patient | Required |
| `GET` | `/api/v1/assignments/unassigned-patients` | List Unassigned Patient Candidates | Required |
| `GET` | `/api/v1/assignments/{patient_id}` | Get Assigned Patient Detail | Required |
| `DELETE` | `/api/v1/assignments/{patient_id}` | Unassign Patient | Required |

### 5.9 audit

| Method | Endpoint | Summary | Auth |
|---|---|---|---|
| `GET` | `/api/v1/audit-logs` | Get Audit Logs | Not declared |
| `GET` | `/api/v1/audit-logs/status` | Get Audit Status | Not declared |
| `GET` | `/api/v1/audit-logs/{audit_id}` | Get Audit Log | Not declared |

### 5.10 bookmark

| Method | Endpoint | Summary | Auth |
|---|---|---|---|
| `GET` | `/api/v1/bookmarks` | List Bookmarks | Required |
| `POST` | `/api/v1/bookmarks` | Create Bookmark | Required |
| `PATCH` | `/api/v1/bookmarks/{bookmark_id}` | Update Bookmark | Required |
| `DELETE` | `/api/v1/bookmarks/{bookmark_id}` | Delete Bookmark | Required |

### 5.11 alert

| Method | Endpoint | Summary | Auth |
|---|---|---|---|
| `GET` | `/api/v1/alerts` | List Alerts | Required |
| `POST` | `/api/v1/alerts/test` | Test Alert | Required |
| `PATCH` | `/api/v1/alerts/{alert_id}/read` | Read Alert | Required |

## 6. 삭제/변경 반영 확인

| 항목 | 확인 결과 |
|---|---|
| `GET /api/v1/seizure-diaries` | 없음 - 삭제 반영 정상 |

## 7. 관리 기준

- 본 문서는 배포 서버의 OpenAPI 자동 생성 결과를 기준으로 한다.
- API 추가, 삭제, 경로 변경, 인증 정책 변경 시 `docs/API_OpenAPI.json`, `docs/API_Endpoint_Inventory.md`, `docs/API_Specification.md`를 함께 갱신한다.
- Swagger/OpenAPI에 노출되지 않는 내부 함수 또는 비공개 로직은 본 명세서의 Endpoint 목록에 포함하지 않는다.
