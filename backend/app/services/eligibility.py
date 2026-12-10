"""Admission eligibility & college matching engine.

Uses only *published* rules and cutoffs. Every output carries reasons and evidence (year, round,
quota, category, closing rank, source document). Classifications describe historical comparison,
never admission probability or a guarantee.
"""
from __future__ import annotations

import statistics
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    College,
    CounsellingAuthority,
    Cutoff,
    EligibilityRule,
    FeeRecord,
    QualifyingCutoff,
    Quota,
)

CLASS_ORDER = ["strong_match", "competitive", "aspirational", "eligibility_concern", "not_eligible", "insufficient_data", "unlikely"]
CLASS_LABELS = {
    "strong_match": "Strong historical match",
    "competitive": "Competitive option",
    "aspirational": "Aspirational option",
    "eligibility_concern": "Eligibility concern",
    "not_eligible": "Not eligible under verified rules",
    "insufficient_data": "Insufficient data",
    "unlikely": "Historically out of range",
}
ROUND_ORDER = {"R1": 1, "R2": 2, "R3": 3, "MOPUP": 4, "STRAY": 5, "FINAL": 6}
LOOKBACK_YEARS = 5


@dataclass
class StudentInput:
    exam_code: str = "NEET_UG"
    exam_year: int | None = None
    marks: float | None = None
    rank: int | None = None
    rank_is_estimate: bool = False
    category_code: str = "GEN"
    state_category_code: str | None = None  # e.g. BR_EBC, HR_BCA: state reservation list (state counselling only)
    is_pwd: bool = False
    domicile_state: str | None = None
    nationality: str = "indian"
    course_code: str = "MBBS"
    class12_pcb_percent: float | None = None
    date_of_birth: date | None = None
    preferred_states: list[str] = field(default_factory=list)
    institution_preference: str = "any"  # government|private|any
    budget_per_year_inr: int | None = None
    quotas: list[str] = field(default_factory=list)  # restrict to these quotas if given


def _rule_check(db: Session, s: StudentInput, rule: EligibilityRule) -> dict:
    p = rule.params or {}
    base = {"rule_id": rule.id, "rule_type": rule.rule_type, "description": rule.description,
            "effective_year": rule.effective_year, "source_document_id": rule.source_document_id,
            "authority_code": rule.authority_code, "quota_code": rule.quota_code}
    t = rule.rule_type
    if t == "qualifying_percentile":
        year = s.exam_year
        q = db.scalar(select(QualifyingCutoff).where(
            QualifyingCutoff.exam_code == s.exam_code, QualifyingCutoff.year == year,
            QualifyingCutoff.category_code == _qual_category(s), QualifyingCutoff.publish_status == "published"))
        if not q or q.marks_min is None:
            return {**base, "status": "unknown", "message": f"Qualifying cut-off for {year} ({_qual_category(s)}) is not published in our database."}
        if s.marks is None:
            return {**base, "status": "unknown", "message": "Enter your marks to check the qualifying cut-off."}
        ok = s.marks >= q.marks_min
        return {**base, "status": "pass" if ok else "fail",
                "message": f"{year} qualifying marks for {_qual_category(s)}: {q.marks_min}. Your marks: {s.marks:g}."}
    if t == "domicile_required":
        need = p.get("state_code")
        if not s.domicile_state:
            return {**base, "status": "unknown", "message": "Add your domicile state to check state-quota eligibility."}
        ok = s.domicile_state == need
        return {**base, "status": "pass" if ok else "fail", "message": f"Requires {need} domicile; yours is {s.domicile_state}."}
    if t == "min_class12_pcb_percent":
        need = p.get(_qual_category(s)) or p.get(s.category_code) or p.get("GEN")
        if need is None:
            return {**base, "status": "unknown", "message": "Rule has no threshold for your category."}
        if s.class12_pcb_percent is None:
            return {**base, "status": "unknown", "message": "Add your Class 12 PCB percentage."}
        ok = s.class12_pcb_percent >= float(need)
        return {**base, "status": "pass" if ok else "fail", "message": f"Minimum PCB {need}%; yours {s.class12_pcb_percent:g}%."}
    if t == "min_age":
        years = int(p.get("years", 17))
        as_of = p.get("as_of", "12-31")
        if not s.date_of_birth or not s.exam_year:
            return {**base, "status": "unknown", "message": "Add your date of birth."}
        mm, dd = (int(x) for x in as_of.split("-"))
        ref = date(s.exam_year, mm, dd)
        age = ref.year - s.date_of_birth.year - ((ref.month, ref.day) < (s.date_of_birth.month, s.date_of_birth.day))
        return {**base, "status": "pass" if age >= years else "fail", "message": f"Minimum age {years} as of {ref.isoformat()}; yours {age}."}
    if t == "category_allowed":
        allowed = p.get("categories", [])
        ok = s.category_code in allowed or _base(s.category_code) in allowed
        return {**base, "status": "pass" if ok else "fail", "message": f"Open to categories: {', '.join(allowed)}."}
    if t == "nationality":
        allowed = p.get("allowed", [])
        ok = s.nationality in allowed
        return {**base, "status": "pass" if ok else "fail", "message": f"Open to: {', '.join(allowed)}."}
    return {**base, "status": "info", "message": p.get("text") or rule.description}


