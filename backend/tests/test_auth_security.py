from datetime import timedelta

import jwt
import pyotp

from app.core.config import settings
from app.core.db import utcnow
from app.models import AuthSession, Consent, User
from tests.conftest import auth, make_user


def register(client, email="new@example.com", password="Str0ng-Passw0rd", **kw):
    body = {"full_name": "New Student", "email": email, "password": password, "accept_terms": True, "accept_privacy": True, **kw}
    return client.post("/api/v1/auth/register", json=body)


def test_register_login_me_and_consent(client, db):
    r = register(client)
    assert r.status_code == 201, r.text
    tok = r.json()["access_token"]
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok}"}).json()
    assert me["role_key"] == "student" and "portal:student" in me["permissions"]
    assert me["entitlements"]["tier"] == 0
    assert db.query(Consent).filter_by(purpose="terms", granted=True).count() == 1
    assert client.post("/api/v1/auth/login", json={"identifier": "new@example.com", "password": "Str0ng-Passw0rd"}).status_code == 200


def test_register_validation(client):
    assert register(client, password="short").json()["error"]["code"] == "weak_password"
    assert register(client, email="x@example.com", accept_terms=False).json()["error"]["code"] == "consent_required"
    assert register(client, role="super_admin").json()["error"]["code"] == "invalid_role"  # no self-signup as staff
    assert register(client).status_code == 201
    assert register(client).json()["error"]["code"] == "email_taken"


def test_lockout_after_failed_logins(client, db):
    make_user(db, email="lock@example.com")
    for _ in range(8):
        assert client.post("/api/v1/auth/login", json={"identifier": "lock@example.com", "password": "wrong-password1"}).status_code == 401
    r = client.post("/api/v1/auth/login", json={"identifier": "lock@example.com", "password": "Str0ng-Passw0rd"})
    assert r.status_code == 423


def test_unknown_user_and_wrong_password_same_error(client, db):
    make_user(db, email="u1@example.com")
    a = client.post("/api/v1/auth/login", json={"identifier": "u1@example.com", "password": "wrong-pass1"}).json()["error"]
    b = client.post("/api/v1/auth/login", json={"identifier": "nobody@example.com", "password": "wrong-pass1"}).json()["error"]
    assert a["code"] == b["code"] == "invalid_credentials" and a["message"] == b["message"]


def test_otp_login_flow(client, db):
    make_user(db, email="otp@example.com")
    r = client.post("/api/v1/auth/otp/send", json={"target": "otp@example.com", "purpose": "login"}).json()
    assert r["dev_otp"] and "not configured" in r["dev_note"]
    bad = client.post("/api/v1/auth/otp/login", json={"target": "otp@example.com", "code": "000000" if r["dev_otp"] != "000000" else "111111"})
    assert bad.json()["error"]["code"] == "otp_invalid"
    ok = client.post("/api/v1/auth/otp/login", json={"target": "otp@example.com", "code": r["dev_otp"]})
    assert ok.status_code == 200 and ok.json()["access_token"]
    # code is single-use
    again = client.post("/api/v1/auth/otp/login", json={"target": "otp@example.com", "code": r["dev_otp"]})
    assert again.status_code == 400


def test_refresh_rotation_and_reuse_detection(client, db):
    tokens = register(client).json()
    r1 = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert r1.status_code == 200
    # reusing the old (rotated) refresh token revokes every session
    r2 = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert r2.json()["error"]["code"] == "refresh_reuse"
    r3 = client.post("/api/v1/auth/refresh", json={"refresh_token": r1.json()["refresh_token"]})
    assert r3.status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {r1.json()['access_token']}"}).json()["error"]["code"] == "token_revoked"


def test_mfa_enrolment_and_login(client, db):
    u = make_user(db, email="mfa@example.com")
    h = auth(u)
    secret = client.post("/api/v1/auth/mfa/setup", headers=h).json()["secret"]
    assert client.post("/api/v1/auth/mfa/enable", headers=h, json={"code": "123456"}).status_code == 400
    assert client.post("/api/v1/auth/mfa/enable", headers=h, json={"code": pyotp.TOTP(secret).now()}).json()["mfa_enabled"]
    r = client.post("/api/v1/auth/login", json={"identifier": "mfa@example.com", "password": "Str0ng-Passw0rd"}).json()
    assert r["mfa_required"] and "access_token" not in r
    ok = client.post("/api/v1/auth/mfa/verify", json={"mfa_token": r["mfa_token"], "code": pyotp.TOTP(secret).now()})
    assert ok.status_code == 200 and ok.json()["access_token"]


