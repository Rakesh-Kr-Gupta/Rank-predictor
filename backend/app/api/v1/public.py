"""Public (unauthenticated-capable) endpoints: reference data, college discovery, cutoffs, seat matrix,
rank prediction, quick eligibility, comparison, content, plans, mentors, calendar, SEO data, contact."""
from __future__ import annotations

from collections import defaultdict

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.orm import Session, aliased

from app.core.config import settings
from app.core.db import get_db, utcnow
from app.core.deps import client_ip, optional_user, rate_limit
from app.core.errors import AppError, NotFound, PaymentRequired
from app.core.pagination import PageParams, apply_sort, paginate
from app.core.serialize import to_dict
from app.models import (
    AnalyticsEvent,
    BlogPost,
    Category,
    College,
    CounsellingAuthority,
    CounsellingEvent,
    Course,
    Cutoff,
    Exam,
    Faq,
    FeeRecord,
    Lead,
    MentorProfile,
    MentorSlot,
    Plan,
    Quota,
    RankPrediction,
    Redirect,
    SeatMatrixEntry,
    SiteSetting,
    SourceDocument,
    State,
    User,
)
from app.services import analytics, billing, rank, rulebook as rb_svc
from app.services.eligibility import LEFTOVER_ROUNDS, RESTRICTED_QUOTAS, StudentInput, analyse

router = APIRouter(prefix="/public", tags=["public"])
PUB = lambda m: and_(m.publish_status == "published", m.deleted_at.is_(None)) if hasattr(m, "deleted_at") else (m.publish_status == "published")  # noqa: E731


def src(db: Session, sid: int | None) -> dict | None:
    if not sid:
        return None
    d = db.get(SourceDocument, sid)
    return {"id": d.id, "title": d.title, "url": d.url, "publication_date": d.publication_date.isoformat() if d.publication_date else None,
            "data_year": d.data_year} if d else None


@router.get("/config")
def config(db: Session = Depends(get_db)):
    public = {s.key: s.value for s in db.scalars(select(SiteSetting).where(SiteSetting.is_public.is_(True)))}
    from app.services.ai.orchestrator import provider_chain

    return {"app_name": settings.app_name, "environment": settings.environment, "settings": public,
            "features": {"online_payments": billing.razorpay_configured(), "razorpay_key_id": settings.razorpay_key_id or None,
                         "ai_llm": bool(provider_chain(db)), "otp_sms": bool(settings.sms_provider), "otp_email": bool(settings.smtp_host)},
            "policy_version": "2026-11"}


@router.get("/reference")
def reference(db: Session = Depends(get_db)):
    return {
        "states": [to_dict(s) for s in db.scalars(select(State).order_by(State.name))],
        "exams": [to_dict(e) for e in db.scalars(select(Exam).where(Exam.is_active.is_(True)).order_by(Exam.code))],
        "courses": [to_dict(c) for c in db.scalars(select(Course).where(Course.is_active.is_(True)).order_by(Course.stream, Course.code))],
        "categories": [to_dict(c) for c in db.scalars(select(Category).order_by(Category.code))],
        "quotas": [to_dict(q) for q in db.scalars(select(Quota).order_by(Quota.code))],
        "authorities": [to_dict(a) for a in db.scalars(select(CounsellingAuthority).order_by(CounsellingAuthority.level, CounsellingAuthority.name))],
    }


def _college_card(c: College, cutoff_courses: set[str] | None = None) -> dict:
    return {"id": c.id, "slug": c.slug, "name": c.name, "state_code": c.state_code, "city": c.city, "district": c.district,
            "institution_type": c.institution_type, "established_year": c.established_year, "hospital_beds": c.hospital_beds,
            "hostel_available": c.hostel_available, "bond_years": c.bond_years, "verification_status": c.verification_status,
            "last_verified_at": c.last_verified_at.isoformat() if c.last_verified_at else None, "is_sponsored": c.is_sponsored,
            "courses": sorted({cc.course_code for cc in c.courses if cc.publish_status == "published"} | (cutoff_courses or set()))}


def _cutoff_courses(db: Session, ids: list[int]) -> dict[int, set[str]]:
    """Courses a college is shown to offer by its published official cutoffs (intake records are not always loaded)."""
    out: dict[int, set[str]] = defaultdict(set)
    if ids:
        for cid, code in db.execute(select(Cutoff.college_id, Cutoff.course_code).where(Cutoff.college_id.in_(ids), PUB(Cutoff)).distinct()):
            out[cid].add(code)
    return out


