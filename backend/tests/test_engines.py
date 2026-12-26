"""Rank prediction, eligibility classification and choice-list engines."""
from sqlalchemy import select

from app.models import College, CounsellingAuthority, Cutoff, EligibilityRule, ExamYearStat, MarksRankPoint, QualifyingCutoff, StateRuleBook, StudentProfile
from app.services import choice, rank
from app.services.eligibility import StudentInput, analyse
from tests.conftest import auth, synthetic_dataset


def test_rank_insufficient_data(db):
    res = rank.predict(db, exam_code="NEET_UG", marks=600)
    assert res["status"] == "insufficient_data" and res["is_official"] is False


def test_rank_prediction_range_and_evaluation(db):
    synthetic_dataset(db)
    mv = rank.train(db, "NEET_UG")
    db.commit()
    assert mv.metrics["status"] == "ok" and mv.metrics["method"] == "leave-one-year-out"
    assert mv.metrics["evaluated_points"] > 50
    res = rank.predict(db, exam_code="NEET_UG", marks=600)
    assert res["status"] == "ok"
    assert res["range_low"] <= res["point_estimate"] <= res["range_high"]
    assert res["confidence"] in ("high", "medium", "low")
    assert res["years_used"] == [2024, 2023, 2022, 2021]
    assert res["model"]["evaluation"]["mape"] < 0.5
    assert res["assumptions"]  # expected candidates assumption is stated
    assert 0 < res["percentile_range"][0] <= res["percentile_range"][1] <= 100
    # higher marks never produce a worse rank
    hi = rank.predict(db, exam_code="NEET_UG", marks=680)
    assert hi["point_estimate"] < res["point_estimate"]


def test_rank_no_extrapolation(db):
    synthetic_dataset(db)
    res = rank.predict(db, exam_code="NEET_UG", marks=50)
    assert res["status"] == "insufficient_data" and "does not extrapolate" in res["explanation"]


def test_rank_ignores_unpublished(db):
    db.add(ExamYearStat(exam_code="NEET_UG", year=2020, appeared=1_000_000, publish_status="draft"))
    for m, r in ((700, 10), (600, 10_000), (500, 60_000)):
        db.add(MarksRankPoint(exam_code="NEET_UG", year=2020, marks=m, rank=r, publish_status="draft"))
    db.commit()
    assert rank.predict(db, exam_code="NEET_UG", marks=600)["status"] == "insufficient_data"


def test_monotone_curve_handles_noise():
    c = rank._build_curve(2024, [(600, 1000), (590, 900), (580, 3000)], 1_000_000)  # 590 noisy (better than 600)
    assert c.rank_at(600) <= c.rank_at(590) <= c.rank_at(580)


def test_eligibility_classification(db):
    synthetic_dataset(db)
    s = StudentInput(rank=5000, category_code="GEN", domicile_state="MH", exam_year=2025)
    res = analyse(db, s)
    assert res["status"] == "ok"
    classes = {o["college"]["name"]: o["classification"] for o in res["options"] if o["quota_code"] == "AIQ"}
    # college 0 closes ~2400 → aspirational/unlikely for rank 5000; college 5 closes ~14400 → strong
    assert classes["Test Medical College 5"] == "strong_match"
    assert "disclaimer" in res and "not admission probabilities" in res["disclaimer"]
    for o in res["options"]:
        assert o["reasons"] and o["history"]


def test_state_quota_domicile_concern(db):
    synthetic_dataset(db)
    res = analyse(db, StudentInput(rank=5000, domicile_state="KA", exam_year=2025))
    sq = [o for o in res["options"] if o["quota_code"] == "SQ"]
    assert sq and all(o["classification"] == "eligibility_concern" for o in sq)


def test_verified_rule_marks_not_eligible(db):
    synthetic_dataset(db)
    db.add(QualifyingCutoff(exam_code="NEET_UG", year=2025, category_code="GEN", marks_min=150, publish_status="published", verification_status="verified"))
    db.add(EligibilityRule(exam_code="NEET_UG", rule_type="qualifying_percentile", params={}, effective_year=2025, description="Must qualify NEET",
                           publish_status="published", verification_status="verified"))
    db.commit()
    res = analyse(db, StudentInput(rank=5000, marks=120, exam_year=2025))
    assert all(o["classification"] == "not_eligible" for o in res["options"])
    assert any(r["status"] == "fail" for r in res["rules"])


