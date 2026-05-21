# Client Signup Role Listener

Keycloak Event Listener SPI that assigns only safe initial roles after user registration.

## Confirmed Project Values

| Item | Value |
|---|---|
| Provider id | `client-signup-role-listener` |
| Keycloak image | `quay.io/keycloak/keycloak:25.0.6` |
| Android client_id | `oceansbio-android` |
| Windows client_id | `oceansbio-windows` |
| Patient role | `patient` |
| Doctor pending role | `pending_doctor` |

## Signup Policy

| Signup client | Assigned role | Attributes |
|---|---|---|
| `oceansbio-android` | `patient` | `signup_client=oceansbio-android`, `approval_status=approved_patient` |
| `oceansbio-windows` | `pending_doctor` | `signup_client=oceansbio-windows`, `approval_status=pending_doctor` |
| unknown | none | none |

`doctor` is never assigned by this provider. A Keycloak administrator must manually approve a pending doctor by removing `pending_doctor` and granting `doctor`.

Missing realm, user, or role data is logged and does not block signup.

The current sanitized realm export in this repository does not include `pending_doctor`.
Before enabling this listener, confirm that the target Keycloak realm has the `pending_doctor` realm role.

## 대체 정책: Windows 가입자 doctor 직접 부여

현재 활성 정책은 `oceansbio-windows → pending_doctor`입니다.
이 SPI는 현재 `doctor` role을 자동 부여하지 않습니다.

팀 정책상 Windows 가입 경로를 신뢰 가능한 의사 등록 경로로 확정하면,
`ClientSignupRoleEventListenerProvider.java`의 주석 처리된 예시처럼
`oceansbio-windows → doctor` 직접 부여 방식으로 전환할 수 있습니다.

단, 이 경우 Keycloak 관리자 승인 절차가 생략되므로 권한 정책상 별도 합의가 필요합니다.

## Build

```bash
cd caredio_backend/infra/keycloak-spi/client-signup-role-listener
mvn clean package
```

Expected output:

```text
target/client-signup-role-listener-1.0.0.jar
```

## Docker Build

```bash
cd caredio_backend/infra/keycloak-spi/client-signup-role-listener
docker build -t oceansbio-keycloak:signup-role-listener .
```

Use the resulting image instead of `quay.io/keycloak/keycloak:25.0.6`, or copy the built jar to `/opt/keycloak/providers/` and run:

```bash
/opt/keycloak/bin/kc.sh build
```

For server deployment from the infra directory:

Update `~/oceansbio/infra/docker-compose.yml`.

Before:

```yaml
keycloak:
  image: quay.io/keycloak/keycloak:25.0.6
```

After:

```yaml
keycloak:
  build:
    context: ../caredio_backend/infra/keycloak-spi/client-signup-role-listener
  image: oceansbio-keycloak:signup-role-listener
```

Do not remove the existing `keycloak` service settings such as `container_name`, `restart`, `environment`, `expose`, `command`, `volumes`, `networks`, and `healthcheck`.

```bash
cd ~/oceansbio/infra
docker compose build keycloak
docker compose up -d keycloak
```

Confirm the provider jar exists:

```bash
docker exec -it keycloak ls -l /opt/keycloak/providers
```

Expected result:

```text
client-signup-role-listener.jar
```

## Enable Listener

In Keycloak Admin Console:

1. Open `Realm Settings`.
2. Open `Events`.
3. Add `client-signup-role-listener` to `Event listeners`.
4. Save.

## Manual Test Scenarios

1. Android client signup
   - Expected: `patient` role is assigned.
2. Windows client signup
   - Expected: `pending_doctor` role is assigned.
   - Expected: `doctor` role is not assigned.
3. Unknown client signup
   - Expected: no automatic role assignment.
4. Admin approval for pending doctor
   - Remove `pending_doctor`.
   - Manually grant `doctor`.
5. Backend login after approval
   - Backend should treat only `doctor` as doctor authority.
   - Doctor DB auto-mapping remains a separate backend task.
