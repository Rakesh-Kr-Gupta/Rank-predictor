"""Pricing, GST, coupons, Razorpay order/checkout/webhooks (gateway HTTP mocked), refunds, invoices, referrals, commissions."""
import hashlib
import hmac
import json
from datetime import timedelta
from unittest.mock import patch

from app.core.db import utcnow
from app.models import Coupon, CreditLedger, Invoice, MentorProfile, MentorSlot, Order, Referral, Subscription, User
from app.services import billing
from tests.conftest import auth, make_user


class FakeResp:
    def __init__(self, status, payload):
        self.status_code, self._p, self.text = status, payload, json.dumps(payload)

    def json(self):
        return self._p


def fake_post(url, **kw):
    if url.endswith("/orders"):
        return FakeResp(200, {"id": "order_TEST" + kw["json"]["receipt"][-8:], "amount": kw["json"]["amount"]})
    if "/refund" in url:
        return FakeResp(200, {"id": "rfnd_TEST1", "status": "processed"})
    raise AssertionError(url)


def sign(order_id, payment_id):
    return hmac.new(b"test_secret_key", f"{order_id}|{payment_id}".encode(), hashlib.sha256).hexdigest()


def webhook(client, payload, event_id="evt_1", secret=b"test_webhook_secret"):
    body = json.dumps(payload).encode()
    sig = hmac.new(secret, body, hashlib.sha256).hexdigest()
    return client.post("/api/v1/webhooks/razorpay", content=body, headers={"x-razorpay-signature": sig, "x-razorpay-event-id": event_id, "content-type": "application/json"})


def test_gst_split_intra_vs_inter_state(db, student):
    q_intra = billing.quote(db, student, subtotal=100000, gst_rate=18, plan_code="pro", coupon_code=None, use_credits=False, place_of_supply="MH")
    assert (q_intra["cgst_paise"], q_intra["sgst_paise"], q_intra["igst_paise"], q_intra["total_paise"]) == (9000, 9000, 0, 118000)
    q_inter = billing.quote(db, student, subtotal=100000, gst_rate=18, plan_code="pro", coupon_code=None, use_credits=False, place_of_supply="KA")
    assert (q_inter["igst_paise"], q_inter["total_paise"]) == (18000, 118000)


def test_coupon_rules(db, client, student):
    db.add(Coupon(code="NEET20", discount_type="percent", discount_value=20, max_discount_paise=50000, per_user_limit=1, plan_codes=["pro"]))
    db.add(Coupon(code="OLD", discount_type="flat", discount_value=10000, valid_until=utcnow() - timedelta(days=1)))
    db.commit()
    h = auth(student)
    q = client.post("/api/v1/me/checkout/quote", headers=h, json={"plan_code": "pro", "coupon_code": "neet20", "state_code": "MH"}).json()
    assert q["discount_paise"] == 50000  # capped
    assert client.post("/api/v1/me/checkout/quote", headers=h, json={"plan_code": "starter", "coupon_code": "NEET20"}).json()["error"]["code"] == "coupon_not_applicable"
    assert client.post("/api/v1/me/checkout/quote", headers=h, json={"plan_code": "pro", "coupon_code": "OLD"}).json()["error"]["code"] == "coupon_expired"


