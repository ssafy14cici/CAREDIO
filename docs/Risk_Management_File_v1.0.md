# Caredio Risk Management File v1.0

| 항목 | 내용 |
|---|---|
| 문서명 | Caredio Risk Management File |
| 버전 | v1.0 |
| 작성일 | 2026-05-21 |
| 대상 시스템 | OceansBio Caredio / Preictal Prediction |
| 대상 구성 | Flutter client, FastAPI backend, Celery worker, PostgreSQL, Redis, Keycloak, S3/NFS storage, alert page |
| 문서 목적 | ISO 14971 기반 위험관리 파일과 IEC 62304 기반 소프트웨어 위험 통제 추적성을 프로젝트 산출물로 보완 |
| 문서 상태 | 프로젝트 기반 규제 대응 보완 산출물 초안. 인허가 제출 전 임상 성능, 사용적합성, 사이버보안, 품질시스템 검토 필요 |

## 1. 적용 범위와 의도된 사용

Caredio는 환자의 ECG CSV 세그먼트를 수집하고, NeuroKit 기반 전처리 및 HRV feature 산출 후 MeanNN 기반 심박 상승 규칙으로 preictal risk score를 계산하여 의료진에게 경고를 제공하는 SaMD 성격의 소프트웨어 시스템이다. 주요 기능은 다음과 같다.

- 환자 앱에서 ECG 수집 세션 시작, 세그먼트 업로드, 세션 종료 수행
- SHA-256 해시로 업로드 및 저장 데이터 무결성 확인
- Redis/Celery 기반 sliding window 분석 파이프라인 수행
- HRV feature와 preictal risk score 산출
- 임계값 이상 score 발생 시 doctor alert 및 WebSocket event 발행
- 의료진의 환자 목록, 상세 ECG/HRV 그래프, bookmark, audit log 확인
- 발작 일지, 복약 일지, 응급 연락처 관리

### 1.1 의도된 사용자

- 환자: ECG 기록 세션 시작/종료, 일지 및 응급 연락처 관리
- 의료진: 배정된 환자의 세션 상태, 분석 결과, 알림, 일지 확인
- 운영자/관리자: 배포, 모니터링, 감사 로그 및 SBOM 관리

### 1.2 의도된 사용 환경

- Android, Windows, Web client
- FastAPI backend와 Celery worker가 Redis, PostgreSQL, S3/NFS 저장소, Keycloak과 연동되는 서버 환경
- 실시간 알림은 WebSocket과 alert page/SMS 연동을 포함할 수 있음

### 1.3 사용 제한 및 라벨링 전제

본 문서는 현재 코드 기준 위험관리를 정리한다. 인허가 제출 또는 제품 배포 전 다음 제한사항은 사용자 라벨, IFU, 온보딩 문구, 경고 화면에 반영되어야 한다.

- Caredio의 score와 alert는 의료진 판단 보조용이며 단독 진단, 단독 치료 결정, 단독 응급 대응 수단으로 사용하지 않는다.
- ECG signal 품질, 지연, 손실, hash mismatch, 네트워크 장애, 모델 한계로 인해 false negative와 false positive가 발생할 수 있다.
- alert 미수신 또는 지연 가능성이 있으므로 고위험 환자 모니터링은 독립적인 임상 절차와 병행한다.
- 현 버전의 preictal score는 MeanNN 기반 rule이며, 임상 성능 검증 완료 모델로 간주하지 않는다.

## 2. 적용 표준 및 규제 프레임

| 표준/가이던스 | 적용 목적 | 본 문서 반영 위치 |
|---|---|---|
| ISO 14971:2019 | 의료기기 위험관리 프로세스, 위험 분석, 위험 평가, 위험 통제, 잔여 위험, 생산/사후 정보 | 3장, 5장, 7장, 10장 |
| IEC 62304:2006 + Amd.1 | 의료기기 소프트웨어 수명주기, software safety class, 요구사항-설계-구현-검증-유지보수 추적성 | 4장, 6장, 8장 |
| IEC 62366-1 | 사용적합성 관련 사용 오류 위험 통제 | 5장, 7장, 9장 |
| IEC 81001-5-1 / FDA Cybersecurity Guidance | 의료 소프트웨어 보안, 인증/권한, 취약점, SBOM, 보안 유지보수 | 5장, 6장, 10장 |
| FDA Content of Premarket Submissions for Device Software Functions | 소프트웨어 기능 제출 문서화, 아키텍처, 요구사항, verification evidence | 6장, 8장, 11장 |
| ISO 13485 | 품질시스템 내 위험관리, 설계 변경, CAPA, 공급업체 관리 연계 | 10장, 11장 |

