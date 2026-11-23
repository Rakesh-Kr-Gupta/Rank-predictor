"""Parent, mentor and counsellor portals. Access to student data is always explicitly authorised:
- parent: approved GuardianLink + per-scope consent from the student
- mentor: active MentorAssignment or a confirmed/completed booking with the student
- counsellor: assigned counselling case (or cases:manage on all cases for senior staff)
"""
from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.db import get_db, utcnow
from app.core.deps import require
from app.core.errors import AppError, Conflict, Forbidden, NotFound
from app.core.serialize import to_dict
from app.core.storage import get_storage
from app.models import (
    Booking,
    ChoiceList,
    College,
    Commission,
    CounsellingCase,
    GuardianLink,
    MentorAssignment,
    MentorProfile,
    MentorSlot,
    Recommendation,
    SavedCollege,
    StudentDocument,
    StudentProfile,
    Task,
    User,
)
from app.services import documents as doc_svc
from app.services.auth import find_user
from app.services.counselling import STAGE_LABELS, log_case, next_actions, upcoming_events
from app.services.notifications import notify

parent = APIRouter(prefix="/parent", tags=["parent portal"])
mentor = APIRouter(prefix="/mentor", tags=["mentor portal"])
counsellor = APIRouter(prefix="/counsellor", tags=["counsellor portal"])
Parent = Depends(require("portal:parent"))
Mentor = Depends(require("portal:mentor"))
Counsellor = Depends(require("portal:counsellor"))


def _student_summary(db: Session, sid: int, scopes: set[str]) -> dict:
    s = db.get(User, sid)
    p = db.get(StudentProfile, sid)
    out: dict = {"student": {"id": s.id, "name": s.full_name}, "scopes": sorted(scopes)}
    if "progress" in scopes and p:
        out["progress"] = {"exam": p.target_exam, "exam_year": p.exam_year, "marks": p.marks, "air": p.air, "result_verified": p.result_verified,
                           "category": p.category_code, "domicile": p.domicile_state}
    if "colleges" in scopes:
        rows = db.execute(select(College.name, College.slug).join(SavedCollege, SavedCollege.college_id == College.id).where(SavedCollege.user_id == sid)).all()
        out["saved_colleges"] = [{"name": n, "slug": sl} for n, sl in rows]
        out["choice_lists"] = [{"name": c.name, "authority": c.authority_code, "status": c.status, "items": len(c.items)}
                               for c in db.scalars(select(ChoiceList).where(ChoiceList.user_id == sid, ChoiceList.deleted_at.is_(None)))]
    if "counselling" in scopes:
        cases = db.scalars(select(CounsellingCase).where(CounsellingCase.user_id == sid)).all()
        out["counselling"] = [{"authority": c.authority_code, "year": c.year, "stage": STAGE_LABELS[c.stage], "next_actions": next_actions(c),
                               "deadlines": [{"title": e.title, "ends_at": e.ends_at.isoformat()} for e in upcoming_events(db, c.authority_code, c.year, days=30)]}
                              for c in cases]
    if "fees" in scopes and p:
        out["budget_per_year_inr"] = p.budget_per_year_inr
    if "documents_status" in scopes:
        out["documents"] = dict(db.execute(select(StudentDocument.status, func.count()).where(StudentDocument.user_id == sid, StudentDocument.deleted_at.is_(None))
                                           .group_by(StudentDocument.status)).all())
    if "mentor" in scopes:
        out["mentor_sessions"] = [{"status": b.status, "starts_at": db.get(MentorSlot, b.slot_id).starts_at.isoformat(), "mentor": db.get(User, b.mentor_id).full_name}
                                  for b in db.scalars(select(Booking).where(Booking.student_id == sid).order_by(Booking.id.desc()).limit(10))]
    return out


# ---------------------------------------------------------------- parent ----
class LinkIn(BaseModel):
    student_identifier: str = Field(min_length=3, max_length=254)
    relationship_type: str = Field("parent", pattern="^(parent|guardian)$")


