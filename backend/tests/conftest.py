"""Test fixtures. Uses a dedicated PostgreSQL test database (DATABASE_URL_TEST).

All admission records created here are SYNTHETIC test fixtures, used only inside the test database
to exercise the engines. They are never seeded into development/production databases.
"""
from __future__ import annotations

import os
import tempfile

os.environ["DATABASE_URL"] = os.environ.get("DATABASE_URL_TEST", "postgresql+psycopg://postgres@localhost:5432/praveshiq_test")
if "test" not in os.environ["DATABASE_URL"].rsplit("/", 1)[-1]:
    raise SystemExit("Refusing to run tests: DATABASE_URL_TEST must point at a database whose name contains 'test'.")
os.environ["ENVIRONMENT"] = "test"
os.environ["STORAGE_LOCAL_PATH"] = tempfile.mkdtemp(prefix="piq-test-")
os.environ["ANTHROPIC_API_KEY"] = ""
os.environ["GEMINI_API_KEY"] = ""
os.environ["RAZORPAY_KEY_ID"] = "rzp_test_dummy"
os.environ["RAZORPAY_KEY_SECRET"] = "test_secret_key"
os.environ["RAZORPAY_WEBHOOK_SECRET"] = "test_webhook_secret"
os.environ["COMPANY_STATE_CODE"] = "MH"
os.environ["COMPANY_GSTIN"] = "27ABCDE1234F1Z5"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.core.db import SessionLocal, engine  # noqa: E402
from app.core.ratelimit import limiter  # noqa: E402
from app.core.security import create_access_token, hash_password  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Base, User  # noqa: E402
from app.seeds import seed  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _schema():
    with engine.begin() as c:
        c.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public;"))
    Base.metadata.create_all(engine)
    yield


@pytest.fixture(autouse=True)
def _clean(_schema):
    tables = ", ".join(f'"{t.name}"' for t in reversed(Base.metadata.sorted_tables))
    with engine.begin() as c:
        c.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    with SessionLocal() as db:
        seed(db)
    limiter.reset()
    yield


@pytest.fixture
def db():
    s = SessionLocal()
    yield s
    s.close()


@pytest.fixture
def client():
    return TestClient(app, headers={"x-test-no-ratelimit": "1"})


@pytest.fixture
def raw_client():
    return TestClient(app)


def make_user(db, role="student", email=None, name="Test Student", password="Str0ng-Passw0rd"):
    email = email or f"{role}{db.query(User).count() + 1}@example.com"
    u = User(email=email, full_name=name, role_key=role, password_hash=hash_password(password), email_verified=True)
    db.add(u)
    db.commit()
    return u


def auth(u: User) -> dict:
    return {"Authorization": f"Bearer {create_access_token(u.id, u.role_key, u.token_version)}"}


@pytest.fixture
def student(db):
    from app.models import StudentProfile

    u = make_user(db, "student", name="Asha Verma")
    db.add(StudentProfile(user_id=u.id))
    db.commit()
    return u


@pytest.fixture
def admin(db):
    return make_user(db, "super_admin", name="Root Admin")


# ---------------------------------------------------------------- synthetic fixtures ----
def synthetic_dataset(db, *, years=(2021, 2022, 2023, 2024), n_colleges=6):
    """Build a SYNTHETIC, internally consistent dataset for engine tests (test DB only)."""
    from app.models import College, CounsellingAuthority, Cutoff, ExamYearStat, FeeRecord, MarksRankPoint

    db.add(CounsellingAuthority(code="MH_TEST", name="Test State Authority", level="state", state_code="MH", exams=["NEET_UG"]))
    db.flush()
    pub = {"publish_status": "published", "verification_status": "verified"}
    appeared = {y: 1_500_000 + (y - 2021) * 100_000 for y in years}
    for y in years:
        db.add(ExamYearStat(exam_code="NEET_UG", year=y, appeared=appeared[y], **pub))
        # monotone synthetic curve: rank grows as marks fall
        for m in range(720, 99, -20):
            frac = ((720 - m) / 620) ** 2.2
            rank = max(1, int(frac * appeared[y] * 0.6))
            db.add(MarksRankPoint(exam_code="NEET_UG", year=y, marks=m, rank=rank, **pub))
    cols = []
    for i in range(n_colleges):
        c = College(slug=f"test-college-{i}", name=f"Test Medical College {i}", official_code=f"T{i:03d}", state_code="MH" if i % 2 == 0 else "KA",
                    city="Pune" if i % 2 == 0 else "Mysuru", institution_type="government" if i < 4 else "private", **pub)
        db.add(c)
        cols.append(c)
    db.flush()
    for i, c in enumerate(cols):
        for y in years:
            base = 2000 * (i + 1) + (y - years[0]) * 100
            db.add(Cutoff(year=y, college_id=c.id, course_code="MBBS", authority_code="MCC", quota_code="AIQ", category_code="GEN", round="R1",
                          opening_rank=base // 2, closing_rank=base, **pub))
            db.add(Cutoff(year=y, college_id=c.id, course_code="MBBS", authority_code="MCC", quota_code="AIQ", category_code="GEN", round="R2",
                          opening_rank=base // 2, closing_rank=int(base * 1.2), **pub))
            if c.state_code == "MH":
                db.add(Cutoff(year=y, college_id=c.id, course_code="MBBS", authority_code="MH_TEST", quota_code="SQ", category_code="GEN", round="R1",
                              closing_rank=base * 3, **pub))
        db.add(FeeRecord(college_id=c.id, course_code="MBBS", year=years[-1], quota_code="AIQ", tuition_per_year=100_000 * (i + 1), hostel_per_year=50_000, **pub))
    db.commit()
    return cols
