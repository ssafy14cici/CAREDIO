package com.oceansbio.keycloak;

import org.jboss.logging.Logger;
import org.keycloak.events.Event;
import org.keycloak.events.EventListenerProvider;
import org.keycloak.events.EventType;
import org.keycloak.events.admin.AdminEvent;
import org.keycloak.models.KeycloakSession;
import org.keycloak.models.RealmModel;
import org.keycloak.models.RoleModel;
import org.keycloak.models.UserModel;

public class ClientSignupRoleEventListenerProvider implements EventListenerProvider {
    private static final Logger LOG = Logger.getLogger(ClientSignupRoleEventListenerProvider.class);

    private static final String ANDROID_CLIENT_ID = "oceansbio-android";
    private static final String WINDOWS_CLIENT_ID = "oceansbio-windows";
    private static final String PATIENT_ROLE = "patient";
    private static final String PENDING_DOCTOR_ROLE = "pending_doctor";
    private static final String ATTR_SIGNUP_CLIENT = "signup_client";
    private static final String ATTR_APPROVAL_STATUS = "approval_status";
    private static final String APPROVED_PATIENT = "approved_patient";
    private static final String PENDING_DOCTOR = "pending_doctor";

    private final KeycloakSession session;

    public ClientSignupRoleEventListenerProvider(KeycloakSession session) {
        this.session = session;
    }

    @Override
    public void onEvent(Event event) {
        try {
            if (event == null || event.getType() != EventType.REGISTER) {
                return;
            }
            handleRegisterEvent(event);
        } catch (Exception ex) {
            LOG.warnf(ex, "client-signup-role-listener failed without blocking signup");
        }
    }

    @Override
    public void onEvent(AdminEvent event, boolean includeRepresentation) {
    }

    @Override
    public void close() {
    }

    private void handleRegisterEvent(Event event) {
        String clientId = event.getClientId();
        String userId = event.getUserId();
        String realmId = event.getRealmId();

        if (isBlank(clientId) || isBlank(userId) || isBlank(realmId)) {
            LOG.warnf(
                "Skipping signup role assignment due to missing event data. realmId=%s clientId=%s userId=%s",
                realmId,
                clientId,
                userId
            );
            return;
        }

        RealmModel realm = session.realms().getRealm(realmId);
        if (realm == null) {
            LOG.warnf("Skipping signup role assignment because realm was not found. realmId=%s clientId=%s userId=%s", realmId, clientId, userId);
            return;
        }

        UserModel user = session.users().getUserById(realm, userId);
        if (user == null) {
            LOG.warnf("Skipping signup role assignment because user was not found. realm=%s clientId=%s userId=%s", realm.getName(), clientId, userId);
            return;
        }

        if (ANDROID_CLIENT_ID.equals(clientId)) {
            assignRealmRoleIfPresent(realm, user, PATIENT_ROLE, clientId);
            setSignupAttributes(user, clientId, APPROVED_PATIENT);
            LOG.infof("Applied initial patient signup policy. realm=%s clientId=%s userId=%s", realm.getName(), clientId, userId);
            return;
        }

        /*
         * 대체 정책: Windows 가입자 doctor 직접 부여
         *
         * 현재는 비활성화된 예시 코드입니다. 이 정책을 활성화하면 oceansbio-windows로
         * 회원가입한 사용자가 pending_doctor가 아니라 doctor role을 바로 받습니다.
         * 이 경우 Keycloak 관리자 수동 승인 절차가 생략되므로, Windows 가입 경로 자체를
         * 신뢰 가능한 의료진 등록 경로로 확정한 경우에만 사용해야 합니다.
         *
         * 활성화하려면 아래 변경이 필요합니다.
         * 1. DOCTOR_ROLE = "doctor" 상수 추가
         * 2. APPROVED_DOCTOR = "approved_doctor" 상수 추가
         * 3. Windows branch에서 PENDING_DOCTOR_ROLE 대신 DOCTOR_ROLE 부여
         * 4. approval_status를 pending_doctor 대신 approved_doctor로 설정
         *
         * 예시:
         *
         * private static final String DOCTOR_ROLE = "doctor";
         * private static final String APPROVED_DOCTOR = "approved_doctor";
         *
         * if (WINDOWS_CLIENT_ID.equals(clientId)) {
         *     assignRealmRoleIfPresent(realm, user, DOCTOR_ROLE, clientId);
         *     setSignupAttributes(user, clientId, APPROVED_DOCTOR);
         *     LOG.infof("Applied direct doctor signup policy. realm=%s clientId=%s userId=%s", realm.getName(), clientId, userId);
         *     return;
         * }
         */
        if (WINDOWS_CLIENT_ID.equals(clientId)) {
            assignRealmRoleIfPresent(realm, user, PENDING_DOCTOR_ROLE, clientId);
            setSignupAttributes(user, clientId, PENDING_DOCTOR);
            LOG.infof("Applied pending doctor signup policy. realm=%s clientId=%s userId=%s", realm.getName(), clientId, userId);
            return;
        }

        LOG.infof("No initial role policy for signup client. realm=%s clientId=%s userId=%s", realm.getName(), clientId, userId);
    }

    private void assignRealmRoleIfPresent(RealmModel realm, UserModel user, String roleName, String clientId) {
        RoleModel role = realm.getRole(roleName);
        if (role == null) {
            LOG.warnf(
                "Skipping signup role assignment because role does not exist. realm=%s clientId=%s userId=%s role=%s",
                realm.getName(),
                clientId,
                user.getId(),
                roleName
            );
            return;
        }

        if (user.hasRole(role)) {
            LOG.infof(
                "User already has signup role. realm=%s clientId=%s userId=%s role=%s",
                realm.getName(),
                clientId,
                user.getId(),
                roleName
            );
            return;
        }

        user.grantRole(role);
    }

    private void setSignupAttributes(UserModel user, String clientId, String approvalStatus) {
        user.setSingleAttribute(ATTR_SIGNUP_CLIENT, clientId);
        user.setSingleAttribute(ATTR_APPROVAL_STATUS, approvalStatus);
    }

    private boolean isBlank(String value) {
        return value == null || value.isBlank();
    }
}
