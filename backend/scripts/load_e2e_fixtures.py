"""Load SYNTHETIC fixtures into an isolated E2E/demo database for automated browser tests.

Refuses to run unless the target database name contains 'e2e' or 'test'. The records are clearly
named "Test Medical College N" and use made-up numbers; they must never be loaded into production.

    DATABASE_URL=postgresql+psycopg://postgres@localhost:5432/praveshiq_e2e python scripts/load_e2e_fixtures.py
"""
from __future__ import annotations

import os
import sys
from datetime import timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

url = os.environ.get("DATABASE_URL", "")
dbname = url.rsplit("/", 1)[-1]
if "e2e" not in dbname and "test" not in dbname:
    raise SystemExit(f"Refusing to load synthetic fixtures into '{dbname}'. Use a database named *_e2e or *_test.")

from app.core.db import SessionLocal, engine, utcnow  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.models import (  # noqa: E402
    Base, College, CollegeCourse, Chapter, CounsellingAuthority, CounsellingCase, CounsellingEvent, Cutoff, ExamYearStat, FeeRecord, MarksRankPoint, MentorProfile,
    MentorSlot, MockTest, Question, SeatMatrixEntry, StudentDocument, StudentProfile, User,
)
from app.seeds import seed  # noqa: E402
from app.services.rank import train  # noqa: E402

PW = os.environ.get("E2E_PASSWORD", "E2e-Passw0rd!")


