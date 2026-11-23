from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.errors import AppError
from app.services import billing

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


@router.post("/razorpay")
async def razorpay_webhook(request: Request, db: Session = Depends(get_db)):
    """Razorpay webhook. Verified with HMAC-SHA256 (X-Razorpay-Signature) and de-duplicated by X-Razorpay-Event-Id."""
    body = await request.body()
    if len(body) > 1_000_000:
        raise AppError("Payload too large.", status_code=413)
    try:
        payload = json.loads(body)
    except json.JSONDecodeError as exc:
        raise AppError("Invalid JSON.") from exc
    try:
        res = billing.process_webhook(db, body, request.headers.get("x-razorpay-signature"), request.headers.get("x-razorpay-event-id"), payload)
    except AppError:
        db.commit()  # keep the record of the rejected event for audit
        raise
    db.commit()
    return res
