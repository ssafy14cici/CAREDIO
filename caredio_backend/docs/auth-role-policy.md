# Role 체계 설계 문서

## 1. 목적

본 문서는 Keycloak 기반 인증 구조에서 doctor / patient Role 체계를 정의한다.  
백엔드는 Keycloak Access Token을 검증한 뒤, 토큰의 Role 정보를 기준으로 API 접근 권한을 제어한다.

## 2. Role 정의

| Role | 설명 | 주요 사용자 |
|---|---|---|
| doctor | 의료진 권한 | 의사, 의료진 사용자 |
| patient | 환자 권한 | ECG를 전송하는 환자 사용자 |

Keycloak 기본 Role인 `offline_access`, `uma_authorization`, `default-roles-oceansbio`는 권한 분기 기준으로 사용하지 않는다.  
서비스 권한 판단은 커스텀 Role인 `doctor`, `patient`만 사용한다.

## 3. 인증/인가 구조

| 구분 | 처리 방식 |
|---|---|
| 로그인 | 프론트 클라이언트가 Keycloak OIDC Authorization Code Flow로 처리 |
| 토큰 관리 | 프론트 클라이언트가 Access Token / Refresh Token 관리 |
| 백엔드 역할 | Resource Server로 Bearer Access Token 검증 |
| 인증 검증 | issuer, audience, azp/client, exp, signature 검증 |
| 권한 검증 | `realm_access.roles`의 doctor / patient Role 기준으로 처리 |

## 4. Role별 접근 권한

| API / 기능 | doctor | patient | 비고 |
|---|---:|---:|---|
| `GET /api/v1/auth/me` | 허용 | 허용 | 현재 로그인 사용자 정보 확인 |
| `GET /api/v1/auth/doctor-only` | 허용 | 차단 | doctor Role 검증 테스트 API |
| `GET /api/v1/auth/patient-only` | 차단 | 허용 | patient Role 검증 테스트 API |
| Session 시작 | 제한 또는 정책에 따름 | 허용 | ECG 전송 주체는 patient 기준 |
| ECG 신호 전송 | 제한 또는 정책에 따름 | 허용 | 환자 앱 기준 |
| 분석 결과 조회 | 허용 | 차단 | 의료진 조회 기준 |
| 환자 목록 조회 | 허용 | 차단 | 의료진 화면 기준 |
| 환자 배정/해제 | 허용 | 차단 | 의료진 관리 기능 기준 |

## 5. 권한 실패 처리

권한이 부족한 사용자가 API에 접근하면 백엔드는 `403 Forbidden`을 반환한다.

예시:

| 상황 | 응답 |
|---|---|
| patient가 doctor 전용 API 접근 | `403 INSUFFICIENT_ROLE` |
| doctor가 patient 전용 API 접근 | `403 INSUFFICIENT_ROLE` |
| 필요한 Role이 토큰에 없음 | `403 INSUFFICIENT_ROLE` |

응답 예시:

```json
{
  "detail": {
    "code": "INSUFFICIENT_ROLE",
    "message": "doctor role is required"
  }
}

## 6. 인증 실패 처리

토큰이 없거나 유효하지 않은 경우 백엔드는 `401 Unauthorized`를 반환한다.

대표 예외 코드:

| Code | 설명 |
|---|---|
| `AUTHORIZATION_HEADER_MISSING` | Authorization header 없음 |
| `INVALID_AUTH_SCHEME` | Bearer scheme 아님 |
| `INVALID_TOKEN` | 토큰 없음 또는 토큰 형식 오류 |
| `TOKEN_EXPIRED` | 토큰 만료 |
| `INVALID_ISSUER` | issuer 불일치 |
| `INVALID_AUDIENCE` | audience 불일치 |
| `INVALID_CLIENT` | azp/client 불일치 |
| `TOKEN_VERIFICATION_FAILED` | 서명키 검증 실패 |

응답 예시:

{
  "detail": {
    "code": "AUTHORIZATION_HEADER_MISSING",
    "message": "Authorization header is required"
  }
}

## 7. Audit 연계

AUTH 관련 실패 이벤트는 Audit DB에 기록한다.

| 이벤트 | Audit action |
|---|---|
| 인증 실패 | `AUTH_FAILED` |
| 권한 실패 | `AUTH_FORBIDDEN` |

Audit content에는 아래 정보를 기록한다.

| 필드 | 설명 |
|---|---|
| `code` | 실패 코드 |
| `message` | 실패 메시지 |
| `path` | 요청 API 경로 |
| `method` | HTTP method |
| `request_id` | 요청 추적 ID |
| `client_id` | Keycloak client 또는 azp |
| `roles` | 토큰 내 Role 목록 |
| `required_role` | API 접근에 필요한 Role |
| `issuer` | 토큰 issuer |
| `audience` | 토큰 audience |
| `azp` | authorized party |
| `client_ip` | 요청 IP |
| `user_agent` | 요청 클라이언트 정보 |

단, 아래 민감정보는 저장하지 않는다.

- raw access token
- Authorization header 전체
- refresh token
- password
- client secret
- JWT 원문

## 8. 테스트 기준

Role 체계 검증은 아래 기준으로 수행한다.

| 테스트 | 기대 결과 |
|---|---|
| doctor 토큰으로 `/api/v1/auth/me` 호출 | 200 |
| doctor 토큰으로 `/api/v1/auth/doctor-only` 호출 | 200 |
| doctor 토큰으로 `/api/v1/auth/patient-only` 호출 | 403 |
| patient 토큰으로 `/api/v1/auth/me` 호출 | 200 |
| patient 토큰으로 `/api/v1/auth/patient-only` 호출 | 200 |
| patient 토큰으로 `/api/v1/auth/doctor-only` 호출 | 403 |
| 토큰 없이 `/api/v1/auth/me` 호출 | 401 |

Audit 검증 기준은 아래와 같다.

| 테스트 | 기대 결과 |
|---|---|
| 토큰 없이 `/api/v1/auth/me` 호출 | `AUTH_FAILED` 기록 |
| invalid token으로 `/api/v1/auth/me` 호출 | `AUTH_FAILED` 기록 |
| patient가 `/api/v1/auth/doctor-only` 호출 | `AUTH_FORBIDDEN` 기록 |
| doctor가 `/api/v1/auth/patient-only` 호출 | `AUTH_FORBIDDEN` 기록 |
| 정상 권한 요청 | 실패 audit 미기록 |
| 민감정보 검색 쿼리 | 0 rows |

## 9. 현재 확정 사항

- Role은 Keycloak Realm Role의 `doctor`, `patient`를 사용한다.
- Keycloak 기본 Role인 `offline_access`, `uma_authorization`, `default-roles-oceansbio`는 권한 분기 기준으로 사용하지 않는다.
- 백엔드는 Keycloak 비밀번호를 저장하지 않는다.
- 백엔드는 `doctor.keycloak_id`, `patient.keycloak_id`에 Keycloak `sub`를 매핑한다.
- 권한 분기는 화면 너비나 클라이언트 종류가 아니라 Role 기준으로 처리한다.
- 프론트는 Keycloak 로그인 및 토큰 관리를 담당한다.
- 백엔드는 Resource Server로서 Bearer Access Token을 검증한다.
- 인증 실패는 `401 Unauthorized`로 처리한다.
- 권한 실패는 `403 Forbidden`으로 처리한다.
- AUTH 실패 이벤트는 Audit DB에 기록한다.
- 정상 인증/정상 권한 요청은 실패 audit에 기록하지 않는다.