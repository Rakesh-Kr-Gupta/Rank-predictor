"""FastAPI dependencies: DB session, current user, permission guards, rate-limit guards."""
from __future__ import annotations

import ipaddress
from functools import lru_cache
from collections.abc import Callable

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import get_db
from app.core.errors import Forbidden, Unauthorized
from app.core.ratelimit import enforce
from app.core.rbac import has_permission
from app.core.security import decode_access_token
from app.models import User

bearer = HTTPBearer(auto_error=False)


@lru_cache(maxsize=1)
def _trusted_networks() -> tuple:
    nets = []
    for part in settings.trusted_proxies.split(","):
        part = part.strip()
        if part:
            try:
                nets.append(ipaddress.ip_network(part, strict=False))
            except ValueError:
                pass
    return tuple(nets)


def _is_trusted_peer(host: str) -> bool:
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return any(ip in n for n in _trusted_networks())


def client_ip(request: Request) -> str:
    """Client address for rate limiting/audit. X-Forwarded-For is honoured only when the direct peer is a
    trusted reverse proxy (nginx overwrites it with $remote_addr), so clients can't spoof it to dodge limits."""
    peer = request.client.host if request.client else "unknown"
    fwd = request.headers.get("x-forwarded-for")
    if fwd and _is_trusted_peer(peer):
        return fwd.split(",")[0].strip()[:64]
    return peer


def _load_user(db: Session, token: str) -> User:
    try:
        payload = decode_access_token(token)
    except jwt.ExpiredSignatureError as exc:
        raise Unauthorized("Session expired. Please sign in again.", code="token_expired") from exc
    except jwt.InvalidTokenError as exc:
        raise Unauthorized("Invalid authentication token.") from exc
    user = db.get(User, int(payload["sub"]))
    if not user or user.deleted_at is not None:
        raise Unauthorized("Account not found.")
    if user.status != "active":
        raise Forbidden("This account is not active.", code="account_inactive")
    if payload.get("tv") != user.token_version:
        raise Unauthorized("Session was revoked. Please sign in again.", code="token_revoked")
    return user


def current_user(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if not creds:
        raise Unauthorized("Authentication required.")
    user = _load_user(db, creds.credentials)
    request.state.user_id = user.id
    return user


def optional_user(
    request: Request,
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User | None:
    if not creds:
        return None
    try:
        user = _load_user(db, creds.credentials)
    except (Unauthorized, Forbidden):
        return None
    request.state.user_id = user.id
    return user


def user_perms(user: User) -> list[str]:
    return list(user.role.permissions or []) if user.role else []


def require(*perms: str) -> Callable[..., User]:
    """Dependency factory: user must hold ALL listed permissions."""

    def _dep(user: User = Depends(current_user)) -> User:
        held = user_perms(user)
        for p in perms:
            if not has_permission(held, p):
                raise Forbidden("You do not have permission to perform this action.")
        return user

    return _dep


def require_any(*perms: str) -> Callable[..., User]:
    def _dep(user: User = Depends(current_user)) -> User:
        held = user_perms(user)
        if not any(has_permission(held, p) for p in perms):
            raise Forbidden("You do not have permission to perform this action.")
        return user

    return _dep


def rate_limit(scope: str, rate: str | None = None) -> Callable[..., None]:
    def _dep(request: Request) -> None:
        if settings.environment == "test" and request.headers.get("x-test-no-ratelimit") == "1":
            return
        uid = getattr(request.state, "user_id", None)
        key = f"{scope}:{uid or client_ip(request)}"
        enforce(key, rate or settings.rate_limit_default)

    return _dep
