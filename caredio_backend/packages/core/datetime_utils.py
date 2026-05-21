from __future__ import annotations

from datetime import datetime, timezone


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def ensure_aware_utc(dt: datetime, *, field_name: str = "datetime") -> datetime:
    """Validate timezone-awareness and normalize to UTC.

    Raises:
        ValueError: when a naive datetime (no offset/tzinfo) is provided.
    """
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError(f"{field_name} must include timezone offset")
    return dt.astimezone(timezone.utc)


def utc_isoformat(dt: datetime | None, *, use_z: bool = True) -> str | None:
    if dt is None:
        return None
    normalized = ensure_aware_utc(dt)
    iso = normalized.isoformat()
    if use_z:
        return iso.replace("+00:00", "Z")
    return iso