@router.get("/colleges")
def colleges(request: Request, params: PageParams = Depends(), q: str | None = Query(None, max_length=100), state: str | None = None,
             district: str | None = None, city: str | None = None, type: str | None = Query(None, alias="type"), course: str | None = None,
             hostel: bool | None = None, max_tuition: int | None = Query(None, ge=0), min_beds: int | None = Query(None, ge=0),
             established_from: int | None = None, established_to: int | None = None, no_bond: bool | None = None,
             rank: int | None = Query(None, ge=1), category: str | None = None, quota: str | None = None,
             db: Session = Depends(get_db), user: User | None = Depends(optional_user), _rl=Depends(rate_limit("search"))):
    stmt = select(College).where(PUB(College))
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(College.name.ilike(like), College.city.ilike(like), College.official_code.ilike(like), College.university.ilike(like)))
    if state:
        stmt = stmt.where(College.state_code.in_([s.strip().upper() for s in state.split(",")]))
    if district:
        stmt = stmt.where(College.district.ilike(district))
    if city:
        stmt = stmt.where(College.city.ilike(city))
    if type:
        stmt = stmt.where(College.institution_type.in_(type.split(",")))
    if hostel is not None:
        stmt = stmt.where(College.hostel_available.is_(hostel))
    if min_beds:
        stmt = stmt.where(College.hospital_beds >= min_beds)
    if established_from:
        stmt = stmt.where(College.established_year >= established_from)
    if established_to:
        stmt = stmt.where(College.established_year <= established_to)
    if no_bond:
        stmt = stmt.where(or_(College.bond_years.is_(None), College.bond_years == 0))
    if course:
        from app.models import CollegeCourse

        stmt = stmt.where(or_(
            exists().where(CollegeCourse.college_id == College.id, CollegeCourse.course_code == course, CollegeCourse.publish_status == "published"),
            exists().where(Cutoff.college_id == College.id, Cutoff.course_code == course, PUB(Cutoff))))
    if max_tuition is not None:
        stmt = stmt.where(exists().where(FeeRecord.college_id == College.id, FeeRecord.tuition_per_year <= max_tuition, PUB(FeeRecord)))
    if rank:
        # Same reading as the admission analysis: each college's own latest year with matching cutoffs, regular rounds only
        # (stray rounds fill a few left-over seats far down the list), and quotas with a personal condition (NRI, minority,
        # institution-internal, CW, ESIC) only when that quota is chosen.
        def match(m):
            conds = [m.college_id == College.id, PUB(m), m.round.not_in(LEFTOVER_ROUNDS)]
            if category:
                conds.append(m.category_code == category)
            conds.append(m.quota_code == quota if quota else m.quota_code.not_in(RESTRICTED_QUOTAS))
            if course:
                conds.append(m.course_code == course)
            return conds
        c2 = aliased(Cutoff)
        latest = select(func.max(c2.year)).where(*match(c2)).correlate(College).scalar_subquery()
        stmt = stmt.where(exists().where(*match(Cutoff), Cutoff.closing_rank >= rank, Cutoff.year == latest))
    stmt = apply_sort(stmt, College, params.sort, {"name", "established_year", "hospital_beds", "state_code"}, default="name")
    page = paginate(db, stmt, params)
    offered = _cutoff_courses(db, [c.id for c in page["items"]])
    page["items"] = [_college_card(c, offered.get(c.id)) for c in page["items"]]
    analytics.bump_usage(db, str(user.id) if user else f"ip:{client_ip(request)}", "college_search")
    db.commit()
    return page


def _get_college(db: Session, slug: str) -> College:
    c = db.scalar(select(College).where(College.slug == slug, PUB(College)))
    if not c:
        r = db.scalar(select(Redirect).where(Redirect.from_path == f"/colleges/{slug}", Redirect.is_active.is_(True)))
        if r:
            raise AppError("Moved", code="redirect", status_code=301, details={"to": r.to_path})
        raise NotFound("College not found.")
    return c


