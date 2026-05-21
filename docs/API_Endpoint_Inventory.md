# API Endpoint Inventory

| Method | Endpoint | Summary |
|---|---|---|
| GET | `/api/v1/auth/me` | Get Me |
| GET | `/api/v1/auth/doctor-only` | Doctor Only |
| GET | `/api/v1/auth/patient-only` | Patient Only |
| GET | `/api/v1/session/active` | Get Active Session |
| POST | `/api/v1/session/start` | Start Record |
| POST | `/api/v1/session/send` | Send Record |
| POST | `/api/v1/session/finish` | Finish Record |
| GET | `/api/v1/results` | Get Result List |
| GET | `/api/v1/results/{session_id}/status` | Get Result Status |
| GET | `/api/v1/results/{session_id}/updates` | Get Result Updates |
| GET | `/api/v1/results/{session_id}` | Get Result Detail |
| GET | `/api/v1/medication-diary/` | List Diaries |
| POST | `/api/v1/medication-diary/` | Create Diary |
| GET | `/api/v1/medication-diary/{diary_id}` | Get Diary |
| PATCH | `/api/v1/medication-diary/{diary_id}` | Update Diary |
| DELETE | `/api/v1/medication-diary/{diary_id}` | Delete Diary |
| POST | `/api/v1/seizure-diaries` | Create Diary |
| GET | `/api/v1/seizure-diaries/{diary_id}` | Get Diary |
| PATCH | `/api/v1/seizure-diaries/{diary_id}` | Update Diary |
| DELETE | `/api/v1/seizure-diaries/{diary_id}` | Delete Diary |
| GET | `/api/v1/emergency-contacts` | List Contacts |
| POST | `/api/v1/emergency-contacts` | Create Contact |
| POST | `/api/v1/emergency-contacts/notify` | Notify Contacts |
| GET | `/api/v1/emergency-contacts/{contact_id}` | Get Contact |
| PATCH | `/api/v1/emergency-contacts/{contact_id}` | Update Contact |
| DELETE | `/api/v1/emergency-contacts/{contact_id}` | Delete Contact |
| GET | `/api/v1/diary/search` | Search Diaries |
| GET | `/api/v1/diary/search/monthly` | Search Monthly Diaries |
| POST | `/api/v1/assignments` | Assign Patient |
| GET | `/api/v1/assignments` | List Assigned Patients |
| GET | `/api/v1/assignments/unassigned-patients` | List Unassigned Patient Candidates |
| GET | `/api/v1/assignments/{patient_id}` | Get Assigned Patient Detail |
| DELETE | `/api/v1/assignments/{patient_id}` | Unassign Patient |
| GET | `/api/v1/audit-logs` | Get Audit Logs |
| POST | `/api/v1/bookmarks` | Create Bookmark |
| GET | `/api/v1/bookmarks` | List Bookmarks |
| PATCH | `/api/v1/bookmarks/{bookmark_id}` | Update Bookmark |
| DELETE | `/api/v1/bookmarks/{bookmark_id}` | Delete Bookmark |
| GET | `/api/v1/alerts` | List Alerts |
| POST | `/api/v1/alerts/test` | Test Alert |
| PATCH | `/api/v1/alerts/{alert_id}/read` | Read Alert |
