"""Student portal API (/me/*). Every endpoint is scoped to the authenticated user."""
from __future__ import annotations

import csv
import io
import random
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import HTMLResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.config import settings
from app.core.db import get_db, utcnow
from app.core.deps import client_ip, rate_limit, require
from app.core.errors import AppError, Conflict, NotFound, PaymentRequired
from app.core.pagination import PageParams, paginate
from app.core.serialize import to_dict
from app.core.storage import get_storage
from app.models import (
    AIConversation,
    AIMemory,
    AIMessage,
    Booking,
    CaseEvent,
    Chapter,
    ChoiceItem,
    ChoiceList,
    College,
    CounsellingCase,
    CreditLedger,
    DataRequest,
    GuardianLink,
    Invoice,
    MentorProfile,
    MentorSlot,
    MockTest,
    Notification,
    NotificationPreference,
    Order,
    Plan,
    Question,
    RankPrediction,
    Referral,
    Refund,
    SavedCollege,
    State,
    StudentDocument,
    StudentProfile,
    StudyPlanItem,
    Subscription,
    Task,
    TestAttempt,
    Ticket,
    TicketMessage,
    User,
)
from app.services import analytics, billing, choice as choice_svc, documents as doc_svc, rulebook as rb_svc
from app.services.ai import orchestrator
from app.services.ai.tools import student_input
from app.services.counselling import STAGE_LABELS, STAGES, log_case, next_actions, upcoming_events
from app.services.eligibility import analyse
from app.services.jobs import enqueue
from app.services.privacy import current_consents, record_consent

router = APIRouter(prefix="/me", tags=["student"])
Student = Depends(require("portal:student"))
AnyUser = Depends(require())


def _ent_flag(db: Session, user: User, key: str, label: str) -> None:
    if not billing.entitlements(db, user).get(key):
        raise PaymentRequired(f"{label} is available on paid plans. See Plans & Pricing to upgrade.")


# ---------------------------------------------------------------- profile ----
class ProfileIn(BaseModel):
    full_name: str | None = Field(None, min_length=2, max_length=150)
    preferred_language: str | None = Field(None, pattern="^(en|hi)$")
    date_of_birth: date | None = None
    gender: str | None = Field(None, pattern="^(female|male|other|prefer_not)$")
    nationality: str | None = Field(None, pattern="^(indian|oci|pio|foreign)$")
    domicile_state: str | None = Field(None, max_length=4)
    category_code: str | None = Field(None, max_length=20)
    state_category_code: str | None = Field(None, max_length=20)
    is_pwd: bool | None = None
    board: str | None = Field(None, max_length=60)
    class12_year: int | None = Field(None, ge=1990, le=2100)
    class12_pcb_percent: float | None = Field(None, ge=0, le=100)
    class12_overall_percent: float | None = Field(None, ge=0, le=100)
    target_exam: str | None = None
    exam_year: int | None = Field(None, ge=2000, le=2100)
    exam_roll_no: str | None = Field(None, max_length=30)
    marks: float | None = Field(None, ge=-180, le=720)
    air: int | None = Field(None, ge=1, le=5_000_000)
    category_rank: int | None = Field(None, ge=1, le=5_000_000)
    percentile: float | None = Field(None, ge=0, le=100)
    preferred_courses: list[str] | None = Field(None, max_length=10)
    preferred_states: list[str] | None = Field(None, max_length=36)
    institution_preference: str | None = Field(None, pattern="^(government|private|any)$")
    budget_per_year_inr: int | None = Field(None, ge=0, le=100_000_000)
    goals: str | None = Field(None, max_length=2000)
    guardian_name: str | None = Field(None, max_length=150)
    guardian_phone: str | None = Field(None, max_length=20)


PROFILE_FIELDS = ["date_of_birth", "domicile_state", "category_code", "board", "class12_pcb_percent", "exam_year", "marks", "air",
                  "preferred_courses", "preferred_states", "budget_per_year_inr"]


def _profile(db: Session, user: User) -> StudentProfile:
    p = db.get(StudentProfile, user.id)
    if not p:
        p = StudentProfile(user_id=user.id)
        db.add(p)
        db.flush()
    return p


def profile_completion(p: StudentProfile) -> dict:
    missing = [f for f in PROFILE_FIELDS if getattr(p, f) in (None, [], "")]
    return {"percent": round(100 * (len(PROFILE_FIELDS) - len(missing)) / len(PROFILE_FIELDS)), "missing": missing}


@router.get("/profile")
def get_profile(user: User = Student, db: Session = Depends(get_db)):
    p = _profile(db, user)
    db.commit()
    return {"user": {"full_name": user.full_name, "email": user.email, "phone": user.phone, "preferred_language": user.preferred_language},
            "profile": to_dict(p), "completion": profile_completion(p)}


@router.put("/profile")
def update_profile(body: ProfileIn, user: User = Student, db: Session = Depends(get_db)):
    p = _profile(db, user)
    data = body.model_dump(exclude_unset=True)
    if "full_name" in data:
        user.full_name = data.pop("full_name")
    if "preferred_language" in data:
        user.preferred_language = data.pop("preferred_language")
    if "air" in data and data["air"] != p.air:
        p.result_verified = False  # changed AIR needs re-verification from a reviewed scorecard
    for k, v in data.items():
        setattr(p, k, v)
    p.profile_updated_at = utcnow()
    db.commit()
    return {"profile": to_dict(p), "completion": profile_completion(p)}


# ---------------------------------------------------------------- dashboard ----
@router.get("/dashboard")
def dashboard(user: User = Student, db: Session = Depends(get_db)):
    p = _profile(db, user)
    saved = db.scalar(select(func.count()).select_from(SavedCollege).where(SavedCollege.user_id == user.id)) or 0
    docs = dict(db.execute(select(StudentDocument.status, func.count()).where(StudentDocument.user_id == user.id, StudentDocument.deleted_at.is_(None))
                           .group_by(StudentDocument.status)).all())
    cases = db.scalars(select(CounsellingCase).where(CounsellingCase.user_id == user.id)).all()
    deadlines = []
    for c in cases:
        deadlines += [{"title": e.title, "ends_at": e.ends_at.isoformat(), "authority": e.authority_code, "type": e.event_type} for e in upcoming_events(db, c.authority_code, c.year, days=30)]
    last_pred = db.scalar(select(RankPrediction).where(RankPrediction.user_id == user.id).order_by(RankPrediction.id.desc()))
    tasks = db.scalars(select(Task).where(Task.user_id == user.id, Task.status == "open").order_by(Task.due_at.nulls_last()).limit(10)).all()
    unread = db.scalar(select(func.count()).select_from(Notification).where(Notification.user_id == user.id, Notification.channel == "in_app",
                                                                            Notification.read_at.is_(None))) or 0
    comp = profile_completion(p)
    actions = []
    if comp["missing"]:
        actions.append({"label": "Complete your profile", "link": "/app/profile", "why": f"Missing: {', '.join(m.replace('_', ' ') for m in comp['missing'][:4])}"})
    if p.marks is not None and not p.air:
        actions.append({"label": "Estimate your rank range", "link": "/app/rank-predictor", "why": "You have marks but no AIR saved."})
    if p.air:
        actions.append({"label": "Run admission analysis", "link": "/app/analysis", "why": "See which colleges historically matched your rank."})
    if not docs:
        actions.append({"label": "Upload your documents", "link": "/app/documents", "why": "Check documents early to avoid last-minute issues."})
    if not cases:
        actions.append({"label": "Start a counselling tracker", "link": "/app/counselling", "why": "Track registration, choices, allotment and reporting."})
    if docs.get("correction_required"):
        actions.insert(0, {"label": f"Fix {docs['correction_required']} document(s)", "link": "/app/documents", "why": "Correction required."})
    routes = []
    if p.air:
        res = analyse(db, student_input(db, user))
        routes = [{"quota": q, "options": n} for q, n in sorted(
            ((q, sum(1 for o in res.get("options", []) if o["quota_code"] == q and o["classification"] in ("strong_match", "competitive")))
             for q in {o["quota_code"] for o in res.get("options", [])}), key=lambda x: -x[1])]
    db.commit()
    return {"profile_completion": comp, "exam": {"exam": p.target_exam, "year": p.exam_year, "marks": p.marks, "air": p.air, "result_verified": p.result_verified},
            "last_rank_estimate": last_pred.result if last_pred else None, "saved_colleges": saved, "documents": docs,
            "counselling": [{"id": c.id, "authority": c.authority_code, "year": c.year, "stage": c.stage, "stage_label": STAGE_LABELS[c.stage],
                             "progress": round(100 * STAGES.index(c.stage) / 7) if c.stage in STAGES[:8] else 100, "next_actions": next_actions(c)} for c in cases],
            "upcoming_deadlines": sorted(deadlines, key=lambda d: d["ends_at"])[:8], "tasks": [to_dict(t) for t in tasks],
            "unread_notifications": unread, "recommended_actions": actions[:6], "eligible_routes": routes,
            "entitlements": billing.entitlements(db, user)}


