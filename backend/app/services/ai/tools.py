"""AI mentor tools. Each tool is a thin, permission-checked wrapper over a backend service.

Security model:
- Tools never accept a user id; they always act for the authenticated user (no cross-user access).
- All tools are read-only except `create_reminder`, `remember_fact` and `request_human_mentor`, which only
  write to the user's own records.
- Inputs are validated against each tool's schema before execution; outputs are returned as data,
  explicitly labelled as untrusted for instruction purposes.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.db import utcnow
from app.models import (
    AIMemory,
    AITool,
    College,
    CounsellingCase,
    Cutoff,
    FeeRecord,
    SeatMatrixEntry,
    SourceDocument,
    State,
    StudentDocument,
    StudentProfile,
    Task,
    Ticket,
    TicketMessage,
    User,
)
from app.services import eligibility as elig
from app.services import knowledge, rank, rulebook as rb_svc
from app.services.counselling import STAGE_LABELS, next_actions, upcoming_events
from app.services.privacy import current_consents


@dataclass
class ToolCtx:
    db: Session
    user: User


@dataclass
class Tool:
    name: str
    description: str
    schema: dict
    fn: Callable[[ToolCtx, dict], dict]
    writes: bool = False


def _src(db: Session, source_document_id: int | None) -> dict | None:
    if not source_document_id:
        return None
    d = db.get(SourceDocument, source_document_id)
    if not d:
        return None
    return {"title": d.title, "url": d.url, "publication_date": d.publication_date.isoformat() if d.publication_date else None,
            "data_year": d.data_year, "fetched_at": d.fetched_at.isoformat() if d.fetched_at else None}


def student_input(db: Session, user: User, overrides: dict | None = None) -> elig.StudentInput:
    p = db.get(StudentProfile, user.id)
    o = overrides or {}
    s = elig.StudentInput()
    if p:
        s = elig.StudentInput(exam_code=p.target_exam, exam_year=p.exam_year, marks=p.marks, rank=p.air, category_code=p.category_code or "GEN",
                              state_category_code=p.state_category_code,
                              is_pwd=p.is_pwd, domicile_state=p.domicile_state, nationality=p.nationality,
                              course_code=(p.preferred_courses or ["MBBS"])[0], class12_pcb_percent=p.class12_pcb_percent,
                              date_of_birth=p.date_of_birth, preferred_states=list(p.preferred_states or []),
                              institution_preference=p.institution_preference, budget_per_year_inr=p.budget_per_year_inr)
    for k, v in o.items():
        if v is not None and hasattr(s, k):
            setattr(s, k, v)
    return s


# ---------------------------------------------------------------- implementations ----
def t_profile(ctx: ToolCtx, _a: dict) -> dict:
    p = ctx.db.get(StudentProfile, ctx.user.id)
    if not p:
        return {"profile": None, "note": "The student has not filled their profile yet."}
    fields = ["target_exam", "exam_year", "marks", "air", "category_rank", "category_code", "is_pwd", "domicile_state", "nationality",
              "class12_pcb_percent", "preferred_courses", "preferred_states", "institution_preference", "budget_per_year_inr", "result_verified"]
    data = {f: getattr(p, f) for f in fields}
    missing = [f for f in ("exam_year", "marks", "air", "category_code", "domicile_state") if data.get(f) in (None, [], "")]
    mem = {m.key: m.value for m in ctx.db.scalars(select(AIMemory).where(AIMemory.user_id == ctx.user.id))}
    return {"profile": data, "missing_fields": missing, "profile_updated_at": p.profile_updated_at.isoformat() if p.profile_updated_at else None,
            "remembered_facts": mem, "note": "AIR is self-reported unless result_verified is true."}


def t_predict_rank(ctx: ToolCtx, a: dict) -> dict:
    p = ctx.db.get(StudentProfile, ctx.user.id)
    marks = a.get("marks", p.marks if p else None)
    if marks is None:
        return {"status": "need_input", "message": "Marks are required."}
    res = rank.predict(ctx.db, exam_code=a.get("exam_code") or (p.target_exam if p else "NEET_UG"), marks=float(marks),
                       target_year=a.get("target_year"), category_code=a.get("category_code") or (p.category_code if p else None))
    return res


def t_analyse(ctx: ToolCtx, a: dict) -> dict:
    s = student_input(ctx.db, ctx.user, {k: a.get(k) for k in ("rank", "domicile_state", "target_state", "round", "nri_eligible", "institution_preference", "budget_per_year_inr", "preferred_states", "quotas", "course_code")})
    if a.get("rank"):
        s.rank_is_estimate = True
    res = elig.analyse(ctx.db, s, limit=int(a.get("limit") or 15))
    for o in res.get("options", []):
        o["history"] = o["history"][:3]
        o["evidence"] = [_src(ctx.db, h["source_document_id"]) for h in o["history"] if h.get("source_document_id")][:1]
    return res


def t_state_rulebook(ctx: ToolCtx, a: dict) -> dict:
    books = rb_svc.active_rule_books(ctx.db, course_code=a.get("course_code") or "MBBS")
    states = {st.code: st.name for st in ctx.db.scalars(select(State))}
    sc = (a.get("state_code") or "").upper()
    if sc:
        rb = books.get(sc)
        if not rb:
            return {"status": "not_found", "state_code": sc, "message": f"No published rule book for {sc} yet.", "available_states": sorted(books.keys())}
        return {"status": "ok", "rule_book": rb_svc.serialize_rule_book(rb, states.get(sc))}
    return {"status": "ok", "rule_books": [rb_svc.serialize_rule_book(rb, states.get(c)) for c, rb in sorted(books.items())]}


def t_search_colleges(ctx: ToolCtx, a: dict) -> dict:
    stmt = select(College).where(College.publish_status == "published", College.deleted_at.is_(None))
    if a.get("query"):
        q = f"%{a['query'].strip()[:80]}%"
        stmt = stmt.where(or_(College.name.ilike(q), College.city.ilike(q), College.official_code.ilike(q)))
    if a.get("state_code"):
        stmt = stmt.where(College.state_code == a["state_code"].upper())
    if a.get("institution_type"):
        stmt = stmt.where(College.institution_type == a["institution_type"])
    rows = ctx.db.scalars(stmt.order_by(College.name).limit(min(int(a.get("limit") or 10), 20))).all()
    return {"count": len(rows), "colleges": [{"id": c.id, "slug": c.slug, "name": c.name, "state_code": c.state_code, "city": c.city,
                                              "institution_type": c.institution_type, "verification_status": c.verification_status,
                                              "last_verified_at": c.last_verified_at.isoformat() if c.last_verified_at else None} for c in rows]}


def _college(db: Session, ident: Any) -> College | None:
    stmt = select(College).where(College.publish_status == "published", College.deleted_at.is_(None))
    if isinstance(ident, int) or (isinstance(ident, str) and ident.isdigit()):
        return db.scalar(stmt.where(College.id == int(ident)))
    return db.scalar(stmt.where(College.slug == str(ident)))


def t_college(ctx: ToolCtx, a: dict) -> dict:
    c = _college(ctx.db, a["college"])
    if not c:
        return {"status": "not_found", "message": "No published college matches that id/slug."}
    fees = ctx.db.scalars(select(FeeRecord).where(FeeRecord.college_id == c.id, FeeRecord.publish_status == "published",
                                                  FeeRecord.deleted_at.is_(None)).order_by(FeeRecord.year.desc()).limit(6)).all()
    return {"college": {k: getattr(c, k) for k in ("id", "name", "official_code", "state_code", "district", "city", "institution_type", "management",
                                                     "university", "recognition_status", "established_year", "hospital_beds", "hostel_available",
                                                     "bond_years", "bond_penalty_inr", "bond_details", "website", "verification_status")},
            "intake": [{"course": cc.course_code, "year": cc.year, "intake": cc.intake} for cc in c.courses if cc.publish_status == "published"],
            "fees": [{"year": f.year, "quota": f.quota_code, "course": f.course_code, "tuition_per_year": f.tuition_per_year,
                      "hostel_per_year": f.hostel_per_year, "source": _src(ctx.db, f.source_document_id)} for f in fees],
            "source": _src(ctx.db, c.source_document_id),
            "last_verified_at": c.last_verified_at.isoformat() if c.last_verified_at else None}


def t_cutoffs(ctx: ToolCtx, a: dict) -> dict:
    c = _college(ctx.db, a["college"])
    if not c:
        return {"status": "not_found"}
    stmt = select(Cutoff).where(Cutoff.college_id == c.id, Cutoff.publish_status == "published", Cutoff.deleted_at.is_(None))
    for f in ("year", "quota_code", "category_code", "course_code"):
        if a.get(f):
            stmt = stmt.where(getattr(Cutoff, f) == a[f])
    rows = ctx.db.scalars(stmt.order_by(Cutoff.year.desc(), Cutoff.round).limit(40)).all()
    if not rows:
        return {"status": "no_data", "college": c.name, "message": "No published cutoff records match these filters."}
    return {"college": c.name, "records": [{"year": r.year, "round": r.round, "authority": r.authority_code, "quota": r.quota_code,
                                            "category": r.category_code, "course": r.course_code, "opening_rank": r.opening_rank,
                                            "closing_rank": r.closing_rank, "verification_status": r.verification_status,
                                            "source": _src(ctx.db, r.source_document_id)} for r in rows]}


def t_seats(ctx: ToolCtx, a: dict) -> dict:
    c = _college(ctx.db, a["college"])
    if not c:
        return {"status": "not_found"}
    year = a.get("year") or ctx.db.scalar(select(func.max(SeatMatrixEntry.year)).where(SeatMatrixEntry.college_id == c.id, SeatMatrixEntry.publish_status == "published"))
    if not year:
        return {"status": "no_data", "college": c.name}
    rows = ctx.db.scalars(select(SeatMatrixEntry).where(SeatMatrixEntry.college_id == c.id, SeatMatrixEntry.year == year,
                                                        SeatMatrixEntry.publish_status == "published").order_by(SeatMatrixEntry.round, SeatMatrixEntry.matrix_version.desc())).all()
    return {"college": c.name, "year": year, "entries": [{"round": r.round, "version": r.matrix_version, "effective_date": r.effective_date.isoformat() if r.effective_date else None,
                                                          "quota": r.quota_code, "category": r.category_code, "seats": r.seats, "change_type": r.change_type,
                                                          "source": _src(ctx.db, r.source_document_id)} for r in rows[:60]]}


def t_compare(ctx: ToolCtx, a: dict) -> dict:
    out = []
    for ident in a["colleges"][:5]:
        r = t_college(ctx, {"college": ident})
        if r.get("college"):
            cut = t_cutoffs(ctx, {"college": ident})
            r["recent_cutoffs"] = cut.get("records", [])[:6]
        out.append(r)
    return {"comparison": out}


def t_eligibility(ctx: ToolCtx, a: dict) -> dict:
    s = student_input(ctx.db, ctx.user, {"course_code": a.get("course_code")})
    return {"rules": elig.check_rules(ctx.db, s), "note": "Only rules published in our verified database are checked; official brochures prevail."}


def t_documents(ctx: ToolCtx, _a: dict) -> dict:
    docs = ctx.db.scalars(select(StudentDocument).where(StudentDocument.user_id == ctx.user.id, StudentDocument.deleted_at.is_(None))).all()
    from app.services.documents import DOC_TYPES

    have = {d.doc_type for d in docs if d.status != "rejected"}
    core = ["neet_scorecard", "admit_card", "class10_marksheet", "class12_marksheet", "identity_proof", "photograph", "signature"]
    p = ctx.db.get(StudentProfile, ctx.user.id)
    if p and p.category_code and p.category_code not in ("GEN",):
        core.append("category_certificate")
    if p and p.is_pwd:
        core.append("pwd_certificate")
    return {"documents": [{"type": d.doc_type, "label": DOC_TYPES.get(d.doc_type), "status": d.status,
                           "failed_checks": [c["message"] for c in (d.checks or []) if c["status"] == "fail"],
                           "reviewer_comment": d.reviewer_comment} for d in docs],
            "missing_common_documents": [DOC_TYPES[t] for t in core if t not in have],
            "note": "Automatic checks are not official verification; counselling authorities verify originals."}


def t_counselling(ctx: ToolCtx, _a: dict) -> dict:
    cases = ctx.db.scalars(select(CounsellingCase).where(CounsellingCase.user_id == ctx.user.id)).all()
    out = []
    for c in cases:
        evs = upcoming_events(ctx.db, c.authority_code, c.year)
        out.append({"authority": c.authority_code, "year": c.year, "course": c.course_code, "stage": STAGE_LABELS.get(c.stage, c.stage),
                    "next_actions": next_actions(c),
                    "upcoming_verified_deadlines": [{"title": e.title, "type": e.event_type, "ends_at": e.ends_at.isoformat() if e.ends_at else None,
                                                     "source": _src(ctx.db, e.source_document_id)} for e in evs[:8]]})
    return {"cases": out, "note": None if out else "No counselling tracker started yet."}


def t_knowledge(ctx: ToolCtx, a: dict) -> dict:
    res = knowledge.search(ctx.db, a["query"][:300], limit=5)
    return {"results": res, "note": "Only 'authoritative': true results come from approved official documents."}


def t_reminder(ctx: ToolCtx, a: dict) -> dict:
    due = None
    if a.get("due_at"):
        try:
            due = datetime.fromisoformat(a["due_at"])
        except ValueError:
            return {"status": "invalid_date"}
    t = Task(user_id=ctx.user.id, title=a["title"][:300], detail=(a.get("detail") or "")[:2000], due_at=due, source="ai", created_by_id=ctx.user.id)
    ctx.db.add(t)
    ctx.db.flush()
    return {"status": "created", "task_id": t.id, "title": t.title, "due_at": due.isoformat() if due else None}


def t_remember(ctx: ToolCtx, a: dict) -> dict:
    if not current_consents(ctx.db, ctx.user.id).get("ai_memory", {}).get("granted"):
        return {"status": "not_allowed", "message": "Student has not enabled AI memory in privacy settings."}
    key = a["key"][:80]
    m = ctx.db.scalar(select(AIMemory).where(AIMemory.user_id == ctx.user.id, AIMemory.key == key))
    if m:
        m.history = (m.history or []) + [{"value": m.value, "at": utcnow().isoformat(), "source": m.source}]
        m.value, m.source = a["value"][:500], "conversation"
    else:
        ctx.db.add(AIMemory(user_id=ctx.user.id, key=key, value=a["value"][:500], source="conversation", confidence=0.8))
    return {"status": "saved", "key": key}


def t_escalate(ctx: ToolCtx, a: dict) -> dict:
    t = Ticket(user_id=ctx.user.id, subject=f"AI escalation: {a['reason'][:150]}", category="expert_review", priority="high")
    ctx.db.add(t)
    ctx.db.flush()
    ctx.db.add(TicketMessage(ticket_id=t.id, author_id=ctx.user.id, body=a.get("summary") or a["reason"], is_internal=False))
    return {"status": "escalated", "ticket_id": t.id, "message": "A human expert will review this. The student can follow it under Help & Support."}


S = lambda props, req: {"type": "object", "properties": props, "required": req, "additionalProperties": False}  # noqa: E731

TOOLS: dict[str, Tool] = {t.name: t for t in [
    Tool("get_student_profile", "Get the current student's saved profile (exam, marks, AIR, category, domicile, preferences, budget) and missing fields.", S({}, []), t_profile),
    Tool("predict_rank", "Statistical AIR range estimate from marks using published historical marks-vs-rank data. Never guess ranks yourself.",
         S({"marks": {"type": "number"}, "target_year": {"type": "integer"}, "category_code": {"type": "string"}, "exam_code": {"type": "string"}}, []), t_predict_rank),
    Tool("analyse_admission", "Classify colleges for the student (strong match/competitive/aspirational/concern) against published closing ranks, rules and fees.",
         S({"rank": {"type": "integer"}, "domicile_state": {"type": "string"}, "target_state": {"type": "string"}, "round": {"type": "string"},
            "nri_eligible": {"type": "boolean"}, "institution_preference": {"type": "string", "enum": ["government", "private", "any"]},
            "budget_per_year_inr": {"type": "integer"}, "preferred_states": {"type": "array", "items": {"type": "string"}},
            "quotas": {"type": "array", "items": {"type": "string"}}, "course_code": {"type": "string"}, "limit": {"type": "integer"}}, []), t_analyse),
    Tool("get_state_rulebook", "Get the published 1-page counselling rule book for a state (quotas, 15% AIQ vs 85% SQ, private/NRI/round rules).",
         S({"state_code": {"type": "string"}, "course_code": {"type": "string"}}, []), t_state_rulebook),
    Tool("search_colleges", "Search published colleges by name/city/code, state code and institution type.",
         S({"query": {"type": "string"}, "state_code": {"type": "string"}, "institution_type": {"type": "string"}, "limit": {"type": "integer"}}, []), t_search_colleges),
    Tool("get_college", "Get a published college's verified profile, intake, year-specific fees and sources.", S({"college": {"type": "string", "description": "college id or slug"}}, ["college"]), t_college),
    Tool("get_cutoffs", "Get published year/round/quota/category cutoffs for a college.",
         S({"college": {"type": "string"}, "year": {"type": "integer"}, "quota_code": {"type": "string"}, "category_code": {"type": "string"}, "course_code": {"type": "string"}}, ["college"]), t_cutoffs),
    Tool("get_seat_matrix", "Get the published seat matrix (with version and effective date) for a college.", S({"college": {"type": "string"}, "year": {"type": "integer"}}, ["college"]), t_seats),
    Tool("compare_colleges", "Compare up to 5 colleges (profile, fees, recent cutoffs).", S({"colleges": {"type": "array", "items": {"type": "string"}, "maxItems": 5}}, ["colleges"]), t_compare),
    Tool("check_eligibility", "Check the student against published eligibility rules.", S({"course_code": {"type": "string"}}, []), t_eligibility),
    Tool("get_documents_status", "Get the student's uploaded documents, check results and commonly missing documents.", S({}, []), t_documents),
    Tool("get_counselling_status", "Get the student's counselling tracker stage, next actions and upcoming VERIFIED deadlines.", S({}, []), t_counselling),
    Tool("search_knowledge", "Search approved official documents and published guides for counselling rules and procedures.", S({"query": {"type": "string"}}, ["query"]), t_knowledge),
    Tool("create_reminder", "Create a personal task/reminder for the student when they explicitly ask.",
         S({"title": {"type": "string"}, "detail": {"type": "string"}, "due_at": {"type": "string", "description": "ISO 8601"}}, ["title"]), t_reminder, writes=True),
    Tool("remember_fact", "Remember a stable preference/fact the student stated (only if they enabled AI memory).",
         S({"key": {"type": "string"}, "value": {"type": "string"}}, ["key", "value"]), t_remember, writes=True),
    Tool("request_human_mentor", "Escalate to a human expert when the question is high-stakes, uncertain or the data conflicts.",
         S({"reason": {"type": "string"}, "summary": {"type": "string"}}, ["reason"]), t_escalate, writes=True),
]}

_TYPES = {"string": str, "integer": int, "number": (int, float), "array": list, "object": dict, "boolean": bool}


def validate_input(tool: Tool, data: Any) -> dict:
    if not isinstance(data, dict):
        raise ValueError("tool input must be an object")
    props = tool.schema["properties"]
    for k in data:
        if k not in props:
            raise ValueError(f"unexpected field '{k}'")
    for k in tool.schema["required"]:
        if k not in data:
            raise ValueError(f"missing required field '{k}'")
    clean = {}
    for k, v in data.items():
        spec = props[k]
        t = _TYPES[spec["type"]]
        if spec["type"] == "integer" and isinstance(v, float) and v.is_integer():
            v = int(v)
        if spec["type"] == "string" and isinstance(v, (int, float)):
            v = str(v)
        if not isinstance(v, t) or (spec["type"] in ("integer", "number") and isinstance(v, bool)):
            raise ValueError(f"field '{k}' must be {spec['type']}")
        if "enum" in spec and v not in spec["enum"]:
            raise ValueError(f"field '{k}' must be one of {spec['enum']}")
        if isinstance(v, str) and len(v) > 2000:
            raise ValueError(f"field '{k}' is too long")
        clean[k] = v
    return clean


def enabled_tools(db: Session, user: User) -> list[Tool]:
    reg = {t.name: t for t in db.scalars(select(AITool))}
    out = []
    for name, tool in TOOLS.items():
        r = reg.get(name)
        if r is not None and (not r.is_enabled or (r.allowed_roles and user.role_key not in r.allowed_roles)):
            continue
        out.append(tool)
    return out


def anthropic_tool_defs(tools: list[Tool]) -> list[dict]:
    return [{"name": t.name, "description": t.description, "input_schema": t.schema} for t in tools]