@parent.post("/links", status_code=201)
def request_link(body: LinkIn, user: User = Parent, db: Session = Depends(get_db)):
    st = find_user(db, body.student_identifier)
    # Same response whether or not the account exists, to prevent account enumeration.
    if st and st.role_key == "student" and st.id != user.id:
        g = db.scalar(select(GuardianLink).where(GuardianLink.guardian_id == user.id, GuardianLink.student_id == st.id))
        if g and g.status == "approved":
            raise Conflict("You are already linked to this student.")
        if not g:
            g = GuardianLink(guardian_id=user.id, student_id=st.id, relationship_type=body.relationship_type)
            db.add(g)
        g.status = "pending"
        db.flush()
        notify(db, st, "guardian_request", {"guardian": user.full_name}, link="/app/settings/family", title="Parent/guardian access request",
               body=f"{user.full_name} asked to follow your admission progress. Approve or decline in Settings → Family.", dedupe_key=f"glink:{g.id}:{utcnow().date()}")
    db.commit()
    return {"status": "requested", "message": "If a student account exists for these details, they will be asked to approve your request."}


@parent.get("/students")
def my_students(user: User = Parent, db: Session = Depends(get_db)):
    rows = db.scalars(select(GuardianLink).where(GuardianLink.guardian_id == user.id)).all()
    return [{"link_id": g.id, "status": g.status, "scopes": g.scopes, "student_name": db.get(User, g.student_id).full_name if g.status == "approved" else None,
             "student_id": g.student_id if g.status == "approved" else None} for g in rows]


@parent.get("/students/{sid}")
def student_overview(sid: int, user: User = Parent, db: Session = Depends(get_db)):
    g = db.scalar(select(GuardianLink).where(GuardianLink.guardian_id == user.id, GuardianLink.student_id == sid, GuardianLink.status == "approved"))
    if not g:
        raise Forbidden("The student has not approved access for your account.")
    audit(db, "parent.view_student", actor_id=user.id, entity="user", entity_id=sid)
    db.commit()
    return _student_summary(db, sid, set(g.scopes or []))


# ---------------------------------------------------------------- mentor ----
def _mentor_can_see(db: Session, mentor_id: int, student_id: int) -> bool:
    if db.scalar(select(MentorAssignment.id).where(MentorAssignment.mentor_id == mentor_id, MentorAssignment.student_id == student_id, MentorAssignment.status == "active")):
        return True
    return bool(db.scalar(select(Booking.id).where(Booking.mentor_id == mentor_id, Booking.student_id == student_id, Booking.status.in_(("confirmed", "completed")))))


class MentorProfileIn(BaseModel):
    headline: str = Field(min_length=5, max_length=200)
    bio: str | None = Field(None, max_length=5000)
    qualifications: str | None = Field(None, max_length=3000)
    specializations: list[str] = Field(default_factory=list, max_length=15)
    languages: list[str] = Field(default_factory=list, max_length=8)
    experience_years: int = Field(0, ge=0, le=60)
    session_price_paise: int = Field(0, ge=0, le=10_000_000)
    session_minutes: int = Field(30, ge=15, le=180)


@mentor.get("/profile")
def mentor_profile(user: User = Mentor, db: Session = Depends(get_db)):
    mp = db.get(MentorProfile, user.id)
    return to_dict(mp, exclude={"payout_details_enc"}) if mp else None


@mentor.put("/profile")
def save_mentor_profile(body: MentorProfileIn, user: User = Mentor, db: Session = Depends(get_db)):
    mp = db.get(MentorProfile, user.id)
    if not mp:
        mp = MentorProfile(user_id=user.id, **body.model_dump())
        db.add(mp)
    else:
        changed_quals = body.qualifications != mp.qualifications
        for k, v in body.model_dump().items():
            setattr(mp, k, v)
        if changed_quals and mp.verification_status == "verified":
            mp.verification_status, mp.is_listed = "pending", False  # qualification changes need re-verification
    db.commit()
    return to_dict(mp, exclude={"payout_details_enc"})


class SlotsIn(BaseModel):
    starts_at: list[datetime] = Field(min_length=1, max_length=100)


@mentor.get("/slots")
def my_slots(user: User = Mentor, db: Session = Depends(get_db)):
    return [to_dict(s) for s in db.scalars(select(MentorSlot).where(MentorSlot.mentor_id == user.id, MentorSlot.starts_at > utcnow() - timedelta(days=1))
                                           .order_by(MentorSlot.starts_at))]


@mentor.post("/slots", status_code=201)
def add_slots(body: SlotsIn, user: User = Mentor, db: Session = Depends(get_db)):
    mp = db.get(MentorProfile, user.id)
    if not mp:
        raise AppError("Create your mentor profile first.")
    created = 0
    for st in body.starts_at:
        if st.tzinfo is None:
            raise AppError("Slot times must include a timezone offset.")
        if st <= utcnow():
            continue
        if db.scalar(select(MentorSlot.id).where(MentorSlot.mentor_id == user.id, MentorSlot.starts_at == st)):
            continue
        db.add(MentorSlot(mentor_id=user.id, starts_at=st, ends_at=st + timedelta(minutes=mp.session_minutes)))
        created += 1
    db.commit()
    return {"created": created}