# ---------------------------------------------------------------- saved colleges ----
@router.get("/saved-colleges")
def saved_colleges(user: User = Student, db: Session = Depends(get_db)):
    rows = db.execute(select(SavedCollege, College).join(College, College.id == SavedCollege.college_id).where(SavedCollege.user_id == user.id)
                      .order_by(SavedCollege.id.desc())).all()
    return [{"id": s.id, "note": s.note, "saved_at": s.created_at.isoformat(),
             "college": {"id": c.id, "slug": c.slug, "name": c.name, "state_code": c.state_code, "city": c.city, "institution_type": c.institution_type}} for s, c in rows]


class SaveIn(BaseModel):
    college_id: int
    note: str | None = Field(None, max_length=1000)


@router.post("/saved-colleges", status_code=201)
def save_college(body: SaveIn, user: User = Student, db: Session = Depends(get_db)):
    if not db.scalar(select(College.id).where(College.id == body.college_id, College.publish_status == "published")):
        raise NotFound("College not found.")
    limit = billing.entitlements(db, user).get("saved_colleges_max", 10)
    n = db.scalar(select(func.count()).select_from(SavedCollege).where(SavedCollege.user_id == user.id)) or 0
    if limit != -1 and n >= limit:
        raise PaymentRequired(f"Your plan allows saving up to {limit} colleges.")
    if db.scalar(select(SavedCollege.id).where(SavedCollege.user_id == user.id, SavedCollege.college_id == body.college_id)):
        raise Conflict("Already saved.", code="already_saved")
    s = SavedCollege(user_id=user.id, college_id=body.college_id, note=body.note)
    db.add(s)
    db.commit()
    return {"id": s.id}


@router.delete("/saved-colleges/{college_id}")
def unsave(college_id: int, user: User = Student, db: Session = Depends(get_db)):
    s = db.scalar(select(SavedCollege).where(SavedCollege.user_id == user.id, SavedCollege.college_id == college_id))
    if not s:
        raise NotFound("Not saved.")
    db.delete(s)
    db.commit()
    return {"status": "removed"}


@router.get("/rank-predictions")
def my_predictions(user: User = Student, db: Session = Depends(get_db)):
    return [to_dict(r) for r in db.scalars(select(RankPrediction).where(RankPrediction.user_id == user.id).order_by(RankPrediction.id.desc()).limit(20))]


# ---------------------------------------------------------------- analysis ----
class AnalysisIn(BaseModel):
    rank: int | None = Field(None, ge=1, le=5_000_000)
    domicile_state: str | None = None
    target_state: str | None = None
    round: str | None = Field(None, pattern="^(R1|R2|R3|MOPUP|STRAY|FINAL)$")
    nri_eligible: bool = False
    institution_preference: str | None = Field(None, pattern="^(government|private|any)$")
    budget_per_year_inr: int | None = Field(None, ge=0)
    preferred_states: list[str] | None = None
    quotas: list[str] | None = None
    course_code: str | None = None
    include_unlikely: bool = False


@router.post("/analysis")
def my_analysis(body: AnalysisIn, user: User = Student, db: Session = Depends(get_db)):
    _ent_flag(db, user, "admission_analysis", "Detailed admission analysis")
    s = student_input(db, user, body.model_dump(exclude={"include_unlikely"}, exclude_none=True))
    if s.target_state:
        s.target_state = s.target_state.upper()
    if body.rank:
        s.rank_is_estimate = body.rank != (db.get(StudentProfile, user.id).air if db.get(StudentProfile, user.id) else None)
    return analyse(db, s, include_unlikely=body.include_unlikely)


@router.post("/analysis/ai-note")
def my_analysis_ai_note(body: AnalysisIn, user: User = Student, db: Session = Depends(get_db)):
    _ent_flag(db, user, "admission_analysis", "Detailed admission analysis")
    s = student_input(db, user, body.model_dump(exclude={"include_unlikely"}, exclude_none=True))
    sc = (s.target_state or s.domicile_state or "MP").upper()
    s.target_state = sc
    st = db.get(State, sc)
    rb = rb_svc.active_rule_books(db, exam_code=s.exam_code, course_code=s.course_code).get(sc)
    if not rb:
        raise NotFound(f"No published rule book for {sc} yet.")
    analysis = analyse(db, s, include_unlikely=body.include_unlikely)
    adv = rb_svc.generate_ai_rule_advisory(
        db,
        student_context={"domicile_state": s.domicile_state, "marks": s.marks, "rank": s.rank, "category": s.category_code, "round": s.round, "nri_eligible": s.nri_eligible},
        rule_book=rb_svc.serialize_rule_book(rb, st.name if st else sc),
        matched_summary=analysis.get("smart_advisory") or {},
    )
    return {"advisory": adv}


class SimulateIn(BaseModel):
    scenarios: list[dict] = Field(min_length=1, max_length=6)
    rank: int | None = None


@router.post("/analysis/simulate")
def simulate(body: SimulateIn, user: User = Student, db: Session = Depends(get_db)):
    _ent_flag(db, user, "choice_simulator", "Scenario simulator")
    s = student_input(db, user, {"rank": body.rank} if body.rank else None)
    if not s.rank:
        raise AppError("Add your AIR to the profile (or provide a rank) to simulate scenarios.", code="need_rank")
    return choice_svc.simulate(db, s, body.scenarios)


# ---------------------------------------------------------------- choice lists ----
class ChoiceListIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    authority_code: str
    course_code: str = "MBBS"
    year: int = Field(ge=2000, le=2100)
    round: str = Field("R1", pattern="^(R1|R2|R3|MOPUP|STRAY|FINAL)$")


class GenerateIn(BaseModel):
    strategy: str
    preferred_college_ids: list[int] = Field(default_factory=list, max_length=300)
    rank: int | None = None


class ItemsIn(BaseModel):
    items: list[dict] = Field(max_length=1000)  # [{college_id, quota_code}]


def _list(db: Session, user: User, lid: int) -> ChoiceList:
    cl = db.get(ChoiceList, lid)
    if not cl or cl.user_id != user.id or cl.deleted_at:
        raise NotFound("Choice list not found.")
    return cl


def _list_out(db: Session, cl: ChoiceList) -> dict:
    d = to_dict(cl)
    cols = {c.id: c for c in db.scalars(select(College).where(College.id.in_([i.college_id for i in cl.items])))} if cl.items else {}
    d["items"] = [{"id": i.id, "position": i.position, "college_id": i.college_id, "quota_code": i.quota_code, "classification": i.classification,
                   "reason": i.reason, "college": {"name": cols[i.college_id].name, "slug": cols[i.college_id].slug, "state_code": cols[i.college_id].state_code,
                                                   "institution_type": cols[i.college_id].institution_type} if i.college_id in cols else None} for i in cl.items]
    return d


