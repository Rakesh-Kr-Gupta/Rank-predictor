"""Pricing, GST, coupons, orders, Razorpay payments, webhooks, fulfilment, invoices, refunds,
referrals, commissions and entitlements. All money is integer paise."""
from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
import zlib
from datetime import datetime, timedelta, timezone

import httpx
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import utcnow
from app.core.errors import AppError, Conflict, NotFound, ServiceUnavailable
from app.models import (
    Booking,
    Commission,
    Coupon,
    CouponRedemption,
    CreditLedger,
    Invoice,
    MentorProfile,
    MentorSlot,
    Order,
    Payment,
    Plan,
    Referral,
    Refund,
    SiteSetting,
    Subscription,
    User,
    WebhookEvent,
)

log = logging.getLogger("app.billing")
RAZORPAY_API = "https://api.razorpay.com/v1"

DEFAULT_BUSINESS = {
    "platform_commission_pct": 20.0,  # platform share of mentor session revenue
    "referral_reward_paise": 10000,  # ₹100 credit to referrer when referee's first paid order succeeds
    "referral_referee_discount_pct": 0.0,
    "referral_expiry_days": 90,
    "max_credit_usage_pct": 50.0,  # credits can pay at most this % of an order
    "refund_window_days": 7,
}

FREE_ENTITLEMENTS = {"ai_questions_per_day": 5, "saved_colleges_max": 10, "compare_max": 2, "cutoff_years": 2,
                     "admission_analysis": False, "choice_simulator": False, "document_ai": False, "counselling_tracker": True,
                     "mock_tests": False, "priority_support": False}


def business_settings(db: Session) -> dict:
    row = db.get(SiteSetting, "business")
    return {**DEFAULT_BUSINESS, **(row.value if row else {})}


def razorpay_configured() -> bool:
    return bool(settings.razorpay_key_id and settings.razorpay_key_secret)


# ---------------------------------------------------------------- entitlements ----
def active_subscriptions(db: Session, user: User) -> list[Subscription]:
    now = utcnow()
    conds = [Subscription.user_id == user.id]
    stmt = select(Subscription).where(Subscription.status == "active", (Subscription.ends_at.is_(None)) | (Subscription.ends_at > now))
    subs = list(db.scalars(stmt.where(*conds)))
    if user.org_id:
        subs += list(db.scalars(stmt.where(Subscription.org_id == user.org_id)))
    return subs


def entitlements(db: Session, user: User | None) -> dict:
    ent = dict(FREE_ENTITLEMENTS)
    free = db.scalar(select(Plan).where(Plan.code == "free", Plan.deleted_at.is_(None)))
    if free:
        ent.update(free.entitlements or {})
    ent["plan_codes"] = ["free"]
    ent["tier"] = 0
    if user is None:
        return ent
    for sub in active_subscriptions(db, user):
        plan = db.get(Plan, sub.plan_id)
        if not plan:
            continue
        ent["plan_codes"].append(plan.code)
        ent["tier"] = max(ent["tier"], plan.tier)
        for k, v in (plan.entitlements or {}).items():
            cur = ent.get(k)
            if isinstance(v, bool):
                ent[k] = bool(cur) or v
            elif isinstance(v, (int, float)) and isinstance(cur, (int, float)):
                ent[k] = -1 if (v == -1 or cur == -1) else max(cur, v)  # -1 = unlimited
            else:
                ent[k] = v
    return ent


# ---------------------------------------------------------------- pricing ----
def _gst_split(taxable: int, rate: float, place_of_supply: str | None) -> tuple[int, int, int]:
    tax = round(taxable * rate / 100)
    seller_state = settings.company_state_code
    if seller_state and place_of_supply and place_of_supply == seller_state:
        cgst = tax // 2
        return cgst, tax - cgst, 0
    return 0, 0, tax


def credit_balance(db: Session, user_id: int) -> int:
    now = utcnow()
    return int(db.scalar(select(func.coalesce(func.sum(CreditLedger.amount_paise), 0)).where(
        CreditLedger.user_id == user_id, (CreditLedger.expires_at.is_(None)) | (CreditLedger.expires_at > now) | (CreditLedger.amount_paise < 0))) or 0)


