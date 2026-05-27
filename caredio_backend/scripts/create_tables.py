"""
테이블 생성 및 확인 스크립트.
프로젝트 루트에서 실행:
  python scripts/create_tables.py                  # 신규 부트스트랩 (Base.metadata.create_all)
  python scripts/create_tables.py --migrate        # 컬럼명 일회성 마이그레이션
  python scripts/create_tables.py --migrate-window # signal/batch_signal 슬라이딩 윈도우 전환
"""
import sys
from sqlalchemy import inspect, text

sys.path.insert(0, ".")

from packages.core.config import settings
from packages.db.session import engine, audit_engine
import packages.db.base  # 모든 모델을 각자 Base/AuditBase.metadata 에 등록

from packages.db.base import Base, AuditBase


def create_tables():
    print(f"APP_DB:   {settings.DATABASE_URL}")
    print(f"AUDIT_DB: {settings.AUDIT_URL}\n")

    Base.metadata.create_all(engine)
    print("APP_DB 테이블 생성 완료.")

    AuditBase.metadata.create_all(audit_engine)
    print("AUDIT_DB 테이블 생성 완료.\n")


def migrate_columns():
    """컬럼명 변경 마이그레이션 (이미 생성된 테이블 대상)."""
    statements = [
        # signal: preprocessing_id → batch_id (FK 대상도 batch로 변경)
        "ALTER TABLE signal DROP CONSTRAINT IF EXISTS signal_preprocessing_id_fkey;",
        "ALTER TABLE signal RENAME COLUMN preprocessing_id TO batch_id;",
        "ALTER TABLE signal ADD CONSTRAINT signal_batch_id_fkey FOREIGN KEY (batch_id) REFERENCES batch(id);",

        # predict_feature: feature_rd → feature_id
        "ALTER TABLE predict_feature DROP CONSTRAINT IF EXISTS predict_feature_feature_rd_fkey;",
        "ALTER TABLE predict_feature RENAME COLUMN feature_rd TO feature_id;",
        "ALTER TABLE predict_feature ADD CONSTRAINT predict_feature_feature_id_fkey FOREIGN KEY (feature_id) REFERENCES feature(id);",
    ]

    with engine.begin() as conn:
        for sql in statements:
            print(f"  실행: {sql}")
            conn.execute(text(sql))

    print("마이그레이션 완료.\n")


def migrate_seizure_diary():
    """seizure_diary 테이블에 deleted_at 컬럼 및 patient_id 인덱스 추가."""
    statements = [
        "ALTER TABLE seizure_diary ADD COLUMN IF NOT EXISTS deleted_at TIMESTAMPTZ;",
        "CREATE INDEX IF NOT EXISTS ix_seizure_diary_patient_id ON seizure_diary(patient_id);",
    ]
    with engine.begin() as conn:
        for sql in statements:
            print(f"  실행: {sql}")
            conn.execute(text(sql))
    print("seizure_diary 마이그레이션 완료.\n")


def migrate_sliding_window():
    """슬라이딩 윈도우 도입에 따른 signal ↔ batch 관계 재편.

    - signal.batch_id 컬럼 + ix_signal_batch_seq 인덱스 제거
    - ix_signal_seq 인덱스 신설
    - batch_signal junction 테이블 + ix_batch_signal_batch_seq 인덱스 생성

    ⚠️ 기존 signal.batch_id 데이터를 batch_signal 로 옮기는 데이터 마이그레이션은
       이 함수에 포함돼 있지 않다. 운영 데이터가 있다면 DROP 전에 별도 백필이 필요하다.
    """
    statements = [
        # signal: batch_id 제거 (FK / 인덱스 / 컬럼)
        "ALTER TABLE signal DROP CONSTRAINT IF EXISTS signal_batch_id_fkey;",
        "DROP INDEX IF EXISTS ix_signal_batch_seq;",
        "ALTER TABLE signal DROP COLUMN IF EXISTS batch_id;",
        "CREATE INDEX IF NOT EXISTS ix_signal_seq ON signal(seq_no);",

        # batch_signal junction
        """
        CREATE TABLE IF NOT EXISTS batch_signal (
            signal_id  INTEGER     NOT NULL REFERENCES signal(id),
            batch_id   INTEGER     NOT NULL REFERENCES batch(id),
            seq_no     INTEGER     NOT NULL,
            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
            PRIMARY KEY (signal_id, batch_id)
        );
        """,
        "CREATE INDEX IF NOT EXISTS ix_batch_signal_batch_seq ON batch_signal(batch_id, seq_no);",
    ]

    with engine.begin() as conn:
        for sql in statements:
            print(f"  실행: {sql.strip()}")
            conn.execute(text(sql))

    print("슬라이딩 윈도우 마이그레이션 완료.\n")


