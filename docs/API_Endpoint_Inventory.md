# API Endpoint Inventory

## 1. 문서 목적

본 문서는 FastAPI에서 생성한 OpenAPI 원본(`docs/API_OpenAPI.json`)을 기준으로 Endpoint 목록을 자동 요약한 문서이다.

## 2. Endpoint Summary

- Total Endpoint Count: **43**

| Tag | Count |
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

## 3. Endpoint Inventory

### 3.1 auth

| Method | Endpoint | Summary | Operation ID | Auth |
|---|---|---|---|---|
| `GET` | `/api/v1/auth/me` | Get Me | `get_me_api_v1_auth_me_get` | Required |
| `GET` | `/api/v1/auth/doctor-only` | Doctor Only | `doctor_only_api_v1_auth_doctor_only_get` | Required |
| `GET` | `/api/v1/auth/patient-only` | Patient Only | `patient_only_api_v1_auth_patient_only_get` | Required |

### 3.2 session

| Method | Endpoint | Summary | Operation ID | Auth |
|---|---|---|---|---|
| `GET` | `/api/v1/session/active` | Get Active Session | `get_active_session_api_v1_session_active_get` | Required |
| `POST` | `/api/v1/session/start` | Start Record | `start_record_api_v1_session_start_post` | Required |
| `POST` | `/api/v1/session/send` | Send Record | `send_record_api_v1_session_send_post` | Required |
| `POST` | `/api/v1/session/finish` | Finish Record | `finish_record_api_v1_session_finish_post` | Required |

### 3.3 result

| Method | Endpoint | Summary | Operation ID | Auth |
|---|---|---|---|---|
| `GET` | `/api/v1/results` | Get Result List | `get_result_list_api_v1_results_get` | Required |
| `GET` | `/api/v1/results/{session_id}/status` | Get Result Status | `get_result_status_api_v1_results__session_id__status_get` | Required |
| `GET` | `/api/v1/results/{session_id}/updates` | Get Result Updates | `get_result_updates_api_v1_results__session_id__updates_get` | Required |
| `GET` | `/api/v1/results/{session_id}` | Get Result Detail | `get_result_detail_api_v1_results__session_id__get` | Required |

### 3.4 medication-diary

| Method | Endpoint | Summary | Operation ID | Auth |
|---|---|---|---|---|
| `GET` | `/api/v1/medication-diary/` | List Diaries | `list_diaries_api_v1_medication_diary__get` | Required |
| `POST` | `/api/v1/medication-diary/` | Create Diary | `create_diary_api_v1_medication_diary__post` | Required |
| `GET` | `/api/v1/medication-diary/{diary_id}` | Get Diary | `get_diary_api_v1_medication_diary__diary_id__get` | Required |
| `PATCH` | `/api/v1/medication-diary/{diary_id}` | Update Diary | `update_diary_api_v1_medication_diary__diary_id__patch` | Required |
| `DELETE` | `/api/v1/medication-diary/{diary_id}` | Delete Diary | `delete_diary_api_v1_medication_diary__diary_id__delete` | Required |

### 3.5 seizure-diary

| Method | Endpoint | Summary | Operation ID | Auth |
|---|---|---|---|---|
| `POST` | `/api/v1/seizure-diaries` | Create Diary | `create_diary_api_v1_seizure_diaries_post` | Required |
| `GET` | `/api/v1/seizure-diaries/{diary_id}` | Get Diary | `get_diary_api_v1_seizure_diaries__diary_id__get` | Required |
| `PATCH` | `/api/v1/seizure-diaries/{diary_id}` | Update Diary | `update_diary_api_v1_seizure_diaries__diary_id__patch` | Required |
| `DELETE` | `/api/v1/seizure-diaries/{diary_id}` | Delete Diary | `delete_diary_api_v1_seizure_diaries__diary_id__delete` | Required |

### 3.6 emergency-contact