## 3. 위험관리 계획

### 3.1 위험관리 활동

| 단계 | 활동 | 산출물 |
|---|---|---|
| 위험 분석 | 의도된 사용, 오용, hazard, hazardous situation, harm 식별 | 5장 Risk Analysis Table |
| 위험 평가 | severity, probability, risk index 산정 | 3.2, 5장 |
| 위험 통제 | 설계 통제, 보호 조치, 정보 제공 통제 정의 | 5장, 6장 |
| 통제 검증 | 코드/테스트/문서 증거 연결 | 5장, 8장 |
| 잔여 위험 평가 | 통제 후 risk index와 추가 조치 필요 여부 판단 | 5장, 7장 |
| 전체 잔여 위험 | 임상적 benefit-risk 및 open issue 검토 | 7장 |
| 생산/사후 정보 | 취약점, 로그, incident, field feedback 모니터링 | 10장 |

### 3.2 위험 평가 기준

Severity는 harm의 임상/보안 영향을 기준으로 한다.

| 등급 | 정의 |
|---|---|
| S1 Negligible | 치료나 개인정보 영향이 없는 경미한 불편 |
| S2 Minor | 일시적 불편, 재시도 필요, 제한적 데이터 오류 |
| S3 Serious | 진료 판단 지연, 불필요한 의료진 대응, 복구 가능한 개인정보 노출 |
| S4 Critical | 환자 안전 대응 지연, 중대한 개인정보 침해, 임상 판단에 중대한 오도 |
| S5 Catastrophic | 사망 또는 생명 위협 상황에 직접 기여 |

Probability는 release 후 사용 조건에서의 발생 가능성을 기준으로 한다.

| 등급 | 정의 |
|---|---|
| P1 Remote | 예외적 조건에서만 가능 |
| P2 Occasional | 드물게 가능 |
| P3 Probable | 정상 사용 중 반복 가능 |
| P4 Frequent | 흔히 발생 가능 |
| P5 Systemic | 설계상 지속 발생 |

Risk Index = S x P.

| Index | 판정 | 기준 |
|---:|---|---|
| 1-4 | Acceptable | 추가 조치 없이 수용 가능 |
| 5-9 | ALARP | 통제 적용 및 근거 문서화 필요 |
| 10-25 | Unacceptable | release 전 추가 통제 또는 benefit-risk 승인 필요 |

## 4. IEC 62304 소프트웨어 안전 등급

### 4.1 제안 등급

현 의도된 사용 문구가 "의료진 판단 보조"이고, Caredio가 단독 진단 또는 단독 응급 경보 장치가 아니라는 전제에서는 IEC 62304 software safety class를 Class B로 제안한다. 소프트웨어 장애가 non-serious injury 또는 진료 지연에 기여할 수 있으나, 독립적인 의료진 판단과 임상 절차가 최종 통제로 존재하기 때문이다.

다만 다음 claim 중 하나라도 제품 라벨 또는 사업 요구사항에 포함되면 Class C 재평가가 필요하다.

- Caredio alert가 환자 생명 유지 또는 즉시 응급 처치의 단독 트리거로 사용됨
- false negative가 사망 또는 serious injury에 직접 연결된다고 주장됨
- 의료진의 독립 확인 없이 자동 처치 또는 자동 호출을 수행함

### 4.2 Class B 기준에서 요구되는 보완 산출물