def test_choice_strategies_and_validation(db):
    synthetic_dataset(db)
    s = StudentInput(rank=3000, budget_per_year_inr=300_000, exam_year=2025)
    opts = [o for o in analyse(db, s)["options"] if o["authority_code"] == "MCC"]
    by_rank = choice.order_options(opts, "historical_rank", s)
    closings = [o["history"][0]["closing_rank"] for o in by_rank]
    assert closings == sorted(closings)
    budget = choice.order_options(opts, "budget_first", s)
    assert budget[0]["within_budget"] is True
    items = [{"college_id": o["college"]["id"], "quota_code": o["quota_code"], "authority_code": "MCC", "classification": o["classification"]} for o in by_rank]
    v = choice.validate_list(items + items[:1], authority_code="MCC")
    assert not v["valid"] and any("duplicate" in e for e in v["errors"])
    assert choice.validate_list(items, authority_code="MCC")["valid"]


def test_scenario_simulation(db, client, student):
    synthetic_dataset(db)
    p = db.get(StudentProfile, student.id)
    p.air, p.exam_year, p.domicile_state = 5000, 2025, "MH"
    db.commit()
    from app.services.choice import simulate
    from app.services.ai.tools import student_input

    out = simulate(db, student_input(db, student), [{"label": "Govt only", "institution_preference": "government"}, {"label": "Cutoffs tighten 20%", "rank_shift_pct": 20}])
    assert len(out["scenarios"]) == 2 and "explanation" in out["scenarios"][0]


def test_public_rank_and_analysis_endpoints(client, db):
    synthetic_dataset(db)
    rank.train(db, "NEET_UG")
    db.commit()
    r = client.post("/api/v1/public/rank/predict", json={"marks": 610})
    assert r.status_code == 200 and r.json()["status"] == "ok"
    a = client.post("/api/v1/public/eligibility/analyse", json={"rank": 5000, "domicile_state": "MH"})
    assert a.status_code == 200 and len(a.json()["options"]) <= 10  # free tier is capped


def test_paid_analysis_requires_entitlement(client, db, student):
    synthetic_dataset(db)
    db.get(StudentProfile, student.id).air = 4000
    db.commit()
    assert client.post("/api/v1/me/analysis", headers=auth(student), json={}).status_code == 402


def test_stray_round_does_not_inflate_chances(db):
    from app.models import Cutoff

    cols = synthetic_dataset(db)
    c0 = cols[0]  # closes ~2,000-2,700 in R2: unlikely for rank 20,000
    for y in (2021, 2022, 2023, 2024):
        db.add(Cutoff(year=y, college_id=c0.id, course_code="MBBS", authority_code="MCC", quota_code="AIQ", category_code="GEN",
                      round="STRAY", opening_rank=19_000, closing_rank=25_000, seats_allotted=1, publish_status="published"))
    db.commit()
    res = analyse(db, StudentInput(rank=20_000, category_code="GEN", exam_year=2025), include_unlikely=True)
    o = next(o for o in res["options"] if o["college"]["id"] == c0.id and o["quota_code"] == "AIQ")
    assert o["classification"] == "unlikely"  # rated on the last regular round, not on one left-over stray seat
    assert all(h["round"] == "R2" for h in o["history"])
    assert any("stray rounds" in r for r in o["reasons"])


def test_rank_range_is_calibrated(db):
    synthetic_dataset(db)
    mv = rank.train(db, "NEET_UG")
    db.commit()
    m = mv.metrics
    assert m["coverage_target"] == 0.8 and m["band_log_error_q"]
    assert m["calibrated_range_coverage"] >= m["range_coverage"]
    res = rank.predict(db, exam_code="NEET_UG", marks=600)
    assert res["status"] == "ok" and res["band_error"] is not None
