"""Public discovery, student workflows (choice list, counselling, tasks), parent consent, counsellor scope, DPDP, admin dashboard."""
from datetime import timedelta

from app.core.db import utcnow
from app.models import (AIMemory, BlogPost, CounsellingCase, CounsellingEvent, DataRequest, Notification, Plan, SeatMatrixEntry, StudentProfile,
                        Subscription, User)
from app.services import jobs
from tests.conftest import auth, make_user, synthetic_dataset


def premium(db, u):
    db.add(Subscription(user_id=u.id, plan_id=db.query(Plan).filter_by(code="premium").one().id, status="active", starts_at=utcnow(), ends_at=utcnow() + timedelta(days=30)))
    db.commit()


def test_public_college_search_filters_pagination_detail(client, db):
    synthetic_dataset(db)
    r = client.get("/api/v1/public/colleges", params={"state": "MH", "page_size": 2, "sort": "name"}).json()
    assert r["total"] == 3 and len(r["items"]) == 2 and r["pages"] == 2
    assert client.get("/api/v1/public/colleges", params={"type": "private"}).json()["total"] == 2
    assert client.get("/api/v1/public/colleges", params={"max_tuition": 150000}).json()["total"] == 1
    assert client.get("/api/v1/public/colleges", params={"rank": 9000, "quota": "AIQ"}).json()["total"] >= 2
    assert client.get("/api/v1/public/colleges", params={"page_size": 500}).status_code == 422  # bounded page size
    d = client.get("/api/v1/public/colleges/test-college-0").json()
    assert d["cutoff_trends"] and d["fees"][0]["year"] == 2024 and "disclaimer" in d
    assert client.get("/api/v1/public/colleges/does-not-exist").status_code == 404
    cut = client.get("/api/v1/public/colleges/test-college-0/cutoffs", params={"year": 2024, "round": "R1"}).json()
    assert cut["total"] == 2


def test_college_finder_course_rank_and_sort_on_official_cutoff_data(client, db):
    """Official data loads cutoffs but no intake rows: course, "match my rank" and sorting must still work."""
    from app.models import College, Cutoff

    cols = synthetic_dataset(db)
    pub = {"publish_status": "published", "verification_status": "verified"}
    dental = College(slug="amc-dental", name="amc dental college", state_code="GJ", institution_type="government", **pub)
    stray_only = College(slug="stray-only", name="ZZ Stray Only College", state_code="GJ", institution_type="private", **pub)
    old = College(slug="old-year", name="Old Year College", state_code="GJ", institution_type="government", **pub)
    db.add_all([dental, stray_only, old])
    db.flush()
    db.add_all([
        Cutoff(year=2024, college_id=dental.id, course_code="BDS", authority_code="MCC", quota_code="AIQ", category_code="GEN", round="R1", closing_rank=90_000, **pub),
        # high closing rank only in a stray round or on an NRI seat: not a match for an ordinary student
        Cutoff(year=2024, college_id=stray_only.id, course_code="MBBS", authority_code="MCC", quota_code="AIQ", category_code="GEN", round="R1", closing_rank=1_000, **pub),
        Cutoff(year=2024, college_id=stray_only.id, course_code="MBBS", authority_code="MCC", quota_code="AIQ", category_code="GEN", round="STRAY", closing_rank=900_000, **pub),
        Cutoff(year=2024, college_id=stray_only.id, course_code="MBBS", authority_code="MCC", quota_code="NRI", category_code="GEN", round="R1", closing_rank=800_000, **pub),
        # a college whose latest published year is older than the newest year in the data still counts
        Cutoff(year=2022, college_id=old.id, course_code="MBBS", authority_code="MCC", quota_code="AIQ", category_code="GEN", round="R1", closing_rank=700_000, **pub),
        # a stray round must not become the year's point in the trend
        Cutoff(year=2024, college_id=cols[0].id, course_code="MBBS", authority_code="MCC", quota_code="AIQ", category_code="GEN", round="STRAY", closing_rank=999_999, **pub),
    ])
    db.commit()
    get = lambda **p: client.get("/api/v1/public/colleges", params={"page_size": 50, **p}).json()  # noqa: E731
    bds = get(course="BDS")
    assert [c["slug"] for c in bds["items"]] == ["amc-dental"] and bds["items"][0]["courses"] == ["BDS"]
    assert get(course="MBBS")["total"] == len(cols) + 2
    big = {c["slug"] for c in get(rank=500_000)["items"]}
    assert big == {"old-year"}
    assert {c["slug"] for c in get(rank=500_000, quota="NRI")["items"]} == {"stray-only"}
    names = [c["name"] for c in get(sort="name")["items"]]
    assert names == sorted(names, key=str.lower) and names[0] == "amc dental college"
    trend = client.get(f"/api/v1/public/colleges/{cols[0].slug}").json()["cutoff_trends"][0]
    assert (trend["course_code"], trend["quota_code"], trend["category_code"]) == ("MBBS", "AIQ", "GEN")
    assert {p["round"] for p in trend["points"]} == {"R2"}