def main() -> None:
    from app.core.ratelimit import limiter

    limiter.reset()  # fresh rate-limit windows so repeated test runs are deterministic
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    db = SessionLocal()
    seed(db)
    pub = {"publish_status": "published", "verification_status": "verified", "verified_at": utcnow()}
    db.add(CounsellingAuthority(code="MH_TEST", name="Test State Counselling Authority (fixture)", level="state", state_code="MH", exams=["NEET_UG"]))
    years = (2021, 2022, 2023, 2024)
    for y in years:
        appeared = 1_500_000 + (y - 2021) * 100_000
        db.add(ExamYearStat(exam_code="NEET_UG", year=y, appeared=appeared, notes="SYNTHETIC TEST FIXTURE", **pub))
        for m in range(720, 99, -10):
            db.add(MarksRankPoint(exam_code="NEET_UG", year=y, marks=m, rank=max(1, int(((720 - m) / 620) ** 2.2 * appeared * 0.6)), **pub))
    cols = []
    cities = [("MH", "Pune"), ("KA", "Mysuru"), ("MH", "Nagpur"), ("TN", "Madurai"), ("RJ", "Jaipur"), ("MH", "Mumbai"), ("UP", "Lucknow"), ("KL", "Kochi")]
    for i, (st, city) in enumerate(cities):
        c = College(slug=f"test-medical-college-{i}", name=f"Test Medical College {i}", official_code=f"TST{i:03d}", state_code=st, city=city,
                    institution_type="government" if i < 5 else "private", established_year=1960 + i * 7, hospital_beds=500 + i * 150,
                    hostel_available=True, bond_years=1 if i % 3 == 0 else None, description="Synthetic test fixture — not a real institution.",
                    last_verified_at=utcnow(), **pub)
        db.add(c)
        cols.append(c)
    db.flush()
    for i, c in enumerate(cols):
        db.add(CollegeCourse(college_id=c.id, course_code="MBBS", year=2024, intake=100 + 50 * (i % 3), **pub))
        for y in years:
            base = 2500 * (i + 1) + (y - years[0]) * 150
            for r, mult in (("R1", 1.0), ("R2", 1.2), ("R3", 1.35)):
                db.add(Cutoff(year=y, college_id=c.id, course_code="MBBS", authority_code="MCC", quota_code="AIQ", category_code="GEN", round=r,
                              opening_rank=base // 3, closing_rank=int(base * mult), **pub))
                db.add(Cutoff(year=y, college_id=c.id, course_code="MBBS", authority_code="MCC", quota_code="AIQ", category_code="OBC", round=r,
                              closing_rank=int(base * mult * 1.6), **pub))
            if c.state_code == "MH":
                db.add(Cutoff(year=y, college_id=c.id, course_code="MBBS", authority_code="MH_TEST", quota_code="SQ", category_code="GEN", round="R1", closing_rank=base * 4, **pub))
        db.add(FeeRecord(college_id=c.id, course_code="MBBS", year=2024, quota_code="AIQ", tuition_per_year=(15_000 if i < 5 else 900_000 + 100_000 * i), hostel_per_year=60_000, **pub))
        for v, seats in ((1, 15), (2, 15 + (i % 2) * 3)):
            db.add(SeatMatrixEntry(year=2024, round="R1", matrix_version=v, college_id=c.id, course_code="MBBS", authority_code="MCC", quota_code="AIQ", category_code="GEN",
                                   seats=seats, change_type="initial" if v == 1 else ("added" if i % 2 else "revised"), **pub))
    now = utcnow()
    db.add(CounsellingEvent(authority_code="MCC", year=now.year, round="R1", event_type="choice_filling", title="Round 1 choice filling (test fixture)",
                            starts_at=now, ends_at=now + timedelta(days=3), **pub))
    users = {}
    for role, email, name in (("super_admin", "admin@e2e.example.com", "E2E Admin"), ("student", "student@e2e.example.com", "Asha Verma"),
                              ("parent", "parent@e2e.example.com", "Sunita Verma"), ("mentor", "mentor@e2e.example.com", "Dr Rohan Mehta"),
                              ("counsellor", "counsellor@e2e.example.com", "Priya Counsellor"), ("data_admin", "data@e2e.example.com", "Data Admin")):
        u = User(email=email, full_name=name, role_key=role, password_hash=hash_password(PW), email_verified=True)
        db.add(u)
        users[role] = u
    db.flush()
    db.add(StudentProfile(user_id=users["student"].id, exam_year=now.year, marks=610, air=9000, category_code="GEN", domicile_state="MH", budget_per_year_inr=300_000,
                          preferred_states=["MH", "KA"], preferred_courses=["MBBS"]))
    db.add(MentorProfile(user_id=users["mentor"].id, headline="NEET UG counselling mentor (test fixture)", bio="Synthetic mentor profile for automated tests.",
                         specializations=["NEET UG", "MCC"], languages=["English", "Hindi"], experience_years=6, session_price_paise=0, verification_status="verified", is_listed=True))
    # A case assigned to the counsellor, with one document awaiting review (no file: status only).
    db.add(CounsellingCase(user_id=users["student"].id, authority_code="MH_TEST", course_code="MBBS", year=now.year, assigned_counsellor_id=users["counsellor"].id))
    db.add(StudentDocument(user_id=users["student"].id, doc_type="class12", filename="fixture-class12.pdf", storage_key="fixtures/missing.pdf",
                           mime="application/pdf", size_bytes=1, sha256="0" * 64, status="pending_manual_review"))
    for d in range(1, 4):
        db.add(MentorSlot(mentor_id=users["mentor"].id, starts_at=now + timedelta(days=d, hours=2), ends_at=now + timedelta(days=d, hours=2, minutes=30)))
    ch = db.query(Chapter).filter_by(name="Units and Measurements").first()
    qids = []
    for k in range(5):
        q = Question(chapter_id=ch.id, stem=f"[Test fixture] Which option is labelled 'correct' in item {k + 1}?", options=["wrong", "correct", "wrong", "wrong"],
                     correct_index=1, explanation="Fixture explanation.", review_status="approved")
        db.add(q)
        db.flush()
        qids.append(q.id)
    db.add(MockTest(title="Fixture chapter test", kind="chapter", duration_minutes=10, question_ids=qids, is_published=True))
    db.commit()
    mv = train(db, "NEET_UG")
    db.commit()
    print("E2E fixtures loaded:", len(cols), "colleges; rank model MAPE", mv.metrics.get("mape"))
    print("Accounts (password from E2E_PASSWORD):", ", ".join(u.email for u in users.values()))


if __name__ == "__main__":
    main()