def _seed_mp_test_rulebook(db):
    pub = {"publish_status": "published", "verification_status": "verified"}
    if not db.get(CounsellingAuthority, "DME_MP"):
        db.add(CounsellingAuthority(code="DME_MP", name="DME MP", level="state", state_code="MP", exams=["NEET_UG"]))
        db.flush()
    aiims = College(slug="aiims-bhopal-t", name="AIIMS Bhopal", state_code="MP", city="Bhopal", institution_type="aiims", **pub)
    gmc = College(slug="gmc-bhopal-t", name="GMC Bhopal", state_code="MP", city="Bhopal", institution_type="government", **pub)
    chirayu = College(slug="chirayu-t", name="Chirayu Medical College", state_code="MP", city="Bhopal", institution_type="private", **pub)
    db.add_all([aiims, gmc, chirayu])
    db.flush()
    db.add_all([
        Cutoff(exam_code="NEET_UG", year=2024, college_id=aiims.id, course_code="MBBS", authority_code="MCC", quota_code="AIIMS", category_code="GEN", round="R3", closing_rank=580, **pub),
        Cutoff(exam_code="NEET_UG", year=2024, college_id=gmc.id, course_code="MBBS", authority_code="MCC", quota_code="AIQ", category_code="GEN", round="R3", closing_rank=8687, **pub),
        Cutoff(exam_code="NEET_UG", year=2024, college_id=gmc.id, course_code="MBBS", authority_code="DME_MP", quota_code="SQ", category_code="GEN", round="R2", closing_rank=16500, **pub),
        Cutoff(exam_code="NEET_UG", year=2024, college_id=chirayu.id, course_code="MBBS", authority_code="DME_MP", quota_code="SQ", category_code="GEN", round="MOPUP", closing_rank=88000, **pub),
        Cutoff(exam_code="NEET_UG", year=2024, college_id=chirayu.id, course_code="MBBS", authority_code="DME_MP", quota_code="NRI", category_code="GEN", round="R2", closing_rank=680000, **pub),
        Cutoff(exam_code="NEET_UG", year=2024, college_id=chirayu.id, course_code="MBBS", authority_code="MCC", quota_code="AIQ", category_code="GEN", round="R1", closing_rank=20000, **pub),
        StateRuleBook(
            state_code="MP", exam_code="NEET_UG", course_code="MBBS", effective_year=2025, authority_code="DME_MP",
            state_policy="closed_state", aiq_percent=15, state_quota_percent=85, private_aiq_applicable=False, nri_quota_percent=15,
            summary="MP closed state in R1/R2; 15% AIQ only in govt.",
            rules_payload={"state_private": {"no_aiq": True, "non_domicile_open_from_round": "MOPUP", "nri_open_to_non_domicile": True}},
            **pub,
        ),
    ])
    db.commit()


def test_mp_rulebook_four_categories_and_rounds(db, client):
    _seed_mp_test_rulebook(db)

    # KA student AIR 500 -> AIIMS & 15% AIQ open; private AIQ blocked; govt SQ blocked
    r1 = analyse(db, StudentInput(rank=500, domicile_state="KA", target_state="MP", round="R1", exam_year=2025))
    by_q = {(o["college"]["name"], o["quota_code"]): o for o in r1["options"]}
    assert by_q[("AIIMS Bhopal", "AIIMS")]["classification"] in ("strong_match", "competitive")
    assert by_q[("AIIMS Bhopal", "AIIMS")]["category_group"] == "Central Government (MCC)"
    assert by_q[("GMC Bhopal", "AIQ")]["classification"] == "strong_match"
    assert by_q[("GMC Bhopal", "SQ")]["classification"] == "not_eligible"
    assert by_q[("Chirayu Medical College", "AIQ")]["classification"] == "not_eligible"
    assert by_q[("Chirayu Medical College", "SQ")]["classification"] == "not_eligible"  # blocked in R1 for KA

    # KA student AIR 75000 in MOPUP -> private SQ becomes round-restricted concern instead of R1 hard block
    rmop = analyse(db, StudentInput(rank=75000, domicile_state="KA", target_state="MP", round="MOPUP", exam_year=2025))
    by_q_mop = {(o["college"]["name"], o["quota_code"]): o for o in rmop["options"]}
    assert by_q_mop[("Chirayu Medical College", "SQ")]["classification"] == "eligibility_concern"

    # KA student AIR 200000 with NRI sponsorship -> Chirayu NRI strong match
    rnri = analyse(db, StudentInput(rank=200000, domicile_state="KA", target_state="MP", nri_eligible=True, exam_year=2025))
    by_q_nri = {(o["college"]["name"], o["quota_code"]): o for o in rnri["options"]}
    assert by_q_nri[("Chirayu Medical College", "NRI")]["classification"] == "strong_match"

    # MP domicile student AIR 75000 in R1 -> Chirayu SQ eligible
    rmp = analyse(db, StudentInput(rank=75000, domicile_state="MP", target_state="MP", round="R1", exam_year=2025))
    by_q_mp = {(o["college"]["name"], o["quota_code"]): o for o in rmp["options"]}
    assert by_q_mp[("Chirayu Medical College", "SQ")]["classification"] == "strong_match"

    # Public rulebook & advisory endpoints
    gb = client.get("/api/v1/public/rule-books/MP")
    assert gb.status_code == 200 and gb.json()["state_code"] == "MP"
    adv = client.post("/api/v1/public/rule-books/MP/advisory", json={"rank": 8000, "domicile_state": "KA"})
    assert adv.status_code == 200 and "advisory" in adv.json() and "analysis" in adv.json()