def show_tables():
    for label, eng in (("APP_DB", engine), ("AUDIT_DB", audit_engine)):
        inspector = inspect(eng)
        tables = inspector.get_table_names()
        print(f"[{label}] 테이블 목록 ({len(tables)}개):")
        for table in sorted(tables):
            cols = [c["name"] for c in inspector.get_columns(table)]
            print(f"  {table}: {', '.join(cols)}")
        print()


def migrate_signal_session_id():
    """signal.session_id 컬럼 신설 + (session_id, seq_no) 인덱스.

    seq_no 연속성 검증을 batch_signal junction 의존에서 분리해 즉시 가능하게 한다.
     기존 signal 행에는 session_id 가 없으므로 dev 데이터를 비운 뒤 NOT NULL 적용.
    """
    statements = [
        "DELETE FROM batch_signal;",
        "DELETE FROM signal;",
        "ALTER TABLE signal ADD COLUMN IF NOT EXISTS session_id INTEGER;",
        "ALTER TABLE signal ALTER COLUMN session_id SET NOT NULL;",
        """
        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint WHERE conname = 'signal_session_id_fkey'
            ) THEN
                ALTER TABLE signal
                    ADD CONSTRAINT signal_session_id_fkey
                    FOREIGN KEY (session_id) REFERENCES session(id);
            END IF;
        END $$;
        """,
        "DROP INDEX IF EXISTS ix_signal_seq;",
        "CREATE INDEX IF NOT EXISTS ix_signal_session_seq ON signal(session_id, seq_no);",
    ]
    with engine.begin() as conn:
        for sql in statements:
            print(f"  실행: {sql.strip()}")
            conn.execute(text(sql))
    print("signal.session_id 마이그레이션 완료.\n")


def migrate_enum_to_varchar():
    """모든 status 류 PG ENUM 컬럼을 VARCHAR(50) 으로 변환하고
    더 이상 참조되지 않는 enum 타입을 제거한다.

    gender_enum 은 정책상 유지(스펙 외).
    """
    columns = [
        # (table, column, old_enum_type_name)
        ("alert", "alert_level", "alert_level"),
        ("alert", "status", "alert_status"),
        ("feature", "status", "feature_status"),
        ("medication_diary", "unit", "medication_unit"),
        ("predict_result", "status", "predict_result_status"),
        ("preprocessing", "status", "preprocessing_status"),
        ("seizure_diary", "category", "seizure_category"),
        ("seizure_diary", "intensity", "seizure_intensity"),
        ("session", "status", "session_status"),
        ("signal", "status", "signal_status"),
    ]
    with engine.begin() as conn:
        for table, column, _ in columns:
            sql = f"ALTER TABLE {table} ALTER COLUMN {column} TYPE VARCHAR(50) USING {column}::text"
            print(f"  실행: {sql}")
            conn.execute(text(sql))
        for _, _, enum_type in columns:
            sql = f"DROP TYPE IF EXISTS {enum_type}"
            print(f"  실행: {sql}")
            conn.execute(text(sql))
    print(f"PG ENUM → VARCHAR(50) 마이그레이션 완료 ({len(columns)}개 컬럼).\n")