def test_cutoff_explorer_respects_plan_years(client, db, student):
    synthetic_dataset(db)
    free = client.get("/api/v1/public/cutoffs", params={"page_size": 100}).json()
    assert {i["year"] for i in free["items"]} == {2023, 2024} and free["plan_years_limit"] == 2
    assert client.get("/api/v1/public/cutoffs", params={"year": 2021}).status_code == 402
    premium(db, student)
    full = client.get("/api/v1/public/cutoffs", headers=auth(student), params={"year": 2021}).json()
    assert full["total"] > 0


def test_seat_matrix_versions_and_diff(client, db):
    cols = synthetic_dataset(db)
    pub = {"publish_status": "published", "verification_status": "verified"}
    db.add(SeatMatrixEntry(year=2024, round="R1", matrix_version=1, college_id=cols[0].id, course_code="MBBS", authority_code="MCC", quota_code="AIQ", category_code="GEN", seats=10, **pub))
    db.add(SeatMatrixEntry(year=2024, round="R1", matrix_version=2, college_id=cols[0].id, course_code="MBBS", authority_code="MCC", quota_code="AIQ", category_code="GEN", seats=15, change_type="added", **pub))
    db.add(SeatMatrixEntry(year=2024, round="R1", matrix_version=2, college_id=cols[1].id, course_code="MBBS", authority_code="MCC", quota_code="AIQ", category_code="GEN", seats=5, change_type="added", **pub))
    db.commit()
    sm = client.get("/api/v1/public/seat-matrix", params={"year": 2024, "version": 2}).json()
    assert sm["total_seats"] == 20 and len(sm["versions"]) == 2
    diff = client.get("/api/v1/public/seat-matrix/diff", params={"year": 2024, "round": "R1", "from_version": 1, "to_version": 2}).json()
    types = sorted(c["type"] for c in diff["changes"])
    assert types == ["added", "modified"]


def test_compare_limit_and_sitemap(client, db):
    cols = synthetic_dataset(db)
    ids = ",".join(str(c.id) for c in cols[:3])
    assert client.get("/api/v1/public/compare", params={"ids": ids}).status_code == 402
    assert len(client.get("/api/v1/public/compare", params={"ids": ids.rsplit(",", 1)[0]}).json()["colleges"]) == 2
    sm = client.get("/api/v1/public/sitemap").json()
    assert len(sm["colleges"]) == 6 and {s["slug"] for s in sm["states"]} == {"maharashtra", "karnataka"}  # no thin state pages


def test_contact_form_honeypot_and_consent(client):
    base = {"name": "Parent", "email": "p@example.com", "message": "Need help with counselling", "consent_contact": True}
    assert client.post("/api/v1/public/contact", json=base).status_code == 201
    assert client.post("/api/v1/public/contact", json={**base, "website": "spam"}).status_code == 422
    assert client.post("/api/v1/public/contact", json={**base, "consent_contact": False}).status_code == 400


def test_blog_only_published(client, db):
    db.add(BlogPost(slug="draft-post", title="Draft", body_md="x", status="draft"))
    db.add(BlogPost(slug="live-post", title="Live", body_md="Body", status="published", published_at=utcnow()))
    db.commit()
    assert [p["slug"] for p in client.get("/api/v1/public/blog").json()["items"]] == ["live-post"]
    assert client.get("/api/v1/public/blog/draft-post").status_code == 404