@mentor.delete("/slots/{sid}")
def delete_slot(sid: int, user: User = Mentor, db: Session = Depends(get_db)):
    s = db.get(MentorSlot, sid)
    if not s or s.mentor_id != user.id:
        raise NotFound("Slot not found.")
    if s.status in ("booked", "held"):
        raise Conflict("Booked slots cannot be deleted; cancel the booking instead.")
    db.delete(s)
    db.commit()
    return {"status": "deleted"}


@mentor.get("/bookings")
def mentor_bookings(user: User = Mentor, db: Session = Depends(get_db)):
    out = []
    for b in db.scalars(select(Booking).where(Booking.mentor_id == user.id).order_by(Booking.id.desc()).limit(200)):
        s = db.get(MentorSlot, b.slot_id)
        out.append({**to_dict(b), "student_name": db.get(User, b.student_id).full_name, "starts_at": s.starts_at.isoformat()})
    return out


@mentor.patch("/bookings/{bid}")
def update_booking(bid: int, body: dict, user: User = Mentor, db: Session = Depends(get_db)):
    b = db.get(Booking, bid)
    if not b or b.mentor_id != user.id:
        raise NotFound("Booking not found.")
    if "meeting_url" in body:
        url = str(body["meeting_url"] or "")
        if url and not url.startswith("https://"):
            raise AppError("Meeting link must be an https:// URL.")
        b.meeting_url = url[:500] or None
        if url:
            notify(db, db.get(User, b.student_id), "booking_link", {"url": url}, link="/app/appointments", title="Session link added",
                   body="Your mentor added the video meeting link for your session.", dedupe_key=f"blink:{b.id}:{url[-20:]}")
    if "mentor_notes" in body:
        b.mentor_notes = str(body["mentor_notes"])[:5000]
    if body.get("status") in ("completed", "no_show"):
        if b.status != "confirmed":
            raise Conflict("Only confirmed sessions can be completed.")
        b.status = body["status"]
        if b.status == "completed":
            for c in db.scalars(select(Commission).where(Commission.order_id == b.order_id, Commission.status == "pending")):
                c.status = "approved"  # payable once the session happened
    db.commit()
    return to_dict(b)


@mentor.get("/students")
def mentor_students(user: User = Mentor, db: Session = Depends(get_db)):
    ids = {a.student_id for a in db.scalars(select(MentorAssignment).where(MentorAssignment.mentor_id == user.id, MentorAssignment.status == "active"))}
    ids |= {b.student_id for b in db.scalars(select(Booking).where(Booking.mentor_id == user.id, Booking.status.in_(("confirmed", "completed"))))}
    return [{"id": i, "name": db.get(User, i).full_name} for i in sorted(ids)]


@mentor.get("/students/{sid}")
def mentor_student(sid: int, user: User = Mentor, db: Session = Depends(get_db)):
    if not _mentor_can_see(db, user.id, sid):
        raise Forbidden("This student is not assigned to you.")
    out = _student_summary(db, sid, {"progress", "colleges", "counselling", "documents_status"})
    out["shared_documents"] = [to_dict(d, exclude={"storage_key", "ocr_text_enc"}) for d in db.scalars(
        select(StudentDocument).where(StudentDocument.user_id == sid, StudentDocument.share_with_mentor.is_(True), StudentDocument.deleted_at.is_(None)))]
    out["recommendations"] = [to_dict(r) for r in db.scalars(select(Recommendation).where(Recommendation.student_id == sid).order_by(Recommendation.id.desc()))]
    audit(db, "mentor.view_student", actor_id=user.id, entity="user", entity_id=sid)
    db.commit()
    return out


@mentor.get("/students/{sid}/documents/{did}/file")
def mentor_doc_file(sid: int, did: int, user: User = Mentor, db: Session = Depends(get_db)):
    d = db.get(StudentDocument, did)
    if not d or d.user_id != sid or not d.share_with_mentor or not _mentor_can_see(db, user.id, sid):
        raise Forbidden("The student has not shared this document with you.")
    audit(db, "mentor.view_document", actor_id=user.id, entity="document", entity_id=did)
    db.commit()
    return Response(get_storage().get(d.storage_key), media_type=d.mime, headers={"Cache-Control": "private, no-store"})