def test_open_and_round_conditional_rulebooks(db):
    pub = {"publish_status": "published", "verification_status": "verified"}
    db.add_all([
        CounsellingAuthority(code="UPDGME", name="UPDGME", level="state", state_code="UP", exams=["NEET_UG"]),
        CounsellingAuthority(code="RUHS_RJ", name="RUHS", level="state", state_code="RJ", exams=["NEET_UG"]),
    ])
    db.flush()
    up_priv = College(slug="up-priv-t", name="UP Private College", state_code="UP", city="Lucknow", institution_type="private", **pub)
    rj_priv = College(slug="rj-priv-t", name="RJ Private College", state_code="RJ", city="Jaipur", institution_type="private", **pub)
    db.add_all([up_priv, rj_priv])
    db.flush()
    db.add_all([
        Cutoff(exam_code="NEET_UG", year=2024, college_id=up_priv.id, course_code="MBBS", authority_code="UPDGME", quota_code="MGMT", category_code="GEN", round="R1", closing_rank=120000, **pub),
        Cutoff(exam_code="NEET_UG", year=2024, college_id=rj_priv.id, course_code="MBBS", authority_code="RUHS_RJ", quota_code="MGMT", category_code="GEN", round="R3", closing_rank=110000, **pub),
        StateRuleBook(state_code="UP", exam_code="NEET_UG", course_code="MBBS", effective_year=2025, authority_code="UPDGME",
                      state_policy="open_state", aiq_percent=15, state_quota_percent=85, private_aiq_applicable=False, nri_quota_percent=15,
                      summary="UP 100% open private.", rules_payload={"state_private": {"no_aiq": True, "domicile_required_for_sq_private": False}}, **pub),
        StateRuleBook(state_code="RJ", exam_code="NEET_UG", course_code="MBBS", effective_year=2025, authority_code="RUHS_RJ",
                      state_policy="round_conditional", aiq_percent=15, state_quota_percent=85, private_aiq_applicable=False, nri_quota_percent=15,
                      summary="RJ R1/R2 domicile; R3 open.", rules_payload={"state_private": {"no_aiq": True, "non_domicile_open_from_round": "R3"}}, **pub),
    ])
    db.commit()

    # MP student in UP private R1 -> directly eligible (open state)
    res_up = analyse(db, StudentInput(rank=80000, domicile_state="MP", target_state="UP", round="R1", exam_year=2025))
    assert res_up["options"][0]["classification"] == "strong_match"
    assert res_up["options"][0]["eligibility_badge"] == "Open State · Non-Domicile Open"

    # MP student in RJ private R1 -> blocked; in R3 -> concern (open in R3)
    res_rj1 = analyse(db, StudentInput(rank=80000, domicile_state="MP", target_state="RJ", round="R1", exam_year=2025))
    assert res_rj1["options"][0]["classification"] == "not_eligible"
    res_rj3 = analyse(db, StudentInput(rank=80000, domicile_state="MP", target_state="RJ", round="R3", exam_year=2025))
    assert res_rj3["options"][0]["classification"] == "eligibility_concern"


