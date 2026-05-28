<div align="center">

# ❤️ Caredio

</div>

**FDA SaMD 관점의 신뢰성과 추적성을 고려한 ECG 기반 이상징후 모니터링 플랫폼**<br>
실시간 ECG 데이터 수집·분석부터 HRV 기반 이상징후 탐지, 의료진 모니터링까지<br>
하나의 흐름으로 제공하는 의료 모니터링 시스템입니다.



* **개발 기간** : 2026.04 ~ 2026.05
* **플랫폼** : Android · Windows · Web
* **개발 인원** : 6명
* **주요 대상** : 환자 및 의료진

<br>

<img src="./readme-assets/caredio_intro.png"/>

</div>

<br>

## 🔎 목차

<div align="center">

### <a href="#developers">🌟 팀원 구성</a>

### <a href="#techStack">🛠️ 기술 스택</a>

### <a href="#systemArchitecture">🌐 시스템 아키텍처</a>

### <a href="#skills">📲 기능 구성</a>

### <a href="#feature">🏥 기능 시연</a>

### <a href="#directories">📂 디렉토리 구조</a>

### <a href="#projectDeliverables">📦 프로젝트 산출물</a>

</div>

<br>

---

## 🌟 팀원 구성

<a name="developers"></a>

<div align="center">

<table width="100%">
  <tr>
    <td width="33%" align="center" valign="bottom">
      <img src="./readme-assets/members/yunseong.png" width="160px"/>
    </td>
    <td width="33%" align="center" valign="bottom">
      <img src="./readme-assets/members/hyeyeok.png" width="160px"/>
    </td>
    <td width="33%" align="center" valign="bottom">
      <img src="./readme-assets/members/naehyun.png" width="160px"/>
    </td>
  </tr>

  <tr>
    <td width="33%" align="center" valign="top">
      <hr>
      <b>김윤성</b><br>
      Infra
    </td>
    <td width="33%" align="center" valign="top">
      <hr>
      <b>고혜역</b><br>
      AI
    </td>
    <td width="33%" align="center" valign="top">
      <hr>
      <b>김내현</b><br>
      Frontend
    </td>
  </tr>

  <tr>
    <td width="33%" valign="top">
      <sub>
        - 전반적인 인프라 환경 구축  <br>
        - 서버 모니터링 환경 구성 <br>
        - CI/CD 파이프라인 <br>
        - n8n 자동화 <br>
      </sub>
    </td>
    <td width="33%" valign="top">
      <sub>
        - NeuroKit 기반 전처리 및 최적화 <br>
        - Feature 추출 <br>
        - ECG 수신 기능 개발 <br>
        - 문자 발송 기능 개발 <br>
      </sub>
    </td>
    <td width="33%" valign="top">
      <sub>
        - 10초 단위 ECG 데이터 전송 개발 <br>
        - 의료진용 결과 대시보드 개발 <br>
        - Websocket 기반의 알림 구현 <br>
        - 각종 사용자 맞춤 기능 개발(발작 일지, 복약 일지 등) <br>
      </sub>
    </td>
  </tr>
</table>

<br>

