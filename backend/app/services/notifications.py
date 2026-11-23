"""Central notification engine with real provider adapters.

Providers are used only when configured via environment variables. If a channel is not configured,
the notification is recorded with status='skipped' and the reason — never reported as sent.
"""
from __future__ import annotations

import json
import logging
import smtplib
import ssl
import time
from email.message import EmailMessage

import httpx
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import utcnow
from app.models import Consent, Notification, NotificationPreference, NotificationTemplate, User

log = logging.getLogger("app.notifications")
CHANNELS = ("in_app", "email", "sms", "whatsapp", "push")


class ProviderNotConfigured(Exception):
    pass


class _SafeDict(dict):
    def __missing__(self, key):
        return "{" + key + "}"


def render(text: str, ctx: dict) -> str:
    return text.format_map(_SafeDict({k: str(v) for k, v in ctx.items()}))


# ---------------------------------------------------------------- providers ----
def send_email(to: str, subject: str, body: str) -> str:
    if not (settings.smtp_host and settings.smtp_from):
        raise ProviderNotConfigured("SMTP is not configured (SMTP_HOST, SMTP_FROM)")
    msg = EmailMessage()
    msg["From"] = settings.smtp_from
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as s:
        if settings.smtp_port != 25:
            s.starttls(context=ssl.create_default_context())
        if settings.smtp_user:
            s.login(settings.smtp_user, settings.smtp_password)
        s.send_message(msg)
    return msg.get("Message-ID", "")


def send_sms(to: str, body: str, *, template_id: str | None = None, otp: str | None = None) -> str:
    if settings.sms_provider == "msg91":
        if not settings.msg91_auth_key:
            raise ProviderNotConfigured("MSG91_AUTH_KEY missing")
        if otp:
            r = httpx.post("https://control.msg91.com/api/v5/otp", timeout=15,
                           headers={"authkey": settings.msg91_auth_key},
                           params={"template_id": template_id or settings.msg91_otp_template_id, "mobile": to.lstrip("+"), "otp": otp})
        else:
            if not template_id:
                raise ProviderNotConfigured("MSG91 requires a DLT-approved template id for transactional SMS")
            r = httpx.post("https://control.msg91.com/api/v5/flow", timeout=15, headers={"authkey": settings.msg91_auth_key},
                           json={"template_id": template_id, "recipients": [{"mobiles": to.lstrip("+"), "message": body}]})
        r.raise_for_status()
        return str(r.json().get("request_id") or r.json().get("message") or "")
    if settings.sms_provider == "twilio":
        if not (settings.twilio_account_sid and settings.twilio_auth_token and settings.twilio_from):
            raise ProviderNotConfigured("Twilio credentials missing")
        r = httpx.post(f"https://api.twilio.com/2010-04-01/Accounts/{settings.twilio_account_sid}/Messages.json", timeout=15,
                       auth=(settings.twilio_account_sid, settings.twilio_auth_token), data={"To": to, "From": settings.twilio_from, "Body": body})
        r.raise_for_status()
        return r.json().get("sid", "")
    raise ProviderNotConfigured("No SMS provider configured (SMS_PROVIDER)")


def send_whatsapp(to: str, template_name: str | None, params: list[str]) -> str:
    if settings.whatsapp_provider != "meta" or not (settings.whatsapp_token and settings.whatsapp_phone_number_id):
        raise ProviderNotConfigured("WhatsApp Cloud API is not configured")
    if not template_name:
        raise ProviderNotConfigured("WhatsApp business-initiated messages require an approved template")
    r = httpx.post(f"https://graph.facebook.com/v20.0/{settings.whatsapp_phone_number_id}/messages", timeout=15,
                   headers={"Authorization": f"Bearer {settings.whatsapp_token}"},
                   json={"messaging_product": "whatsapp", "to": to.lstrip("+"), "type": "template",
                         "template": {"name": template_name, "language": {"code": "en"},
                                      "components": [{"type": "body", "parameters": [{"type": "text", "text": p} for p in params]}]}})
    r.raise_for_status()
    return r.json()["messages"][0]["id"]


