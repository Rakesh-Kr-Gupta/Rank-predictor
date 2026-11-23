"""Authentication flows: registration, password login with lockout, OTP, MFA, refresh rotation, sessions."""
from __future__ import annotations

import logging
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import utcnow
from app.core.errors import AppError, Conflict, ServiceUnavailable, Unauthorized
from app.core.rbac import SELF_SIGNUP_ROLES
from app.core.security import (
    create_access_token,
    create_purpose_token,
    decode_purpose_token,
    decrypt_str,
    generate_otp,
    hash_password,
    hmac_hex,
    new_refresh_token,
    password_problems,
    sha256_hex,
    verify_password,
    verify_totp,
)
from app.models import AuthSession, NotificationPreference, OtpCode, Referral, StudentProfile, User
from app.services import notifications as notif
from app.services.privacy import REQUIRED_CONSENTS, record_consent

log = logging.getLogger("app.auth")
LOCK_AFTER = 8
LOCK_MINUTES = 15


def normalize_phone(phone: str | None) -> str | None:
    if not phone:
        return None
    digits = "".join(c for c in phone if c.isdigit())
    if len(digits) == 10:
        digits = "91" + digits
    if len(digits) < 11 or len(digits) > 15:
        raise AppError("Enter a valid mobile number.", code="invalid_phone")
    return "+" + digits


def normalize_email(email: str | None) -> str | None:
    return email.strip().lower() if email else None


def find_user(db: Session, identifier: str) -> User | None:
    ident = identifier.strip()
    if "@" in ident:
        return db.scalar(select(User).where(User.email == normalize_email(ident), User.deleted_at.is_(None)))
    try:
        phone = normalize_phone(ident)
    except AppError:
        return None
    return db.scalar(select(User).where(User.phone == phone, User.deleted_at.is_(None)))


def register(db: Session, *, full_name: str, email: str | None, phone: str | None, password: str, role: str, consents: dict[str, bool],
             referral_code: str | None, ip: str | None, ua: str | None) -> User:
    if role not in SELF_SIGNUP_ROLES:
        raise AppError("This account type cannot be self-registered.", code="invalid_role")
    if not email and not phone:
        raise AppError("Provide an email address or mobile number.", code="identifier_required")
    for c in REQUIRED_CONSENTS:
        if not consents.get(c):
            raise AppError("You must accept the Terms and Privacy Policy to create an account.", code="consent_required")
    problems = password_problems(password)
    if problems:
        raise AppError(problems[0], code="weak_password", details=problems)
    email, phone = normalize_email(email), normalize_phone(phone)
    if email and db.scalar(select(User.id).where(User.email == email)):
        raise Conflict("An account with this email already exists.", code="email_taken")
    if phone and db.scalar(select(User.id).where(User.phone == phone)):
        raise Conflict("An account with this mobile number already exists.", code="phone_taken")
    user = User(full_name=full_name.strip()[:150], email=email, phone=phone, password_hash=hash_password(password), role_key=role, status="active")
    db.add(user)
    db.flush()
    for purpose, granted in consents.items():
        if purpose in ("terms", "privacy", "marketing", "whatsapp", "ai_memory"):
            record_consent(db, user.id, purpose, bool(granted), ip, ua)
    db.add(NotificationPreference(user_id=user.id, marketing=bool(consents.get("marketing")), whatsapp=bool(consents.get("whatsapp"))))
    if role == "student":
        db.add(StudentProfile(user_id=user.id))
    if referral_code:
        referrer = db.scalar(select(User).where(User.referral_code == referral_code.strip().upper()))
        if referrer and referrer.id != user.id:
            db.add(Referral(referrer_id=referrer.id, referee_id=user.id, code=referrer.referral_code, signup_ip=ip))
    from app.services.billing import ensure_referral_code

    ensure_referral_code(db, user)
    return user


def issue_tokens(db: Session, user: User, *, device: str | None, ip: str | None) -> dict:
    refresh = new_refresh_token()
    db.add(AuthSession(user_id=user.id, token_hash=sha256_hex(refresh), device=(device or "")[:200], ip=ip,
                       expires_at=utcnow() + timedelta(days=settings.refresh_token_days), last_used_at=utcnow()))
    user.last_login_at = utcnow()
    user.failed_login_count = 0
    return {"access_token": create_access_token(user.id, user.role_key, user.token_version), "refresh_token": refresh, "token_type": "bearer",
            "expires_in": settings.access_token_minutes * 60}


def password_login(db: Session, identifier: str, password: str, *, device: str | None, ip: str | None) -> dict:
    user = find_user(db, identifier)
    if user and user.locked_until and user.locked_until > utcnow():
        raise AppError("Too many failed attempts. Try again in a few minutes or sign in with OTP.", code="account_locked", status_code=423)
    if not user or not verify_password(password, user.password_hash):
        if user:
            user.failed_login_count += 1
            if user.failed_login_count >= LOCK_AFTER:
                user.locked_until = utcnow() + timedelta(minutes=LOCK_MINUTES)
            db.commit()
        raise Unauthorized("Incorrect email/mobile or password.", code="invalid_credentials")
    if user.status != "active":
        raise AppError("This account is not active. Contact support.", code="account_inactive", status_code=403)
    if user.mfa_enabled:
        return {"mfa_required": True, "mfa_token": create_purpose_token(str(user.id), "mfa", minutes=5)}
    return issue_tokens(db, user, device=device, ip=ip)