<table width="100%">
  <tr>
    <td width="33%" align="center" valign="bottom">
      <img src="./readme-assets/members/chaea.png" width="160px"/>
    </td>
    <td width="33%" align="center" valign="bottom">
      <img src="./readme-assets/members/heesu.png" width="160px"/>
    </td>
    <td width="33%" align="center" valign="bottom">
      <img src="./readme-assets/members/haneun.png" width="160px"/>
    </td>
  </tr>

  <tr>
    <td width="33%" align="center" valign="top">
      <hr>
      <b>김채아</b><br>
      Backend
    </td>
    <td width="33%" align="center" valign="top">
      <hr>
      <b>정희수</b><br>
      Backend
    </td>
    <td width="33%" align="center" valign="top">
      <hr>
      <b>장하은</b><br>
      Backend
    </td>
  </tr>

  <tr>
    <td width="33%" valign="top">
      <sub>
        - Keycloak OIDC 로그인 <br>
        - JWT 검증 <br>
        - 사용자 인증/권한 체크 <br>
        - 발작 일지 기능 개발 <br>
      </sub>
    </td>
    <td width="33%" valign="top">
      <sub>
        - ECG 분석 비동기 파이프라인 개발 <br>
        - Auto-Recovery(복구 로직) 개발 <br>
        - HRV 북마크 기능 개발 <br>
        - 알림 기능 개발
      </sub>
    </td>
    <td width="33%" valign="top">
      <sub>
        - 로그 통합 관리(access log, audit log) <br>
        - NFS 및 S3 연결 <br>
        - Hash check 모듈화 <br>
        - 결과 조회 개발 <br>
        - 복약 일지 기능 개발
      </sub>
    </td>
  </tr>
</table>

</div>

<br>

---

## 🛠️ 기술 스택

### 🌕 Frontend

<div align="center">

<img src="https://img.shields.io/badge/Flutter-02569B?style=for-the-badge&logo=flutter&logoColor=white">
<img src="https://img.shields.io/badge/Dart-0175C2?style=for-the-badge&logo=dart&logoColor=white">
<img src="https://img.shields.io/badge/go_router-EA4335?style=for-the-badge">
<img src="https://img.shields.io/badge/Dio-0088CC?style=for-the-badge">
<br>
<img src="https://img.shields.io/badge/WebSocket-010101?style=for-the-badge&logo=socketdotio&logoColor=white">
<img src="https://img.shields.io/badge/fl_chart-FF6384?style=for-the-badge">
<img src="https://img.shields.io/badge/JWT-000000?style=for-the-badge&logo=jsonwebtokens&logoColor=white">

</div>

<br>

| 기술 | 버전 | 사용 목적 |
|:---:|:---:|:---|
| Flutter | SDK ^3.11.4 | Android / Windows / Web 크로스플랫폼 앱 개발 |
| go_router | ^17.2.1 | 선언적 라우팅 및 화면 전환 관리 |
| DIO | ^4.0.6 | HTTP 클라이언트, Interceptor 기반 토큰 처리 |
| web_socket_channel | ^3.0.3 | 실시간 분석 상태 WebSocket 수신 |
| fl_chart | ^1.2.0 | ECG 파형 및 분석 결과 시각화 |
| jwt_decoder | ^2.0.1 | JWT Payload 파싱 및 Role 확인 |
| app_links | ^7.0.0 | Android OAuth2 Callback Deep Link 처리 |
| crypto | ^3.0.7 | 클라이언트 측 SHA-256 Hash 생성 |
| audioplayers | ^6.6.0 | 긴급 알림 사운드 재생 |
| file_picker | ^11.0.2 | ECG CSV 파일 선택 및 업로드 |
| window_manager | ^0.5.1 | Windows Desktop 창 관리 |

---

### 🌑 Backend

<div align="center">

<img src="https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=FastAPI&logoColor=white">
<img src="https://img.shields.io/badge/Uvicorn-4051B5?style=for-the-badge">
<img src="https://img.shields.io/badge/SQLAlchemy-D71F00?style=for-the-badge&logo=sqlalchemy&logoColor=white">
<img src="https://img.shields.io/badge/Alembic-222222?style=for-the-badge">
<br>
<img src="https://img.shields.io/badge/Pydantic-E92063?style=for-the-badge">
<img src="https://img.shields.io/badge/Structlog-000000?style=for-the-badge">
<img src="https://img.shields.io/badge/Boto3-FF9900?style=for-the-badge&logo=amazonaws&logoColor=white">

</div>

<br>