class RecIn(BaseModel):
    topic: str = Field(pattern="^(document|choice_list|eligibility|general)$")
    body: str = Field(min_length=5, max_length=5000)
    evidence: dict = Field(default_factory=dict)
    escalate_to_id: int | None = None
    follow_up_task: str | None = Field(None, max_length=300)


def _recommend(db: Session, author: User, sid: int, body: RecIn) -> Recommendation:
    r = Recommendation(student_id=sid, author_id=author.id, topic=body.topic, body=body.body, evidence=body.evidence, escalated_to_id=body.escalate_to_id,
                       status="escalated" if body.escalate_to_id else "open")
    db.add(r)
    if body.follow_up_task:
        db.add(Task(user_id=sid, title=body.follow_up_task, source="mentor", created_by_id=author.id))
    st = db.get(User, sid)
    notify(db, st, "recommendation", {"author": author.full_name}, link="/app/mentor", title="New recommendation from your mentor",
           body=body.body[:200], channels=("in_app", "email"))
    audit(db, "recommendation.create", actor_id=author.id, entity="user", entity_id=sid, data={"topic": body.topic})
    return r


@mentor.post("/students/{sid}/recommendations", status_code=201)
def mentor_recommend(sid: int, body: RecIn, user: User = Mentor, db: Session = Depends(get_db)):
    if not _mentor_can_see(db, user.id, sid):
        raise Forbidden("This student is not assigned to you.")
    r = _recommend(db, user, sid, body)
    db.commit()
    return to_dict(r)


@mentor.get("/earnings")
def earnings(user: User = Mentor, db: Session = Depends(get_db)):
    rows = db.scalars(select(Commission).where(Commission.beneficiary_id == user.id).order_by(Commission.id.desc())).all()
    by = {}
    for c in rows:
        by[c.status] = by.get(c.status, 0) + c.payable_paise
    return {"totals_paise": by, "commissions": [to_dict(c) for c in rows[:200]]}


# ---------------------------------------------------------------- counsellor ----
def _cases_scope(user: User):
    return select(CounsellingCase).where(CounsellingCase.assigned_counsellor_id == user.id)


@counsellor.get("/cases")
def my_cases(stage: str | None = None, user: User = Counsellor, db: Session = Depends(get_db)):
    stmt = _cases_scope(user)
    if stage:
        stmt = stmt.where(CounsellingCase.stage == stage)
    return [{**to_dict(c), "student_name": db.get(User, c.user_id).full_name, "stage_label": STAGE_LABELS[c.stage]}
            for c in db.scalars(stmt.order_by(CounsellingCase.updated_at.desc()).limit(500))]


def _my_case(db: Session, user: User, cid: int) -> CounsellingCase:
    c = db.get(CounsellingCase, cid)
    if not c or c.assigned_counsellor_id != user.id:
        raise Forbidden("This case is not assigned to you.")
    return c


@counsellor.get("/cases/{cid}")
def case_detail(cid: int, user: User = Counsellor, db: Session = Depends(get_db)):
    c = _my_case(db, user, cid)
    out = _student_summary(db, c.user_id, {"progress", "colleges", "counselling", "documents_status"})
    out["case"] = to_dict(c)
    out["choice_lists"] = [{"id": cl.id, "name": cl.name, "status": cl.status, "validation": cl.validation, "items": [
        {"position": i.position, "college": db.get(College, i.college_id).name, "quota": i.quota_code, "classification": i.classification} for i in cl.items]}
        for cl in db.scalars(select(ChoiceList).where(ChoiceList.user_id == c.user_id, ChoiceList.deleted_at.is_(None)))]
    out["documents"] = [to_dict(d, exclude={"storage_key", "ocr_text_enc"}) for d in db.scalars(
        select(StudentDocument).where(StudentDocument.user_id == c.user_id, StudentDocument.deleted_at.is_(None)))]
    audit(db, "counsellor.view_case", actor_id=user.id, entity="counselling_case", entity_id=cid)
    db.commit()
    return out


@counsellor.patch("/cases/{cid}")
def counsellor_update_case(cid: int, body: dict, user: User = Counsellor, db: Session = Depends(get_db)):
    c = _my_case(db, user, cid)
    if "notes" in body:
        c.notes = str(body["notes"])[:5000]
    log_case(db, c, user.id, "counsellor_note", {"notes": c.notes[:200] if c.notes else None})
    db.commit()
    return to_dict(c)