LEFTOVER_ROUNDS = ("STRAY", "FINAL")  # FINAL = special stray / last vacancy round in the lists loaded
RESTRICTED_QUOTAS = ("NRI", "MINORITY", "INTERNAL", "CW", "ESIC_IP")


def _base(code: str) -> str:
    return code.replace("_PWD", "")


def _qual_category(s: StudentInput) -> str:
    b = _base(s.category_code)
    return f"{b}_PWD" if s.is_pwd else b


def seat_categories(s: StudentInput) -> list[str]:
    """Seat categories the student can compete in: own reserved category, open (GEN), and PwD variants."""
    b = _base(s.category_code)
    cats = [b]
    if s.state_category_code and _base(s.state_category_code) not in cats:
        cats.append(_base(s.state_category_code))
    if b != "GEN":
        cats.append("GEN")
    if s.is_pwd:
        cats = [f"{c}_PWD" for c in cats] + cats
    return cats


def check_rules(db: Session, s: StudentInput) -> list[dict]:
    year = s.exam_year or 9999
    rules = db.scalars(
        select(EligibilityRule).where(
            EligibilityRule.exam_code == s.exam_code,
            EligibilityRule.publish_status == "published",
            EligibilityRule.deleted_at.is_(None),
            EligibilityRule.effective_year <= year,
            (EligibilityRule.course_code.is_(None)) | (EligibilityRule.course_code == s.course_code),
        ).order_by(EligibilityRule.effective_year.desc())
    ).all()
    # keep only the most recent version of each (type, authority, quota)
    seen, latest = set(), []
    for r in rules:
        k = (r.rule_type, r.authority_code, r.quota_code, r.course_code)
        if k in seen:
            continue
        seen.add(k)
        latest.append(r)
    return [_rule_check(db, s, r) for r in latest]


def _classify(rank: int, closings: list[int]) -> tuple[str, float]:
    margins = [c / rank for c in closings]
    med = statistics.median(margins)
    if med >= 1.15 and min(margins) >= 1.0:
        return "strong_match", med
    if med >= 0.9:
        return "competitive", med
    if med >= 0.65:
        return "aspirational", med
    return "unlikely", med