def _fcm_access_token() -> str:
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding
    import base64

    sa = json.loads(settings.fcm_service_account_json)
    now = int(time.time())
    header = base64.urlsafe_b64encode(json.dumps({"alg": "RS256", "typ": "JWT"}).encode()).rstrip(b"=")
    claims = base64.urlsafe_b64encode(json.dumps({"iss": sa["client_email"], "scope": "https://www.googleapis.com/auth/firebase.messaging",
                                                   "aud": "https://oauth2.googleapis.com/token", "iat": now, "exp": now + 3600}).encode()).rstrip(b"=")
    key = serialization.load_pem_private_key(sa["private_key"].encode(), password=None)
    sig = base64.urlsafe_b64encode(key.sign(header + b"." + claims, padding.PKCS1v15(), hashes.SHA256())).rstrip(b"=")
    r = httpx.post("https://oauth2.googleapis.com/token", timeout=15,
                   data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": (header + b"." + claims + b"." + sig).decode()})
    r.raise_for_status()
    return r.json()["access_token"]


def send_push(tokens: list[str], title: str, body: str, link: str | None) -> str:
    if not (settings.fcm_project_id and settings.fcm_service_account_json):
        raise ProviderNotConfigured("FCM is not configured (FCM_PROJECT_ID, FCM_SERVICE_ACCOUNT_JSON)")
    if not tokens:
        raise ProviderNotConfigured("User has no registered devices")
    access = _fcm_access_token()
    ids = []
    for t in tokens[:10]:
        r = httpx.post(f"https://fcm.googleapis.com/v1/projects/{settings.fcm_project_id}/messages:send", timeout=15,
                       headers={"Authorization": f"Bearer {access}"},
                       json={"message": {"token": t, "notification": {"title": title, "body": body}, "data": {"link": link or ""}}})
        if r.status_code < 400:
            ids.append(r.json().get("name", ""))
    if not ids:
        raise RuntimeError("all push deliveries failed")
    return ",".join(ids)


# ---------------------------------------------------------------- engine ----
def _has_consent(db: Session, user_id: int, purpose: str) -> bool:
    c = db.scalar(select(Consent).where(Consent.user_id == user_id, Consent.purpose == purpose).order_by(Consent.id.desc()))
    return bool(c and c.granted)


def notify(db: Session, user: User, key: str, ctx: dict | None = None, *, channels: tuple[str, ...] = ("in_app",), link: str | None = None,
           dedupe_key: str | None = None, title: str | None = None, body: str | None = None) -> list[Notification]:
    """Queue a notification on each channel. In-app is delivered immediately; others by the worker."""
    ctx = {"name": user.full_name, **(ctx or {})}
    prefs = db.get(NotificationPreference, user.id)
    created = []
    for ch in channels:
        tpl = db.scalar(select(NotificationTemplate).where(NotificationTemplate.key == key, NotificationTemplate.channel == ch,
                                                           NotificationTemplate.is_active.is_(True)))
        t = render(tpl.subject or title or key, ctx) if tpl else (title or key)
        b = render(tpl.body, ctx) if tpl else (body or "")
        n = Notification(user_id=user.id, channel=ch, template_key=key, title=t[:200], body=b, link=link,
                         dedupe_key=f"{dedupe_key}:{ch}" if dedupe_key else None)
        skip_reason = None
        if ch != "in_app" and prefs is not None and not getattr(prefs, ch, True):
            skip_reason = "user disabled this channel"
        if ch == "whatsapp" and not _has_consent(db, user.id, "whatsapp"):
            skip_reason = "no WhatsApp consent"
        if ch == "email" and not user.email:
            skip_reason = "no email on account"
        if ch in ("sms", "whatsapp") and not user.phone:
            skip_reason = "no phone on account"
        if ch == "in_app":
            n.status, n.sent_at = "delivered", utcnow()
        elif skip_reason:
            n.status, n.error = "skipped", skip_reason
        try:
            with db.begin_nested():
                db.add(n)
                db.flush()
        except IntegrityError:
            continue  # duplicate (dedupe_key) — already notified
        created.append(n)
        if n.status == "queued":
            from app.services.jobs import enqueue

            enqueue(db, "deliver_notification", {"notification_id": n.id}, dedupe_key=f"notif:{n.id}")
    return created


def deliver(db: Session, notification_id: int) -> Notification:
    n = db.get(Notification, notification_id)
    if not n or n.status not in ("queued", "failed"):
        return n
    user = db.get(User, n.user_id)
    tpl = db.scalar(select(NotificationTemplate).where(NotificationTemplate.key == n.template_key, NotificationTemplate.channel == n.channel)) if n.template_key else None
    n.attempts += 1
    try:
        if n.channel == "email":
            pid = send_email(user.email, n.title, n.body + (f"\n\n{settings.public_web_url}{n.link}" if n.link else ""))
        elif n.channel == "sms":
            pid = send_sms(user.phone, n.body, template_id=tpl.provider_template_id if tpl else None)
        elif n.channel == "whatsapp":
            pid = send_whatsapp(user.phone, tpl.provider_template_id if tpl else None, [user.full_name, n.body[:900]])
        elif n.channel == "push":
            prefs = db.get(NotificationPreference, user.id)
            pid = send_push(list(prefs.device_tokens) if prefs else [], n.title, n.body, n.link)
        else:
            pid = ""
        n.status, n.sent_at, n.provider_message_id, n.error = "sent", utcnow(), (pid or "")[:100], None
    except ProviderNotConfigured as exc:
        n.status, n.error = "skipped", str(exc)
    except Exception as exc:
        n.status, n.error = "failed", f"{type(exc).__name__}: {str(exc)[:400]}"
        log.warning("notification %s failed: %s", n.id, exc)
        if n.attempts < 4:
            raise  # let the job system retry with backoff
    return n