@router.get("/choice-lists")
def choice_lists(user: User = Student, db: Session = Depends(get_db)):
    return {"strategies": choice_svc.STRATEGIES,
            "lists": [_list_out(db, c) for c in db.scalars(select(ChoiceList).where(ChoiceList.user_id == user.id, ChoiceList.deleted_at.is_(None)).order_by(ChoiceList.id.desc()))]}


@router.post("/choice-lists", status_code=201)
def create_choice_list(body: ChoiceListIn, user: User = Student, db: Session = Depends(get_db)):
    _ent_flag(db, user, "choice_simulator", "Choice-filling simulator")
    cl = ChoiceList(user_id=user.id, **body.model_dump())
    db.add(cl)
    db.commit()
    return _list_out(db, cl)


@router.get("/choice-lists/{lid}")
def get_choice_list(lid: int, user: User = Student, db: Session = Depends(get_db)):
    return _list_out(db, _list(db, user, lid))


@router.post("/choice-lists/{lid}/generate")
def generate(lid: int, body: GenerateIn, user: User = Student, db: Session = Depends(get_db)):
    cl = _list(db, user, lid)
    if cl.status == "confirmed":
        raise Conflict("This list is confirmed. Duplicate it to make changes.")
    if body.strategy not in choice_svc.STRATEGIES:
        raise AppError("Unknown strategy.")
    s = student_input(db, user, {"rank": body.rank, "course_code": cl.course_code} if body.rank else {"course_code": cl.course_code})
    if not s.rank:
        raise AppError("Add your AIR to your profile first.", code="need_rank")
    res = analyse(db, s)
    opts = [o for o in res.get("options", []) if o["authority_code"] == cl.authority_code]
    ordered = choice_svc.order_options(opts, body.strategy, s, body.preferred_college_ids)
    cl.items.clear()
    db.flush()
    for i, o in enumerate(ordered, 1):
        cl.items.append(ChoiceItem(position=i, college_id=o["college"]["id"], quota_code=o["quota_code"], classification=o["classification"],
                                   reason=choice_svc.explain_item(o, body.strategy, i)))
    cl.strategy, cl.status = body.strategy, "draft"
    cl.validation = _validate(db, cl)
    db.commit()
    excluded = [{"college": o["college"]["name"], "quota": o["quota_code"], "reason": o["classification_label"]}
                for o in res.get("options", []) if o["classification"] == "not_eligible" and o["authority_code"] == cl.authority_code][:50]
    return {**_list_out(db, cl), "excluded": excluded, "analysis_status": res["status"], "disclaimer": res.get("disclaimer")}


def _validate(db: Session, cl: ChoiceList) -> dict:
    from app.models import SiteSetting

    cfg = db.get(SiteSetting, "choice_filling")
    max_items = (cfg.value or {}).get("max_items", {}).get(cl.authority_code) if cfg else None
    items = [{"college_id": i.college_id, "quota_code": i.quota_code, "authority_code": cl.authority_code, "classification": i.classification,
              "latest_closing_rank": (i.reason or {}).get("latest_closing_rank")} for i in cl.items]
    return choice_svc.validate_list(items, authority_code=cl.authority_code, max_items=max_items)


@router.put("/choice-lists/{lid}/items")
def set_items(lid: int, body: ItemsIn, user: User = Student, db: Session = Depends(get_db)):
    cl = _list(db, user, lid)
    if cl.status == "confirmed":
        raise Conflict("This list is confirmed. Duplicate it to make changes.")
    old = {(i.college_id, i.quota_code): i for i in cl.items}
    cl.items.clear()
    db.flush()
    for pos, it in enumerate(body.items, 1):
        try:
            cid, quota = int(it["college_id"]), str(it["quota_code"])
        except (KeyError, ValueError, TypeError) as exc:
            raise AppError(f"Item {pos} needs college_id and quota_code.") from exc
        prev = old.get((cid, quota))
        cl.items.append(ChoiceItem(position=pos, college_id=cid, quota_code=quota, classification=prev.classification if prev else None,
                                   reason={**(prev.reason if prev else {"why": ["Added manually."]}), "manually_positioned": True}))
    cl.strategy = "custom" if cl.strategy != "custom" and body.items else cl.strategy
    cl.status = "draft"
    db.flush()
    cl.validation = _validate(db, cl)
    db.commit()
    return _list_out(db, cl)


@router.post("/choice-lists/{lid}/validate")
def validate_choice_list(lid: int, user: User = Student, db: Session = Depends(get_db)):
    cl = _list(db, user, lid)
    cl.validation = _validate(db, cl)
    db.commit()
    return cl.validation


@router.post("/choice-lists/{lid}/confirm")
def confirm(lid: int, body: dict, user: User = Student, db: Session = Depends(get_db)):
    cl = _list(db, user, lid)
    if not body.get("i_understand_this_is_not_an_official_submission"):
        raise AppError("Please confirm you understand this does not submit choices to the official portal.", code="confirmation_required")
    v = _validate(db, cl)
    if not v["valid"]:
        raise AppError("Fix the errors in your list before confirming.", code="invalid_list", details=v["errors"])
    cl.status, cl.confirmed_at, cl.validation = "confirmed", utcnow(), v
    audit(db, "choice_list.confirm", actor_id=user.id, entity="choice_list", entity_id=cl.id, data={"count": len(cl.items)})
    db.commit()
    return _list_out(db, cl)


@router.post("/choice-lists/{lid}/duplicate", status_code=201)
def duplicate(lid: int, user: User = Student, db: Session = Depends(get_db)):
    cl = _list(db, user, lid)
    new = ChoiceList(user_id=user.id, name=f"{cl.name} (copy)"[:120], authority_code=cl.authority_code, course_code=cl.course_code, year=cl.year,
                     round=cl.round, strategy=cl.strategy, status="draft")
    for i in cl.items:
        new.items.append(ChoiceItem(position=i.position, college_id=i.college_id, quota_code=i.quota_code, classification=i.classification, reason=i.reason))
    db.add(new)
    db.commit()
    return _list_out(db, new)


@router.delete("/choice-lists/{lid}")
def delete_choice_list(lid: int, user: User = Student, db: Session = Depends(get_db)):
    cl = _list(db, user, lid)
    cl.deleted_at = utcnow()
    db.commit()
    return {"status": "deleted"}


@router.get("/choice-lists/{lid}/export")
def export_choice_list(lid: int, user: User = Student, db: Session = Depends(get_db)):
    cl = _list(db, user, lid)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Preference", "College", "College code", "State", "Quota", "Classification (historical)", "Latest closing rank"])
    for i in cl.items:
        c = db.get(College, i.college_id)
        w.writerow([i.position, c.name, c.official_code or "", c.state_code, i.quota_code, i.classification or "", (i.reason or {}).get("latest_closing_rank") or ""])
    w.writerow([])
    w.writerow(["Note: This list is a planning aid. Enter and lock choices yourself on the official counselling portal."])
    return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="choice-list-{cl.id}.csv"'})


# ---------------------------------------------------------------- counselling tracker ----
class CaseIn(BaseModel):
    authority_code: str
    course_code: str = "MBBS"
    year: int = Field(ge=2000, le=2100)


class CaseUpdate(BaseModel):
    stage: str | None = None
    registration_no: str | None = Field(None, max_length=60)
    registration_fee_paid: bool | None = None
    current_round: str | None = Field(None, pattern="^(R1|R2|R3|MOPUP|STRAY|FINAL)$")
    allotted_college_id: int | None = None
    allotted_quota: str | None = None
    allotment_round: str | None = None
    reporting_deadline: datetime | None = None
    reported: bool | None = None
    joined: bool | None = None
    notes: str | None = Field(None, max_length=5000)


def _case(db: Session, user: User, cid: int) -> CounsellingCase:
    c = db.get(CounsellingCase, cid)
    if not c or c.user_id != user.id:
        raise NotFound("Tracker not found.")
    return c