| 기술 | 버전 | 사용 목적 |
|:---:|:---:|:---|
| FastAPI | 0.119.0 | REST API 서버 및 OpenAPI 문서 자동 생성 |
| Uvicorn | 0.38.0 | ASGI 서버 |
| SQLAlchemy | 2.0.44 | ORM 및 DB 세션 관리 |
| Alembic | 1.17.0 | DB Migration 관리 |
| Pydantic | 2.12.3 | Request / Response Schema 검증 |
| PyJWT | >=2.10,<3 | Keycloak JWKS 기반 JWT 검증 |
| structlog | 25.5.0 | JSON 구조화 로깅 |
| boto3 | >=1.34.0 | S3 / MinIO ECG 파일 이관 |
| pydantic-settings | - | 환경변수 타입 안전 로드 |

---

### 🤖 AI / Data

<div align="center">

<img src="https://img.shields.io/badge/Celery-37814A?style=for-the-badge&logo=celery&logoColor=white">
<img src="https://img.shields.io/badge/NeuroKit2-6A5ACD?style=for-the-badge">
<img src="https://img.shields.io/badge/NumPy-013243?style=for-the-badge&logo=numpy&logoColor=white">
<img src="https://img.shields.io/badge/SciPy-8CAAE6?style=for-the-badge&logo=scipy&logoColor=white">
<br>
<img src="https://img.shields.io/badge/PyWavelets-00599C?style=for-the-badge">
<img src="https://img.shields.io/badge/Pandas-150458?style=for-the-badge&logo=pandas&logoColor=white">
<img src="https://img.shields.io/badge/scikit--learn-F7931E?style=for-the-badge&logo=scikitlearn&logoColor=white">
<br>
<img src="https://img.shields.io/badge/CatBoost-FFCC00?style=for-the-badge">
<img src="https://img.shields.io/badge/LightGBM-9ACD32?style=for-the-badge">
<img src="https://img.shields.io/badge/Matplotlib-11557C?style=for-the-badge">

</div>

<br>

| 기술 | 버전 | 사용 목적 |
|:---:|:---:|:---|
| Celery | 5.5.3 | 비동기 ECG 분석 Task Queue |
| NeuroKit2 | 0.2.12 | ECG 전처리 및 R-peak 검출 |
| NumPy | 1.26.4 | 신호 배열 연산 |
| SciPy | 1.10.1 | DSP 필터링 |
| PyWavelets | 1.4.1 | Wavelet 기반 노이즈 처리 |
| Pandas | 2.3.3 | HRV Feature 데이터 처리 |
| scikit-learn | 1.7.2 | Feature Scaling 및 전처리 |
| CatBoost | 1.2.8 | 이상징후 참고 점수 산출 모델 |
| LightGBM | 4.6.0 | 이상징후 참고 점수 산출 모델 |
| Matplotlib | 3.10.7 | 분석 결과 시각화 |

---

### ⚙️ Infra / DevOps

<div align="center">

<img src="https://img.shields.io/badge/PostgreSQL-316192?style=for-the-badge&logo=postgresql&logoColor=white">
<img src="https://img.shields.io/badge/Redis-DC382D?style=for-the-badge&logo=redis&logoColor=white">
<img src="https://img.shields.io/badge/Keycloak-4D4D4D?style=for-the-badge&logo=keycloak&logoColor=white">
<br>
<img src="https://img.shields.io/badge/Nginx-009639?style=for-the-badge&logo=nginx&logoColor=white">
<img src="https://img.shields.io/badge/NFS-555555?style=for-the-badge">
<img src="https://img.shields.io/badge/S3%20%2F%20MinIO-C72E49?style=for-the-badge&logo=minio&logoColor=white">
<br>
<img src="https://img.shields.io/badge/Docker_Compose-2496ED?style=for-the-badge&logo=docker&logoColor=white">
<img src="https://img.shields.io/badge/Jenkins-D24939?style=for-the-badge&logo=jenkins&logoColor=white">
<img src="https://img.shields.io/badge/Flower-2E8B57?style=for-the-badge">