def complete_mfa(db: Session, mfa_token: str, code: str, *, device: str | None, ip: str | None) -> dict:
    try:
        uid = int(decode_purpose_token(mfa_token, "mfa"))
    except Exception as exc:
        raise Unauthorized("MFA session expired. Sign in again.", code="mfa_expired") from exc
    user = db.get(User, uid)
    secret = decrypt_str(user.mfa_secret_enc) if user else None
    if not user or not secret or not verify_totp(secret, code.strip()):
        raise Unauthorized("Invalid authenticator code.", code="invalid_mfa_code")
    return issue_tokens(db, user, device=device, ip=ip)


def send_otp(db: Session, target: str, purpose: str) -> dict:
    channel = "email" if "@" in target else "sms"
    target = normalize_email(target) if channel == "email" else normalize_phone(target)
    recent = db.scalar(select(OtpCode).where(OtpCode.target == target, OtpCode.purpose == purpose, OtpCode.created_at > utcnow() - timedelta(seconds=45)))
    if recent:
        raise AppError("Please wait a few seconds before requesting another code.", code="otp_cooldown", status_code=429)
    db.execute(update(OtpCode).where(OtpCode.target == target, OtpCode.purpose == purpose, OtpCode.consumed_at.is_(None)).values(consumed_at=utcnow()))
    code = generate_otp()
    db.add(OtpCode(target=target, channel=channel, purpose=purpose, code_hash=hmac_hex(f"{target}:{purpose}:{code}"),
                   expires_at=utcnow() + timedelta(seconds=settings.otp_ttl_seconds)))
    exists = find_user(db, target) is not None
    resp = {"sent": True, "channel": channel, "expires_in": settings.otp_ttl_seconds}
    # Do not reveal whether an account exists for login/reset; only deliver when it does.
    deliver = exists or purpose in ("register", "verify")
    try:
        if deliver:
            if channel == "email":
                notif.send_email(target, f"{settings.app_name} verification code", f"Your verification code is {code}. It expires in {settings.otp_ttl_seconds // 60} minutes. Do not share it.")
            else:
                notif.send_sms(target, f"{code} is your {settings.app_name} verification code.", otp=code)
    except notif.ProviderNotConfigured as exc:
        if settings.environment in ("development", "test") and settings.dev_expose_otp:
            resp["dev_otp"] = code if deliver else None
            resp["dev_note"] = f"{channel.upper()} provider not configured; code returned because ENVIRONMENT={settings.environment}."
        else:
            raise ServiceUnavailable(f"Verification codes cannot be sent right now ({channel} provider not configured).") from exc
    return resp


def verify_otp(db: Session, target: str, purpose: str, code: str) -> str:
    target = normalize_email(target) if "@" in target else normalize_phone(target)
    otp = db.scalar(select(OtpCode).where(OtpCode.target == target, OtpCode.purpose == purpose, OtpCode.consumed_at.is_(None)).order_by(OtpCode.id.desc()))
    if not otp or otp.expires_at < utcnow():
        raise AppError("The code has expired. Request a new one.", code="otp_expired")
    if otp.attempts >= settings.otp_max_attempts:
        raise AppError("Too many incorrect attempts. Request a new code.", code="otp_locked")
    if otp.code_hash != hmac_hex(f"{target}:{purpose}:{code.strip()}"):
        otp.attempts += 1
        db.commit()
        raise AppError("Incorrect code.", code="otp_invalid")
    otp.consumed_at = utcnow()
    return target


def otp_login(db: Session, target: str, code: str, *, device: str | None, ip: str | None) -> dict:
    t = verify_otp(db, target, "login", code)
    user = find_user(db, t)
    if not user or user.status != "active":
        raise Unauthorized("No active account for this email/mobile.", code="no_account")
    if "@" in t:
        user.email_verified = True
    else:
        user.phone_verified = True
    if user.mfa_enabled:
        return {"mfa_required": True, "mfa_token": create_purpose_token(str(user.id), "mfa", minutes=5)}
    return issue_tokens(db, user, device=device, ip=ip)


def refresh(db: Session, token: str, *, device: str | None, ip: str | None) -> dict:
    sess = db.scalar(select(AuthSession).where(AuthSession.token_hash == sha256_hex(token)))
    if not sess:
        raise Unauthorized("Invalid session.", code="invalid_refresh")
    if sess.revoked_at is not None:
        # refresh-token reuse => likely theft: revoke every session for this user
        db.execute(update(AuthSession).where(AuthSession.user_id == sess.user_id, AuthSession.revoked_at.is_(None)).values(revoked_at=utcnow()))
        u = db.get(User, sess.user_id)
        u.token_version += 1
        db.commit()
        log.warning("refresh token reuse detected for user %s", sess.user_id)
        raise Unauthorized("Session reuse detected. Please sign in again.", code="refresh_reuse")
    if sess.expires_at < utcnow():
        raise Unauthorized("Session expired. Please sign in again.", code="refresh_expired")
    user = db.get(User, sess.user_id)
    if not user or user.status != "active" or user.deleted_at:
        raise Unauthorized("Account not active.")
    sess.revoked_at = utcnow()
    return issue_tokens(db, user, device=device or sess.device, ip=ip)


def logout(db: Session, token: str) -> None:
    sess = db.scalar(select(AuthSession).where(AuthSession.token_hash == sha256_hex(token)))
    if sess and not sess.revoked_at:
        sess.revoked_at = utcnow()


def reset_password(db: Session, target: str, code: str, new_password: str) -> None:
    t = verify_otp(db, target, "reset", code)
    user = find_user(db, t)
    if not user:
        raise AppError("No account found.", code="no_account")
    problems = password_problems(new_password)
    if problems:
        raise AppError(problems[0], code="weak_password", details=problems)
    user.password_hash = hash_password(new_password)
    user.token_version += 1
    user.failed_login_count = 0
    user.locked_until = None
    db.execute(update(AuthSession).where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None)).values(revoked_at=utcnow()))