def seed_enum_codes():
    """enum_code_group / enum_code_detail 시드 (멱등).

    스펙 + 누락 보강:
      - SESSION_STATUS 에 TIMEOUT_PROCESSING, FAILED 추가
    """
    groups = [
        ("FEATURE_STATUS", "피처 상태"),
        ("PREPROCESSING_STATUS", "전처리 상태"),
        ("ALERT_LEVEL", "알림 레벨"),
        ("ALERT_STATUS", "알림 상태"),
        ("SEIZURE_CATEGORY", "발작 카테고리"),
        ("SEIZURE_INTENSITY", "발작 강도"),
        ("SIGNAL_STATUS", "신호 상태"),
        ("MEDICATION_UNIT", "투약 단위"),
        ("SESSION_STATUS", "세션 상태"),
        ("RECORD_UPLOAD_TYPE", "업로드 타입"),
        ("SMS_STATUS", "SMS status"),
    ]
    details = [
        ("FEATURE_STATUS", "QUEUED", "처리 대기"),
        ("FEATURE_STATUS", "DONE", "처리 완료"),
        ("FEATURE_STATUS", "DROPPED", "처리 제외"),
        ("PREPROCESSING_STATUS", "WAITING", "전처리 대기"),
        ("PREPROCESSING_STATUS", "DONE", "전처리 완료"),
        ("PREPROCESSING_STATUS", "POOR", "전처리 품질 불량"),
        ("ALERT_LEVEL", "INFO", "정보"),
        ("ALERT_LEVEL", "WARNING", "경고"),
        ("ALERT_LEVEL", "CRITICAL", "위험"),
        ("ALERT_STATUS", "CREATED", "생성됨"),
        ("ALERT_STATUS", "READ", "읽음"),
        ("ALERT_STATUS", "DELETED", "삭제됨"),
        ("SEIZURE_CATEGORY", "CONVULSIVE", "경련성"),
        ("SEIZURE_CATEGORY", "NON_CONVULSIVE", "비경련성"),
        ("SEIZURE_CATEGORY", "UNKNOWN", "알 수 없음"),
        ("SEIZURE_INTENSITY", "MILD", "경미"),
        ("SEIZURE_INTENSITY", "MODERATE", "중등도"),
        ("SEIZURE_INTENSITY", "SEVERE", "심각"),
        ("SEIZURE_INTENSITY", "UNCERTAIN", "불확실"),
        ("SIGNAL_STATUS", "WAITING", "수신 대기"),
        ("SIGNAL_STATUS", "QUEUED", "처리 큐 등록"),
        ("SIGNAL_STATUS", "DONE", "처리 완료"),
        ("SIGNAL_STATUS", "DELAYED", "지연"),
        ("SIGNAL_STATUS", "UNRELIABLE", "신뢰 불가"),
        ("SIGNAL_STATUS", "LOST", "신호 유실"),
        ("SIGNAL_STATUS", "DROPPED", "신호 제외"),
        ("SIGNAL_STATUS", "BUFFERED", "버퍼 대기"),
        ("MEDICATION_UNIT", "mg", "밀리그램"),
        ("MEDICATION_UNIT", "ml", "밀리리터"),
        ("MEDICATION_UNIT", "g", "그램"),
        ("SESSION_STATUS", "RECORDING", "녹화 중"),
        ("SESSION_STATUS", "TIMEOUT", "녹화 실패"),
        ("SESSION_STATUS", "TIMEOUT_PROCESSING", "타임아웃 처리 중"),
        ("SESSION_STATUS", "COMPLETING", "완료 처리 중"),
        ("SESSION_STATUS", "COMPLETED", "녹화 완료"),
        ("SESSION_STATUS", "COMPLETED_WITH_GAP", "갭 포함 완료"),
        ("SESSION_STATUS", "COMPLETED_WITH_TIMEOUT", "타임아웃 완료"),
        ("SESSION_STATUS", "TERMINATED_BY_TIMEOUT", "타임아웃 종료"),
        ("SESSION_STATUS", "FAILED", "처리 실패"),
        ("RECORD_UPLOAD_TYPE", "STREAM", "스트리밍"),
        ("RECORD_UPLOAD_TYPE", "CHUNK", "청크"),
        ("SMS_STATUS", "QUEUED", "Queued"),
        ("SMS_STATUS", "SENT", "Sent"),
        ("SMS_STATUS", "FAILED", "Failed"),
    ]
    with engine.begin() as conn:
        for code, name in groups:
            conn.execute(
                text(
                    "INSERT INTO enum_code_group (group_code, group_name, is_use) "
                    "VALUES (:c, :n, TRUE) ON CONFLICT (group_code) DO UPDATE "
                    "SET group_name = EXCLUDED.group_name"
                ),
                {"c": code, "n": name},
            )
        for code, detail, name in details:
            conn.execute(
                text(
                    "INSERT INTO enum_code_detail (group_code, group_code_detail, code_name) "
                    "VALUES (:c, :d, :n) ON CONFLICT (group_code, group_code_detail) "
                    "DO UPDATE SET code_name = EXCLUDED.code_name"
                ),
                {"c": code, "d": detail, "n": name},
            )
    print(f"enum_code_group {len(groups)}건, enum_code_detail {len(details)}건 시드 완료.\n")


def migrate_session_status_timeout():
    """session_status enum 에 timeout 흐름 값 3개 추가.

    추가:
      - TIMEOUT
      - TIMEOUT_PROCESSING
      - COMPLETED_WITH_TIMEOUT

    ALTER TYPE ADD VALUE 는 동일 트랜잭션 내에서 그 값을 사용할 수 없는 제약이 있어
    AUTOCOMMIT 으로 각 문장을 개별 실행한다 (IF NOT EXISTS 로 idempotent).
    """
    new_values = ("TIMEOUT", "TIMEOUT_PROCESSING", "COMPLETED_WITH_TIMEOUT")
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
        for value in new_values:
            sql = f"ALTER TYPE session_status ADD VALUE IF NOT EXISTS '{value}'"
            print(f"  실행: {sql}")
            conn.execute(text(sql))
    print("session_status enum 확장 완료.\n")


if __name__ == "__main__":
    if "--migrate" in sys.argv:
        migrate_columns()
    elif "--migrate-window" in sys.argv:
        migrate_sliding_window()
    elif "--migrate-seizure-diary" in sys.argv:
        migrate_seizure_diary()
    elif "--migrate-signal-session" in sys.argv:
        migrate_signal_session_id()
    elif "--migrate-session-status-timeout" in sys.argv:
        migrate_session_status_timeout()
    elif "--migrate-enum-to-varchar" in sys.argv:
        migrate_enum_to_varchar()
    elif "--seed-enum-codes" in sys.argv:
        seed_enum_codes()
    else:
        create_tables()
    show_tables()
