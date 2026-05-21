BEGIN;

DROP TABLE IF EXISTS public.predict_feature CASCADE;
DROP TABLE IF EXISTS public.predict_result CASCADE;
DROP TABLE IF EXISTS public.feature CASCADE;
DROP TABLE IF EXISTS public.preprocessing CASCADE;
DROP TABLE IF EXISTS public.batch_signal CASCADE;
DROP TABLE IF EXISTS public.signal CASCADE;
DROP TABLE IF EXISTS public.batch CASCADE;
DROP TABLE IF EXISTS public.config CASCADE;
DROP TABLE IF EXISTS public.model CASCADE;
DROP TABLE IF EXISTS public.hrv_bookmark CASCADE;
DROP TABLE IF EXISTS public.sms_message CASCADE;
DROP TABLE IF EXISTS public.emergency_contact CASCADE;
DROP TABLE IF EXISTS public.medication_diary CASCADE;
DROP TABLE IF EXISTS public.seizure_diary CASCADE;
DROP TABLE IF EXISTS public.alert CASCADE;
DROP TABLE IF EXISTS public.enum_code_detail CASCADE;
DROP TABLE IF EXISTS public.enum_code_group CASCADE;
DROP TABLE IF EXISTS public.session CASCADE;
DROP TABLE IF EXISTS public.patient CASCADE;
DROP TABLE IF EXISTS public.doctor CASCADE;

CREATE TABLE public.doctor (
    id          serial PRIMARY KEY,
    name        varchar(50) NOT NULL,
    keycloak_id varchar(36) NOT NULL,
    created_at  timestamp with time zone DEFAULT now() NOT NULL,
    updated_at  timestamp with time zone,
    deleted_at  timestamp with time zone
) USING tde_heap;

ALTER TABLE public.doctor OWNER TO postgres;

CREATE TABLE public.patient (
    id           serial PRIMARY KEY,
    doctor_id    integer REFERENCES public.doctor(id),
    name         varchar(50) NOT NULL,
    phone_number varchar(50),
    keycloak_id  varchar(36) NOT NULL,
    created_at   timestamp with time zone DEFAULT now() NOT NULL,
    updated_at   timestamp with time zone,
    deleted_at   timestamp with time zone
) USING tde_heap;

ALTER TABLE public.patient OWNER TO postgres;

CREATE TABLE public.session (
    id           serial PRIMARY KEY,
    patient_id   integer NOT NULL REFERENCES public.patient(id),
    start_at     timestamp with time zone,
    end_at       timestamp with time zone,
    upload_type  varchar(50) DEFAULT 'stream'::character varying,
    fs           integer,
    final_seq_no integer,
    file_path    varchar(200) DEFAULT ''::character varying NOT NULL,
    status       varchar(50) DEFAULT 'RECORDING'::character varying NOT NULL,
    created_at   timestamp with time zone DEFAULT now() NOT NULL
) USING tde_heap;

ALTER TABLE public.session OWNER TO postgres;

CREATE TABLE public.batch (
    id             serial PRIMARY KEY,
    session_id     integer NOT NULL REFERENCES public.session(id),
    batch_duration integer NOT NULL,
    created_at     timestamp with time zone
) USING tde_heap;

ALTER TABLE public.batch OWNER TO postgres;

CREATE INDEX ix_batch_session_id
    ON public.batch (session_id);

CREATE TABLE public.signal (
    id          serial PRIMARY KEY,
    session_id  integer NOT NULL
        CONSTRAINT fk_signal_session REFERENCES public.session(id),
    seq_no      integer NOT NULL,
    start_at    timestamp with time zone,
    end_at      timestamp with time zone,
    duration    integer NOT NULL,
    file_path   text,
    hash        text,
    status      varchar(50) DEFAULT 'WAITING'::character varying,
    send_at     timestamp with time zone,
    received_at timestamp with time zone,
    created_at  timestamp with time zone DEFAULT now() NOT NULL,
    CONSTRAINT uq_signal_session_seq UNIQUE (session_id, seq_no)
) USING tde_heap;

ALTER TABLE public.signal OWNER TO postgres;

CREATE INDEX ix_signal_seq
    ON public.signal (seq_no);

CREATE INDEX ix_signal_session_seq
    ON public.signal (session_id, seq_no);

CREATE TABLE public.batch_signal (
    signal_id  integer NOT NULL REFERENCES public.signal(id),
    batch_id   integer NOT NULL REFERENCES public.batch(id),
    seq_no     integer NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL,
    PRIMARY KEY (signal_id, batch_id),
    CONSTRAINT uq_batch_signal_batch_seq UNIQUE (batch_id, seq_no)
) USING tde_heap;