</div>

<br>

| 기술 | 버전 | 사용 목적 |
|:---:|:---:|:---|
| PostgreSQL | 15-alpine | Main Application DB |
| PostgreSQL | 15-alpine | Audit 전용 DB |
| Redis | 7-alpine | Celery Broker/Backend, ECG Buffer, Pub/Sub |
| Keycloak | 25.0 | OIDC / OAuth2 인증 서버 |
| Nginx | stable | Reverse Proxy, TLS Termination, Security Headers |
| NFS | alpine | API Server와 Worker 간 ECG 파일 공유 |
| S3 / MinIO | - | 분석 완료 ECG 파일 아카이빙 |
| Docker Compose | - | 서비스 오케스트레이션 |
| Jenkins | local | CI/CD Pipeline |
| Flower | 2.0 | Celery Task 모니터링 |

---

### 📈 Monitoring

<div align="center">

<img src="https://img.shields.io/badge/Grafana-F46800?style=for-the-badge&logo=grafana&logoColor=white">
<img src="https://img.shields.io/badge/Loki-FCC624?style=for-the-badge&logo=grafana&logoColor=black">
<img src="https://img.shields.io/badge/Prometheus-E6522C?style=for-the-badge&logo=prometheus&logoColor=white">
<br>
<img src="https://img.shields.io/badge/Promtail-333333?style=for-the-badge">
<img src="https://img.shields.io/badge/Node_Exporter-4A90E2?style=for-the-badge">
<img src="https://img.shields.io/badge/cAdvisor-4285F4?style=for-the-badge">
<br>
<img src="https://img.shields.io/badge/Blackbox_Exporter-000000?style=for-the-badge">
<img src="https://img.shields.io/badge/n8n-EA4B71?style=for-the-badge&logo=n8n&logoColor=white">
<img src="https://img.shields.io/badge/FileBrowser-1F6FEB?style=for-the-badge">

</div>

<br>

| 기술 | 버전 | 사용 목적 |
|:---:|:---:|:---|
| Grafana | latest | 메트릭 / 로그 통합 대시보드 |
| Loki | 2.9.8 | 로그 집계 |
| Promtail | 2.9.8 | 로그 수집 Agent |
| Prometheus | latest | 메트릭 수집 |
| Node Exporter | latest | 서버 리소스 메트릭 |
| cAdvisor | v0.49.1 | Docker 컨테이너 메트릭 |
| Blackbox Exporter | latest | 엔드포인트 가용성 모니터링 |
| n8n | latest | 알림 자동화 Workflow |
| FileBrowser | latest | NFS 파일 브라우저 |

---

### 🔐 Security

<div align="center">

<img src="https://img.shields.io/badge/OIDC-4D4D4D?style=for-the-badge&logo=openid&logoColor=white">
<img src="https://img.shields.io/badge/JWT_RS256-000000?style=for-the-badge&logo=jsonwebtokens&logoColor=white">
<img src="https://img.shields.io/badge/RBAC-6A5ACD?style=for-the-badge">
<br>
<img src="https://img.shields.io/badge/SHA--256-2F4F4F?style=for-the-badge">
<img src="https://img.shields.io/badge/TLS_1.3-008000?style=for-the-badge">
<img src="https://img.shields.io/badge/Audit_DB-316192?style=for-the-badge&logo=postgresql&logoColor=white">
<br>
<img src="https://img.shields.io/badge/SBOM-CycloneDX-FF6F00?style=for-the-badge">
<img src="https://img.shields.io/badge/Syft-5A4FCF?style=for-the-badge">

</div>

<br>

