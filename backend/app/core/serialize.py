"""Serialise ORM rows to JSON-safe dicts, never leaking secrets."""
from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlalchemy import inspect as sa_inspect

NEVER_EXPOSE = {"password_hash", "mfa_secret_enc", "api_key_enc", "ocr_text_enc", "payout_details_enc", "token_hash", "code_hash"}


def to_dict(obj: Any, *, exclude: set[str] | None = None, include: set[str] | None = None) -> dict:
    if obj is None:
        return None  # type: ignore[return-value]
    out = {}
    for attr in sa_inspect(obj).mapper.column_attrs:
        k = attr.key
        if k in NEVER_EXPOSE or (exclude and k in exclude) or (include and k not in include):
            continue
        v = getattr(obj, k)
        if isinstance(v, (datetime, date)):
            v = v.isoformat()
        out[k] = v
    return out
