#!/bin/sh
set -eu

: "${AUDIT_DB_NAME:?AUDIT_DB_NAME is required}"
: "${AUDIT_DB_USER:?AUDIT_DB_USER is required}"
: "${AUDIT_DB_PASSWORD:?AUDIT_DB_PASSWORD is required}"

psql -v ON_ERROR_STOP=1 \
  --username "$POSTGRES_USER" \
  --dbname "$AUDIT_DB_NAME" \
  -v audit_db="$AUDIT_DB_NAME" \
  -v audit_user="$AUDIT_DB_USER" \
  -v audit_password="$AUDIT_DB_PASSWORD" <<'SQL'
SELECT format('CREATE USER %I WITH PASSWORD %L', :'audit_user', :'audit_password')
WHERE NOT EXISTS (
    SELECT FROM pg_catalog.pg_roles
    WHERE rolname = :'audit_user'
)
\gexec

GRANT CONNECT ON DATABASE :"audit_db" TO :"audit_user";
GRANT USAGE ON SCHEMA public TO :"audit_user";

REVOKE ALL ON ALL TABLES IN SCHEMA public FROM :"audit_user";
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM :"audit_user";

GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA public TO :"audit_user";
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO :"audit_user";

ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT SELECT, INSERT ON TABLES TO :"audit_user";

ALTER DEFAULT PRIVILEGES IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO :"audit_user";
SQL