| IEC 62304 활동 | 현재 증거 | 보완 필요 |
|---|---|---|
| Software development planning | `exec/01-build-deploy-docs`, Jenkins pipeline, repo structure | 소프트웨어 개발 계획서와 변경관리 절차 문서화 |
| Software requirements analysis | `docs/API_Specification.md`, OpenAPI, SDS docx | 안전 요구사항을 risk control별로 명시 |
| Software architectural design | `exec/system-architecture.png`, README architecture | safety-critical data flow와 failure mode 표시 |
| Software detailed design / unit implementation | FastAPI/Celery/Flutter source | safety requirement ID를 코드/테스트와 연결 |
| Verification | `caredio_backend/tests`, ValidationReport, Traceability Matrix | risk control verification result를 위험관리 파일에 연결 |
| Software maintenance | SBOM, test suite, audit logs | post-release anomaly/CAPA workflow 필요 |
| Risk management linkage | 본 문서 | 변경 시 risk table 업데이트 절차 필요 |

## 5. Risk Analysis Table

| ID | Hazard / Hazardous Situation | Harm | Initial S/P/R | Existing / Planned Risk Controls | Verification Evidence | Residual S/P/R | Status |
|---|---|---|---|---|---|---|---|
| RM-01 | Preictal score false negative로 alert 미발생 | 환자 발작 전 대응 지연, 낙상/외상 위험 증가 | S4/P3/12 | 의도된 사용을 "의료진 판단 보조"로 제한, MeanNN insufficient 시 score 0과 status 기록, signal lost/unreliable 처리, alert 단독 의존 금지 라벨링 | `worker/ai/preictal_hr_rule.py`, `tests/ai/test_preictal_hr_rule.py`, IFU 보완 필요 | S4/P2/8 | ALARP, 임상 성능 검증 필요 |
| RM-02 | Preictal score false positive로 불필요한 alert 발생 | alarm fatigue, 불필요한 의료진 확인, 환자 불안 | S3/P3/9 | WARNING/CRITICAL threshold 분리, score와 rule 세부값 제공, 의료진 read 상태 관리, alert test endpoint 분리 | `worker/tasks/finalize_analysis.py`, `fast_api/api/v1/endpoints/alert.py` | S3/P2/6 | ALARP, 사용적합성 검증 필요 |
| RM-03 | ECG file hash mismatch 또는 변조 데이터가 분석에 사용됨 | 잘못된 HRV/score 산출, 진료 판단 오류 | S4/P3/12 | upload hash 검증, mismatch/invalid hash signal UNRELIABLE 처리, analysis window clear, read/migration hash verification | `packages/core/integrity.py`, `session.py`, `tests/core/test_hash_integrity_flow.py` | S4/P1/4 | Acceptable |
| RM-04 | 수집 세그먼트 지연, 순서 역전, 누락 | trend 왜곡, false positive/negative | S4/P3/12 | seq_no duplicate 거부, gap wait 후 LOST placeholder, DELAYED/UNRELIABLE/DROPPED 상태, sliding window clear | `worker/tasks/check_new_signals.py`, `session.py`, core timeout/gap tests | S4/P2/8 | ALARP |
| RM-05 | 잘못된 sampling frequency 또는 resampling 오류 | HRV feature 왜곡, score 오류 | S3/P3/9 | session fs 저장, upload fs mismatch 거부, TARGET_FS resampling, config 기반 window size | `session.py`, `worker/tasks/analyze_segment.py`, `packages/core/config.py` | S3/P2/6 | ALARP, signal quality validation 추가 필요 |
| RM-06 | 활성 세션 중복 시작 또는 이전 세션 미종료 | 데이터 혼재, 다른 세션 데이터 분석 | S3/P3/9 | Redis session start lock, 기존 세션 SUPERSEDING 처리, 202 Retry-After 응답, complete_session enqueue | `session.py`, `worker/tasks/complete_session.py` | S3/P1/3 | Acceptable |
| RM-07 | 환자-의사 배정 오류 또는 권한 우회 | 잘못된 환자 정보 열람/조치, 개인정보 침해 | S4/P3/12 | Keycloak JWT issuer/audience/azp 검증, doctor/patient role guard, doctor-patient ownership check | `packages/core/security.py`, `fast_api/api/dependencies.py`, `tests/core/test_security.py`, assignment tests | S4/P1/4 | Acceptable |
| RM-08 | WebSocket token 누락/위조 또는 doctor_id mismatch | 미인가 실시간 알림 접근 | S4/P2/8 | WebSocket token 검증, doctor role 확인, doctor_id 일치 확인, 1008 close | `fast_api/api/v1/endpoints/alert.py` | S4/P1/4 | Acceptable |
| RM-09 | S3/NFS 마이그레이션 실패 또는 저장소 장애 | 기록 조회 불가, audit/분석 재현성 저하 | S3/P3/9 | local path 저장, hash verification, migration result 기록, retry task enqueue, failure audit | `worker/tasks/complete_session.py`, `packages/db/crud/s3_migration.py`, `worker/tasks/retry_s3_migration.py`, S3 consistency tests | S3/P2/6 | ALARP, backup/restore SOP 필요 |
| RM-10 | Celery 분석 task timeout 또는 worker 장애 | alert 지연/누락, 세션 완료 지연 | S4/P3/12 | SoftTimeLimitExceeded 카운트, 임계 횟수 초과 시 system alert, retry/wait logic, audit failure record | `worker/tasks/analyze_segment.py`, `finalize_analysis.py`, `complete_session.py`, `packages/core/audit/audit_log.py` | S4/P2/8 | ALARP, 운영 모니터링 threshold 정의 필요 |
| RM-11 | Audit log 누락 또는 조작 | incident 재구성 불가, 규제 추적성 부족 | S3/P2/6 | access_log/task_audit_log, audit DB 분리, failure event append, request_id/session_id context | `packages/core/audit/*`, `tests/audit/*` | S3/P1/3 | Acceptable |
| RM-12 | 민감정보/의료정보가 로그 또는 외부 연동으로 과다 노출 | 개인정보 침해, 법적 리스크 | S4/P3/12 | JWT subject 기반 인증, audit content 구조화, SMS 설정 feature flag, hash prefix logging | `packages/core/security.py`, `packages/core/audit/log_helper.py`, `packages/core/sms_client.py` | S4/P2/8 | ALARP, 개인정보 영향평가 필요 |
| RM-13 | 취약한 dependency 또는 container image 사용 | 시스템 침해, 데이터 변조/유출 | S4/P3/12 | SBOM 생성, backend/frontend/container SBOM 보관, dependency report | `docs/SBOM`, `docs/SBOM_Report.md` | S4/P2/8 | ALARP, vulnerability triage SLA 필요 |
| RM-14 | UI가 alert severity/score를 오해하게 표시 | 의료진 판단 오류, 대응 우선순위 오류 | S3/P3/9 | WARNING/CRITICAL level 분리, alert title/message/status 제공, read 처리 | `fast_api/api/v1/endpoints/alert.py`, Flutter doctor detail/list screens | S3/P2/6 | ALARP, usability validation 필요 |
| RM-15 | 응급 연락처 알림 오발송 또는 미발송 | 개인정보 노출, 보호자 연락 실패 | S3/P3/9 | emergency contact CRUD, notify endpoint auth required, SMS_ENABLED flag | `fast_api/api/v1/endpoints/clinical/emergency_contact.py`, `packages/core/sms_client.py`, clinical tests | S3/P2/6 | ALARP, consent/phone verification 필요 |
| RM-16 | 분석 모델/threshold 설정 오류 | alert 민감도/특이도 악화 | S4/P2/8 | config DB, ALERT_THRESHOLD 상수, score calculation unit tests | `worker/tasks/finalize_analysis.py`, `worker/ai/preictal_hr_rule.py`, `tests/ai/test_preictal_hr_rule.py` | S4/P2/8 | ALARP, model config change control 필요 |
| RM-17 | OpenAPI와 실제 구현/권한 정책 불일치 | endpoint 오용, 검증 누락 | S3/P2/6 | OpenAPI export, endpoint inventory, schema tests | `docs/API_OpenAPI.json`, `docs/API_Endpoint_Inventory.md`, `tests/test_openapi_schema.py` | S3/P1/3 | Acceptable |
| RM-18 | 환자 diary/medication 기록 오류 | 의료진 참고 정보 왜곡 | S2/P3/6 | CRUD validation, role-based access, diary search, unicode medication tests | `fast_api/api/v1/endpoints/clinical/*`, `tests/clinical/*` | S2/P2/4 | Acceptable |

