"""Rank prediction, eligibility classification and choice-list engines."""
from app.models import EligibilityRule, ExamYearStat, MarksRankPoint, QualifyingCutoff, StudentProfile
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