def test_public_chatbot_endpoint(db, client):
    _seed_mp_test_rulebook(db)
    r1 = client.post("/api/v1/public/chat", json={"message": "MP private college rule kya hai?"})
    assert r1.status_code == 200 and "MP" in r1.json()["states"] and "Madhya Pradesh" in r1.json()["reply"]
    r_ka = client.post("/api/v1/public/chat", json={"message": "mp ka rule kya addmission k liya"})
    assert r_ka.status_code == 200 and r_ka.json()["states"] == ["MP"] and "Madhya Pradesh" in r_ka.json()["reply"]
    r_choose = client.post("/api/v1/public/chat", json={"message": "specialy state konsa hota hai neet k badh agar choose akran hoga to"})
    assert r_choose.status_code == 200 and "Open States" in r_choose.json()["reply"] and "85% State Quota" in r_choose.json()["reply"]
    r2 = client.post("/api/v1/public/chat", json={"message": "4 medical college categories me farak batao"})
    assert r2.status_code == 200 and "Central Govt" in r2.json()["reply"] and "Deemed" in r2.json()["reply"]


def test_gemini_provider_chatbot_and_admin(db, client, admin, monkeypatch):
    from types import SimpleNamespace
    from unittest.mock import patch

    _seed_mp_test_rulebook(db)
    # Add Gemini provider via Admin API
    r_add = client.post("/api/v1/admin/ai/providers", headers=auth(admin), json={
        "name": "gemini-test", "kind": "gemini", "model": "gemini-2.5-flash", "api_key": "AIza-fake-test-key", "priority": 1,
    })
    assert r_add.status_code == 201 and r_add.json()["kind"] == "gemini"

    fake_resp = SimpleNamespace(
        raise_for_status=lambda: None,
        json=lambda: {"candidates": [{"content": {"parts": [{"text": "Haan, Gemini AI reply: MP me outside student ko Mop-Up ya NRI se milta hai."}]}}]},
    )
    with patch("httpx.post", return_value=fake_resp) as m_post:
        res = client.post("/api/v1/public/chat", json={"message": "kuch bhi general sawal ya MP rule"})
        assert res.status_code == 200
        j = res.json()
        assert j["mode"] == "ai_grounded" and j["provider"] == "gemini"
        assert "Gemini AI reply" in j["reply"]
        assert m_post.called


def test_unverified_rule_book_warns_but_never_excludes(db):
    _seed_mp_test_rulebook(db)
    rb = db.scalar(select(StateRuleBook).where(StateRuleBook.state_code == "MP"))
    rb.verification_status = "unverified"
    db.commit()
    r = analyse(db, StudentInput(rank=500, domicile_state="KA", target_state="MP", round="R1", exam_year=2025))
    o = next(o for o in r["options"] if o["college"]["name"] == "GMC Bhopal" and o["quota_code"] == "SQ")
    assert o["classification"] == "eligibility_concern"
    assert any("not yet verified" in c for c in o["concerns"])


def test_seed_rule_books_is_unverified_and_keeps_reviewed_books(db):
    from app.seeds import seed
    from app.services.rule_book_seed import seed_rule_books

    seed(db)
    res = seed_rule_books(db)
    assert res["created"] >= 30
    books = db.scalars(select(StateRuleBook)).all()
    assert all(b.verification_status == "unverified" for b in books)
    mp = next(b for b in books if b.state_code == "MP")
    assert mp.authority_code == "MP_DME"  # aligned with the authority the official cutoffs use
    mp.verification_status, mp.summary = "verified", "reviewed text"
    db.commit()
    again = seed_rule_books(db)
    assert again["verified_kept"] == 1 and db.get(StateRuleBook, mp.id).summary == "reviewed text"


def test_analysis_lists_every_class_when_one_class_is_long(db):
    synthetic_dataset(db)
    full = analyse(db, StudentInput(rank=8_000, category_code="GEN", exam_year=2025), limit=10_000)
    small = analyse(db, StudentInput(rank=8_000, category_code="GEN", exam_year=2025), limit=1)
    assert small["summary"] == full["summary"]  # counts are not cut by the list limit
    assert {o["classification"] for o in small["options"]} == set(full["summary"])
