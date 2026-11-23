"""Audit logging and generic record versioning helpers."""
from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import inspect as sa_inspect
from sqlalchemy.orm import Session

from app.core.db import utcnow
from app.models import AuditLog, RecordVersion

SENSITIVE_KEYS = {"password", "password_hash", "mfa_secret_enc", "api_key", "api_key_enc", "token", "otp", "code", "ocr_text_enc", "payout_details_enc"}


def _jsonable(v: Any) -> Any:
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, (list, tuple)):
        return [_jsonable(x) for x in v]
    if isinstance(v, dict):
        return {k: _jsonable(x) for k, x in v.items()}
    return v


def scrub(data: dict | None) -> dict | None:
    if data is None:
        return None
    return {k: ("[redacted]" if k in SENSITIVE_KEYS else _jsonable(v)) for k, v in data.items()}


def audit(
    db: Session,
    action: str,
    *,
    actor_id: int | None = None,
    entity: str | None = None,
    entity_id: Any = None,
    data: dict | None = None,
    ip: str | None = None,
    request_id: str | None = None,
) -> None:
    db.add(
        AuditLog(
            at=utcnow(),
            actor_id=actor_id,
            action=action,
            entity=entity,
            entity_id=str(entity_id) if entity_id is not None else None,
            data=scrub(data),
            ip=ip,
            request_id=request_id,
        )
    )


def snapshot(obj: Any) -> dict:
    mapper = sa_inspect(obj).mapper
    return {c.key: _jsonable(getattr(obj, c.key)) for c in mapper.column_attrs}


def diff(before: dict | None, after: dict) -> dict:
    before = before or {}
    skip = {"updated_at", "created_at", "version"}
    return {
        k: {"from": before.get(k), "to": v}
        for k, v in after.items()
        if k not in skip and before.get(k) != v
    }


def record_version(
    db: Session, obj: Any, action: str, *, actor_id: int | None, before: dict | None = None, reason: str | None = None
) -> None:
    after = snapshot(obj)
    entity = obj.__tablename__
    db.add(
        RecordVersion(
            entity=entity,
            entity_id=str(after.get("id") or after.get("code") or after.get("key")),
            version=int(after.get("version") or 1),
            action=action,
            snapshot=scrub(after),
            diff=scrub(diff(before, after)) if before is not None else None,
            reason=reason,
            actor_id=actor_id,
            at=utcnow(),
        )
    )