def check_coupon(db: Session, code: str, user: User, plan_code: str | None, subtotal: int) -> tuple[Coupon, int]:
    c = db.scalar(select(Coupon).where(func.upper(Coupon.code) == code.strip().upper(), Coupon.deleted_at.is_(None)))
    now = utcnow()
    if not c or not c.is_active:
        raise AppError("This coupon code is not valid.", code="coupon_invalid")
    if c.valid_from and now < c.valid_from:
        raise AppError("This coupon is not active yet.", code="coupon_not_started")
    if c.valid_until and now > c.valid_until:
        raise AppError("This coupon has expired.", code="coupon_expired")
    if c.max_redemptions is not None and c.redemption_count >= c.max_redemptions:
        raise AppError("This coupon has reached its usage limit.", code="coupon_exhausted")
    if c.plan_codes and plan_code not in c.plan_codes:
        raise AppError("This coupon does not apply to the selected plan.", code="coupon_not_applicable")
    if subtotal < c.min_order_paise:
        raise AppError(f"Minimum order for this coupon is ₹{c.min_order_paise / 100:,.0f}.", code="coupon_min_order")
    used = db.scalar(select(func.count()).select_from(CouponRedemption).where(CouponRedemption.coupon_id == c.id, CouponRedemption.user_id == user.id)) or 0
    if used >= c.per_user_limit:
        raise AppError("You have already used this coupon.", code="coupon_used")
    disc = round(subtotal * c.discount_value / 100) if c.discount_type == "percent" else int(c.discount_value)
    if c.max_discount_paise:
        disc = min(disc, c.max_discount_paise)
    return c, max(0, min(disc, subtotal))


def quote(db: Session, user: User, *, subtotal: int, gst_rate: float, plan_code: str | None, coupon_code: str | None,
          use_credits: bool, place_of_supply: str | None) -> dict:
    discount, coupon = 0, None
    if coupon_code:
        coupon, discount = check_coupon(db, coupon_code, user, plan_code, subtotal)
    after = subtotal - discount
    credits = 0
    if use_credits and after > 0:
        cap = round(after * business_settings(db)["max_credit_usage_pct"] / 100)
        credits = min(credit_balance(db, user.id), cap)
    taxable = after - credits
    cgst, sgst, igst = _gst_split(taxable, gst_rate, place_of_supply)
    return {"subtotal_paise": subtotal, "discount_paise": discount, "credits_applied_paise": credits, "taxable_paise": taxable,
            "cgst_paise": cgst, "sgst_paise": sgst, "igst_paise": igst, "gst_rate_pct": gst_rate,
            "total_paise": taxable + cgst + sgst + igst, "coupon_id": coupon.id if coupon else None,
            "coupon_code": coupon.code if coupon else None, "place_of_supply": place_of_supply}


# ---------------------------------------------------------------- orders ----
def _razorpay_create_order(order: Order) -> str:
    if not razorpay_configured():
        raise ServiceUnavailable("Online payments are not configured yet (Razorpay keys missing). Please contact support.",
                                 code="payments_not_configured")
    try:
        r = httpx.post(f"{RAZORPAY_API}/orders", auth=(settings.razorpay_key_id, settings.razorpay_key_secret), timeout=15,
                       json={"amount": order.total_paise, "currency": "INR", "receipt": order.public_id,
                             "notes": {"order": order.public_id}})
    except httpx.HTTPError as exc:
        raise ServiceUnavailable("Payment gateway is unreachable. Please try again shortly.", code="gateway_unreachable") from exc
    if r.status_code >= 400:
        log.error("razorpay order create failed %s %s", r.status_code, r.text[:300])
        raise ServiceUnavailable("Payment gateway rejected the request. Please try again later.", code="gateway_error")
    return r.json()["id"]