@counsellor.post("/choice-lists/{lid}/review")
def review_choice_list(lid: int, body: dict, user: User = Counsellor, db: Session = Depends(get_db)):
    cl = db.get(ChoiceList, lid)
    if not cl or not db.scalar(select(CounsellingCase.id).where(CounsellingCase.user_id == cl.user_id, CounsellingCase.assigned_counsellor_id == user.id)):
        raise Forbidden("This student's case is not assigned to you.")
    cl.reviewed_by_id, cl.reviewer_note = user.id, str(body.get("note") or "")[:3000]
    if cl.status == "draft":
        cl.status = "reviewed"
    notify(db, db.get(User, cl.user_id), "choice_list_reviewed", {}, link="/app/choice-filling", title="Your choice list was reviewed",
           body=(cl.reviewer_note or "")[:200])
    db.commit()
    return to_dict(cl)


@counsellor.post("/students/{sid}/recommendations", status_code=201)
def counsellor_recommend(sid: int, body: RecIn, user: User = Counsellor, db: Session = Depends(get_db)):
    if not db.scalar(select(CounsellingCase.id).where(CounsellingCase.user_id == sid, CounsellingCase.assigned_counsellor_id == user.id)):
        raise Forbidden("This student's case is not assigned to you.")
    r = _recommend(db, user, sid, body)
    db.commit()
    return to_dict(r)


# ---------------------------------------------------------------- document review queue (counsellor + document admin) ----
review = APIRouter(prefix="/review", tags=["document review"])
Reviewer = Depends(require("documents:review"))


@review.get("/documents")
def review_queue(status: str = "pending_manual_review", user: User = Reviewer, db: Session = Depends(get_db)):
    stmt = select(StudentDocument).where(StudentDocument.status == status, StudentDocument.deleted_at.is_(None))
    if user.role_key == "counsellor":  # counsellors only see their assigned students
        ids = select(CounsellingCase.user_id).where(CounsellingCase.assigned_counsellor_id == user.id)
        stmt = stmt.where(StudentDocument.user_id.in_(ids))
    rows = db.scalars(stmt.order_by(StudentDocument.created_at).limit(200)).all()
    return [{**to_dict(d, exclude={"storage_key"}), "student_name": db.get(User, d.user_id).full_name, "doc_label": doc_svc.DOC_TYPES.get(d.doc_type)} for d in rows]


def _reviewable(db: Session, user: User, did: int) -> StudentDocument:
    d = db.get(StudentDocument, did)
    if not d or d.deleted_at:
        raise NotFound("Document not found.")
    if user.role_key == "counsellor" and not db.scalar(select(CounsellingCase.id).where(CounsellingCase.user_id == d.user_id, CounsellingCase.assigned_counsellor_id == user.id)):
        raise Forbidden("This student's case is not assigned to you.")
    return d


@review.get("/documents/{did}")
def review_doc(did: int, user: User = Reviewer, db: Session = Depends(get_db)):
    d = _reviewable(db, user, did)
    p = db.get(StudentProfile, d.user_id)
    audit(db, "review.view_document", actor_id=user.id, entity="document", entity_id=did)
    db.commit()
    return {"document": to_dict(d, exclude={"storage_key"}), "ocr_text": (doc_svc.ocr_text(d) or "")[:20000], "student": {"name": db.get(User, d.user_id).full_name,
            "dob": p.date_of_birth.isoformat() if p and p.date_of_birth else None, "category": p.category_code if p else None,
            "marks": p.marks if p else None, "air": p.air if p else None}}


@review.get("/documents/{did}/file")
def review_doc_file(did: int, user: User = Reviewer, db: Session = Depends(get_db)):
    d = _reviewable(db, user, did)
    return Response(get_storage().get(d.storage_key), media_type=d.mime, headers={"Cache-Control": "private, no-store"})


@review.post("/documents/{did}/decision")
def review_decision(did: int, body: dict, user: User = Reviewer, db: Session = Depends(get_db)):
    d = _reviewable(db, user, did)
    doc_svc.review(db, d, user, body.get("decision"), body.get("comment"))
    st = db.get(User, d.user_id)
    notify(db, st, "document_reviewed", {"doc": d.filename, "status": d.status}, channels=("in_app", "email"), link="/app/documents",
           title="Document review update", body=f"{doc_svc.DOC_TYPES.get(d.doc_type)}: {d.status.replace('_', ' ')}. {d.reviewer_comment or ''}".strip())
    audit(db, "review.decision", actor_id=user.id, entity="document", entity_id=did, data={"decision": d.status})
    db.commit()
    return to_dict(d, exclude={"storage_key"})

