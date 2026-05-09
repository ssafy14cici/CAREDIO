# packages/core/constants.py

class AuditResult:
    SUCCESS = "success"
    FAILED = "failed"


class AuditAction:
    SESSION_START = "session_start"
    SIGNAL_SEND = "signal_send"
    SESSION_FINISH = "session_finish"
    SESSION_ACTIVE_GET = "session_active_get"

    AUTH_ME = "auth_me"
    AUTH_DOCTOR_ONLY = "auth_doctor_only"
    AUTH_PATIENT_ONLY = "auth_patient_only"

    RESULT_LIST = "result_list"
    RESULT_DETAIL = "result_detail"

    WS_SESSION_CONNECT = "ws_session_connect"
    WS_PATIENT_CONNECT = "ws_patient_connect"

    AUTH_VALIDATE_TOKEN = "auth.validate_token"
    AUTH_VERIFY_TOKEN = "auth.verify_token"
    AUTH_REQUIRE_ROLE = "auth.require_role"

    SECURITY_TOKEN_VALIDATE = "security_token_validate"


class AuditMessage:
    API_SESSION_START = "api_session_start"
    API_SIGNAL_SEND = "api_signal_send"
    API_SESSION_FINISH = "api_session_finish"
    API_SESSION_ACTIVE = "api_session_active"

    API_RESULT_LIST = "api_result_list"
    API_RESULT_DETAIL = "api_result_detail"

    API_AUTH = "api_auth"

    SECURITY_TOKEN_VALIDATE = "security_token_validate"