def create_order(db: Session, user: User, *, plan_code: str | None = None, booking_id: int | None = None, coupon_code: str | None = None,
                 use_credits: bool = False, place_of_supply: str | None = None, buyer_gstin: str | None = None,
                 idempotency_key: str | None = None) -> Order:
    if idempotency_key:
        existing = db.scalar(select(Order).where(Order.idempotency_key == idempotency_key))
        if existing:
            if existing.user_id != user.id:
                raise Conflict("Idempotency key already used.")
            return existing
    plan = booking = None
    if plan_code:
        plan = db.scalar(select(Plan).where(Plan.code == plan_code, Plan.is_active.is_(True), Plan.deleted_at.is_(None)))
        if not plan:
            raise NotFound("This plan is not available.")
        subtotal, rate, desc = plan.price_paise, plan.gst_rate_pct, plan.name
    elif booking_id:
        booking = db.get(Booking, booking_id)
        if not booking or booking.student_id != user.id or booking.status != "pending_payment":
            raise NotFound("Booking not found or not awaiting payment.")
        mp = db.get(MentorProfile, booking.mentor_id)
        subtotal, rate, desc = mp.session_price_paise, 18.0, f"Mentor session with {db.get(User, booking.mentor_id).full_name}"
    else:
        raise AppError("Choose a plan or booking to pay for.")
    q = quote(db, user, subtotal=subtotal, gst_rate=rate, plan_code=plan_code, coupon_code=coupon_code, use_credits=use_credits,
              place_of_supply=place_of_supply)
    order = Order(public_id="ord_" + secrets.token_hex(10), user_id=user.id, org_id=user.org_id, plan_id=plan.id if plan else None,
                  booking_id=booking.id if booking else None, description=desc,
                  **{k: q[k] for k in ("subtotal_paise", "discount_paise", "credits_applied_paise", "taxable_paise", "cgst_paise",
                                       "sgst_paise", "igst_paise", "total_paise", "gst_rate_pct", "coupon_id", "place_of_supply")},
                  buyer_gstin=buyer_gstin, idempotency_key=idempotency_key, status="created")
    db.add(order)
    db.flush()
    if order.total_paise == 0:
        order.gateway = "free"
        fulfil(db, order, payment_id=None, method="free")
    else:
        order.gateway_order_id = _razorpay_create_order(order)
        order.status = "pending"
    return order


def verify_checkout_signature(order_id: str, payment_id: str, signature: str) -> bool:
    if not settings.razorpay_key_secret:
        return False
    expected = hmac.new(settings.razorpay_key_secret.encode(), f"{order_id}|{payment_id}".encode(), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature or "")