def analyse(db: Session, s: StudentInput, *, include_unlikely: bool = False, limit: int = 300) -> dict:
    rules = check_rules(db, s)
    global_fail = [r for r in rules if r["status"] == "fail" and r["quota_code"] is None and r["authority_code"] is None]
    if s.rank is None:
        return {"status": "need_rank", "message": "Enter your AIR (or predict it from marks) to analyse colleges.", "rules": rules, "options": []}

    quotas = {q.code: q for q in db.scalars(select(Quota))}
    authorities = {a.code: a for a in db.scalars(select(CounsellingAuthority))}
    cats = seat_categories(s)
    max_year = db.scalar(select(func.max(Cutoff.year)).where(Cutoff.publish_status == "published", Cutoff.course_code == s.course_code))
    if not max_year:
        return {"status": "insufficient_data", "message": "No published cutoff data is available yet for this course.",
                "rules": rules, "options": [], "summary": {}}
    min_year = max_year - LOOKBACK_YEARS + 1

    stmt = select(Cutoff).where(
        Cutoff.publish_status == "published",
        Cutoff.deleted_at.is_(None),
        Cutoff.course_code == s.course_code,
        Cutoff.year >= min_year,
        Cutoff.category_code.in_(cats),
        Cutoff.closing_rank.is_not(None),
    )
    if s.quotas:
        stmt = stmt.where(Cutoff.quota_code.in_(s.quotas))
    else:
        # Quotas with a personal eligibility condition are shown only when asked for: NRI seats need NRI status or
        # sponsorship, minority seats need membership of the institution's community, internal seats need study at or
        # domicile of the institution, CW seats a Kendriya Sainik Board certificate, ESIC IP seats an insured parent.
        restricted = set(RESTRICTED_QUOTAS)
        if s.nationality in ("oci", "pio", "foreign", "nri"):
            restricted.discard("NRI")
        stmt = stmt.where(Cutoff.quota_code.not_in(restricted))
    rows = db.scalars(stmt).all()

    # final closing rank per (college, authority, quota, category, year) = closing of the last round recorded
    # Stray / special-stray rounds fill a handful of left-over seats far down the list (MCC 2023: 95 of 210 AIQ
    # MBBS GEN groups closed >1.5x lower in the stray round than in Round 3). Judging chances on them would be
    # misleadingly optimistic, so the last *regular* round decides; a stray closing is shown as a note.
    def _round_key(c: Cutoff) -> tuple[int, int]:
        return (0 if c.round in LEFTOVER_ROUNDS else 1, ROUND_ORDER.get(c.round, 0))

    last_round: dict[tuple, Cutoff] = {}
    leftover: dict[tuple, Cutoff] = {}
    for c in rows:
        k = (c.college_id, c.authority_code, c.quota_code, c.category_code, c.year)
        if k not in last_round or _round_key(c) > _round_key(last_round[k]):
            last_round[k] = c
        if c.round in LEFTOVER_ROUNDS and (k not in leftover or ROUND_ORDER.get(c.round, 0) > ROUND_ORDER.get(leftover[k].round, 0)):
            leftover[k] = c
    grouped: dict[tuple, list[Cutoff]] = defaultdict(list)
    for (cid, auth, quota, cat, _y), c in last_round.items():
        grouped[(cid, auth, quota, cat)].append(c)

    college_ids = {k[0] for k in grouped}
    colleges = {c.id: c for c in db.scalars(select(College).where(College.id.in_(college_ids), College.publish_status == "published", College.deleted_at.is_(None)))} if college_ids else {}
    fee_rows = db.scalars(select(FeeRecord).where(FeeRecord.college_id.in_(college_ids), FeeRecord.course_code == s.course_code,
                                                   FeeRecord.publish_status == "published", FeeRecord.deleted_at.is_(None))).all() if college_ids else []
    fees: dict[tuple, FeeRecord] = {}
    for f in fee_rows:
        k = (f.college_id, f.quota_code)
        if k not in fees or f.year > fees[k].year:
            fees[k] = f

    best: dict[tuple, dict] = {}
    for (cid, auth, quota, cat), cutoffs in grouped.items():
        col = colleges.get(cid)
        if not col:
            continue
        if s.preferred_states and col.state_code not in s.preferred_states and quotas.get(quota) and quotas[quota].requires_domicile:
            continue
        if s.institution_preference == "government" and col.institution_type not in ("government", "central", "aiims", "jipmer", "esic", "afmc"):
            continue
        if s.institution_preference == "private" and col.institution_type not in ("private", "deemed"):
            continue
        cutoffs.sort(key=lambda c: c.year, reverse=True)
        closings = [c.closing_rank for c in cutoffs]
        reasons, concerns = [], []
        q = quotas.get(quota)
        a = authorities.get(auth)
        if s.state_category_code and cat == _base(s.state_category_code) and a and a.state_code and s.domicile_state != a.state_code:
            continue  # a state reservation list applies only to that state's own domicile candidates
        if q and q.requires_domicile:
            auth_state = a.state_code if a else None
            if not s.domicile_state:
                concerns.append("This quota requires state domicile; your domicile state is not set.")
            elif auth_state and s.domicile_state != auth_state:
                concerns.append(f"{q.name} normally requires {auth_state} domicile; your domicile is {s.domicile_state}.")
        quota_rule_fail = [r for r in rules if r["status"] == "fail" and (r["quota_code"] == quota or r["authority_code"] == auth)]

        cls, margin = _classify(s.rank, closings)
        if global_fail or quota_rule_fail:
            cls = "not_eligible"
            reasons += [r["message"] for r in (global_fail + quota_rule_fail)]
        elif concerns:
            cls = "eligibility_concern"
        elif len(cutoffs) < 2 and cls != "unlikely":
            reasons.append("Only one year of closing-rank data is available, so year-to-year movement is unknown.")
        if cls == "unlikely" and not include_unlikely:
            continue
        late = [leftover[(cid, auth, quota, cat, c.year)] for c in cutoffs[:LOOKBACK_YEARS]
                if (cid, auth, quota, cat, c.year) in leftover and leftover[(cid, auth, quota, cat, c.year)] is not c]
        if late:
            reasons.append("Left-over seats in later stray rounds went to ranks up to "
                           + ", ".join(f"{x.year}: {x.closing_rank:,}" + (f" ({x.seats_allotted} seat{'s' if x.seats_allotted != 1 else ''})"
                                                                         if x.seats_allotted else "") for x in late)
                           + "; such seats are few and not counted in this rating.")
        reasons.insert(0, f"Your rank {s.rank:,}{' (estimated)' if s.rank_is_estimate else ''} vs. last-round closing ranks "
                          + ", ".join(f"{c.year}: {c.closing_rank:,} ({c.round})" for c in cutoffs[:LOOKBACK_YEARS]))
        fee = fees.get((cid, quota))
        fee_info = None
        if fee:
            annual = sum(x or 0 for x in (fee.tuition_per_year, fee.hostel_per_year, fee.misc_per_year))
            fee_info = {"year": fee.year, "tuition_per_year": fee.tuition_per_year, "hostel_per_year": fee.hostel_per_year,
                        "estimated_annual_total": annual or None, "is_current": fee.year >= (s.exam_year or fee.year),
                        "source_document_id": fee.source_document_id}
            if s.budget_per_year_inr and annual and annual > s.budget_per_year_inr:
                concerns.append(f"Estimated annual cost ₹{annual:,} ({fee.year} fees) exceeds your budget ₹{s.budget_per_year_inr:,}.")
        option = {
            "college": {"id": col.id, "slug": col.slug, "name": col.name, "state_code": col.state_code, "city": col.city,
                        "institution_type": col.institution_type, "is_sponsored": col.is_sponsored},
            "authority_code": auth,
            "quota_code": quota,
            "category_code": cat,
            "classification": cls,
            "classification_label": CLASS_LABELS[cls],
            "median_margin": round(margin, 3),
            "history": [{"year": c.year, "round": c.round, "opening_rank": c.opening_rank, "closing_rank": c.closing_rank,
                          "verification_status": c.verification_status, "source_document_id": c.source_document_id} for c in cutoffs],
            "fees": fee_info,
            "reasons": reasons,
            "concerns": concerns,
            "within_budget": None if not (fee_info and fee_info["estimated_annual_total"] and s.budget_per_year_inr)
            else fee_info["estimated_annual_total"] <= s.budget_per_year_inr,
        }
        key = (cid, auth, quota)
        prev = best.get(key)
        if prev is None or CLASS_ORDER.index(cls) < CLASS_ORDER.index(prev["classification"]):
            best[key] = option

    # within a class, the most competitive (lowest closing rank) seat first: the best realistic options lead the list
    options = sorted(best.values(), key=lambda o: (CLASS_ORDER.index(o["classification"]), o["history"][0]["closing_rank"]))[:limit]
    summary = defaultdict(int)
    for o in options:
        summary[o["classification"]] += 1
    return {
        "status": "ok",
        "rank_used": s.rank,
        "rank_is_estimate": s.rank_is_estimate,
        "seat_categories_considered": cats,
        "data_years": [min_year, max_year],
        "rules": rules,
        "summary": dict(summary),
        "options": options,
        "disclaimer": "Classifications compare your rank with published historical closing ranks. They are not admission "
        "probabilities or guarantees; cutoffs change every year and official counselling rules prevail.",
    }