def test_student_choice_list_counselling_and_dashboard(client, db, student):
    synthetic_dataset(db)
    premium(db, student)
    h = auth(student)
    client.put("/api/v1/me/profile", headers=h, json={"air": 4000, "exam_year": 2025, "domicile_state": "MH", "category_code": "GEN", "budget_per_year_inr": 400000})
    cl = client.post("/api/v1/me/choice-lists", headers=h, json={"name": "Plan A", "authority_code": "MCC", "year": 2025}).json()
    gen = client.post(f"/api/v1/me/choice-lists/{cl['id']}/generate", headers=h, json={"strategy": "historical_rank"}).json()
    assert gen["items"] and gen["validation"]["valid"] and all(i["reason"]["why"] for i in gen["items"])
    items = [{"college_id": i["college_id"], "quota_code": i["quota_code"]} for i in gen["items"]]
    items = items[1:] + items[:1]  # bury the most competitive option at the bottom
    reordered = client.put(f"/api/v1/me/choice-lists/{cl['id']}/items", headers=h, json={"items": items}).json()
    assert reordered["strategy"] == "custom" and any("closed much earlier" in w for w in reordered["validation"]["warnings"])
    assert client.post(f"/api/v1/me/choice-lists/{cl['id']}/confirm", headers=h, json={}).json()["error"]["code"] == "confirmation_required"
    conf = client.post(f"/api/v1/me/choice-lists/{cl['id']}/confirm", headers=h, json={"i_understand_this_is_not_an_official_submission": True}).json()
    assert conf["status"] == "confirmed"
    assert client.post(f"/api/v1/me/choice-lists/{cl['id']}/generate", headers=h, json={"strategy": "broad"}).status_code == 409
    csv_ = client.get(f"/api/v1/me/choice-lists/{cl['id']}/export", headers=h).text
    assert "official counselling portal" in csv_
    case = client.post("/api/v1/me/counselling", headers=h, json={"authority_code": "MCC", "year": 2025}).json()
    assert case["next_actions"]
    up = client.patch(f"/api/v1/me/counselling/{case['id']}", headers=h, json={"stage": "fee_paid", "registration_no": "REG123"}).json()
    assert up["stage_label"] == "Registration fee paid" and up["events"]
    dash = client.get("/api/v1/me/dashboard", headers=h).json()
    assert dash["profile_completion"]["percent"] > 0 and dash["counselling"][0]["stage"] == "fee_paid" and dash["eligible_routes"]


def test_deadline_reminders_only_for_verified_events(client, db, student):
    db.add(CounsellingCase(user_id=student.id, authority_code="MCC", year=2025, stage="fee_paid"))
    soon = utcnow() + timedelta(hours=20)
    db.add(CounsellingEvent(authority_code="MCC", year=2025, event_type="choice_filling", title="Round 1 choice filling", ends_at=soon,
                            publish_status="published", verification_status="verified"))
    db.add(CounsellingEvent(authority_code="MCC", year=2025, event_type="choice_filling", title="Rumoured extension", ends_at=soon,
                            publish_status="published", verification_status="unverified"))
    db.commit()
    from app.services.counselling import send_deadline_reminders

    assert send_deadline_reminders(db) == 1
    db.commit()
    assert send_deadline_reminders(db) == 0  # deduplicated
    titles = [n.title for n in db.query(Notification).filter_by(user_id=student.id, channel="in_app")]
    assert titles == ["Deadline: Round 1 choice filling"]
    skipped = db.query(Notification).filter_by(user_id=student.id, channel="sms").one()
    jobs.drain(db)
    db.refresh(skipped)
    assert skipped.status == "skipped"  # no phone / provider → recorded honestly, not "sent"


def test_parent_access_requires_student_consent_and_scopes(client, db, student):
    parent = make_user(db, "parent", email="parent@example.com")
    ph = auth(parent)
    r = client.post("/api/v1/parent/links", headers=ph, json={"student_identifier": student.email}).json()
    assert "If a student account exists" in r["message"]
    assert client.post("/api/v1/parent/links", headers=ph, json={"student_identifier": "ghost@example.com"}).json()["message"] == r["message"]
    assert client.get(f"/api/v1/parent/students/{student.id}", headers=ph).status_code == 403
    gid = client.get("/api/v1/me/guardians", headers=auth(student)).json()[0]["id"]
    client.post(f"/api/v1/me/guardians/{gid}/decision", headers=auth(student), json={"decision": "approve", "scopes": ["counselling", "admin_everything"]})
    view = client.get(f"/api/v1/parent/students/{student.id}", headers=ph).json()
    assert view["scopes"] == ["counselling"] and "progress" not in view and "documents" not in view
    client.post(f"/api/v1/me/guardians/{gid}/decision", headers=auth(student), json={"decision": "revoke"})
    assert client.get(f"/api/v1/parent/students/{student.id}", headers=ph).status_code == 403