## 6. Risk Control Requirements

| Requirement ID | Risk ID | Requirement | Implementation Evidence | Verification Evidence |
|---|---|---|---|---|
| RM-SR-001 | RM-03 | 서버는 모든 ECG upload에 대해 client-provided SHA-256을 검증하고 mismatch/invalid format을 신뢰 가능한 분석 입력에서 제외해야 한다. | `session.py`, `packages/core/integrity.py` | `tests/core/test_hash_integrity_flow.py` |
| RM-SR-002 | RM-04 | 서버는 session 내 `seq_no` 중복, 역전, gap을 감지하고 LOST/DELAYED/UNRELIABLE 상태로 구분해야 한다. | `session.py`, `worker/tasks/check_new_signals.py` | gap/delayed handling tests, timeout flow scripts |
| RM-SR-003 | RM-07 | 모든 protected API는 Keycloak JWT issuer, audience, azp, role을 검증해야 한다. | `packages/core/security.py`, `fast_api/api/dependencies.py` | `tests/core/test_security.py`, `tests/auth/*` |
| RM-SR-004 | RM-07 | 의료진은 배정된 환자 데이터에만 접근해야 한다. | `assignments/patient_assignment.py`, patient detail/list endpoints | `tests/assignments/test_patient_assignment.py` |
| RM-SR-005 | RM-08 | WebSocket alert channel은 token과 doctor_id ownership을 모두 검증해야 한다. | `fast_api/api/v1/endpoints/alert.py` | 추가 integration test 필요 |
| RM-SR-006 | RM-09 | 세션 완료 후 raw/preprocessed/merged artifact는 hash 검증 후 S3로 마이그레이션하고 실패 시 재시도해야 한다. | `complete_session.py`, `s3_migration.py`, `retry_s3_migration.py` | `tests/core/test_s3_migration_consistency.py` |
| RM-SR-007 | RM-10 | Celery soft-timeout 연속 실패는 audit/system alert로 기록되어 운영자가 탐지할 수 있어야 한다. | `analyze_segment.py`, `finalize_analysis.py`, `complete_session.py` | `tests/core/test_celery_timeout_migration_policy.py` |
| RM-SR-008 | RM-11 | 주요 API와 Celery pipeline event는 request_id/session_id와 함께 audit log로 남아야 한다. | `packages/core/audit/*` | `tests/audit/*`, `tests/core/test_auth_audit_content.py` |
| RM-SR-009 | RM-13 | release마다 backend/frontend/container SBOM을 생성하고 vulnerability review 대상으로 보관해야 한다. | `docs/SBOM`, `docs/SBOM_Report.md` | SBOM generation guide, dependency report |
| RM-SR-010 | RM-01/RM-02/RM-16 | preictal score 산출 로직은 unit test로 임계 구간, insufficient data, invalid value를 검증해야 한다. | `worker/ai/preictal_hr_rule.py` | `tests/ai/test_preictal_hr_rule.py` |
| RM-SR-011 | RM-14 | Alert UI/API는 score, level, patient_id, session_id, read status를 명확히 구분해야 한다. | `alert.py`, Flutter doctor screens | usability validation 필요 |
| RM-SR-012 | RM-15 | 응급 연락처 notification은 인증된 사용자와 등록 연락처에 대해서만 수행되어야 하며, 운영 환경에서 SMS enable flag로 통제되어야 한다. | `emergency_contact.py`, `sms_client.py`, `config.py` | clinical/emergency contact tests, consent test 필요 |

