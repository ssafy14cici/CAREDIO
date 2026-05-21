CREATE UNIQUE INDEX IF NOT EXISTS uq_doctor_keycloak_id
ON public.doctor (keycloak_id);