@router.get("/colleges/{slug}")
def college_detail(slug: str, db: Session = Depends(get_db)):
    c = _get_college(db, slug)
    fees = db.scalars(select(FeeRecord).where(FeeRecord.college_id == c.id, PUB(FeeRecord)).order_by(FeeRecord.year.desc(), FeeRecord.quota_code)).all()
    cuts = db.scalars(select(Cutoff).where(Cutoff.college_id == c.id, PUB(Cutoff)).order_by(Cutoff.year.desc())).all()
    trend: dict[tuple, dict] = defaultdict(dict)
    # last REGULAR round of each year (R1-R3, mop-up); stray / special-stray lists fill a few left-over seats far down
    # the merit list and are loaded only for some years, so they would make the trend jump. They are used only for a
    # year that has nothing else.
    order = {"R1": 1, "R2": 2, "R3": 3, "MOPUP": 4, "STRAY": -2, "FINAL": -1}
    for x in cuts:
        k = (x.course_code, x.authority_code, x.quota_code, x.category_code)
        cur = trend[k].get(x.year)
        if cur is None or order.get(x.round, 0) > order.get(cur["round"], 0):
            trend[k][x.year] = {"year": x.year, "round": x.round, "closing_rank": x.closing_rank, "opening_rank": x.opening_rank}
    seat_year = db.scalar(select(func.max(SeatMatrixEntry.year)).where(SeatMatrixEntry.college_id == c.id, SeatMatrixEntry.publish_status == "published"))
    seats = db.scalars(select(SeatMatrixEntry).where(SeatMatrixEntry.college_id == c.id, SeatMatrixEntry.year == seat_year,
                                                     SeatMatrixEntry.publish_status == "published")).all() if seat_year else []
    current_year = utcnow().year
    return {
        "college": {**to_dict(c, exclude={"import_job_id", "verified_by_id"}), "state_name": db.get(State, c.state_code).name if db.get(State, c.state_code) else None},
        "source": src(db, c.source_document_id),
        "intake": [{"course_code": cc.course_code, "year": cc.year, "intake": cc.intake, "source": src(db, cc.source_document_id)}
                   for cc in sorted(c.courses, key=lambda x: (-x.year, x.course_code)) if cc.publish_status == "published"],
        "fees": [{**to_dict(f, include={"year", "course_code", "quota_code", "tuition_per_year", "hostel_per_year", "admission_fee", "security_deposit",
                                        "misc_per_year", "other_charges", "notes", "verification_status"}),
                  "is_historical": f.year < current_year, "source": src(db, f.source_document_id)} for f in fees],
        # the first series is what the page shows by default: MBBS, then the open all-India / state seats
        "cutoff_trends": [{"course_code": k[0], "authority_code": k[1], "quota_code": k[2], "category_code": k[3],
                           "points": sorted(v.values(), key=lambda p: p["year"])}
                          for k, v in sorted(trend.items(), key=lambda kv: (kv[0][0] != "MBBS", kv[0][2] not in ("AIQ", "SQ"), kv[0][3] != "GEN",
                                                                             kv[0][2] in RESTRICTED_QUOTAS, -len(kv[1]), kv[0]))],
        "seat_matrix": {"year": seat_year, "entries": [{"round": s.round, "version": s.matrix_version, "quota_code": s.quota_code, "category_code": s.category_code,
                                                         "seats": s.seats, "change_type": s.change_type,
                                                         "effective_date": s.effective_date.isoformat() if s.effective_date else None} for s in seats]},
        "disclaimer": "Fees and cutoffs are year-specific and taken from the cited official documents. Confirm current figures with the college or counselling authority.",
    }


@router.get("/colleges/{slug}/cutoffs")
def college_cutoffs(slug: str, params: PageParams = Depends(), year: int | None = None, quota: str | None = None, category: str | None = None,
                    round: str | None = None, course: str | None = None, db: Session = Depends(get_db)):
    c = _get_college(db, slug)
    stmt = select(Cutoff).where(Cutoff.college_id == c.id, PUB(Cutoff))
    for col, v in ((Cutoff.year, year), (Cutoff.quota_code, quota), (Cutoff.category_code, category), (Cutoff.round, round), (Cutoff.course_code, course)):
        if v is not None:
            stmt = stmt.where(col == v)
    stmt = apply_sort(stmt, Cutoff, params.sort, {"year", "closing_rank", "round"}, default="-year")
    page = paginate(db, stmt, params)
    page["items"] = [{**to_dict(x, include={"id", "year", "round", "course_code", "authority_code", "quota_code", "category_code", "opening_rank",
                                            "closing_rank", "closing_marks", "seats_allotted", "verification_status"}), "source": src(db, x.source_document_id)}
                     for x in page["items"]]
    return page