| 기술 | 적용 목적 |
|:---:|:---|
| Keycloak OIDC | OAuth2/OIDC 기반 인증 및 JWKS 기반 서명 검증 |
| JWT RS256 | Access Token 서버 측 검증 |
| RBAC | doctor / patient Role 기반 API 접근 제어 |
| SHA-256 Hash | ECG 업로드 및 분석 단계 데이터 무결성 검증 |
| TLS 1.3 | 클라이언트-서버 전송 구간 암호화 |
| Cache-Control: no-store | 민감 데이터 브라우저 캐시 방지 |
| Audit DB 분리 | 감사 로그를 별도 DB에 저장 |
| Syft SBOM | CycloneDX 기반 소프트웨어 구성 목록 생성 |

---

# 🌐 시스템 아키텍처

### 전체 데이터 흐름

```text
┌──────────────────────────────────────────────────────────────┐
│                         Client Layer                          │
│                                                              │
│  Patient App                      Doctor App                  │
│  - ECG Upload                     - Patient Monitoring         │
│  - Real-time Waveform             - Session / Result View      │
│  - PHR / Emergency                - HRV / ECG Graph            │
└───────────────┬──────────────────────────────┬───────────────┘
                │ HTTPS / WebSocket             │
                │ TLS 1.3 via Nginx             │
                ▼                              ▼
┌──────────────────────────────────────────────────────────────┐
│                 Nginx Reverse Proxy                           │
│  - TLS Termination                                             │
│  - Security Headers                                            │
│  - API / Auth / WebSocket Routing                              │
└──────────────────────────────┬───────────────────────────────┘
                               ▼
┌──────────────────────────────────────────────────────────────┐
│                    FastAPI API Server                          │
│                                                              │
│  - Auth Middleware: Keycloak JWT / JWKS 검증                  │
│  - Access Logger: request_id / task_id 기반 구조화 로그        │
│  - Cache Headers: no-store / no-cache                         │
│  - API Router: auth, session, results, diary, audit            │
└───────────────┬────────────────────┬─────────────────────────┘
                │                    │
                ▼                    ▼
┌──────────────────────┐   ┌───────────────────────────────────┐
│ PostgreSQL App DB     │   │ Redis                              │
│ - Doctor / Patient    │   │ - Celery Broker / Backend          │
│ - Session / Signal    │   │ - ECG Buffer                       │
│ - Batch / Feature     │   │ - Signal Sliding Window            │
│ - Predict Result      │   │ - Feature Window                   │
│ - Clinical Records    │   │ - Pub/Sub Event Channel            │
└──────────────────────┘   └──────────────────┬────────────────┘
                                                │ Celery Task Dispatch
                                                ▼
┌──────────────────────────────────────────────────────────────┐
│                       Celery Worker                           │
│                                                              │
│  1. check_new_signals                                         │
│     - Redis Buffer 확인                                       │
│     - seq_no 순서 검증                                        │
│     - Sliding Window 구성                                     │
│                                                              │
│  2. analyze_segment                                           │
│     - NFS의 10초 ECG Segment 로드                             │
│     - NeuroKit2 기반 전처리                                   │
│     - HRV Feature Extraction                                  │
│                                                              │
│  3. finalize_analysis                                         │
│     - 이상징후 참고 점수 생성                                 │
│     - Predict Result 저장                                     │
│     - Redis Pub/Sub 이벤트 발행                               │
│                                                              │
│  4. complete_session                                          │
│     - 잔여 Buffer 처리 확인                                   │
│     - Session 최종 상태 전이                                  │
│     - NFS → S3 / MinIO 파일 이관                              │
└──────────────────────────────┬───────────────────────────────┘
                               ▼
                    ┌──────────────────────┐
                    │ NFS Shared Storage    │
                    │ - raw ECG             │
                    │ - preprocessed ECG    │
                    │ - merged ECG          │
                    └──────────┬───────────┘
                               ▼
                    ┌──────────────────────┐
                    │ S3 / MinIO Archive    │
                    │ - permanent storage   │
                    └──────────────────────┘
```

---

### 인증 흐름

