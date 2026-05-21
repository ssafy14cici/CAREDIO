# Keycloak oceansbio Realm 재현 가이드

## 목적

이 디렉토리는 Keycloak `oceansbio` Realm 설정을 재현하기 위한 기준 자료를 보관합니다.

로컬 환경, 팀원 PC, 서버 환경에서 같은 인증 구성을 다시 만들 수 있도록 Realm, Client, Role, Audience Mapper 설정을 참고 자료로 남깁니다. 다만 client secret, user credential, password 같은 민감정보는 Git에 올리지 않습니다.

## 파일 설명

### `realm-export/oceansbio-realm.json`

로컬 Keycloak에서 직접 export한 원본 Realm 파일입니다.

이 파일에는 client secret, user credential hash, credential metadata 같은 민감정보가 들어갈 수 있습니다. 따라서 절대 커밋하지 않습니다.

### `realm-export/oceansbio-realm.example.json`

민감정보를 제거한 sanitized example 파일입니다.

Realm, Client, Role, Audience Mapper 구조를 확인하고 다른 환경에서 설정을 재현할 때 참고하기 위한 파일입니다. secret과 credential을 제거한 상태이므로 Git에 커밋할 수 있습니다.

## Example 파일에 포함된 주요 설정

`oceansbio-realm.example.json`에는 백엔드 인증 흐름을 재현하는 데 필요한 주요 설정이 남아 있습니다.

- Realm: `oceansbio`
- Client: `oceansbio-windows`
- Backend audience client: `oceansbio-backend`
- Realm roles: `doctor`, `patient`
- Audience Mapper: `oceansbio-windows`에서 발급된 access token의 `aud` claim에 `oceansbio-backend`가 포함되도록 설정
- PKCE S256 설정
- 테스트 user role mapping은 포함될 수 있으나 password credential은 제거됨

## 원본 Export 생성 방법

Git Bash에서는 MSYS path conversion 때문에 컨테이너 내부 경로가 의도치 않게 변환될 수 있습니다. 그래서 아래 명령은 `MSYS_NO_PATHCONV=1`을 붙여 실행합니다.

```bash
MSYS_NO_PATHCONV=1 docker exec caredio-keycloak sh -lc '/opt/keycloak/bin/kc.sh export --dir /opt/keycloak/data/export --realm oceansbio --users realm_file'
MSYS_NO_PATHCONV=1 docker cp caredio-keycloak:/opt/keycloak/data/export/oceansbio-realm.json infra/keycloak/realm-export/oceansbio-realm.json
```

생성된 `oceansbio-realm.json`은 원본 export 파일입니다. 민감정보가 포함될 수 있으므로 커밋 대상에 넣지 않습니다.

## 민감정보 검사

원본 export 파일에는 `credentials`, `secretData`, `credentialData`, client secret 등이 들어갈 수 있습니다. sanitized example을 만들거나 갱신하기 전에 아래 명령으로 민감정보 후보를 확인합니다.

```bash
grep -nE '"credentials"|"credentialData"|"secretData"|PBKDF|pbkdf|secret' infra/keycloak/realm-export/oceansbio-realm.json | head -n 80
```

이 명령에 잡히는 값이 모두 위험하다는 뜻은 아니지만, 커밋 가능한 example 파일에는 secret이나 credential 원문이 남아 있으면 안 됩니다.

## Sanitized Example 생성 정책

`oceansbio-realm.example.json`을 만들거나 수정할 때는 아래 기준을 지킵니다.

- `user.credentials` 제거
- client secret 제거 또는 non-secret placeholder 처리
- `secretData` 제거
- `credentialData` 제거
- access token, refresh token, password, client secret 원문은 절대 포함 금지

example 파일의 목적은 “그대로 운영에 쓰는 설정 파일”이 아니라 “구조를 재현하기 위한 안전한 참고 자료”입니다.

## Import / Recreate 주의사항

example 파일은 secret과 password credential이 제거된 상태입니다. 따라서 import 후 client secret과 user password는 각 환경에서 별도로 설정해야 합니다.

기존 Realm이 있는 Keycloak에 import하면 같은 Realm, Client, Role 이름 때문에 충돌이 날 수 있습니다. 깨끗한 로컬 재현이 필요하면 기존 Keycloak volume을 초기화한 뒤 import하는 방식을 권장합니다.

공유 서버나 운영 서버에서는 이 절차를 무작정 실행하면 안 됩니다. 기존 Realm을 덮어쓰기 전에 반드시 백업하고, import 영향 범위를 확인한 뒤 진행해야 합니다.

## Import 예시

sanitized example 파일을 Keycloak 컨테이너의 import 디렉토리로 복사할 수 있습니다.