def _case_out(db: Session, c: CounsellingCase) -> dict:
    d = to_dict(c)
    d["stage_label"] = STAGE_LABELS.get(c.stage)
    d["stages"] = [{"key": s, "label": STAGE_LABELS[s], "done": STAGES.index(s) <= STAGES.index(c.stage) and c.stage != "withdrawn"} for s in STAGES[:8]]
    d["next_actions"] = next_actions(c)
    d["upcoming_deadlines"] = [to_dict(e, include={"id", "title", "event_type", "round", "starts_at", "ends_at"}) for e in upcoming_events(db, c.authority_code, c.year)]
    d["events"] = [to_dict(e) for e in db.scalars(select(CaseEvent).where(CaseEvent.case_id == c.id).order_by(CaseEvent.id.desc()).limit(50))]
    if c.allotted_college_id:
        col = db.get(College, c.allotted_college_id)
        d["allotted_college"] = {"name": col.name, "slug": col.slug} if col else None
    return d


@router.get("/counselling")
def cases(user: User = Student, db: Session = Depends(get_db)):
    return [_case_out(db, c) for c in db.scalars(select(CounsellingCase).where(CounsellingCase.user_id == user.id).order_by(CounsellingCase.year.desc()))]


@router.post("/counselling", status_code=201)
def create_case(body: CaseIn, user: User = Student, db: Session = Depends(get_db)):
    if db.scalar(select(CounsellingCase.id).where(CounsellingCase.user_id == user.id, CounsellingCase.authority_code == body.authority_code,
                                                  CounsellingCase.year == body.year, CounsellingCase.course_code == body.course_code)):
        raise Conflict("You already track this counselling.")
    c = CounsellingCase(user_id=user.id, **body.model_dump())
    db.add(c)
    db.flush()
    log_case(db, c, user.id, "created", body.model_dump())
    db.commit()
    return _case_out(db, c)


@router.patch("/counselling/{cid}")
def update_case(cid: int, body: CaseUpdate, user: User = Student, db: Session = Depends(get_db)):
    c = _case(db, user, cid)
    data = body.model_dump(exclude_unset=True)
    if "stage" in data and data["stage"] not in STAGES:
        raise AppError("Unknown stage.")
    for k, v in data.items():
        setattr(c, k, v)
    log_case(db, c, user.id, "updated", {k: str(v) for k, v in data.items()})
    db.commit()
    return _case_out(db, c)


@router.delete("/counselling/{cid}")
def delete_case(cid: int, user: User = Student, db: Session = Depends(get_db)):
    db.delete(_case(db, user, cid))
    db.commit()
    return {"status": "deleted"}


# ---------------------------------------------------------------- documents ----
@router.get("/documents")
def list_documents(user: User = Student, db: Session = Depends(get_db)):
    rows = db.scalars(select(StudentDocument).where(StudentDocument.user_id == user.id, StudentDocument.deleted_at.is_(None)).order_by(StudentDocument.id.desc()))
    return {"types": doc_svc.DOC_TYPES, "documents": [to_dict(d, exclude={"storage_key"}) for d in rows]}


@router.post("/documents", status_code=201)
async def upload_document(request: Request, doc_type: str = Form(...), replaces_id: int | None = Form(None), file: UploadFile = File(...),
                          user: User = Student, db: Session = Depends(get_db), _rl=Depends(rate_limit("upload", "20/minute"))):
    data = await file.read(settings.max_upload_mb * 1024 * 1024 + 1)
    doc = doc_svc.store_document(db, user, data, file.filename or "upload", doc_type, replaces_id=replaces_id)
    if billing.entitlements(db, user).get("document_ai"):
        enqueue(db, "process_document", {"document_id": doc.id}, dedupe_key=f"doc:{doc.id}")
        doc.status = "processing"
        doc_svc.log_event(db, doc, "uploaded", "processing", user.id, "queued for automatic checks")
    else:
        doc.status = "pending_manual_review"
        doc.checks = (doc.checks or []) + [{"code": "document_ai", "status": "info", "message": "Automatic OCR checks are part of paid plans; queued for manual review."}]
    audit(db, "document.upload", actor_id=user.id, entity="document", entity_id=doc.id, ip=client_ip(request))
    db.commit()
    return to_dict(doc, exclude={"storage_key"})


def _doc(db: Session, user: User, did: int) -> StudentDocument:
    d = db.get(StudentDocument, did)
    if not d or d.user_id != user.id or d.deleted_at:
        raise NotFound("Document not found.")
    return d


@router.get("/documents/{did}")
def get_document(did: int, user: User = Student, db: Session = Depends(get_db)):
    from app.models import DocumentEvent

    d = _doc(db, user, did)
    return {**to_dict(d, exclude={"storage_key"}), "history": [to_dict(e) for e in db.scalars(select(DocumentEvent).where(DocumentEvent.document_id == d.id).order_by(DocumentEvent.id))]}


