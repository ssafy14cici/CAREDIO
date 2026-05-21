CREATE TABLE IF NOT EXISTS public.sms_message (
    id                   serial PRIMARY KEY,
    patient_id            integer NOT NULL REFERENCES public.patient(id),
    emergency_contact_id  integer REFERENCES public.emergency_contact(id),
    to_number             varchar(20) NOT NULL,
    message               text NOT NULL,
    alert_page_url        text NOT NULL,
    latitude              double precision NOT NULL,
    longitude             double precision NOT NULL,
    occurred_at           timestamp with time zone NOT NULL,
    status                varchar(50) DEFAULT 'QUEUED' NOT NULL,
    provider              varchar(50) DEFAULT 'solapi' NOT NULL,
    task_id               varchar(155),
    provider_response     text,
    error_message         text,
    sent_at               timestamp with time zone,
    created_at            timestamp with time zone DEFAULT now() NOT NULL,
    updated_at            timestamp with time zone
);

CREATE INDEX IF NOT EXISTS ix_sms_message_patient_id
    ON public.sms_message (patient_id);

CREATE INDEX IF NOT EXISTS ix_sms_message_emergency_contact_id
    ON public.sms_message (emergency_contact_id);

CREATE INDEX IF NOT EXISTS ix_sms_message_status
    ON public.sms_message (status);

INSERT INTO public.enum_code_group (group_code, group_name, is_use)
VALUES ('SMS_STATUS', 'SMS status', TRUE)
ON CONFLICT (group_code) DO UPDATE
SET group_name = EXCLUDED.group_name,
    is_use = EXCLUDED.is_use;

INSERT INTO public.enum_code_detail (group_code, group_code_detail, code_name)
VALUES
    ('SMS_STATUS', 'QUEUED', 'Queued'),
    ('SMS_STATUS', 'SENT', 'Sent'),
    ('SMS_STATUS', 'FAILED', 'Failed')
ON CONFLICT (group_code, group_code_detail) DO UPDATE
SET code_name = EXCLUDED.code_name;