def test_counsellor_sees_only_assigned_cases(client, db, student):
    case = CounsellingCase(user_id=student.id, authority_code="MCC", year=2025)
    db.add(case)
    db.commit()
    c1, c2 = make_user(db, "counsellor", email="c1@example.com"), make_user(db, "counsellor", email="c2@example.com")
    lead = make_user(db, "super_admin", email="lead@example.com")
    client.post("/api/v1/admin/assignments/counsellor", headers=auth(lead), json={"case_id": case.id, "counsellor_id": c1.id})
    assert client.get(f"/api/v1/counsellor/cases/{case.id}", headers=auth(c1)).status_code == 200
    assert client.get(f"/api/v1/counsellor/cases/{case.id}", headers=auth(c2)).status_code == 403
    assert client.get("/api/v1/counsellor/cases", headers=auth(c2)).json() == []


def test_dpdp_export_erasure_and_consent(client, db, student):
    h = auth(student)
    client.post("/api/v1/me/privacy/consents", headers=h, json={"purpose": "ai_memory", "granted": True})
    client.put("/api/v1/me/ai/memory/budget", headers=h, json={"value": "10 lakh per year"})
    assert db.query(AIMemory).count() == 1
    client.post("/api/v1/me/privacy/consents", headers=h, json={"purpose": "ai_memory", "granted": False})
    assert db.query(AIMemory).count() == 0  # withdrawing consent deletes memory
    req = client.post("/api/v1/me/privacy/requests", headers=h, json={"request_type": "export"}).json()
    jobs.drain(db)
    data = client.get(f"/api/v1/me/privacy/requests/{req['id']}/download", headers=h).json()
    assert data["account"]["email"] == student.email and "password_hash" not in data["account"]
    client.post("/api/v1/public/rank/predict", headers=h, json={"marks": 500})
    assert client.post("/api/v1/me/tickets", headers=h, json={"subject": "Personal question", "body": "My phone is 98xxxxxx"}).status_code == 201
    er = client.post("/api/v1/me/privacy/requests", headers=h, json={"request_type": "erasure", "details": "delete me"}).json()
    dpo = make_user(db, "support_admin", email="dpo@example.com")
    out = client.post(f"/api/v1/admin/data-requests/{er['id']}/process", headers=auth(dpo), json={"action": "erase"}).json()
    assert out["status"] == "completed"
    db.expire_all()
    u = db.get(User, student.id)
    assert u.email is None and u.full_name == "Deleted user" and db.get(StudentProfile, student.id) is None
    assert client.get("/api/v1/auth/me", headers=h).status_code in (401, 403)
    assert db.query(DataRequest).count() == 2
    from app.models import RankPrediction, Ticket
    assert db.query(Ticket).filter_by(user_id=student.id).count() == 0
    assert db.query(RankPrediction).filter_by(user_id=student.id).count() == 0


def test_admin_dashboard_and_health_are_live(client, db, admin, student):
    d = client.get("/api/v1/admin/dashboard", headers=auth(admin)).json()
    assert d["users"]["by_role"]["student"] == 1 and d["users"]["by_role"]["super_admin"] == 1
    h = client.get("/api/v1/admin/system/health", headers=auth(admin)).json()
    assert h["checks"]["database"]["ok"] and h["checks"]["storage"]["ok"]
    assert any(i["key"] == "razorpay" and i["status"] == "configured" for i in h["integrations"])
    assert any(i["key"] == "smtp" and i["status"] == "not_configured" for i in h["integrations"])
    m = client.get("/api/v1/metrics").text
    assert "app_http_requests_total" in m


def test_forwarded_for_only_trusted_from_proxy():
    from starlette.requests import Request as SReq

    from app.core.deps import client_ip

    def req(peer):
        return SReq({"type": "http", "headers": [(b"x-forwarded-for", b"203.0.113.9")], "client": (peer, 1234)})

    assert client_ip(req("127.0.0.1")) == "203.0.113.9"   # behind our nginx
    assert client_ip(req("198.51.100.7")) == "198.51.100.7"  # direct public client can't spoof


def test_admin_test_notification_reports_real_status(client, db, admin):
    h = auth(admin)
    r = client.post("/api/v1/admin/notifications/test", headers=h, json={"channel": "in_app"}).json()
    assert r["status"] == "delivered"
    r = client.post("/api/v1/admin/notifications/test", headers=h, json={"channel": "email"}).json()
    assert r["status"] == "skipped" and "SMTP" in r["error"]  # no provider configured in tests: never reported as sent