## 7. 잔여 위험 및 Benefit-Risk 평가

현재 구현은 데이터 무결성, 인증/인가, 세션 상태 관리, 감사 추적성, SBOM 측면에서 핵심 위험 통제를 포함한다. 특히 ECG upload hash 검증, sequence gap 처리, Keycloak JWT 검증, doctor-patient ownership check, S3 migration retry, Celery failure audit는 소프트웨어 failure가 분석 결과에 직접 전파되는 위험을 낮춘다.

그러나 다음 잔여 위험은 제품 claim과 임상 배포 전 반드시 별도 승인되어야 한다.

- RM-01/RM-02: preictal score의 clinical sensitivity/specificity가 현재 문서와 테스트만으로 입증되지 않았다.
- RM-14: alert UI와 workflow가 alarm fatigue 또는 severity 오해를 유발하지 않는지 사용적합성 검증이 필요하다.
- RM-13: SBOM은 존재하지만 취약점 triage SLA, 보안 업데이트 release policy, end-of-support policy가 명시되어 있지 않다.
- RM-12/RM-15: 의료정보, 응급 연락처, SMS 연동에 대한 개인정보 영향평가와 동의/철회 절차가 필요하다.

Benefit-risk 결론은 다음 조건을 만족할 때 수용 가능으로 제안한다.