@router.get("/states/{slug}")
def state_page(slug: str, db: Session = Depends(get_db)):
    s = db.scalar(select(State).where(State.slug == slug))
    if not s:
        raise NotFound("State not found.")
    by_type = dict(db.execute(select(College.institution_type, func.count()).where(College.state_code == s.code, PUB(College)).group_by(College.institution_type)).all())
    cols = db.scalars(select(College).where(College.state_code == s.code, PUB(College)).order_by(College.name).limit(500)).all()
    auths = db.scalars(select(CounsellingAuthority).where(CounsellingAuthority.state_code == s.code)).all()
    offered = _cutoff_courses(db, [c.id for c in cols])
    rb = rb_svc.active_rule_books(db).get(s.code)
    return {"state": to_dict(s), "college_count": sum(by_type.values()), "by_type": by_type, "colleges": [_college_card(c, offered.get(c.id)) for c in cols],
            "authorities": [to_dict(a) for a in auths], "rule_book": rb_svc.serialize_rule_book(rb, s.name) if rb else None}



@router.get("/rule-books")
def list_rule_books(exam_code: str = "NEET_UG", course_code: str = "MBBS", db: Session = Depends(get_db)):
    states = {st.code: st.name for st in db.scalars(select(State))}
    books = rb_svc.active_rule_books(db, exam_code=exam_code, course_code=course_code)
    return {"items": [rb_svc.serialize_rule_book(rb, states.get(code)) for code, rb in sorted(books.items())]}


@router.get("/rule-books/{state_code}")
def get_rule_book(state_code: str, exam_code: str = "NEET_UG", course_code: str = "MBBS", db: Session = Depends(get_db)):
    sc = state_code.upper()
    st = db.get(State, sc)
    if not st:
        raise NotFound("State not found.")
    rb = rb_svc.active_rule_books(db, exam_code=exam_code, course_code=course_code).get(sc)
    if not rb:
        raise NotFound(f"No published rule book for {st.name} yet.")
    return rb_svc.serialize_rule_book(rb, st.name)


@router.get("/cutoffs")
def cutoff_explorer(params: PageParams = Depends(), year: int | None = None, course: str | None = None, quota: str | None = None,
                    category: str | None = None, round: str | None = None, authority: str | None = None, state: str | None = None,
                    type: str | None = None, rank_min: int | None = None, rank_max: int | None = None, q: str | None = Query(None, max_length=100),
                    db: Session = Depends(get_db), user: User | None = Depends(optional_user)):
    ent = billing.entitlements(db, user)
    stmt = select(Cutoff).join(College, College.id == Cutoff.college_id).where(PUB(Cutoff), PUB(College))
    max_year = db.scalar(select(func.max(Cutoff.year)).where(PUB(Cutoff)))
    years_allowed = ent.get("cutoff_years", 2)
    if max_year and years_allowed != -1:
        stmt = stmt.where(Cutoff.year > max_year - years_allowed)
        if year and year <= max_year - years_allowed:
            raise PaymentRequired(f"Your plan includes the latest {years_allowed} years of cutoff history. Upgrade to see {year}.")
    for col, v in ((Cutoff.year, year), (Cutoff.course_code, course), (Cutoff.quota_code, quota), (Cutoff.category_code, category),
                   (Cutoff.round, round), (Cutoff.authority_code, authority), (College.state_code, state), (College.institution_type, type)):
        if v is not None:
            stmt = stmt.where(col == v)
    if rank_min:
        stmt = stmt.where(Cutoff.closing_rank >= rank_min)
    if rank_max:
        stmt = stmt.where(Cutoff.closing_rank <= rank_max)
    if q:
        stmt = stmt.where(College.name.ilike(f"%{q}%"))
    stmt = apply_sort(stmt, Cutoff, params.sort, {"year", "closing_rank", "opening_rank", "round"}, default="closing_rank")
    page = paginate(db, stmt, params)
    page["items"] = [{**to_dict(x, include={"id", "year", "round", "course_code", "authority_code", "quota_code", "category_code", "opening_rank",
                                            "closing_rank", "closing_marks", "verification_status"}),
                      "college": {"id": x.college.id, "slug": x.college.slug, "name": x.college.name, "state_code": x.college.state_code,
                                  "institution_type": x.college.institution_type}, "source": src(db, x.source_document_id)} for x in page["items"]]
    page["years_available"] = [y for (y,) in db.execute(select(Cutoff.year).where(PUB(Cutoff)).distinct().order_by(Cutoff.year.desc()))]
    page["plan_years_limit"] = years_allowed
    return page