```text
Patient / Doctor Client        Keycloak                 FastAPI
        │                          │                       │
        │── Login Request ────────▶│                       │
        │◀─ Authorization Code ────│                       │
        │── Token Exchange ───────▶│                       │
        │◀─ Access Token(JWT) ─────│                       │
        │                          │                       │
        │── API Request + Bearer Token ───────────────────▶│
        │                          │                       │
        │                          │   JWKS Cache 기반 검증 │
        │                          │   issuer / audience    │
        │                          │   role 검증             │
        │                          │                       │
        │◀──────────────────────── API Response ───────────│
```

- Android Client: `app_links` 기반 OAuth2 Callback 처리
- Windows Client: Desktop Redirect URI 기반 로그인 처리
- Backend: Keycloak JWKS를 캐싱하여 JWT 서명 검증
- API 접근 제어: `doctor` / `patient` Role 기반 RBAC 적용

---

### 실시간 스트리밍 흐름

```text
Celery Worker
    ↓ 분석 결과 / 상태 이벤트 발행
Redis Pub/Sub
    ↓ patient:{id} channel
FastAPI WebSocket
    ↓
Doctor / Patient Client
```

- 분석 상태와 결과 이벤트를 Redis Pub/Sub으로 발행
- FastAPI WebSocket이 클라이언트에 실시간 전달
- 의료진 화면에서 환자별 Session 상태와 분석 진행 상황 확인

---

### 저장소 구성

<div align="center">

<img src="https://img.shields.io/badge/PostgreSQL_App_DB-316192?style=for-the-badge&logo=postgresql&logoColor=white">
<img src="https://img.shields.io/badge/PostgreSQL_Audit_DB-316192?style=for-the-badge&logo=postgresql&logoColor=white">
<img src="https://img.shields.io/badge/Redis_Buffer-DC382D?style=for-the-badge&logo=redis&logoColor=white">
<br>
<img src="https://img.shields.io/badge/NFS_Shared_Storage-555555?style=for-the-badge">
<img src="https://img.shields.io/badge/S3_Archive-569A31?style=for-the-badge&logo=amazons3&logoColor=white">
<img src="https://img.shields.io/badge/MinIO_Archive-C72E49?style=for-the-badge&logo=minio&logoColor=white">

</div>

<br>

| 저장소 | 역할 |
|:---:|:---|
| PostgreSQL App DB | 환자, 의료진, Session, Signal, Feature, Predict Result 저장 |
| PostgreSQL Audit DB | API 요청 및 Celery 작업 감사 로그 저장 |
| Redis | Celery Broker, ECG Buffer, Sliding Window, Pub/Sub |
| NFS | 분석 중 ECG 원본/전처리/병합 파일 임시 저장 |
| S3 / MinIO | 분석 완료 후 ECG 파일 영구 아카이빙 |

---

# 📲 기능 구성

<a name="skills"></a>

## ❤️ 주요 기능

### 1️⃣ 실시간 ECG 분석

* ECG CSV 데이터를 10초 단위 Segment로 전송
* Sliding Window 기반 HRV Feature 분석
* 실시간 Predict Score 기반 이상징후 분석
* WebSocket 기반 실시간 결과 스트리밍

---

### 2️⃣ 데이터 무결성 및 신호 상태 관리

* SHA-256 기반 데이터 무결성 검증
* seq_no 기반 신호 순서 검증
* LOST / DROPPED / DELAYED / UNRELIABLE 상태 관리
* Audit DB 기반 추적성 확보

---

### 3️⃣ 의료진 모니터링

* 환자별 Session 이력 조회
* HRV 변화 추이 시각화
* 실시간 상태 모니터링
* 분석 결과 및 신호 상태 확인

---

### 4️⃣ PHR(개인건강기록) 관리

* 발작·전조 증상 기록
* 복약 기록 관리
* 특이사항 메모 관리
* 환자 기록 기반 분석 지원

---

### 5️⃣ 인증 및 보안

