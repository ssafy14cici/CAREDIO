-- Patient profile auto-sync support.
-- New Keycloak patient accounts are represented as unassigned patients.

ALTER TABLE patient
    ALTER COLUMN doctor_id DROP NOT NULL;

CREATE UNIQUE INDEX IF NOT EXISTS uq_patient_keycloak_id
    ON patient (keycloak_id);