@router.get("/seat-matrix")
def seat_matrix(params: PageParams = Depends(), year: int | None = None, round: str | None = None, authority: str | None = None,
                quota: str | None = None, category: str | None = None, course: str | None = None, state: str | None = None,
                college: int | None = None, version: int | None = None, db: Session = Depends(get_db)):
    stmt = select(SeatMatrixEntry).join(College, College.id == SeatMatrixEntry.college_id).where(SeatMatrixEntry.publish_status == "published", PUB(College))
    for col, v in ((SeatMatrixEntry.year, year), (SeatMatrixEntry.round, round), (SeatMatrixEntry.authority_code, authority),
                   (SeatMatrixEntry.quota_code, quota), (SeatMatrixEntry.category_code, category), (SeatMatrixEntry.course_code, course),
                   (College.state_code, state), (SeatMatrixEntry.college_id, college), (SeatMatrixEntry.matrix_version, version)):
        if v is not None:
            stmt = stmt.where(col == v)
    total = db.scalar(select(func.coalesce(func.sum(stmt.subquery().c.seats), 0)))
    stmt = apply_sort(stmt, SeatMatrixEntry, params.sort, {"year", "seats", "round", "matrix_version"}, default="-year")
    page = paginate(db, stmt, params)
    page["items"] = [{**to_dict(s, include={"id", "year", "round", "matrix_version", "effective_date", "course_code", "authority_code", "quota_code",
                                            "category_code", "seats", "change_type", "change_note", "verification_status"}),
                      "college": {"id": s.college.id, "slug": s.college.slug, "name": s.college.name, "state_code": s.college.state_code},
                      "source": src(db, s.source_document_id)} for s in page["items"]]
    page["total_seats"] = int(total or 0)
    page["versions"] = [{"year": y, "round": r, "version": v, "effective_date": e.isoformat() if e else None}
                        for y, r, v, e in db.execute(select(SeatMatrixEntry.year, SeatMatrixEntry.round, SeatMatrixEntry.matrix_version,
                                                            func.max(SeatMatrixEntry.effective_date)).where(SeatMatrixEntry.publish_status == "published")
                                                     .group_by(SeatMatrixEntry.year, SeatMatrixEntry.round, SeatMatrixEntry.matrix_version)
                                                     .order_by(SeatMatrixEntry.year.desc(), SeatMatrixEntry.round, SeatMatrixEntry.matrix_version.desc()).limit(100))]
    return page


@router.get("/seat-matrix/diff")
def seat_matrix_diff(year: int, round: str, from_version: int, to_version: int, db: Session = Depends(get_db)):
    def load(v):
        rows = db.scalars(select(SeatMatrixEntry).where(SeatMatrixEntry.year == year, SeatMatrixEntry.round == round, SeatMatrixEntry.matrix_version == v,
                                                        SeatMatrixEntry.publish_status == "published")).all()
        return {(r.college_id, r.course_code, r.authority_code, r.quota_code, r.category_code): r for r in rows}

    a, b = load(from_version), load(to_version)
    changes = []
    for k in sorted(set(a) | set(b)):
        before, after = (a[k].seats if k in a else 0), (b[k].seats if k in b else 0)
        if before != after:
            c = db.get(College, k[0])
            changes.append({"college": {"id": c.id, "name": c.name, "slug": c.slug}, "course_code": k[1], "authority_code": k[2], "quota_code": k[3],
                            "category_code": k[4], "before": before, "after": after, "delta": after - before,
                            "type": "added" if k not in a else "withdrawn" if k not in b else "modified"})
    return {"year": year, "round": round, "from_version": from_version, "to_version": to_version, "changes": changes,
            "source_from": src(db, next(iter(a.values())).source_document_id) if a else None,
            "source_to": src(db, next(iter(b.values())).source_document_id) if b else None}


class PredictIn(BaseModel):
    marks: float = Field(ge=-180, le=720)
    exam_code: str = "NEET_UG"
    target_year: int | None = Field(None, ge=2000, le=2100)
    category_code: str | None = None
    expected_candidates: int | None = Field(None, ge=1000, le=10_000_000)


@router.post("/rank/predict")
def predict_rank(body: PredictIn, db: Session = Depends(get_db), user: User | None = Depends(optional_user), _rl=Depends(rate_limit("rank", "30/minute"))):
    res = rank.predict(db, exam_code=body.exam_code, marks=body.marks, target_year=body.target_year, expected_candidates=body.expected_candidates,
                       category_code=body.category_code)
    db.add(RankPrediction(user_id=user.id if user else None, exam_code=body.exam_code, target_year=res["target_year"], marks=body.marks,
                          category_code=body.category_code, result={k: v for k, v in res.items() if k != "per_year"},
                          model_version=res["model"]["version"], dataset_version=res["model"]["dataset_version"]))
    db.commit()
    return res