1. 제품 라벨이 "의료진 판단 보조" 범위를 벗어나지 않는다.
2. clinical performance validation이 목표 사용 집단과 ECG acquisition 조건에서 완료된다.
3. cybersecurity vulnerability management와 incident response 절차가 운영 문서로 승인된다.
4. 사용적합성 validation에서 alert 해석, false alarm 대응, missed alert 한계 고지가 확인된다.

## 8. Traceability to Existing Project Evidence

| Evidence | File / Directory | 관련 위험 |
|---|---|---|
| API specification and endpoint inventory | `docs/API_Specification.md`, `docs/API_Endpoint_Inventory.md`, `docs/API_OpenAPI.json` | RM-07, RM-11, RM-17 |
| Software design specification | `docs/SDS_v1.12.docx` and previous SDS versions | 전체 architecture/risk control linkage |
| Validation report | `docs/ValidationReport_v1.1.docx` | verification summary |
| Test traceability matrix | `docs/TracabilityMatrix_TestCases_v1.0.xlsx` | verification traceability |
| SBOM package | `docs/SBOM`, `docs/SBOM_Report.md` | RM-13 |
| Auth/security controls | `packages/core/security.py`, `fast_api/api/dependencies.py`, `tests/core/test_security.py` | RM-07, RM-08 |
| ECG session upload controls | `fast_api/api/v1/endpoints/session.py` | RM-03, RM-04, RM-05, RM-06 |
| Signal pipeline controls | `worker/tasks/check_new_signals.py`, `analyze_segment.py`, `finalize_analysis.py`, `complete_session.py` | RM-01, RM-04, RM-09, RM-10 |
| Integrity controls | `packages/core/integrity.py`, `packages/core/hash_util.py`, `tests/core/test_hash_integrity_flow.py` | RM-03, RM-09 |
| Audit controls | `packages/core/audit`, `tests/audit` | RM-11 |
| Clinical diary and contact controls | `fast_api/api/v1/endpoints/clinical`, `tests/clinical` | RM-15, RM-18 |

## 9. 사용적합성 위험 통제 요구

다음 항목은 IEC 62366-1 관점에서 추가 validation protocol에 포함되어야 한다.

| Use Scenario | Potential Use Error | Required Control |
|---|---|---|
| 의료진이 alert list를 확인 | WARNING과 CRITICAL 의미 혼동 | 색상, 텍스트, 정렬, filter, timestamp 표시 기준 정의 |
| 환자가 ECG 기록을 시작/종료 | 세션 중복 시작, 종료 누락 | active session 표시, 종료 확인, timeout 안내 |
| 환자가 ECG CSV를 업로드 | 잘못된 파일 또는 시간 불일치 업로드 | upload validation error를 사용자가 이해 가능한 문구로 표시 |
| 의료진이 score를 해석 | score를 진단 확정으로 오해 | "보조 지표" 라벨, 원자료/HRV trend 함께 표시 |
| 응급 연락처 알림 사용 | 잘못된 연락처로 SMS 발송 | 연락처 검증, 미리보기, 동의/철회 안내 |

## 10. 생산 및 사후 정보 관리

### 10.1 모니터링 항목

- false positive/false negative incident
- alert delayed/missed event
- signal status distribution: WAITING, QUEUED, DONE, LOST, DELAYED, UNRELIABLE, DROPPED
- Celery soft-timeout and retry count
- S3 migration failure and retry exhaustion
- auth failure, forbidden role, doctor_id mismatch
- WebSocket disconnect/error rate
- SBOM vulnerability severity and remediation status

