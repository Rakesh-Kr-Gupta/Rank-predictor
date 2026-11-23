from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.config import settings
from app.core.db import get_db, utcnow
from app.core.deps import client_ip, current_user, rate_limit, user_perms
from app.core.errors import AppError, Unauthorized
from app.core.security import decrypt_str, encrypt_str, hash_password, new_totp_secret, password_problems, totp_uri, verify_password, verify_totp
from app.core.serialize import to_dict
from app.models import AuthSession, User
from app.services import auth as svc

router = APIRouter(prefix="/auth", tags=["auth"])
RL = Depends(rate_limit("auth", settings.rate_limit_auth))


class RegisterIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr | None = None
    phone: str | None = Field(None, max_length=20)
    password: str = Field(min_length=1, max_length=200)
    role: str = "student"
    accept_terms: bool
    accept_privacy: bool
    marketing_opt_in: bool = False
    whatsapp_opt_in: bool = False
    referral_code: str | None = Field(None, max_length=16)


class LoginIn(BaseModel):
    identifier: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=200)
    device: str | None = Field(None, max_length=200)


class OtpSendIn(BaseModel):
    target: str = Field(min_length=3, max_length=254)
    purpose: str = Field(pattern="^(login|register|verify|reset)$")


class OtpLoginIn(BaseModel):
    target: str = Field(min_length=3, max_length=254)
    code: str = Field(min_length=4, max_length=8)
    device: str | None = None


class MfaIn(BaseModel):
    mfa_token: str
    code: str = Field(min_length=6, max_length=8)
    device: str | None = None


class RefreshIn(BaseModel):
    refresh_token: str = Field(min_length=20, max_length=200)
    device: str | None = None


class ResetIn(BaseModel):
    target: str
    code: str
    new_password: str = Field(min_length=1, max_length=200)


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=1, max_length=200)


class CodeIn(BaseModel):
    code: str = Field(min_length=6, max_length=8)


class VerifyContactIn(BaseModel):
    target: str
    code: str


def me_payload(db: Session, user: User) -> dict:
    from app.services.billing import entitlements

    d = to_dict(user, exclude={"failed_login_count", "locked_until", "token_version"})
    d["permissions"] = user_perms(user)
    d["role_name"] = user.role.name if user.role else user.role_key
    d["is_staff"] = bool(user.role and user.role.is_staff)
    d["entitlements"] = entitlements(db, user)
    return d


@router.post("/register", status_code=201, dependencies=[RL])
def register(body: RegisterIn, request: Request, db: Session = Depends(get_db)):
    user = svc.register(db, full_name=body.full_name, email=body.email, phone=body.phone, password=body.password, role=body.role,
                        consents={"terms": body.accept_terms, "privacy": body.accept_privacy, "marketing": body.marketing_opt_in,
                                  "whatsapp": body.whatsapp_opt_in}, referral_code=body.referral_code,
                        ip=client_ip(request), ua=request.headers.get("user-agent"))
    tokens = svc.issue_tokens(db, user, device=request.headers.get("user-agent"), ip=client_ip(request))
    audit(db, "auth.register", actor_id=user.id, entity="user", entity_id=user.id, ip=client_ip(request))
    db.commit()
    return {**tokens, "user": me_payload(db, user)}


@router.post("/login", dependencies=[RL])
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    res = svc.password_login(db, body.identifier, body.password, device=body.device or request.headers.get("user-agent"), ip=client_ip(request))
    if "access_token" in res:
        user = svc.find_user(db, body.identifier)
        audit(db, "auth.login", actor_id=user.id, ip=client_ip(request))
        res["user"] = me_payload(db, user)
    db.commit()
    return res


@router.post("/mfa/verify", dependencies=[RL])
def mfa_verify(body: MfaIn, request: Request, db: Session = Depends(get_db)):
    res = svc.complete_mfa(db, body.mfa_token, body.code, device=body.device, ip=client_ip(request))
    db.commit()
    return res


@router.post("/otp/send", dependencies=[RL])
def otp_send(body: OtpSendIn, db: Session = Depends(get_db)):
    res = svc.send_otp(db, body.target, body.purpose)
    db.commit()
    return res


@router.post("/otp/login", dependencies=[RL])
def otp_login(body: OtpLoginIn, request: Request, db: Session = Depends(get_db)):
    res = svc.otp_login(db, body.target, body.code, device=body.device, ip=client_ip(request))
    if "access_token" in res:
        res["user"] = me_payload(db, svc.find_user(db, body.target))
    db.commit()
    return res