@router.get("/rank/model")
def rank_model(exam_code: str = "NEET_UG", db: Session = Depends(get_db)):
    from app.models import ModelVersion

    mv = db.scalar(select(ModelVersion).where(ModelVersion.exam_code == exam_code, ModelVersion.status == "active").order_by(ModelVersion.id.desc()))
    pts = rank.load_points(db, exam_code)
    return {"model": to_dict(mv) if mv else None, "years_with_data": sorted(pts), "points": sum(len(v) for v in pts.values()),
            "candidate_counts": rank.load_appeared(db, exam_code), "method": rank.__doc__}


class QuickEligibilityIn(BaseModel):
    exam_code: str = "NEET_UG"
    exam_year: int | None = None
    marks: float | None = None
    rank: int = Field(ge=1, le=5_000_000)
    category_code: str = "GEN"
    state_category_code: str | None = Field(None, max_length=20)
    is_pwd: bool = False
    domicile_state: str | None = None
    course_code: str = "MBBS"
    institution_preference: str = Field("any", pattern="^(government|private|any)$")
    budget_per_year_inr: int | None = Field(None, ge=0)
    preferred_states: list[str] = Field(default_factory=list, max_length=36)
    quotas: list[str] = Field(default_factory=list, max_length=20)
    class12_pcb_percent: float | None = Field(None, ge=0, le=100)
    round: str | None = Field(None, pattern="^(R1|R2|R3|R4|MOPUP|STRAY|FINAL)$")
    nri_eligible: bool = False
    target_state: str | None = Field(None, min_length=2, max_length=4)


@router.post("/eligibility/analyse")
def quick_analyse(body: QuickEligibilityIn, db: Session = Depends(get_db), user: User | None = Depends(optional_user), _rl=Depends(rate_limit("analyse", "30/minute"))):
    s = StudentInput(**body.model_dump())
    if s.target_state:
        s.target_state = s.target_state.upper()
    res = analyse(db, s)
    return res


@router.post("/rule-books/{state_code}/advisory")
def rule_book_advisory(state_code: str, body: QuickEligibilityIn, db: Session = Depends(get_db), _rl=Depends(rate_limit("analyse", "20/minute"))):
    sc = state_code.upper()
    st = db.get(State, sc)
    if not st:
        raise NotFound("State not found.")
    rb = rb_svc.active_rule_books(db, exam_code=body.exam_code, course_code=body.course_code).get(sc)
    if not rb:
        raise NotFound(f"No published rule book for {st.name} yet.")
    s = StudentInput(**{**body.model_dump(), "target_state": sc})
    analysis = analyse(db, s, include_unlikely=True, limit=50)
    adv = rb_svc.generate_ai_rule_advisory(
        db,
        student_context={"domicile_state": s.domicile_state, "marks": s.marks, "rank": s.rank, "category": s.category_code, "round": s.round, "nri_eligible": s.nri_eligible},
        rule_book=rb_svc.serialize_rule_book(rb, st.name),
        matched_summary=analysis.get("smart_advisory") or {},
    )
    return {"advisory": adv, "analysis": analysis}


@router.get("/compare")
def compare(ids: str = Query(..., max_length=200), db: Session = Depends(get_db), user: User | None = Depends(optional_user)):
    try:
        id_list = [int(x) for x in ids.split(",") if x.strip()][:10]
    except ValueError as exc:
        raise AppError("ids must be comma-separated numbers") from exc
    ent = billing.entitlements(db, user)
    limit = ent.get("compare_max", 2)
    if limit != -1 and len(id_list) > limit:
        raise PaymentRequired(f"Your plan allows comparing up to {limit} colleges at once.")
    out = []
    for cid in id_list:
        c = db.scalar(select(College).where(College.id == cid, PUB(College)))
        if c:
            out.append(college_detail(c.slug, db))
    return {"colleges": out}


@router.get("/blog")
def blog(params: PageParams = Depends(), category: str | None = None, kind: str | None = None, tag: str | None = None, db: Session = Depends(get_db)):
    stmt = select(BlogPost).where(BlogPost.status == "published", BlogPost.deleted_at.is_(None))
    if category:
        stmt = stmt.where(BlogPost.category == category)
    if kind:
        stmt = stmt.where(BlogPost.kind == kind)
    if tag:
        stmt = stmt.where(BlogPost.tags.any(tag))
    stmt = apply_sort(stmt, BlogPost, params.sort, {"published_at", "title"}, default="-published_at")
    page = paginate(db, stmt, params)
    page["items"] = [to_dict(p, exclude={"body_md", "reviewed_by_id"}) for p in page["items"]]
    return page