### 10.2 변경관리 트리거

다음 변경은 위험관리 파일 업데이트와 regression verification을 요구한다.

- preictal scoring algorithm, threshold, feature set 변경
- ECG sampling frequency, window size, resampling method 변경
- authentication/authorization policy 변경
- storage migration, hash algorithm, encryption, backup policy 변경
- alert channel, SMS provider, emergency contact workflow 변경
- dependency major upgrade 또는 CVSS high/critical vulnerability remediation
- product claim, intended use, target user, operating environment 변경

### 10.3 CAPA / Incident 처리

1. incident 접수: audit log, alert event, session id, patient id, request id 수집
2. 영향 평가: 환자 안전, 개인정보, 데이터 무결성, regulatory reporting 필요성 판단
3. 원인 분석: code defect, configuration, infrastructure, user error, external provider 분류
4. 시정 조치: code/config/process/labeling/test 보완
5. 예방 조치: monitoring rule, automated test, documentation, training update
6. 검증: 재현 테스트와 regression suite 수행
7. 위험관리 파일 업데이트: 관련 RM ID residual risk 재평가

## 11. Open Items

| ID | 항목 | 필요 조치 | 우선순위 |
|---|---|---|---|
| OPEN-01 | Intended Use / Indications for Use 확정 | 단독 진단/응급 알림이 아님을 명확히 한 제품 claim 승인 | High |
| OPEN-02 | Clinical performance validation | sensitivity, specificity, false alarm rate, missed alert rate, target population protocol 작성 | High |
| OPEN-03 | Usability validation | 의료진 alert triage, 환자 upload/recording flow, emergency contact flow 검증 | High |
| OPEN-04 | Cybersecurity plan | threat model, vulnerability disclosure, patch SLA, penetration test evidence 추가 | High |
| OPEN-05 | Privacy impact assessment | PHI/PII data map, retention, consent, deletion, SMS disclosure risk 평가 | High |
| OPEN-06 | Software maintenance plan | release/change control, anomaly classification, CAPA linkage 문서화 | Medium |
| OPEN-07 | SOUP/OTS management | Keycloak, Redis, PostgreSQL, Celery, NeuroKit, Flutter dependency risk assessment | Medium |
| OPEN-08 | Backup/restore validation | PostgreSQL, S3/NFS, audit DB 복구 목표와 restore test evidence 추가 | Medium |
| OPEN-09 | WebSocket/SMS failure handling test | alert delivery fallback과 operator monitoring 검증 | Medium |
| OPEN-10 | Audit retention policy | 보존 기간, 접근권한, tamper evidence 기준 확정 | Medium |

## 12. Approval Checklist

| 검토 항목 | Owner | 상태 |
|---|---|---|
| Intended use와 labeling이 위험관리 전제와 일치함 | Product / Regulatory | Pending |
| IEC 62304 software safety class가 승인됨 | Software / Regulatory | Pending |
| RM-SR requirement가 SDS/SRS와 test matrix에 반영됨 | Software QA | Pending |
| Clinical validation protocol이 승인됨 | Clinical / Regulatory | Pending |
| Usability validation protocol이 승인됨 | UX / QA | Pending |
| Cybersecurity plan과 SBOM triage 절차가 승인됨 | Security / DevOps | Pending |
| 개인정보/의료정보 처리 방침이 승인됨 | Privacy / Legal | Pending |
| 잔여 위험 및 benefit-risk 결론이 승인됨 | Risk Management Team | Pending |

## 13. References

- ISO 14971:2019, Medical devices - Application of risk management to medical devices
- IEC 62304:2006 + Amendment 1, Medical device software - Software life cycle processes
- IEC 62366-1, Medical devices - Application of usability engineering to medical devices
- IEC 81001-5-1, Health software and health IT systems safety, effectiveness and security - Security
- FDA, Content of Premarket Submissions for Device Software Functions, Final Guidance, 2023-06-14
- FDA, Cybersecurity in Medical Devices: Quality System Considerations and Content of Premarket Submissions, Final Guidance, 2025-06-27
- IMDRF SaMD clinical evaluation and risk categorization principles