Git Bash에서는 MSYS path conversion 문제를 피하기 위해 `MSYS_NO_PATHCONV=1`을 사용합니다.

```bash
MSYS_NO_PATHCONV=1 docker cp infra/keycloak/realm-export/oceansbio-realm.example.json caredio-keycloak:/opt/keycloak/data/import/oceansbio-realm.json
```

Keycloak을 `--import-realm` 옵션으로 시작하면 `/opt/keycloak/data/import` 아래의 Realm 파일을 startup 시 import할 수 있습니다.

이 절차는 주로 clean local reproduction 용도입니다. 공유 서버나 운영 서버의 기존 Realm에 대해 그대로 실행하면 안 됩니다. 기존 Realm을 덮어쓰기 전에는 반드시 백업해야 합니다.

example 파일에는 secret/password credential이 제거되어 있으므로 import 후 client secret과 user password는 각 환경에서 별도로 설정합니다.

## 서버 환경 주의사항

서버 환경에서는 FastAPI 설정과 Keycloak token claim이 정확히 맞아야 합니다.

- `KEYCLOAK_ISSUER_URL`은 token의 `iss` claim과 정확히 일치해야 함
- `KEYCLOAK_JWKS_URL`은 서버 네트워크 접근 정책에 맞게 설정해야 함
- `KEYCLOAK_AUDIENCE=oceansbio-backend`
- `KEYCLOAK_JWKS_CACHE_TTL_SECONDS=3600`
- 프론트 배포 origin은 `CORS_ALLOWED_ORIGINS`에 추가해야 함

특히 issuer와 JWKS URL은 로컬 주소, Docker 내부 주소, 서버 외부 주소 중 어떤 경로를 기준으로 쓸지 환경별로 명확히 정해야 합니다.

## 수동 검증 체크리스트

Realm 설정을 import하거나 새 환경에서 다시 구성한 뒤 아래 항목을 확인합니다.

- patient token `aud`에 `oceansbio-backend` 포함
- doctor token `aud`에 `oceansbio-backend` 포함
- `GET /api/v1/auth/me` 200
- patient token으로 `/api/v1/auth/patient-only` 200
- patient token으로 `/api/v1/auth/doctor-only` 403
- doctor token으로 `/api/v1/auth/doctor-only` 200
- doctor token으로 `/api/v1/auth/patient-only` 403

위 체크가 통과하면 audience mapper, Realm role mapping, FastAPI role dependency가 기본적으로 맞물려 동작한다고 볼 수 있습니다.

## Auth DB Profile Seed

Keycloak 로그인 이후 `/api/v1/auth/login`은 Keycloak user의 `sub` 값을 기준으로  
`doctor` 또는 `patient` DB profile을 조회한다.

개발/테스트 환경에서는 아래 스크립트로 테스트 계정 profile을 생성할 수 있다.

실행 방법:

export AUTH_SEED_DOCTOR_KEYCLOAK_ID=2d356182-08d2-4dbc-84ef-e142d5be93e6
export AUTH_SEED_PATIENT_KEYCLOAK_ID=0bc374f8-4e2c-40a6-b721-41fa7a49264b

python scripts/seed_auth_profiles.py

주의사항:

- 위 UUID는 서버 Keycloak의 doctor_test / patient_test 계정의 sub 값이다
- 로컬 Keycloak을 사용하는 경우 각 사용자 sub 값으로 교체해야 한다
- 스크립트는 재실행해도 중복 생성되지 않는다 (idempotent)
- 운영 환경에서는 회원가입 또는 관리자 등록 로직에서 해당 매핑이 생성되어야 한다



### 왜 DB Profile Seed가 필요한가

Keycloak은 로그인, 토큰 발급, Role 관리를 담당한다.
하지만 서비스 내부의 의사/환자 정보는 PostgreSQL의 `doctor` / `patient` 테이블에서 관리한다.

따라서 `/api/v1/auth/login`은 Keycloak access token의 `sub` 값을 읽고,
이 값을 `doctor.keycloak_id` 또는 `patient.keycloak_id`와 매칭해 서비스 profile을 조회한다.

즉 Keycloak 로그인 자체가 성공해도 DB profile row가 없으면 서비스 로그인은 실패한다.

개발/테스트 환경에서는 `seed_auth_profiles.py`를 실행해
Keycloak 테스트 계정과 DB profile을 미리 연결한다.

이 스크립트는 Keycloak user를 생성하지 않는다.
이미 존재하는 Keycloak user의 `sub` 값을 DB profile의 `keycloak_id`로 저장할 뿐이다.

프론트엔드 개발자는 이 스크립트를 직접 실행할 필요는 없다.
서버/로컬 테스트 환경을 준비하는 백엔드 또는 인프라 담당자가 실행한다.