@router.post("/verify-contact", dependencies=[RL])
def verify_contact(body: VerifyContactIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    t = svc.verify_otp(db, body.target, "verify", body.code)
    if "@" in t:
        if t != user.email:
            raise AppError("This email is not on your account.")
        user.email_verified = True
    else:
        if t != user.phone:
            raise AppError("This number is not on your account.")
        user.phone_verified = True
    db.commit()
    return {"email_verified": user.email_verified, "phone_verified": user.phone_verified}


@router.post("/refresh", dependencies=[RL])
def refresh(body: RefreshIn, request: Request, db: Session = Depends(get_db)):
    res = svc.refresh(db, body.refresh_token, device=body.device, ip=client_ip(request))
    db.commit()
    return res


@router.post("/logout")
def logout(body: RefreshIn, db: Session = Depends(get_db)):
    svc.logout(db, body.refresh_token)
    db.commit()
    return {"status": "signed_out"}


@router.post("/password/reset", dependencies=[RL])
def reset(body: ResetIn, db: Session = Depends(get_db)):
    svc.reset_password(db, body.target, body.code, body.new_password)
    db.commit()
    return {"status": "password_updated"}


@router.get("/me")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return me_payload(db, user)


@router.post("/password/change")
def change_password(body: ChangePasswordIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not verify_password(body.current_password, user.password_hash):
        raise Unauthorized("Current password is incorrect.", code="invalid_credentials")
    problems = password_problems(body.new_password)
    if problems:
        raise AppError(problems[0], code="weak_password", details=problems)
    user.password_hash = hash_password(body.new_password)
    user.token_version += 1
    tokens = svc.issue_tokens(db, user, device=request.headers.get("user-agent"), ip=client_ip(request))
    audit(db, "auth.password_change", actor_id=user.id)
    db.commit()
    return tokens


@router.get("/sessions")
def sessions(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(AuthSession).where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None), AuthSession.expires_at > utcnow())
                      .order_by(AuthSession.last_used_at.desc())).all()
    return [{"id": s.id, "device": s.device, "ip": s.ip, "created_at": s.created_at.isoformat(),
             "last_used_at": s.last_used_at.isoformat() if s.last_used_at else None} for s in rows]


@router.delete("/sessions/{sid}")
def revoke_session(sid: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    s = db.get(AuthSession, sid)
    if not s or s.user_id != user.id:
        raise AppError("Session not found.", code="not_found", status_code=404)
    s.revoked_at = utcnow()
    db.commit()
    return {"status": "revoked"}


@router.post("/sessions/revoke-all")
def revoke_all(user: User = Depends(current_user), db: Session = Depends(get_db)):
    for s in db.scalars(select(AuthSession).where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))):
        s.revoked_at = utcnow()
    user.token_version += 1
    audit(db, "auth.revoke_all", actor_id=user.id)
    db.commit()
    return {"status": "all_sessions_revoked"}


@router.post("/mfa/setup")
def mfa_setup(user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.mfa_enabled:
        raise AppError("Two-factor authentication is already enabled.")
    secret = new_totp_secret()
    user.mfa_secret_enc = encrypt_str(secret)
    db.commit()
    return {"secret": secret, "otpauth_uri": totp_uri(secret, user.email or user.phone or str(user.id))}


@router.post("/mfa/enable")
def mfa_enable(body: CodeIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    secret = decrypt_str(user.mfa_secret_enc)
    if not secret or not verify_totp(secret, body.code):
        raise AppError("Invalid code. Check your authenticator app's time and try again.", code="invalid_mfa_code")
    user.mfa_enabled = True
    audit(db, "auth.mfa_enabled", actor_id=user.id)
    db.commit()
    return {"mfa_enabled": True}


@router.post("/mfa/disable")
def mfa_disable(body: CodeIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    secret = decrypt_str(user.mfa_secret_enc)
    if not user.mfa_enabled or not secret or not verify_totp(secret, body.code):
        raise AppError("Invalid code.", code="invalid_mfa_code")
    user.mfa_enabled, user.mfa_secret_enc = False, None
    audit(db, "auth.mfa_disabled", actor_id=user.id)
    db.commit()
    return {"mfa_enabled": False}