ALTER TABLE public.batch_signal OWNER TO postgres;

CREATE INDEX ix_batch_signal_batch_seq
    ON public.batch_signal (batch_id, seq_no);

CREATE TABLE public.preprocessing (
    id                  integer PRIMARY KEY REFERENCES public.batch(id),
    processing_duration double precision,
    measured_at         timestamp with time zone,
    hash                text DEFAULT ''::text NOT NULL,
    file_path           text DEFAULT ''::text NOT NULL,
    status              varchar(50) DEFAULT 'WAITING'::character varying,
    created_at          timestamp with time zone DEFAULT now() NOT NULL
) USING tde_heap;

ALTER TABLE public.preprocessing OWNER TO postgres;

CREATE TABLE public.model (
    id             serial PRIMARY KEY,
    model_name     varchar(100),
    model_version  varchar(10),
    system_name    varchar(100),
    system_version varchar(10),
    indication     varchar(100),
    description    varchar(500),
    limitation     varchar(500),
    created_at     timestamp with time zone DEFAULT now() NOT NULL
) USING tde_heap;

ALTER TABLE public.model OWNER TO postgres;

CREATE TABLE public.feature (
    id         integer PRIMARY KEY REFERENCES public.batch(id),
    features   jsonb NOT NULL,
    status     varchar(50) DEFAULT 'QUEUED'::character varying NOT NULL,
    created_at timestamp with time zone DEFAULT now() NOT NULL
) USING tde_heap;

ALTER TABLE public.feature OWNER TO postgres;

CREATE TABLE public.predict_result (
    id                  serial PRIMARY KEY,
    session_id          integer NOT NULL REFERENCES public.session(id),
    model_id            integer NOT NULL REFERENCES public.model(id),
    score               double precision,
    processing_duration double precision,
    status              varchar(50),
    measured_at         timestamp with time zone,
    created_at          timestamp with time zone DEFAULT now() NOT NULL
) USING tde_heap;

ALTER TABLE public.predict_result OWNER TO postgres;

CREATE TABLE public.predict_feature (
    predict_result_id integer NOT NULL REFERENCES public.predict_result(id),
    feature_id        integer NOT NULL REFERENCES public.feature(id),
    feature_seq_no    integer NOT NULL,
    created_at        timestamp with time zone DEFAULT now() NOT NULL,
    PRIMARY KEY (predict_result_id, feature_id)
) USING tde_heap;

ALTER TABLE public.predict_feature OWNER TO postgres;

CREATE TABLE public.alert (
    id           serial PRIMARY KEY,
    doctor_id    integer NOT NULL REFERENCES public.doctor(id),
    patient_id   integer NOT NULL REFERENCES public.patient(id),
    alert_type   varchar(50) NOT NULL,
    alert_level  varchar(50),
    title        varchar(50),
    message      varchar(200) NOT NULL,
    triggered_at timestamp with time zone,
    read_at      timestamp with time zone,
    status       varchar(50) DEFAULT 'CREATED'::character varying NOT NULL,
    created_at   timestamp with time zone DEFAULT now() NOT NULL,
    deleted_at   timestamp with time zone
) USING tde_heap;

ALTER TABLE public.alert OWNER TO postgres;

CREATE TABLE public.seizure_diary (
    id           serial PRIMARY KEY,
    patient_id   integer NOT NULL REFERENCES public.patient(id),
    content      varchar(1000),
    start_at     timestamp with time zone NOT NULL,
    duration_sec integer NOT NULL,
    category     varchar(50) NOT NULL,
    type         varchar(50) NOT NULL,
    intensity    varchar(50) NOT NULL,
    trigger      varchar(150),
    note         varchar(1000),
    location     varchar(200),
    is_warning   boolean NOT NULL,
    created_at   timestamp with time zone DEFAULT now() NOT NULL,
    deleted_at   timestamp with time zone
) USING tde_heap;

ALTER TABLE public.seizure_diary OWNER TO postgres;

CREATE INDEX ix_seizure_diary_patient_id
    ON public.seizure_diary (patient_id);