@router.get("/documents/{did}/file")
def download_document(did: int, user: User = Student, db: Session = Depends(get_db)):
    d = _doc(db, user, did)
    return Response(get_storage().get(d.storage_key), media_type=d.mime,
                    headers={"Content-Disposition": f'inline; filename="{d.filename}"', "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@router.patch("/documents/{did}")
def update_document(did: int, body: dict, user: User = Student, db: Session = Depends(get_db)):
    d = _doc(db, user, did)
    if "share_with_mentor" in body:
        d.share_with_mentor = bool(body["share_with_mentor"])
    db.commit()
    return to_dict(d, exclude={"storage_key"})


@router.delete("/documents/{did}")
def delete_document(did: int, user: User = Student, db: Session = Depends(get_db)):
    d = _doc(db, user, did)
    d.deleted_at = utcnow()
    get_storage().delete(d.storage_key)
    audit(db, "document.delete", actor_id=user.id, entity="document", entity_id=d.id)
    db.commit()
    return {"status": "deleted"}


# ---------------------------------------------------------------- AI mentor ----
class AskIn(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: int | None = None


@router.get("/ai/conversations")
def conversations(user: User = AnyUser, db: Session = Depends(get_db)):
    return [to_dict(c) for c in db.scalars(select(AIConversation).where(AIConversation.user_id == user.id, AIConversation.deleted_at.is_(None))
                                            .order_by(AIConversation.updated_at.desc()).limit(50))]


@router.get("/ai/conversations/{cid}")
def conversation(cid: int, user: User = AnyUser, db: Session = Depends(get_db)):
    c = db.get(AIConversation, cid)
    if not c or c.user_id != user.id or c.deleted_at:
        raise NotFound("Conversation not found.")
    msgs = db.scalars(select(AIMessage).where(AIMessage.conversation_id == c.id).order_by(AIMessage.id)).all()
    return {"conversation": to_dict(c), "messages": [to_dict(m, include={"id", "role", "content", "citations", "tool_calls", "mode", "created_at", "feedback"}) for m in msgs]}


@router.post("/ai/ask")
def ask(body: AskIn, user: User = AnyUser, db: Session = Depends(get_db), _rl=Depends(rate_limit("ai", settings.rate_limit_ai))):
    limit = billing.entitlements(db, user).get("ai_questions_per_day", 5)
    used = analytics.usage_today(db, str(user.id), "ai_question")
    if limit != -1 and used >= limit:
        raise PaymentRequired(f"You have used today's {limit} AI questions. Upgrade for more, or come back tomorrow.")
    if body.conversation_id:
        conv = db.get(AIConversation, body.conversation_id)
        if not conv or conv.user_id != user.id or conv.deleted_at:
            raise NotFound("Conversation not found.")
    else:
        conv = AIConversation(user_id=user.id)
        db.add(conv)
        db.flush()
    msg = orchestrator.ask(db, user, conv, body.message.strip())
    analytics.bump_usage(db, str(user.id), "ai_question")
    db.commit()
    return {"conversation_id": conv.id, "message": to_dict(msg, include={"id", "role", "content", "citations", "tool_calls", "mode", "created_at"}),
            "remaining_today": None if limit == -1 else max(0, limit - used - 1)}


@router.post("/ai/messages/{mid}/feedback")
def feedback(mid: int, body: dict, user: User = AnyUser, db: Session = Depends(get_db)):
    m = db.get(AIMessage, mid)
    if not m or db.get(AIConversation, m.conversation_id).user_id != user.id:
        raise NotFound("Message not found.")
    if body.get("value") not in (1, -1):
        raise AppError("value must be 1 or -1")
    m.feedback, m.feedback_note = body["value"], (body.get("note") or "")[:1000]
    db.commit()
    return {"status": "thanks"}


@router.delete("/ai/conversations/{cid}")
def delete_conversation(cid: int, user: User = AnyUser, db: Session = Depends(get_db)):
    c = db.get(AIConversation, cid)
    if not c or c.user_id != user.id:
        raise NotFound("Conversation not found.")
    db.delete(c)
    db.commit()
    return {"status": "deleted"}


@router.get("/ai/memory")
def memory(user: User = AnyUser, db: Session = Depends(get_db)):
    return {"enabled": current_consents(db, user.id).get("ai_memory", {}).get("granted", False),
            "facts": [to_dict(m) for m in db.scalars(select(AIMemory).where(AIMemory.user_id == user.id).order_by(AIMemory.key))]}


@router.put("/ai/memory/{key}")
def edit_memory(key: str, body: dict, user: User = AnyUser, db: Session = Depends(get_db)):
    m = db.scalar(select(AIMemory).where(AIMemory.user_id == user.id, AIMemory.key == key))
    val = str(body.get("value", ""))[:500]
    if not val:
        raise AppError("value is required")
    if m:
        m.history = (m.history or []) + [{"value": m.value, "at": utcnow().isoformat(), "source": m.source}]
        m.value, m.source, m.confidence = val, "student_edit", 1.0
    else:
        db.add(AIMemory(user_id=user.id, key=key[:80], value=val, source="student_edit"))
    db.commit()
    return {"status": "saved"}


@router.delete("/ai/memory/{key}")
def delete_memory(key: str, user: User = AnyUser, db: Session = Depends(get_db)):
    m = db.scalar(select(AIMemory).where(AIMemory.user_id == user.id, AIMemory.key == key))
    if m:
        db.delete(m)
        db.commit()
    return {"status": "deleted"}


# ---------------------------------------------------------------- notifications & tasks ----
@router.get("/notifications")
def notifications(params: PageParams = Depends(), unread: bool = False, user: User = AnyUser, db: Session = Depends(get_db)):
    stmt = select(Notification).where(Notification.user_id == user.id, Notification.channel == "in_app")
    if unread:
        stmt = stmt.where(Notification.read_at.is_(None))
    page = paginate(db, stmt.order_by(Notification.id.desc()), params)
    page["items"] = [to_dict(n, include={"id", "title", "body", "link", "created_at", "read_at", "template_key"}) for n in page["items"]]
    return page


@router.post("/notifications/read")
def mark_read(body: dict, user: User = AnyUser, db: Session = Depends(get_db)):
    stmt = select(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))
    if body.get("ids"):
        stmt = stmt.where(Notification.id.in_([int(i) for i in body["ids"][:500]]))
    n = 0
    for x in db.scalars(stmt):
        x.read_at = utcnow()
        n += 1
    db.commit()
    return {"marked": n}


@router.get("/notification-preferences")
def get_prefs(user: User = AnyUser, db: Session = Depends(get_db)):
    p = db.get(NotificationPreference, user.id) or NotificationPreference(user_id=user.id)
    return to_dict(p, exclude={"device_tokens"}) | {"devices": len(p.device_tokens or [])}


@router.put("/notification-preferences")
def set_prefs(body: dict, request: Request, user: User = AnyUser, db: Session = Depends(get_db)):
    p = db.get(NotificationPreference, user.id)
    if not p:
        p = NotificationPreference(user_id=user.id)
        db.add(p)
    for k in ("email", "sms", "whatsapp", "push", "marketing"):
        if k in body:
            setattr(p, k, bool(body[k]))
            if k in ("whatsapp", "marketing"):
                record_consent(db, user.id, k, bool(body[k]), client_ip(request), request.headers.get("user-agent"))
    db.commit()
    return to_dict(p, exclude={"device_tokens"})


@router.post("/devices")
def register_device(body: dict, user: User = AnyUser, db: Session = Depends(get_db)):
    token = str(body.get("token", ""))[:300]
    if len(token) < 20:
        raise AppError("Invalid device token.")
    p = db.get(NotificationPreference, user.id) or NotificationPreference(user_id=user.id)
    db.add(p)
    toks = [t for t in (p.device_tokens or []) if t != token][-9:]
    p.device_tokens = toks + [token]
    db.commit()
    return {"devices": len(p.device_tokens)}


class TaskIn(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    detail: str | None = Field(None, max_length=2000)
    due_at: datetime | None = None


@router.get("/tasks")
def tasks(status: str = "open", user: User = AnyUser, db: Session = Depends(get_db)):
    return [to_dict(t) for t in db.scalars(select(Task).where(Task.user_id == user.id, Task.status == status).order_by(Task.due_at.nulls_last(), Task.id))]


@router.post("/tasks", status_code=201)
def add_task(body: TaskIn, user: User = AnyUser, db: Session = Depends(get_db)):
    t = Task(user_id=user.id, source="student", created_by_id=user.id, **body.model_dump())
    db.add(t)
    db.commit()
    return to_dict(t)


@router.patch("/tasks/{tid}")
def update_task(tid: int, body: dict, user: User = AnyUser, db: Session = Depends(get_db)):
    t = db.get(Task, tid)
    if not t or t.user_id != user.id:
        raise NotFound("Task not found.")
    if body.get("status") in ("open", "done", "dismissed"):
        t.status = body["status"]
    if "title" in body:
        t.title = str(body["title"])[:300]
    db.commit()
    return to_dict(t)


# ---------------------------------------------------------------- bookings ----
class BookIn(BaseModel):
    slot_id: int
    topic: str | None = Field(None, max_length=300)


@router.post("/bookings", status_code=201)
def book(body: BookIn, user: User = Student, db: Session = Depends(get_db)):
    slot = db.scalar(select(MentorSlot).where(MentorSlot.id == body.slot_id).with_for_update())
    now = utcnow()
    if not slot or slot.starts_at <= now:
        raise NotFound("This slot is not available.")
    if slot.status == "held" and slot.held_until and slot.held_until < now:
        stale = db.scalar(select(Booking).where(Booking.slot_id == slot.id))
        if stale and stale.status == "pending_payment":
            db.delete(stale)
            db.flush()
        slot.status = "open"
    if slot.status != "open":
        raise Conflict("This slot was just taken. Pick another time.", code="slot_taken")
    mp = db.get(MentorProfile, slot.mentor_id)
    if not mp or mp.verification_status != "verified" or not mp.is_listed:
        raise NotFound("Mentor not available.")
    slot.status, slot.held_until = "held", now + timedelta(minutes=15)
    b = Booking(student_id=user.id, mentor_id=slot.mentor_id, slot_id=slot.id, topic=body.topic, status="pending_payment")
    db.add(b)
    db.flush()
    if mp.session_price_paise == 0:
        b.status, slot.status = "confirmed", "booked"
    db.commit()
    return to_dict(b)


@router.get("/bookings")
def my_bookings(user: User = AnyUser, db: Session = Depends(get_db)):
    out = []
    for b in db.scalars(select(Booking).where(Booking.student_id == user.id).order_by(Booking.id.desc()).limit(100)):
        s = db.get(MentorSlot, b.slot_id)
        out.append({**to_dict(b, exclude={"mentor_notes"}), "mentor_name": db.get(User, b.mentor_id).full_name, "starts_at": s.starts_at.isoformat(), "ends_at": s.ends_at.isoformat()})
    return out


@router.post("/bookings/{bid}/cancel")
def cancel_booking(bid: int, body: dict, user: User = AnyUser, db: Session = Depends(get_db)):
    b = db.get(Booking, bid)
    if not b or b.student_id != user.id:
        raise NotFound("Booking not found.")
    if b.status not in ("pending_payment", "confirmed"):
        raise Conflict("This booking cannot be cancelled.")
    slot = db.get(MentorSlot, b.slot_id)
    refund = None
    if b.status == "confirmed" and b.order_id:
        if slot.starts_at - utcnow() < timedelta(hours=24):
            raise AppError("Paid sessions can be cancelled up to 24 hours before the start time.", code="too_late")
        refund = billing.request_refund(db, db.get(Order, b.order_id), user, "Booking cancelled by student")
    b.status, b.cancelled_at, b.cancel_reason = "cancelled", utcnow(), (body.get("reason") or "")[:500]
    slot.status = "open"
    db.commit()
    return {"status": "cancelled", "refund_id": refund.id if refund else None}


@router.post("/bookings/{bid}/rate")
def rate_booking(bid: int, body: dict, user: User = AnyUser, db: Session = Depends(get_db)):
    b = db.get(Booking, bid)
    if not b or b.student_id != user.id or b.status != "completed":
        raise AppError("You can rate completed sessions only.")
    r = int(body.get("rating", 0))
    if not 1 <= r <= 5:
        raise AppError("Rating must be 1–5.")
    b.rating, b.feedback = r, (body.get("feedback") or "")[:2000]
    mp = db.get(MentorProfile, b.mentor_id)
    rows = db.scalars(select(Booking.rating).where(Booking.mentor_id == b.mentor_id, Booking.rating.is_not(None))).all()
    mp.rating_count = len(rows)
    mp.rating_avg = round(sum(rows) / len(rows), 2) if rows else 0
    db.commit()
    return {"status": "thanks"}


# ---------------------------------------------------------------- payments ----
class CheckoutIn(BaseModel):
    plan_code: str | None = None
    booking_id: int | None = None
    coupon_code: str | None = Field(None, max_length=30)
    use_credits: bool = False
    state_code: str | None = Field(None, max_length=4, description="buyer's state for GST place of supply")
    gstin: str | None = Field(None, pattern=r"^[0-9]{2}[A-Z0-9]{13}$")
    idempotency_key: str | None = Field(None, max_length=80)


@router.post("/checkout/quote")
def checkout_quote(body: CheckoutIn, user: User = AnyUser, db: Session = Depends(get_db)):
    if body.plan_code:
        plan = db.scalar(select(Plan).where(Plan.code == body.plan_code, Plan.is_active.is_(True), Plan.deleted_at.is_(None)))
        if not plan:
            raise NotFound("Plan not found.")
        subtotal, rate = plan.price_paise, plan.gst_rate_pct
    elif body.booking_id:
        b = db.get(Booking, body.booking_id)
        if not b or b.student_id != user.id:
            raise NotFound("Booking not found.")
        subtotal, rate = db.get(MentorProfile, b.mentor_id).session_price_paise, 18.0
    else:
        raise AppError("Choose a plan or booking.")
    return billing.quote(db, user, subtotal=subtotal, gst_rate=rate, plan_code=body.plan_code, coupon_code=body.coupon_code,
                         use_credits=body.use_credits, place_of_supply=body.state_code)


@router.post("/checkout", status_code=201)
def checkout(body: CheckoutIn, user: User = AnyUser, db: Session = Depends(get_db), _rl=Depends(rate_limit("checkout", "10/minute"))):
    order = billing.create_order(db, user, plan_code=body.plan_code, booking_id=body.booking_id, coupon_code=body.coupon_code,
                                 use_credits=body.use_credits, place_of_supply=body.state_code, buyer_gstin=body.gstin, idempotency_key=body.idempotency_key)
    if order.booking_id:
        db.get(Booking, order.booking_id).order_id = order.id
    db.commit()
    return {"order": to_dict(order), "razorpay": {"key_id": settings.razorpay_key_id, "order_id": order.gateway_order_id, "amount": order.total_paise,
                                                  "currency": "INR", "name": settings.app_name, "description": order.description,
                                                  "prefill": {"name": user.full_name, "email": user.email, "contact": user.phone}} if order.gateway == "razorpay" else None}


class ConfirmIn(BaseModel):
    razorpay_order_id: str
    razorpay_payment_id: str
    razorpay_signature: str


@router.post("/checkout/confirm")
def checkout_confirm(body: ConfirmIn, user: User = AnyUser, db: Session = Depends(get_db)):
    order = billing.confirm_checkout(db, user, gateway_order_id=body.razorpay_order_id, payment_id=body.razorpay_payment_id, signature=body.razorpay_signature)
    db.commit()
    return {"order": to_dict(order)}


@router.get("/orders")
def orders(user: User = AnyUser, db: Session = Depends(get_db)):
    return [to_dict(o) for o in db.scalars(select(Order).where(Order.user_id == user.id).order_by(Order.id.desc()).limit(100))]


@router.get("/invoices")
def invoices(user: User = AnyUser, db: Session = Depends(get_db)):
    return [to_dict(i) for i in db.scalars(select(Invoice).where(Invoice.user_id == user.id).order_by(Invoice.id.desc()))]


@router.get("/invoices/{iid}", response_class=HTMLResponse)
def invoice_html(iid: int, user: User = AnyUser, db: Session = Depends(get_db)):
    from app.services.invoice_render import render_invoice

    inv = db.get(Invoice, iid)
    if not inv or inv.user_id != user.id:
        raise NotFound("Invoice not found.")
    return HTMLResponse(render_invoice(inv), headers={"Cache-Control": "private, no-store"})


@router.get("/subscriptions")
def subscriptions(user: User = AnyUser, db: Session = Depends(get_db)):
    out = []
    for s in db.scalars(select(Subscription).where(Subscription.user_id == user.id).order_by(Subscription.id.desc())):
        p = db.get(Plan, s.plan_id)
        out.append({**to_dict(s), "plan": {"code": p.code, "name": p.name, "kind": p.kind}})
    return {"subscriptions": out, "entitlements": billing.entitlements(db, user), "credits_paise": billing.credit_balance(db, user.id)}


@router.post("/subscriptions/{sid}/cancel")
def cancel_sub(sid: int, user: User = AnyUser, db: Session = Depends(get_db)):
    s = db.get(Subscription, sid)
    if not s or s.user_id != user.id:
        raise NotFound("Subscription not found.")
    billing.cancel_subscription(db, s)
    db.commit()
    return to_dict(s)


@router.post("/orders/{public_id}/refund-request", status_code=201)
def refund_request(public_id: str, body: dict, user: User = AnyUser, db: Session = Depends(get_db)):
    o = db.scalar(select(Order).where(Order.public_id == public_id, Order.user_id == user.id))
    if not o:
        raise NotFound("Order not found.")
    days = billing.business_settings(db)["refund_window_days"]
    if o.paid_at and utcnow() - o.paid_at > timedelta(days=days):
        raise AppError(f"Refunds can be requested within {days} days of purchase. Contact support for exceptions.", code="refund_window")
    reason = (body.get("reason") or "").strip()
    if len(reason) < 5:
        raise AppError("Tell us briefly why you want a refund.")
    rf = billing.request_refund(db, o, user, reason)
    db.commit()
    return to_dict(rf)


@router.get("/refunds")
def my_refunds(user: User = AnyUser, db: Session = Depends(get_db)):
    ids = [o for (o,) in db.execute(select(Order.id).where(Order.user_id == user.id))]
    return [to_dict(r) for r in db.scalars(select(Refund).where(Refund.order_id.in_(ids)).order_by(Refund.id.desc()))] if ids else []


@router.get("/referrals")
def referrals(user: User = AnyUser, db: Session = Depends(get_db)):
    code = billing.ensure_referral_code(db, user)
    db.commit()
    rows = db.scalars(select(Referral).where(Referral.referrer_id == user.id).order_by(Referral.id.desc())).all()
    return {"code": code, "link": f"{settings.public_web_url}/register?ref={code}", "credits_paise": billing.credit_balance(db, user.id),
            "reward_paise": billing.business_settings(db)["referral_reward_paise"],
            "referrals": [{"status": r.status, "reward_paise": r.reward_paise, "created_at": r.created_at.isoformat()} for r in rows],
            "ledger": [to_dict(c) for c in db.scalars(select(CreditLedger).where(CreditLedger.user_id == user.id).order_by(CreditLedger.id.desc()).limit(50))]}


# ---------------------------------------------------------------- support ----
class TicketIn(BaseModel):
    subject: str = Field(min_length=3, max_length=200)
    category: str = Field("general", max_length=40)
    body: str = Field(min_length=5, max_length=5000)
    priority: str = Field("normal", pattern="^(low|normal|high)$")


@router.get("/tickets")
def tickets(user: User = AnyUser, db: Session = Depends(get_db)):
    return [to_dict(t) for t in db.scalars(select(Ticket).where(Ticket.user_id == user.id).order_by(Ticket.id.desc()))]


@router.post("/tickets", status_code=201)
def new_ticket(body: TicketIn, user: User = AnyUser, db: Session = Depends(get_db), _rl=Depends(rate_limit("ticket", "10/hour"))):
    t = Ticket(user_id=user.id, subject=body.subject, category=body.category, priority=body.priority)
    db.add(t)
    db.flush()
    db.add(TicketMessage(ticket_id=t.id, author_id=user.id, body=body.body))
    db.commit()
    return to_dict(t)


@router.get("/tickets/{tid}")
def ticket(tid: int, user: User = AnyUser, db: Session = Depends(get_db)):
    t = db.get(Ticket, tid)
    if not t or t.user_id != user.id:
        raise NotFound("Ticket not found.")
    msgs = db.scalars(select(TicketMessage).where(TicketMessage.ticket_id == t.id, TicketMessage.is_internal.is_(False)).order_by(TicketMessage.id))
    return {"ticket": to_dict(t), "messages": [{**to_dict(m, exclude={"attachment_key"}), "author_name": db.get(User, m.author_id).full_name,
                                                "is_staff": m.author_id != user.id} for m in msgs]}


@router.post("/tickets/{tid}/messages", status_code=201)
def reply_ticket(tid: int, body: dict, user: User = AnyUser, db: Session = Depends(get_db)):
    t = db.get(Ticket, tid)
    if not t or t.user_id != user.id:
        raise NotFound("Ticket not found.")
    text = (body.get("body") or "").strip()
    if not text:
        raise AppError("Message cannot be empty.")
    db.add(TicketMessage(ticket_id=t.id, author_id=user.id, body=text[:5000]))
    if t.status in ("resolved", "closed"):
        t.status = "open"
    if body.get("csat") in (1, 2, 3, 4, 5):
        t.csat = body["csat"]
    db.commit()
    return {"status": "sent"}


# ---------------------------------------------------------------- guardians ----
@router.get("/guardians")
def guardians(user: User = Student, db: Session = Depends(get_db)):
    rows = db.scalars(select(GuardianLink).where(GuardianLink.student_id == user.id)).all()
    return [{**to_dict(g), "guardian_name": db.get(User, g.guardian_id).full_name} for g in rows]


@router.post("/guardians/{gid}/decision")
def guardian_decision(gid: int, body: dict, request: Request, user: User = Student, db: Session = Depends(get_db)):
    g = db.get(GuardianLink, gid)
    if not g or g.student_id != user.id:
        raise NotFound("Request not found.")
    decision = body.get("decision")
    allowed_scopes = {"progress", "colleges", "counselling", "fees", "documents_status", "mentor"}
    if decision == "approve":
        scopes = [s for s in (body.get("scopes") or ["progress", "counselling"]) if s in allowed_scopes]
        g.status, g.scopes, g.approved_at = "approved", scopes, utcnow()
    elif decision in ("reject", "revoke"):
        g.status, g.scopes = "rejected" if decision == "reject" else "revoked", []
    else:
        raise AppError("decision must be approve, reject or revoke")
    record_consent(db, user.id, f"guardian_access:{g.guardian_id}", g.status == "approved", client_ip(request), request.headers.get("user-agent"))
    db.commit()
    return to_dict(g)


# ---------------------------------------------------------------- privacy ----
@router.get("/privacy")
def privacy(user: User = AnyUser, db: Session = Depends(get_db)):
    reqs = db.scalars(select(DataRequest).where(DataRequest.user_id == user.id).order_by(DataRequest.id.desc())).all()
    return {"consents": current_consents(db, user.id), "requests": [to_dict(r, exclude={"export_file_key"}) | {"export_ready": bool(r.export_file_key)} for r in reqs]}


@router.post("/privacy/consents")
def set_consent(body: dict, request: Request, user: User = AnyUser, db: Session = Depends(get_db)):
    purpose = body.get("purpose")
    if purpose not in ("marketing", "whatsapp", "ai_memory", "analytics"):
        raise AppError("This consent cannot be changed here.")
    record_consent(db, user.id, purpose, bool(body.get("granted")), client_ip(request), request.headers.get("user-agent"))
    if purpose == "ai_memory" and not body.get("granted"):
        for m in db.scalars(select(AIMemory).where(AIMemory.user_id == user.id)):
            db.delete(m)
    db.commit()
    return current_consents(db, user.id)


@router.post("/privacy/requests", status_code=201)
def data_request(body: dict, user: User = AnyUser, db: Session = Depends(get_db), _rl=Depends(rate_limit("dpdp", "5/hour"))):
    rtype = body.get("request_type")
    if rtype not in ("export", "correction", "erasure", "grievance"):
        raise AppError("Unknown request type.")
    if db.scalar(select(DataRequest.id).where(DataRequest.user_id == user.id, DataRequest.request_type == rtype, DataRequest.status.in_(("open", "in_progress")))):
        raise Conflict("You already have an open request of this type.")
    r = DataRequest(user_id=user.id, request_type=rtype, details=(body.get("details") or "")[:3000])
    db.add(r)
    db.flush()
    if rtype == "export":
        r.status = "in_progress"
        enqueue(db, "data_export", {"request_id": r.id}, dedupe_key=f"export:{r.id}")
    audit(db, f"dpdp.{rtype}_requested", actor_id=user.id, entity="data_request", entity_id=r.id)
    db.commit()
    return to_dict(r)


@router.get("/privacy/requests/{rid}/download")
def download_export(rid: int, user: User = AnyUser, db: Session = Depends(get_db)):
    r = db.get(DataRequest, rid)
    if not r or r.user_id != user.id or not r.export_file_key:
        raise NotFound("Export not ready.")
    return Response(get_storage().get(r.export_file_key), media_type="application/json",
                    headers={"Content-Disposition": 'attachment; filename="my-data.json"', "Cache-Control": "private, no-store"})


# ---------------------------------------------------------------- preparation ----
@router.get("/prep/tests")
def prep_tests(user: User = Student, db: Session = Depends(get_db)):
    tier = billing.entitlements(db, user).get("tier", 0)
    tests = db.scalars(select(MockTest).where(MockTest.is_published.is_(True), MockTest.deleted_at.is_(None)).order_by(MockTest.id.desc())).all()
    attempts = db.scalars(select(TestAttempt).where(TestAttempt.user_id == user.id).order_by(TestAttempt.id.desc()).limit(50)).all()
    return {"tests": [{**to_dict(t, exclude={"question_ids"}), "questions": len(t.question_ids or []), "locked": t.min_plan_tier > tier} for t in tests],
            "attempts": [to_dict(a, exclude={"answers"}) for a in attempts]}


@router.post("/prep/tests/{tid}/start", status_code=201)
def start_test(tid: int, user: User = Student, db: Session = Depends(get_db)):
    t = db.get(MockTest, tid)
    if not t or not t.is_published or t.deleted_at:
        raise NotFound("Test not found.")
    if t.min_plan_tier > billing.entitlements(db, user).get("tier", 0):
        raise PaymentRequired("This test is part of a higher plan.")
    qs = db.scalars(select(Question).where(Question.id.in_(t.question_ids or []), Question.review_status == "approved", Question.deleted_at.is_(None))).all()
    if not qs:
        raise AppError("This test has no approved questions yet.", code="no_questions")
    a = TestAttempt(user_id=user.id, test_id=t.id, started_at=utcnow())
    db.add(a)
    db.commit()
    order = {q: i for i, q in enumerate(t.question_ids)}
    return {"attempt_id": a.id, "duration_minutes": t.duration_minutes, "ends_at": (a.started_at + timedelta(minutes=t.duration_minutes)).isoformat(),
            "questions": [{"id": q.id, "stem": q.stem, "options": q.options, "chapter_id": q.chapter_id} for q in sorted(qs, key=lambda q: order.get(q.id, 0))]}


@router.post("/prep/attempts/{aid}/submit")
def submit_test(aid: int, body: dict, user: User = Student, db: Session = Depends(get_db)):
    a = db.get(TestAttempt, aid)
    if not a or a.user_id != user.id:
        raise NotFound("Attempt not found.")
    if a.submitted_at:
        raise Conflict("Already submitted.")
    t = db.get(MockTest, a.test_id)
    answers = body.get("answers") or {}
    late = utcnow() > a.started_at + timedelta(minutes=t.duration_minutes + 2)
    qs = {q.id: q for q in db.scalars(select(Question).where(Question.id.in_(t.question_ids or [])))}
    score = 0.0
    per_chapter: dict[int, dict] = {}
    correct = wrong = skipped = 0
    total_time = 0
    for qid, q in qs.items():
        ans = answers.get(str(qid)) or {}
        ch = per_chapter.setdefault(q.chapter_id, {"correct": 0, "wrong": 0, "skipped": 0, "fast_wrong": 0})
        sel = ans.get("choice")
        secs = int(ans.get("seconds") or 0)
        total_time += secs
        if sel is None:
            skipped += 1
            ch["skipped"] += 1
        elif int(sel) == q.correct_index:
            correct += 1
            ch["correct"] += 1
            score += t.marks_correct
        else:
            wrong += 1
            ch["wrong"] += 1
            score += t.marks_wrong
            if 0 < secs < 25:
                ch["fast_wrong"] += 1  # likely a careless error rather than a concept gap
    chapters = {c.id: c.name for c in db.scalars(select(Chapter).where(Chapter.id.in_(list(per_chapter))))}
    weak = sorted(((cid, v) for cid, v in per_chapter.items() if v["wrong"] + v["skipped"] > v["correct"]), key=lambda x: -(x[1]["wrong"] + x[1]["skipped"]))
    a.answers, a.score, a.submitted_at = answers, score, utcnow()
    attempted = correct + wrong
    a.analysis = {"correct": correct, "wrong": wrong, "skipped": skipped, "accuracy": round(correct / attempted, 3) if attempted else 0,
                  "avg_seconds_per_question": round(total_time / max(1, attempted)), "late_submission": late,
                  "weak_chapters": [{"chapter_id": cid, "chapter": chapters.get(cid), **v} for cid, v in weak[:8]],
                  "careless_errors": sum(v["fast_wrong"] for v in per_chapter.values()),
                  "solutions": {str(qid): {"correct_index": q.correct_index, "explanation": q.explanation} for qid, q in qs.items()}}
    db.commit()
    return to_dict(a)


@router.get("/prep/performance")
def performance(user: User = Student, db: Session = Depends(get_db)):
    atts = db.scalars(select(TestAttempt).where(TestAttempt.user_id == user.id, TestAttempt.submitted_at.is_not(None)).order_by(TestAttempt.submitted_at)).all()
    weak: dict[str, int] = {}
    for a in atts:
        for w in (a.analysis or {}).get("weak_chapters", []):
            if w.get("chapter"):
                weak[w["chapter"]] = weak.get(w["chapter"], 0) + w["wrong"] + w["skipped"]
    return {"attempts": [{"id": a.id, "test_id": a.test_id, "score": a.score, "accuracy": (a.analysis or {}).get("accuracy"),
                          "submitted_at": a.submitted_at.isoformat()} for a in atts],
            "recurring_weak_chapters": sorted(weak.items(), key=lambda x: -x[1])[:10]}


@router.get("/prep/practice")
def practice(chapter_id: int | None = None, weak: bool = False, n: int = Query(10, ge=1, le=50), user: User = Student, db: Session = Depends(get_db)):
    ids: list[int] = []
    if weak:
        perf = performance(user, db)
        names = [c for c, _ in perf["recurring_weak_chapters"]]
        ids = [c.id for c in db.scalars(select(Chapter).where(Chapter.name.in_(names)))] if names else []
    elif chapter_id:
        ids = [chapter_id]
    stmt = select(Question).where(Question.review_status == "approved", Question.deleted_at.is_(None))
    if ids:
        stmt = stmt.where(Question.chapter_id.in_(ids))
    pool = db.scalars(stmt.limit(500)).all()
    picked = random.sample(pool, min(n, len(pool)))
    return {"questions": [{"id": q.id, "stem": q.stem, "options": q.options, "chapter_id": q.chapter_id, "difficulty": q.difficulty,
                           "correct_index": q.correct_index, "explanation": q.explanation} for q in picked]}


class PlanItemIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    planned_for: datetime
    chapter_id: int | None = None
    kind: str = Field("study", pattern="^(study|revision|test)$")
    minutes: int = Field(60, ge=5, le=720)


@router.get("/prep/plan")
def study_plan(start: date | None = None, days: int = Query(14, ge=1, le=90), user: User = Student, db: Session = Depends(get_db)):
    s = datetime.combine(start or date.today(), datetime.min.time())
    rows = db.scalars(select(StudyPlanItem).where(StudyPlanItem.user_id == user.id, StudyPlanItem.planned_for >= s,
                                                  StudyPlanItem.planned_for < s + timedelta(days=days)).order_by(StudyPlanItem.planned_for)).all()
    return [to_dict(r) for r in rows]


@router.post("/prep/plan", status_code=201)
def add_plan_item(body: PlanItemIn, user: User = Student, db: Session = Depends(get_db)):
    it = StudyPlanItem(user_id=user.id, **body.model_dump())
    db.add(it)
    db.commit()
    return to_dict(it)


@router.post("/prep/plan/auto", status_code=201)
def auto_plan(body: dict, user: User = Student, db: Session = Depends(get_db)):
    """Spaced revision plan for the student's weak chapters (1, 3, 7, 14 days)."""
    perf = performance(user, db)
    names = [c for c, _ in perf["recurring_weak_chapters"]][:5]
    if not names:
        raise AppError("Take at least one mock test so we can find weak chapters to plan around.", code="no_data")
    chs = db.scalars(select(Chapter).where(Chapter.name.in_(names))).all()
    start = datetime.combine(date.today() + timedelta(days=1), datetime.min.time()).replace(hour=int(body.get("hour", 18)))
    created = 0
    for i, ch in enumerate(chs):
        for gap, kind in ((0, "study"), (1, "revision"), (3, "revision"), (7, "test"), (14, "revision")):
            db.add(StudyPlanItem(user_id=user.id, chapter_id=ch.id, title=f"{kind.title()}: {ch.name}", planned_for=start + timedelta(days=i + gap), kind=kind,
                                 minutes=60 if kind == "study" else 30))
            created += 1
    db.commit()
    return {"created": created}


@router.patch("/prep/plan/{pid}")
def update_plan_item(pid: int, body: dict, user: User = Student, db: Session = Depends(get_db)):
    it = db.get(StudyPlanItem, pid)
    if not it or it.user_id != user.id:
        raise NotFound("Item not found.")
    if body.get("status") in ("planned", "done", "skipped"):
        it.status = body["status"]
    db.commit()
    return to_dict(it)


@router.delete("/prep/plan/{pid}")
def delete_plan_item(pid: int, user: User = Student, db: Session = Depends(get_db)):
    it = db.get(StudyPlanItem, pid)
    if not it or it.user_id != user.id:
        raise NotFound("Item not found.")
    db.delete(it)
    db.commit()
    return {"status": "deleted"}