def verify_webhook_signature(body: bytes, signature: str | None) -> bool:
    if not settings.razorpay_webhook_secret or not signature:
        return False
    expected = hmac.new(settings.razorpay_webhook_secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def confirm_checkout(db: Session, user: User, *, gateway_order_id: str, payment_id: str, signature: str) -> Order:
    order = db.scalar(select(Order).where(Order.gateway_order_id == gateway_order_id).with_for_update())
    if not order or order.user_id != user.id:
        raise NotFound("Order not found.")
    if not verify_checkout_signature(gateway_order_id, payment_id, signature):
        raise AppError("Payment signature verification failed.", code="invalid_signature", status_code=400)
    if order.status != "paid":
        fulfil(db, order, payment_id=payment_id, method=None)
    return order


def process_webhook(db: Session, body: bytes, signature: str | None, event_id: str | None, payload: dict) -> dict:
    valid = verify_webhook_signature(body, signature)
    eid = event_id or hashlib.sha256(body).hexdigest()
    if db.scalar(select(WebhookEvent).where(WebhookEvent.event_id == eid)):
        return {"status": "duplicate"}
    ev = WebhookEvent(provider="razorpay", event_id=eid, event_type=str(payload.get("event", ""))[:60], signature_valid=valid, payload=payload)
    db.add(ev)
    if not valid:
        ev.error = "invalid signature"
        db.flush()
        raise AppError("Invalid webhook signature.", code="invalid_signature", status_code=400)
    etype = payload.get("event")
    ent = ((payload.get("payload") or {}).get("payment") or {}).get("entity") or {}
    if etype in ("payment.captured", "order.paid") and ent.get("order_id"):
        order = db.scalar(select(Order).where(Order.gateway_order_id == ent["order_id"]).with_for_update())
        if order and order.status != "paid":
            if int(ent.get("amount", -1)) != order.total_paise:
                ev.error = "amount mismatch"
                log.error("webhook amount mismatch for %s", order.public_id)
            else:
                fulfil(db, order, payment_id=ent.get("id"), method=ent.get("method"))
    elif etype == "payment.failed" and ent.get("order_id"):
        order = db.scalar(select(Order).where(Order.gateway_order_id == ent["order_id"]))
        if order and order.status in ("created", "pending"):
            order.status = "failed"
            db.add(Payment(order_id=order.id, gateway_payment_id=ent.get("id"), amount_paise=int(ent.get("amount", 0)), status="failed",
                           method=ent.get("method"), error=str(ent.get("error_description") or "")[:500]))
    elif etype == "refund.processed":
        rent = ((payload.get("payload") or {}).get("refund") or {}).get("entity") or {}
        rf = db.scalar(select(Refund).where(Refund.gateway_refund_id == rent.get("id")))
        if rf:
            rf.status = "processed"
            rf.processed_at = utcnow()
    ev.processed_at = utcnow()
    return {"status": "processed"}


def record_manual_payment(db: Session, order: Order, admin: User, reference: str) -> Order:
    """Finance admin records an offline (bank transfer/UPI) payment against an order."""
    if order.status == "paid":
        raise Conflict("Order is already paid.")
    order.gateway = "manual"
    fulfil(db, order, payment_id=f"manual:{reference}", method="manual", recorded_by=admin.id)
    return order


# ---------------------------------------------------------------- fulfilment ----
def fulfil(db: Session, order: Order, *, payment_id: str | None, method: str | None, recorded_by: int | None = None) -> None:
    """Idempotent: mark paid, record payment, activate entitlement, invoice, coupons, credits, referral, commission."""
    if order.status == "paid":
        return
    now = utcnow()
    order.status = "paid"
    order.paid_at = now
    db.add(Payment(order_id=order.id, gateway_payment_id=payment_id, amount_paise=order.total_paise, status="captured",
                   method=method, recorded_by_id=recorded_by))
    if order.coupon_id:
        db.add(CouponRedemption(coupon_id=order.coupon_id, user_id=order.user_id, order_id=order.id, discount_paise=order.discount_paise))
        c = db.get(Coupon, order.coupon_id)
        c.redemption_count += 1
    if order.credits_applied_paise:
        db.add(CreditLedger(user_id=order.user_id, amount_paise=-order.credits_applied_paise, reason="order_payment", ref=order.public_id, at=now))
    if order.plan_id:
        plan = db.get(Plan, order.plan_id)
        if plan.kind in ("subscription", "institutional"):
            current = db.scalar(select(Subscription).where(Subscription.user_id == order.user_id, Subscription.plan_id == plan.id,
                                                           Subscription.status == "active").order_by(Subscription.ends_at.desc()))
            start = max(now, current.ends_at) if current and current.ends_at else now
            ends = start + timedelta(days=plan.billing_period_days) if plan.billing_period_days else None
            if current and current.ends_at and current.ends_at > now:
                current.ends_at = ends  # renewal extends the existing subscription
                current.source_order_id = order.id
            else:
                db.add(Subscription(user_id=order.user_id, plan_id=plan.id, status="active", starts_at=now, ends_at=ends, source_order_id=order.id))
        elif plan.kind == "one_time":
            db.add(Subscription(user_id=order.user_id, plan_id=plan.id, status="active", starts_at=now,
                                ends_at=now + timedelta(days=plan.billing_period_days) if plan.billing_period_days else None, source_order_id=order.id))
    if order.booking_id:
        b = db.get(Booking, order.booking_id)
        b.status = "confirmed"
        slot = db.get(MentorSlot, b.slot_id)
        slot.status = "booked"
        mp = db.get(MentorProfile, b.mentor_id)
        pct = mp.commission_pct if mp.commission_pct is not None else business_settings(db)["platform_commission_pct"]
        gross = order.taxable_paise
        db.add(Commission(beneficiary_id=b.mentor_id, order_id=order.id, kind="mentor_session", gross_paise=gross, platform_pct=pct,
                          payable_paise=round(gross * (100 - pct) / 100)))
    db.flush()
    issue_invoice(db, order)
    _qualify_referral(db, order)


def _financial_year(d: datetime) -> str:
    y = d.year if d.month >= 4 else d.year - 1
    return f"{y}-{str(y + 1)[-2:]}"


def issue_invoice(db: Session, order: Order, kind: str = "tax_invoice", amount_override: dict | None = None) -> Invoice:
    if kind == "tax_invoice":
        existing = db.scalar(select(Invoice).where(Invoice.order_id == order.id))
        if existing:
            return existing
    now = utcnow()
    fy = _financial_year(now)
    lock_key = zlib.crc32(f"invoice:{fy}:{kind}".encode()) & 0x7FFFFFFF  # deterministic across processes
    db.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": lock_key})
    seq = (db.scalar(select(func.max(Invoice.sequence)).where(Invoice.financial_year == fy, Invoice.kind == kind)) or 0) + 1
    prefix = settings.invoice_prefix + ("CN" if kind == "credit_note" else "")
    user = db.get(User, order.user_id)
    plan = db.get(Plan, order.plan_id) if order.plan_id else None
    totals = amount_override or {k: getattr(order, k) for k in ("subtotal_paise", "discount_paise", "credits_applied_paise", "taxable_paise",
                                                                  "cgst_paise", "sgst_paise", "igst_paise", "total_paise")}
    inv = Invoice(
        number=f"{prefix}/{fy}/{seq:06d}", financial_year=fy, sequence=seq, kind=kind,
        order_id=order.id if kind == "tax_invoice" else None, related_order_id=order.id, user_id=order.user_id, issued_at=now,
        seller={"name": settings.company_legal_name or settings.app_name, "gstin": settings.company_gstin or None,
                "state_code": settings.company_state_code or None},
        buyer={"name": user.full_name, "email": user.email, "phone": user.phone, "gstin": order.buyer_gstin, "place_of_supply": order.place_of_supply},
        lines=[{"description": order.description, "sac": (plan.sac_code if plan else None) or "999293", "qty": 1,
                "unit_price_paise": order.subtotal_paise, "gst_rate_pct": order.gst_rate_pct}],
        totals={**totals, "order": order.public_id},
    )
    db.add(inv)
    db.flush()
    return inv


def _qualify_referral(db: Session, order: Order) -> None:
    ref = db.scalar(select(Referral).where(Referral.referee_id == order.user_id, Referral.status == "signed_up"))
    if not ref:
        return
    biz = business_settings(db)
    if ref.created_at and (utcnow() - ref.created_at).days > biz["referral_expiry_days"]:
        ref.status = "expired"
        return
    flags = list(ref.fraud_flags or [])
    referrer = db.get(User, ref.referrer_id)
    referee = db.get(User, ref.referee_id)
    if referrer and referee and referrer.phone and referee.phone and referrer.phone[-10:] == referee.phone[-10:]:
        flags.append("same_phone")
    same_ip = db.scalar(select(func.count()).select_from(Referral).where(Referral.referrer_id == ref.referrer_id, Referral.signup_ip == ref.signup_ip)) or 0
    if ref.signup_ip and same_ip >= 3:
        flags.append("many_signups_same_ip")
    ref.fraud_flags = flags
    ref.qualifying_order_id = order.id
    ref.reward_paise = biz["referral_reward_paise"]
    ref.status = "flagged" if flags else "qualified"  # flagged ones need manual approval; qualified are auto-approved below
    if not flags:
        approve_referral(db, ref, None)


def approve_referral(db: Session, ref: Referral, admin_id: int | None) -> None:
    if ref.status not in ("qualified", "flagged"):
        raise Conflict("Referral is not awaiting approval.")
    ref.status = "approved"
    ref.reviewed_by_id = admin_id
    db.add(CreditLedger(user_id=ref.referrer_id, amount_paise=ref.reward_paise, reason="referral_reward", ref=f"referral:{ref.id}",
                        at=utcnow(), expires_at=utcnow() + timedelta(days=365)))


# ---------------------------------------------------------------- refunds & cancellation ----
def request_refund(db: Session, order: Order, user: User, reason: str, amount_paise: int | None = None) -> Refund:
    if order.status not in ("paid", "partially_refunded"):
        raise AppError("Only paid orders can be refunded.", code="not_refundable")
    already = db.scalar(select(func.coalesce(func.sum(Refund.amount_paise), 0)).where(Refund.order_id == order.id, Refund.status.in_(("requested", "approved", "processed")))) or 0
    amount = amount_paise or (order.total_paise - already)
    if amount <= 0 or amount + already > order.total_paise:
        raise AppError("Refund amount exceeds the refundable balance.", code="refund_amount")
    rf = Refund(order_id=order.id, amount_paise=amount, reason=reason[:2000], requested_by_id=user.id)
    db.add(rf)
    db.flush()
    return rf


def approve_refund(db: Session, rf: Refund, admin: User) -> Refund:
    if rf.status != "requested":
        raise Conflict("Refund is not awaiting approval.")
    order = db.get(Order, rf.order_id)
    rf.approved_by_id = admin.id
    rf.status = "approved"
    if order.gateway == "razorpay":
        pay = db.scalar(select(Payment).where(Payment.order_id == order.id, Payment.status == "captured"))
        if not razorpay_configured():
            raise ServiceUnavailable("Razorpay is not configured; cannot process gateway refund.", code="payments_not_configured")
        try:
            r = httpx.post(f"{RAZORPAY_API}/payments/{pay.gateway_payment_id}/refund", auth=(settings.razorpay_key_id, settings.razorpay_key_secret),
                           json={"amount": rf.amount_paise, "notes": {"refund": str(rf.id)}}, timeout=15)
        except httpx.HTTPError as exc:
            rf.status = "failed"
            raise ServiceUnavailable("Payment gateway unreachable; refund marked failed and can be retried.") from exc
        if r.status_code >= 400:
            rf.status = "failed"
            raise ServiceUnavailable(f"Gateway refused the refund: {r.json().get('error', {}).get('description', 'unknown error')}")
        rf.gateway_refund_id = r.json().get("id")
        rf.status = "processed" if r.json().get("status") == "processed" else "approved"
    else:
        rf.status = "processed"  # manual/offline refund recorded by finance
    if rf.status == "processed":
        rf.processed_at = utcnow()
    total_refunded = db.scalar(select(func.coalesce(func.sum(Refund.amount_paise), 0)).where(Refund.order_id == order.id, Refund.status.in_(("approved", "processed")))) or 0
    order.status = "refunded" if total_refunded >= order.total_paise else "partially_refunded"
    if order.status == "refunded":
        for sub in db.scalars(select(Subscription).where(Subscription.source_order_id == order.id)):
            sub.status = "refunded"
            sub.ends_at = utcnow()
        for cm in db.scalars(select(Commission).where(Commission.order_id == order.id, Commission.status.in_(("pending", "approved")))):
            cm.status = "reversed"
        if order.booking_id:
            b = db.get(Booking, order.booking_id)
            b.status = "refunded"
            db.get(MentorSlot, b.slot_id).status = "open"
    ratio = rf.amount_paise / order.total_paise
    issue_invoice(db, order, kind="credit_note", amount_override={
        "taxable_paise": -round(order.taxable_paise * ratio), "cgst_paise": -round(order.cgst_paise * ratio),
        "sgst_paise": -round(order.sgst_paise * ratio), "igst_paise": -round(order.igst_paise * ratio),
        "total_paise": -rf.amount_paise, "refund_id": rf.id})
    return rf


def cancel_subscription(db: Session, sub: Subscription) -> Subscription:
    """Cancels auto-renewal; access continues until ends_at (no pro-rata refund unless finance approves one)."""
    if sub.status != "active":
        raise Conflict("Subscription is not active.")
    sub.auto_renew = False
    sub.cancelled_at = utcnow()
    return sub


def expire_subscriptions(db: Session) -> int:
    now = utcnow()
    n = 0
    for sub in db.scalars(select(Subscription).where(Subscription.status == "active", Subscription.ends_at.is_not(None), Subscription.ends_at <= now)):
        sub.status = "expired"
        n += 1
    return n


def ensure_referral_code(db: Session, user: User) -> str:
    if not user.referral_code:
        while True:
            code = secrets.token_hex(4).upper()
            if not db.scalar(select(User.id).where(User.referral_code == code)):
                break
        user.referral_code = code
    return user.referral_code


def as_utc(d: datetime | None) -> datetime | None:
    if d and d.tzinfo is None:
        return d.replace(tzinfo=timezone.utc)
    return d
