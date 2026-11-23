"""Password hashing (Argon2id), JWT access tokens, opaque refresh tokens, TOTP MFA, field encryption."""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone

import jwt
import pyotp
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import settings

_ph = PasswordHasher()  # Argon2id with library-recommended parameters
JWT_ALG = "HS256"


# ---------------------------------------------------------------- passwords ----
def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password: str, hashed: str | None) -> bool:
    if not hashed:
        # constant-ish time dummy verify to reduce user-enumeration timing differences
        try:
            _ph.verify(_DUMMY_HASH, password)
        except VerificationError:
            pass
        return False
    try:
        return _ph.verify(hashed, password)
    except (VerificationError, InvalidHashError):
        return False


_DUMMY_HASH = _ph.hash("dummy-password-for-timing")


COMMON_PASSWORDS = {"password", "password123", "12345678", "123456789", "qwerty123", "iloveyou", "neet2026", "admin123"}


def password_problems(password: str) -> list[str]:
    problems = []
    if len(password) < settings.password_min_length:
        problems.append(f"Password must be at least {settings.password_min_length} characters")
    if password.lower() in COMMON_PASSWORDS:
        problems.append("Password is too common")
    classes = sum(bool(any(f(c) for c in password)) for f in (str.islower, str.isupper, str.isdigit))
    if classes < 2:
        problems.append("Use a mix of letters and numbers")
    return problems


# ---------------------------------------------------------------- tokens ----
def create_access_token(user_id: int, role: str, token_version: int, extra: dict | None = None) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "role": role,
        "tv": token_version,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.access_token_minutes)).timestamp()),
        "typ": "access",
        "jti": secrets.token_hex(8),
    }
    if extra:
        payload.update(extra)
    return jwt.encode(payload, settings.secret_key, algorithm=JWT_ALG)


def decode_access_token(token: str) -> dict:
    payload = jwt.decode(token, settings.secret_key, algorithms=[JWT_ALG], options={"require": ["exp", "sub"]})
    if payload.get("typ") != "access":
        raise jwt.InvalidTokenError("wrong token type")
    return payload


def create_purpose_token(subject: str, purpose: str, minutes: int = 10) -> str:
    """Short-lived token for multi-step flows (e.g. MFA challenge after password check)."""
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {"sub": subject, "typ": purpose, "exp": int((now + timedelta(minutes=minutes)).timestamp())},
        settings.secret_key,
        algorithm=JWT_ALG,
    )


def decode_purpose_token(token: str, purpose: str) -> str:
    payload = jwt.decode(token, settings.secret_key, algorithms=[JWT_ALG])
    if payload.get("typ") != purpose:
        raise jwt.InvalidTokenError("wrong token type")
    return payload["sub"]


def new_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def sha256_hex(value: str | bytes) -> str:
    if isinstance(value, str):
        value = value.encode()
    return hashlib.sha256(value).hexdigest()


def hmac_hex(value: str) -> str:
    """Keyed hash for OTP codes etc. (prevents offline brute force if DB leaks)."""
    return hmac.new(settings.secret_key.encode(), value.encode(), hashlib.sha256).hexdigest()


def generate_otp(length: int = 6) -> str:
    return "".join(secrets.choice("0123456789") for _ in range(length))


def constant_time_equals(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())


# ---------------------------------------------------------------- MFA ----
def new_totp_secret() -> str:
    return pyotp.random_base32()


def totp_uri(secret: str, account: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=account, issuer_name=settings.app_name)


def verify_totp(secret: str, code: str) -> bool:
    return pyotp.TOTP(secret).verify(code, valid_window=1)


# ---------------------------------------------------------------- encryption at rest ----
def _fernet() -> Fernet:
    key = settings.data_encryption_key
    if not key:
        # Development fallback derived from SECRET_KEY. Production config validation refuses this.
        key = base64.urlsafe_b64encode(hashlib.sha256(("enc:" + settings.secret_key).encode()).digest()).decode()
    return Fernet(key.encode())


def encrypt_str(value: str | None) -> str | None:
    if value is None:
        return None
    return _fernet().encrypt(value.encode()).decode()


def decrypt_str(token: str | None) -> str | None:
    if token is None:
        return None
    try:
        return _fernet().decrypt(token.encode()).decode()
    except InvalidToken:
        return None


def mask_secret(value: str | None) -> str | None:
    if not value:
        return None
    return value[:3] + "…" + value[-2:] if len(value) > 6 else "••••"
