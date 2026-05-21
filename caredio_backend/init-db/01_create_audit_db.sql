-- audit_db가 없으면 생성
SELECT 'CREATE DATABASE audit_db OWNER oceansbio'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'audit_db')\gexec