| Method | Endpoint | Summary | Operation ID | Auth |
|---|---|---|---|---|
| `GET` | `/api/v1/emergency-contacts` | List Contacts | `list_contacts_api_v1_emergency_contacts_get` | Required |
| `POST` | `/api/v1/emergency-contacts` | Create Contact | `create_contact_api_v1_emergency_contacts_post` | Required |
| `POST` | `/api/v1/emergency-contacts/notify` | Notify Contacts | `notify_contacts_api_v1_emergency_contacts_notify_post` | Required |
| `GET` | `/api/v1/emergency-contacts/{contact_id}` | Get Contact | `get_contact_api_v1_emergency_contacts__contact_id__get` | Required |
| `PATCH` | `/api/v1/emergency-contacts/{contact_id}` | Update Contact | `update_contact_api_v1_emergency_contacts__contact_id__patch` | Required |
| `DELETE` | `/api/v1/emergency-contacts/{contact_id}` | Delete Contact | `delete_contact_api_v1_emergency_contacts__contact_id__delete` | Required |

### 3.7 diary

| Method | Endpoint | Summary | Operation ID | Auth |
|---|---|---|---|---|
| `GET` | `/api/v1/diary/search/monthly` | Search Monthly Diaries | `search_monthly_diaries_api_v1_diary_search_monthly_get` | Required |
| `GET` | `/api/v1/diary/search` | Search Diaries | `search_diaries_api_v1_diary_search_get` | Required |

### 3.8 assignments

| Method | Endpoint | Summary | Operation ID | Auth |
|---|---|---|---|---|
| `GET` | `/api/v1/assignments` | List Assigned Patients | `list_assigned_patients_api_v1_assignments_get` | Required |
| `POST` | `/api/v1/assignments` | Assign Patient | `assign_patient_api_v1_assignments_post` | Required |
| `GET` | `/api/v1/assignments/unassigned-patients` | List Unassigned Patient Candidates | `list_unassigned_patient_candidates_api_v1_assignments_unassigned_patients_get` | Required |
| `GET` | `/api/v1/assignments/{patient_id}` | Get Assigned Patient Detail | `get_assigned_patient_detail_api_v1_assignments__patient_id__get` | Required |
| `DELETE` | `/api/v1/assignments/{patient_id}` | Unassign Patient | `unassign_patient_api_v1_assignments__patient_id__delete` | Required |

### 3.9 audit

| Method | Endpoint | Summary | Operation ID | Auth |
|---|---|---|---|---|
| `GET` | `/api/v1/audit-logs` | Get Audit Logs | `get_audit_logs_api_v1_audit_logs_get` | Not declared |
| `GET` | `/api/v1/audit-logs/status` | Get Audit Status | `get_audit_status_api_v1_audit_logs_status_get` | Not declared |
| `GET` | `/api/v1/audit-logs/{audit_id}` | Get Audit Log | `get_audit_log_api_v1_audit_logs__audit_id__get` | Not declared |

### 3.10 bookmark

| Method | Endpoint | Summary | Operation ID | Auth |
|---|---|---|---|---|
| `GET` | `/api/v1/bookmarks` | List Bookmarks | `list_bookmarks_api_v1_bookmarks_get` | Required |
| `POST` | `/api/v1/bookmarks` | Create Bookmark | `create_bookmark_api_v1_bookmarks_post` | Required |
| `PATCH` | `/api/v1/bookmarks/{bookmark_id}` | Update Bookmark | `update_bookmark_api_v1_bookmarks__bookmark_id__patch` | Required |
| `DELETE` | `/api/v1/bookmarks/{bookmark_id}` | Delete Bookmark | `delete_bookmark_api_v1_bookmarks__bookmark_id__delete` | Required |

### 3.11 alert

| Method | Endpoint | Summary | Operation ID | Auth |
|---|---|---|---|---|
| `GET` | `/api/v1/alerts` | List Alerts | `list_alerts_api_v1_alerts_get` | Required |
| `POST` | `/api/v1/alerts/test` | Test Alert | `test_alert_api_v1_alerts_test_post` | Required |
| `PATCH` | `/api/v1/alerts/{alert_id}/read` | Read Alert | `read_alert_api_v1_alerts__alert_id__read_patch` | Required |
