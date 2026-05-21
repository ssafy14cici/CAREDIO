ALTER TABLE public.emergency_contact
    ADD COLUMN IF NOT EXISTS updated_at timestamp with time zone,
    ADD COLUMN IF NOT EXISTS deleted_at timestamp with time zone;

CREATE INDEX IF NOT EXISTS ix_emergency_contact_patient_id
    ON public.emergency_contact (patient_id);