* Keycloak 기반 OIDC 인증
* JWT RS256 검증
* Role 기반 접근 제어(RBAC)
* TLS 1.3 기반 전송 암호화

---

### 6️⃣ 장애 복구 및 추적성

* WAITING → QUEUED → DONE 상태 머신
* Auto-Recovery 기반 미처리 데이터 복구
* Access Log + Audit DB 기반 추적성 확보
* SBOM 기반 의존성 관리

<br>

---

# 🏥 기능 시연

<a name="feature"></a>

## 🖥️ 환자 앱

<div align="center">

<table>
  <tr>
    <td align="center" width="33%"><b>로그인</b></td>
    <td align="center" width="33%"><b>ECG 전송 및 실시간 ECG 파형</b></td>
    <td align="center" width="33%"><b>긴급 구조 요청</b></td>
  </tr>

  <tr>
    <td align="center"><img src="./readme-assets/keycloak.gif"/></td>
    <td align="center"><img src="./readme-assets/ecg_send.gif"/></td>
    <td align="center"><img src="./readme-assets/message_send.gif"/></td>
  </tr>
</table>

</div>

<br>

## 🧑‍⚕️ 의료진 모니터링

<div align="center">

<table>
  <tr>
    <td align="center" width="33%"><b>실시간 분석 시각화</b></td>
    <td align="center" width="33%"><b>과거 분석 결과 조회</b></td>
  </tr>

  <tr>
    <td align="center"><img src="./readme-assets/result.gif"/></td>
    <td align="center"><img src="./readme-assets/past.gif"/></td>
  </tr>

  <tr>
    <td align="center" width="33%"><b>알림</b></td>
  </tr>

  <tr>
    <td align="center"><img src="./readme-assets/alarm.gif"/></td>
  </tr>
</table>

</div>

<br>

---

# 📂 디렉토리 구조

<a name="directories"></a>

```text
S14P31S304/
├── caredio_backend/
│   ├── fast_api/
│   │   ├── api/v1/endpoints/
│   │   ├── middleware/
│   │   ├── websocket/
│   │   └── main.py
│   │
│   ├── worker/
│   │   ├── tasks/
│   │   ├── pipeline/
│   │   └── ai/
│   │
│   ├── packages/
│   │   ├── core/
│   │   ├── db/
│   │   ├── schemas/
│   │   └── audit/
│   │
│   ├── tests/
│   └── scripts/
│
├── caredio_frontend/
│   ├── lib/
│   │   ├── features/
│   │   ├── core/
│   │   ├── routes/
│   │   └── shared/
│   │
│   ├── android/
│   ├── windows/
│   └── web/
│
├── docs/
│   ├── SDS/
│   ├── Validation/
│   ├── API/
│   ├── SBOM/
│   └── Traceability/
│
├── infra/
│   ├── nginx/
│   ├── monitoring/
│   ├── keycloak/
│   └── docker/
│
└── exec/
    └── schema.sql
```

<br>

---

# 📦 프로젝트 산출물

<a name="projectDeliverables"></a>

### 📋 문서

* SRS (Software Requirements Specification)
* SDS (System Design Specification)
* Validation Report
* Traceability Matrix
* OpenAPI Specification
* SBOM (CycloneDX)

<br>

### 🗄️ ERD

<div align="center">

<img src="./readme-assets/caredio_erd.png"/>

</div>

<br>

### 📡 API 명세서

<div align="center">

<img src="./readme-assets/caredio_api.png"/>

</div>

<br>

---

# 🚀 Getting Started

## Backend

```bash
cd caredio_backend
docker compose up -d
```

<br>

## Frontend

```bash
cd caredio_frontend
flutter pub get
flutter run
```

<br>

---

<div align="center">

# 🎉 Thank You!

**Caredio** | ECG 기반 의료 모니터링 플랫폼

---

**© 2026 Caredio Team. All rights reserved.**

</div>
