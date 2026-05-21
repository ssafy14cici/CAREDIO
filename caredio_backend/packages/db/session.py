from datetime import datetime

from sqlalchemy import create_engine, event, inspect
from sqlalchemy.orm import declarative_base, sessionmaker, Session

from ..core.config import settings

_POSTGRES_ENGINE_KWARGS = {
    "client_encoding": "utf8",
}

# APP_DB
engine = create_engine(
    settings.DATABASE_URL,
    pool_size=20,
    max_overflow=20,
    **_POSTGRES_ENGINE_KWARGS,
)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# AUDIT_DB
audit_engine = create_engine(
    settings.AUDIT_URL,
    pool_size=10,
    max_overflow=10,
    **_POSTGRES_ENGINE_KWARGS,
)
AuditSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=audit_engine)
AuditBase = declarative_base()


def _assert_aware_datetimes(session: Session, flush_context, instances) -> None:
    for obj in session.new.union(session.dirty):
        state = inspect(obj)
        for attr in state.mapper.column_attrs:
            value = getattr(obj, attr.key, None)
            if isinstance(value, datetime) and (value.tzinfo is None or value.utcoffset() is None):
                raise ValueError(f"Naive datetime is not allowed: {obj.__class__.__name__}.{attr.key}")


event.listen(SessionLocal, "before_flush", _assert_aware_datetimes)
event.listen(AuditSessionLocal, "before_flush", _assert_aware_datetimes)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_audit_db():
    db = AuditSessionLocal()
    try:
        yield db
    finally:
        db.close()