@router.get("/blog/{slug}")
def blog_post(slug: str, db: Session = Depends(get_db)):
    p = db.scalar(select(BlogPost).where(BlogPost.slug == slug, BlogPost.status == "published", BlogPost.deleted_at.is_(None)))
    if not p:
        raise NotFound("Article not found.")
    related = db.scalars(select(BlogPost).where(BlogPost.status == "published", BlogPost.id != p.id, BlogPost.category == p.category,
                                                BlogPost.deleted_at.is_(None)).order_by(BlogPost.published_at.desc()).limit(4)).all()
    return {"post": to_dict(p, exclude={"reviewed_by_id"}), "related": [{"slug": r.slug, "title": r.title, "excerpt": r.excerpt} for r in related]}


@router.get("/faqs")
def faqs(topic: str | None = None, db: Session = Depends(get_db)):
    stmt = select(Faq).where(Faq.is_published.is_(True), Faq.deleted_at.is_(None))
    if topic:
        stmt = stmt.where(Faq.topic == topic)
    return [to_dict(f) for f in db.scalars(stmt.order_by(Faq.topic, Faq.sort_order))]


@router.get("/plans")
def plans(db: Session = Depends(get_db)):
    rows = db.scalars(select(Plan).where(Plan.is_active.is_(True), Plan.is_public.is_(True), Plan.deleted_at.is_(None)).order_by(Plan.sort_order, Plan.tier))
    out = []
    for p in rows:
        d = to_dict(p)
        d["gst_paise"] = round(p.price_paise * p.gst_rate_pct / 100)
        d["price_with_gst_paise"] = p.price_paise + d["gst_paise"]
        out.append(d)
    return out