@patch("app.services.billing.httpx.post", side_effect=fake_post)
def test_checkout_signature_activation_invoice_and_idempotency(_m, client, db, student):
    h = auth(student)
    r = client.post("/api/v1/me/checkout", headers=h, json={"plan_code": "pro", "state_code": "MH", "idempotency_key": "k1"}).json()
    order = r["order"]
    assert order["status"] == "pending" and r["razorpay"]["order_id"].startswith("order_TEST") and order["total_paise"] == 353882
    again = client.post("/api/v1/me/checkout", headers=h, json={"plan_code": "pro", "state_code": "MH", "idempotency_key": "k1"}).json()
    assert again["order"]["id"] == order["id"]
    gid = r["razorpay"]["order_id"]
    bad = client.post("/api/v1/me/checkout/confirm", headers=h, json={"razorpay_order_id": gid, "razorpay_payment_id": "pay_1", "razorpay_signature": "forged"})
    assert bad.json()["error"]["code"] == "invalid_signature"
    ok = client.post("/api/v1/me/checkout/confirm", headers=h, json={"razorpay_order_id": gid, "razorpay_payment_id": "pay_1", "razorpay_signature": sign(gid, "pay_1")})
    assert ok.json()["order"]["status"] == "paid"
    ent = client.get("/api/v1/auth/me", headers=h).json()["entitlements"]
    assert ent["admission_analysis"] is True and "pro" in ent["plan_codes"]
    inv = db.query(Invoice).one()
    assert inv.number.startswith("PIQ/") and inv.totals["cgst_paise"] == inv.totals["sgst_paise"]
    html = client.get(f"/api/v1/me/invoices/{inv.id}", headers=h).text
    assert "Tax Invoice" in html and "27ABCDE1234F1Z5" in html
    # duplicate webhook after confirm doesn't double-fulfil
    payload = {"event": "payment.captured", "payload": {"payment": {"entity": {"id": "pay_1", "order_id": gid, "amount": order["total_paise"], "method": "upi"}}}}
    assert webhook(client, payload).json()["status"] == "processed"
    assert webhook(client, payload).json()["status"] == "duplicate"
    assert db.query(Subscription).count() == 1 and db.query(Invoice).count() == 1


@patch("app.services.billing.httpx.post", side_effect=fake_post)
def test_webhook_signature_and_amount_tampering(_m, client, db, student):
    r = client.post("/api/v1/me/checkout", headers=auth(student), json={"plan_code": "starter"}).json()
    gid = r["razorpay"]["order_id"]
    forged = webhook(client, {"event": "payment.captured", "payload": {"payment": {"entity": {"id": "p", "order_id": gid, "amount": 1}}}}, secret=b"wrong")
    assert forged.status_code == 400
    wrong_amount = webhook(client, {"event": "payment.captured", "payload": {"payment": {"entity": {"id": "p2", "order_id": gid, "amount": 100}}}}, event_id="e2")
    assert wrong_amount.status_code == 200
    db.expire_all()
    assert db.query(Order).filter_by(gateway_order_id=gid).one().status == "pending"  # not fulfilled


def test_payments_not_configured_is_honest(client, db, student, monkeypatch):
    monkeypatch.setattr(billing.settings, "razorpay_key_id", "")
    r = client.post("/api/v1/me/checkout", headers=auth(student), json={"plan_code": "starter"})
    assert r.status_code == 503 and r.json()["error"]["code"] == "payments_not_configured"


def test_free_order_via_full_coupon(client, db, student):
    db.add(Coupon(code="FULL", discount_type="percent", discount_value=100, per_user_limit=1))
    db.commit()
    r = client.post("/api/v1/me/checkout", headers=auth(student), json={"plan_code": "starter", "coupon_code": "FULL"}).json()
    assert r["order"]["status"] == "paid" and r["order"]["gateway"] == "free" and r["razorpay"] is None
    assert db.query(Coupon).filter_by(code="FULL").one().redemption_count == 1


@patch("app.services.billing.httpx.post", side_effect=fake_post)
def test_refund_flow_with_credit_note(_m, client, db, student):
    h = auth(student)
    r = client.post("/api/v1/me/checkout", headers=h, json={"plan_code": "pro", "state_code": "KA"}).json()
    gid = r["razorpay"]["order_id"]
    client.post("/api/v1/me/checkout/confirm", headers=h, json={"razorpay_order_id": gid, "razorpay_payment_id": "pay_9", "razorpay_signature": sign(gid, "pay_9")})
    rf = client.post(f"/api/v1/me/orders/{r['order']['public_id']}/refund-request", headers=h, json={"reason": "Changed my mind about the plan"}).json()
    fin = make_user(db, "finance_admin")
    assert client.post(f"/api/v1/admin/refunds/{rf['id']}/approve", headers=auth(student)).status_code == 403
    done = client.post(f"/api/v1/admin/refunds/{rf['id']}/approve", headers=auth(fin)).json()
    assert done["status"] == "processed"
    db.expire_all()
    assert db.query(Order).one().status == "refunded"
    assert db.query(Subscription).one().status == "refunded"
    cn = db.query(Invoice).filter_by(kind="credit_note").one()
    assert cn.number.startswith("PIQCN/") and cn.totals["igst_paise"] < 0
    assert client.get("/api/v1/auth/me", headers=h).json()["entitlements"]["admission_analysis"] is False