CREATE TABLE public.medication_diary (
    id            serial PRIMARY KEY,
    patient_id    integer NOT NULL REFERENCES public.patient(id),
    medicine_name varchar(100) NOT NULL,
    dosage        integer,
    taken_at      timestamp with time zone NOT NULL,
    unit          varchar(10),
    note          text,
    created_at    timestamp with time zone DEFAULT now() NOT NULL,
    updated_at    timestamp with time zone,
    deleted_at    timestamp with time zone
) USING tde_heap;

ALTER TABLE public.medication_diary OWNER TO postgres;

CREATE TABLE public.hrv_bookmark (
    id         serial PRIMARY KEY,
    doctor_id  integer NOT NULL REFERENCES public.doctor(id),
    session_id integer NOT NULL REFERENCES public.session(id),
    start_at   timestamp with time zone NOT NULL,
    end_at     timestamp with time zone NOT NULL,
    note       varchar(1000),
    hrv_metric varchar(50),
    created_at timestamp with time zone DEFAULT now() NOT NULL
) USING tde_heap;

ALTER TABLE public.hrv_bookmark OWNER TO postgres;

CREATE TABLE public.emergency_contact (
    id           serial PRIMARY KEY,
    patient_id   integer NOT NULL REFERENCES public.patient(id),
    phone_number varchar(20),
    relationship varchar(50),
    contact_name varchar(100),
    created_at   timestamp with time zone DEFAULT now() NOT NULL,
    updated_at   timestamp with time zone,
    deleted_at   timestamp with time zone
) USING tde_heap;

ALTER TABLE public.emergency_contact OWNER TO postgres;

CREATE INDEX ix_emergency_contact_patient_id
    ON public.emergency_contact (patient_id);

CREATE TABLE public.sms_message (
    id                   serial PRIMARY KEY,
    patient_id            integer NOT NULL REFERENCES public.patient(id),
    emergency_contact_id  integer REFERENCES public.emergency_contact(id),
    to_number             varchar(20) NOT NULL,
    message               text NOT NULL,
    alert_page_url        text NOT NULL,
    latitude              double precision NOT NULL,
    longitude             double precision NOT NULL,
    occurred_at           timestamp with time zone NOT NULL,
    status                varchar(50) DEFAULT 'QUEUED'::character varying NOT NULL,
    provider              varchar(50) DEFAULT 'solapi'::character varying NOT NULL,
    task_id               varchar(155),
    provider_response     text,
    error_message         text,
    sent_at               timestamp with time zone,
    created_at            timestamp with time zone DEFAULT now() NOT NULL,
    updated_at            timestamp with time zone
) USING tde_heap;

ALTER TABLE public.sms_message OWNER TO postgres;

CREATE INDEX ix_sms_message_patient_id
    ON public.sms_message (patient_id);

CREATE INDEX ix_sms_message_emergency_contact_id
    ON public.sms_message (emergency_contact_id);

CREATE INDEX ix_sms_message_status
    ON public.sms_message (status);

CREATE TABLE public.enum_code_group (
    group_code varchar(50) PRIMARY KEY,
    group_name varchar(100) NOT NULL,
    is_use     boolean DEFAULT true NOT NULL
) USING tde_heap;

ALTER TABLE public.enum_code_group OWNER TO postgres;

CREATE TABLE public.enum_code_detail (
    group_code        varchar(50) NOT NULL REFERENCES public.enum_code_group(group_code),
    group_code_detail varchar(50) NOT NULL,
    code_name         varchar(100) NOT NULL,
    PRIMARY KEY (group_code, group_code_detail)
) USING tde_heap;

ALTER TABLE public.enum_code_detail OWNER TO postgres;

CREATE TABLE public.config (
    id                       serial PRIMARY KEY,
    model_id                 integer NOT NULL REFERENCES public.model(id),
    redis_signals_max_count  integer,
    redis_features_max_count integer,
    soft_time_limit_sec      integer NOT NULL,
    created_at               timestamp with time zone
) USING tde_heap;

ALTER TABLE public.config OWNER TO postgres;

COMMIT;

INSERT INTO enum_code_group (group_code, group_name, is_use) VALUES
('FEATURE_STATUS', '피처 상태', TRUE),
('PREPROCESSING_STATUS', '전처리 상태', TRUE),
('SIGNAL_STATUS', '신호 상태', TRUE),
('SESSION_STATUS', '세션 상태', TRUE),
('RECORD_UPLOAD_TYPE', '업로드 타입', TRUE),
('MEDICATION_UNIT', '투약 단위', TRUE),
('ALERT_LEVEL', '알림 레벨', TRUE),
('ALERT_STATUS', '알림 상태', TRUE),
('SMS_STATUS', 'SMS status', TRUE),
('SEIZURE_CATEGORY', '발작 카테고리', TRUE),
('SEIZURE_INTENSITY', '발작 강도', TRUE);