def test_password_reset_revokes_sessions(client, db):
    tokens = register(client, email="reset@example.com").json()
    otp = client.post("/api/v1/auth/otp/send", json={"target": "reset@example.com", "purpose": "reset"}).json()["dev_otp"]
    assert client.post("/api/v1/auth/password/reset", json={"target": "reset@example.com", "code": otp, "new_password": "N3w-Passw0rd!"}).status_code == 200
    assert client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}).status_code == 401
    assert client.post("/api/v1/auth/login", json={"identifier": "reset@example.com", "password": "N3w-Passw0rd!"}).status_code == 200


def test_invalid_expired_and_tampered_tokens(client, db):
    u = make_user(db)
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer garbage"}).status_code == 401
    expired = jwt.encode({"sub": str(u.id), "typ": "access", "tv": 0, "exp": int((utcnow() - timedelta(minutes=1)).timestamp())}, settings.secret_key, algorithm="HS256")
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"}).json()["error"]["code"] == "token_expired"
    forged = jwt.encode({"sub": str(u.id), "typ": "access", "tv": 0, "role": "super_admin", "exp": 9999999999}, "attacker-key-attacker-key-attacker-key!", algorithm="HS256")
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {forged}"}).status_code == 401
    none_alg = jwt.encode({"sub": str(u.id), "typ": "access", "tv": 0, "exp": 9999999999}, None, algorithm="none")
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {none_alg}"}).status_code == 401


def test_rbac_student_cannot_reach_admin(client, student):
    h = auth(student)
    for path in ("/api/v1/admin/dashboard", "/api/v1/admin/users", "/api/v1/admin/r/colleges", "/api/v1/admin/roles", "/api/v1/review/documents"):
        assert client.get(path, headers=h).status_code == 403, path
    assert client.post("/api/v1/admin/r/plans", headers=h, json={"code": "hack", "name": "x"}).status_code == 403


def test_role_escalation_blocked(client, db):
    ua = make_user(db, "support_admin")
    target = make_user(db, "student")
    # support admin lacks users:write
    assert client.patch(f"/api/v1/admin/users/{target.id}", headers=auth(ua), json={"role_key": "super_admin"}).status_code == 403
    finance = make_user(db, "finance_admin")
    from app.models import Role

    r = db.query(Role).filter_by(key="finance_admin").one()
    r.permissions = r.permissions + ["users:write"]
    db.commit()
    db.refresh(finance)
    res = client.patch(f"/api/v1/admin/users/{target.id}", headers=auth(finance), json={"role_key": "super_admin"})
    assert res.status_code == 403 and "super admin" in res.json()["error"]["message"]


def test_suspended_user_blocked_and_sessions_revoked(client, db, admin):
    u = make_user(db)
    h = auth(u)
    assert client.get("/api/v1/auth/me", headers=h).status_code == 200
    client.patch(f"/api/v1/admin/users/{u.id}", headers=auth(admin), json={"status": "suspended"})
    assert client.get("/api/v1/auth/me", headers=h).status_code in (401, 403)


def test_sql_injection_payloads_are_inert(client, db):
    for q in ("' OR 1=1 --", "\"; DROP TABLE users; --", "%' UNION SELECT password_hash FROM users --"):
        r = client.get("/api/v1/public/colleges", params={"q": q})
        assert r.status_code == 200 and r.json()["total"] == 0
    assert db.query(User).count() >= 0  # users table still exists


def test_security_headers(client):
    r = client.get("/api/v1/health")
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["x-frame-options"] == "DENY"
    assert "default-src 'none'" in r.headers["content-security-policy"]
    assert r.headers["x-request-id"]


def test_rate_limiting_on_auth(raw_client, db):
    codes = [raw_client.post("/api/v1/auth/login", json={"identifier": "rl@example.com", "password": "whatever-1"}).status_code for _ in range(14)]
    assert 429 in codes


def test_sessions_list_and_revoke(client, db):
    tokens = register(client, email="sess@example.com").json()
    h = {"Authorization": f"Bearer {tokens['access_token']}"}
    sessions = client.get("/api/v1/auth/sessions", headers=h).json()
    assert len(sessions) == 1
    assert client.delete(f"/api/v1/auth/sessions/{sessions[0]['id']}", headers=h).status_code == 200
    assert db.query(AuthSession).filter(AuthSession.revoked_at.is_not(None)).count() == 1


def test_error_envelope_on_validation(client):
    r = client.post("/api/v1/auth/login", json={"identifier": "a"})
    body = r.json()
    assert r.status_code == 422 and body["error"]["code"] == "validation_error" and body["error"]["details"]