def test_manual_payment_and_referral_reward(client, db):
    referrer = make_user(db, email="ref@example.com")
    code = billing.ensure_referral_code(db, referrer)
    db.commit()
    reg = client.post("/api/v1/auth/register", json={"full_name": "Referee", "email": "referee@example.com", "password": "Str0ng-Passw0rd",
                                                     "accept_terms": True, "accept_privacy": True, "referral_code": code}).json()
    referee = db.query(User).filter_by(email="referee@example.com").one()
    fin = make_user(db, "finance_admin")
    o = client.post("/api/v1/admin/orders/manual", headers=auth(fin), json={"user_id": referee.id, "plan_code": "starter", "state_code": "MH"}).json()
    assert client.post(f"/api/v1/admin/orders/{o['id']}/manual-payment", headers=auth(fin), json={"reference": "UTR12345"}).json()["status"] == "paid"
    ref = db.query(Referral).one()
    assert ref.status == "approved"
    assert billing.credit_balance(db, referrer.id) == 10000
    assert reg["user"]["referral_code"]


def test_mentor_booking_payment_commission_payout(client, db, student):
    from tests.test_billing import fake_post as fp

    m = make_user(db, "mentor", name="Dr Mentor")
    db.add(MentorProfile(user_id=m.id, headline="NEET counselling mentor", session_price_paise=50000, verification_status="verified", is_listed=True))
    slot = MentorSlot(mentor_id=m.id, starts_at=utcnow() + timedelta(days=3), ends_at=utcnow() + timedelta(days=3, minutes=30))
    db.add(slot)
    db.commit()
    h = auth(student)
    b = client.post("/api/v1/me/bookings", headers=h, json={"slot_id": slot.id, "topic": "Choice filling"}).json()
    assert b["status"] == "pending_payment"
    other = make_user(db, "student", email="other@example.com")
    assert client.post("/api/v1/me/bookings", headers=auth(other), json={"slot_id": slot.id}).json()["error"]["code"] == "slot_taken"
    with patch("app.services.billing.httpx.post", side_effect=fp):
        r = client.post("/api/v1/me/checkout", headers=h, json={"booking_id": b["id"]}).json()
    gid = r["razorpay"]["order_id"]
    client.post("/api/v1/me/checkout/confirm", headers=h, json={"razorpay_order_id": gid, "razorpay_payment_id": "pay_m", "razorpay_signature": sign(gid, "pay_m")})
    mh = auth(m)
    assert client.patch(f"/api/v1/mentor/bookings/{b['id']}", headers=mh, json={"meeting_url": "http://insecure"}).status_code == 400
    client.patch(f"/api/v1/mentor/bookings/{b['id']}", headers=mh, json={"meeting_url": "https://meet.example.com/abc"})
    assert client.patch(f"/api/v1/mentor/bookings/{b['id']}", headers=mh, json={"status": "completed"}).json()["status"] == "completed"
    e = client.get("/api/v1/mentor/earnings", headers=mh).json()
    assert e["totals_paise"]["approved"] == 40000  # 20% platform commission
    fin = make_user(db, "finance_admin")
    p = client.post("/api/v1/admin/payouts/generate", headers=auth(fin)).json()["payouts"][0]
    assert p["amount_paise"] == 40000
    assert client.post(f"/api/v1/admin/payouts/{p['id']}/mark-paid", headers=auth(fin), json={"reference": "UTR998877"}).json()["status"] == "paid"
    assert client.post(f"/api/v1/me/bookings/{b['id']}/rate", headers=h, json={"rating": 5, "feedback": "Very helpful"}).json()["status"] == "thanks"
    db.expire_all()
    assert db.get(MentorProfile, m.id).rating_avg == 5


def test_revenue_report_from_transactions(client, db, student):
    db.add(Coupon(code="FREE", discount_type="percent", discount_value=100))
    db.commit()
    client.post("/api/v1/me/checkout", headers=auth(student), json={"plan_code": "starter", "coupon_code": "FREE"})
    fin = make_user(db, "finance_admin")
    rep = client.get("/api/v1/admin/reports/revenue", headers=auth(fin)).json()
    assert rep["orders"] == 1 and rep["gross_paise"] == 0 and rep["active_subscriptions"] == 1
    assert rep["mrr_paise"] > 0  # MRR counts list price of active recurring subscriptions
    _ = CreditLedger