INSERT INTO enum_code_detail (group_code, group_code_detail, code_name) VALUES
('FEATURE_STATUS', 'QUEUED', '처리 대기'),
('FEATURE_STATUS', 'DONE', '처리 완료'),
('FEATURE_STATUS', 'DROPPED', '처리 제외'),

('PREPROCESSING_STATUS', 'WAITING', '전처리 대기'),
('PREPROCESSING_STATUS', 'DONE', '전처리 완료'),
('PREPROCESSING_STATUS', 'POOR', '전처리 품질 불량'),

('ALERT_LEVEL', 'INFO', '정보'),
('ALERT_LEVEL', 'WARNING', '경고'),
('ALERT_LEVEL', 'CRITICAL', '위험'),

('ALERT_STATUS', 'CREATED', '생성됨'),
('ALERT_STATUS', 'READ', '읽음'),
('ALERT_STATUS', 'DELETED', '삭제됨'),

('SMS_STATUS', 'QUEUED', 'Queued'),
('SMS_STATUS', 'SENT', 'Sent'),
('SMS_STATUS', 'FAILED', 'Failed'),

('SEIZURE_CATEGORY', 'CONVULSIVE', '경련성'),
('SEIZURE_CATEGORY', 'NON_CONVULSIVE', '비경련성'),
('SEIZURE_CATEGORY', 'UNKNOWN', '알 수 없음'),

('SEIZURE_INTENSITY', 'MILD', '경미'),
('SEIZURE_INTENSITY', 'MODERATE', '중등도'),
('SEIZURE_INTENSITY', 'SEVERE', '심각'),
('SEIZURE_INTENSITY', 'UNCERTAIN', '불확실'),

('SIGNAL_STATUS', 'WAITING', '수신 대기'),
('SIGNAL_STATUS', 'QUEUED', '처리 큐 등록'),
('SIGNAL_STATUS', 'DONE', '처리 완료'),
('SIGNAL_STATUS', 'DELAYED', '지연'),
('SIGNAL_STATUS', 'UNRELIABLE', '신뢰 불가'),
('SIGNAL_STATUS', 'LOST', '신호 유실'),
('SIGNAL_STATUS', 'DROPPED', '신호 제외'),
('SIGNAL_STATUS', 'BUFFERED', '버퍼 대기'),
('SIGNAL_STATUS', 'POOR', '신호 품질 불량'),

('MEDICATION_UNIT', 'mg', '밀리그램'),
('MEDICATION_UNIT', 'ml', '밀리리터'),
('MEDICATION_UNIT', 'g', '그램'),

('SESSION_STATUS', 'RECORDING', '녹화 중'),
('SESSION_STATUS', 'COMPLETING', '완료 처리 중'),
('SESSION_STATUS', 'COMPLETED', '녹화 완료'),
('SESSION_STATUS', 'COMPLETED_WITH_GAP', '갭 포함 완료'),
('SESSION_STATUS', 'TIMEOUT', '녹화 실패'),
('SESSION_STATUS', 'TERMINATED_BY_TIMEOUT', '타임아웃 종료'),
('SESSION_STATUS', 'COMPLETED_WITH_TIMEOUT', '타임아웃 완료'),
('SESSION_STATUS', 'TIMEOUT_PROCESSING', '타임아웃 처리 중'),
('SESSION_STATUS', 'COMPLETING_WITH_TIMEOUT', '완료 처리 중 (타임아웃)'),

('RECORD_UPLOAD_TYPE', 'STREAM', '스트리밍'),
('RECORD_UPLOAD_TYPE', 'CHUNK', '청크');

-- stored procedure
CREATE OR REPLACE PROCEDURE create_window_result(
    p_session_id      INT,
    p_newest_batch_id INT,
    p_window_size     INT DEFAULT 12
)
LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO preprocessing (id, status, hash, file_path, created_at)
    VALUES (p_newest_batch_id, 'WAITING', '', '', NOW());

    INSERT INTO batch_signal (signal_id, batch_id, seq_no, created_at)
    SELECT s.id, p_newest_batch_id, s.seq_no, NOW()
    FROM (
        SELECT id, seq_no
        FROM signal
        WHERE session_id = p_session_id
            AND status = 'QUEUED'
        ORDER BY seq_no DESC
        LIMIT p_window_size
    ) s;
END;
$$;