class ContactIn(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    email: EmailStr | None = None
    phone: str | None = Field(None, max_length=20)
    lead_type: str = Field("student", pattern="^(student|parent|institution|mentor|other)$")
    message: str = Field(min_length=5, max_length=3000)
    consent_contact: bool
    consent_marketing: bool = False
    utm: dict = Field(default_factory=dict)
    website: str | None = Field(None, max_length=0, description="honeypot; must be empty")


@router.post("/contact", status_code=201)
def contact(body: ContactIn, db: Session = Depends(get_db), _rl=Depends(rate_limit("contact", "5/minute"))):
    if not body.consent_contact:
        raise AppError("Please allow us to contact you about this enquiry.", code="consent_required")
    if not body.email and not body.phone:
        raise AppError("Provide an email or phone number so we can reply.", code="contact_required")
    lead = Lead(name=body.name, email=body.email, phone=body.phone, lead_type=body.lead_type, message=body.message, source="contact_form",
                utm={k: str(v)[:80] for k, v in list(body.utm.items())[:6]}, consent_marketing=body.consent_marketing)
    db.add(lead)
    db.commit()
    return {"status": "received", "id": lead.id}


@router.get("/mentors")
def mentors(params: PageParams = Depends(), specialization: str | None = None, language: str | None = None, db: Session = Depends(get_db)):
    stmt = select(MentorProfile).where(MentorProfile.is_listed.is_(True), MentorProfile.verification_status == "verified")
    if specialization:
        stmt = stmt.where(MentorProfile.specializations.any(specialization))
    if language:
        stmt = stmt.where(MentorProfile.languages.any(language))
    stmt = stmt.order_by(MentorProfile.rating_avg.desc(), MentorProfile.user_id)
    page = paginate(db, stmt, params)
    page["items"] = [{**to_dict(m, exclude={"payout_details_enc", "commission_pct", "verified_by_id"}), "name": db.get(User, m.user_id).full_name} for m in page["items"]]
    return page


@router.get("/mentors/{mentor_id}")
def mentor_detail(mentor_id: int, db: Session = Depends(get_db)):
    m = db.get(MentorProfile, mentor_id)
    if not m or not m.is_listed or m.verification_status != "verified":
        raise NotFound("Mentor not found.")
    slots = db.scalars(select(MentorSlot).where(MentorSlot.mentor_id == mentor_id, MentorSlot.status == "open", MentorSlot.starts_at > utcnow())
                       .order_by(MentorSlot.starts_at).limit(60)).all()
    return {"mentor": {**to_dict(m, exclude={"payout_details_enc", "commission_pct", "verified_by_id"}), "name": db.get(User, m.user_id).full_name},
            "open_slots": [{"id": s.id, "starts_at": s.starts_at.isoformat(), "ends_at": s.ends_at.isoformat()} for s in slots]}


@router.get("/calendar")
def calendar(authority: str | None = None, year: int | None = None, db: Session = Depends(get_db)):
    stmt = select(CounsellingEvent).where(PUB(CounsellingEvent), CounsellingEvent.superseded_by_id.is_(None))
    if authority:
        stmt = stmt.where(CounsellingEvent.authority_code == authority)
    if year:
        stmt = stmt.where(CounsellingEvent.year == year)
    rows = db.scalars(stmt.order_by(CounsellingEvent.starts_at.nulls_last()).limit(500)).all()
    return [{**to_dict(e, include={"id", "authority_code", "year", "round", "event_type", "title", "starts_at", "ends_at", "notes", "verification_status"}),
             "source": src(db, e.source_document_id)} for e in rows]


@router.get("/data-status")
def data_status(db: Session = Depends(get_db)):
    return analytics.data_completeness(db)


class PublicChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    state_code: str | None = Field(None, min_length=2, max_length=4)
    domicile_state: str | None = Field(None, min_length=2, max_length=4)
    rank: int | None = Field(None, ge=1, le=5_000_000)
    marks: float | None = Field(None, ge=-180, le=720)


@router.post("/chat")
def public_chat(body: PublicChatIn, db: Session = Depends(get_db), _rl=Depends(rate_limit("ai", "30/minute"))):
    return rb_svc.public_chat_reply(
        db,
        message=body.message.strip(),
        context_state=body.state_code,
        domicile_state=body.domicile_state,
        rank_val=body.rank,
        marks_val=body.marks,
    )


@router.get("/sitemap")
def sitemap_data(db: Session = Depends(get_db)):
    cols = db.execute(select(College.slug, College.updated_at).where(PUB(College)).order_by(College.id)).all()
    posts = db.execute(select(BlogPost.slug, BlogPost.updated_at).where(BlogPost.status == "published", BlogPost.deleted_at.is_(None))).all()
    states_with = db.execute(select(State.slug, func.max(College.updated_at)).join(College, College.state_code == State.code)
                             .where(PUB(College)).group_by(State.slug)).all()
    mentors = db.execute(select(MentorProfile.user_id, MentorProfile.updated_at).where(MentorProfile.is_listed.is_(True), MentorProfile.verification_status == "verified")).all()
    return {"colleges": [{"slug": s, "lastmod": u.isoformat()} for s, u in cols],
            "posts": [{"slug": s, "lastmod": u.isoformat()} for s, u in posts],
            "states": [{"slug": s, "lastmod": u.isoformat() if u else None} for s, u in states_with],  # only states that have published colleges (no thin pages)
            "mentors": [{"id": i, "lastmod": u.isoformat()} for i, u in mentors]}


@router.get("/redirect")
def resolve_redirect(path: str = Query(..., max_length=400), db: Session = Depends(get_db)):
    r = db.scalar(select(Redirect).where(Redirect.from_path == path, Redirect.is_active.is_(True)))
    if not r:
        raise NotFound("No redirect.")
    r.hits += 1
    db.commit()
    return {"to": r.to_path, "status_code": r.status_code}


class TrackIn(BaseModel):
    name: str = Field(pattern="^[a-z_]{3,60}$")
    path: str | None = Field(None, max_length=300)
    session_id: str | None = Field(None, max_length=64)
    props: dict = Field(default_factory=dict)
    utm_source: str | None = Field(None, max_length=80)
    utm_campaign: str | None = Field(None, max_length=80)
    analytics_consent: bool


@router.post("/track", status_code=202)
def track(body: TrackIn, db: Session = Depends(get_db), user: User | None = Depends(optional_user), _rl=Depends(rate_limit("track", "120/minute"))):
    if not body.analytics_consent:
        return {"status": "ignored_no_consent"}
    db.add(AnalyticsEvent(at=utcnow(), name=body.name, user_id=user.id if user else None, session_id=body.session_id, path=body.path,
                          props={k: str(v)[:100] for k, v in list(body.props.items())[:10]}, utm_source=body.utm_source, utm_campaign=body.utm_campaign))
    db.commit()
    return {"status": "recorded"}
