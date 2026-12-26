"""Admin operations beyond generic CRUD."""
from __future__ import annotations

import secrets
import time
from datetime import timedelta

import redis
from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.config import settings
from app.core.db import get_db, utcnow
from app.core.deps import client_ip, require
from app.core.errors import AppError, Conflict, NotFound
from app.core.pagination import PageParams, paginate
from app.core.rbac import PERMISSIONS
from app.core.security import encrypt_str, hash_password, mask_secret, password_problems
from app.core.serialize import to_dict
from app.core.storage import get_storage
from app.models import (
    AIProvider,
    AuthSession,
    Commission,
    CounsellingCase,
    DataRequest,
    DataSource,
    EvalCase,
    ImportJob,
    Integration,
    Job,
    KnowledgeChunk,
    MentorAssignment,
    MentorProfile,
    Order,
    Payout,
    Plan,
    Referral,
    Refund,
    Role,
    SourceDocument,
    StudentProfile,
    Ticket,
    TicketMessage,
    User,
)
from app.services import analytics, billing, importer, knowledge, privacy, rank
from app.services.collectors import archive, fetch
from app.services.jobs import enqueue, retry_dead
from app.services.notifications import notify

router = APIRouter(prefix="/admin", tags=["admin"])


# ---------------------------------------------------------------- dashboards ----
@router.get("/dashboard")
def dashboard(user: User = Depends(require("portal:admin")), db: Session = Depends(get_db)):
    return analytics.overview(db)


@router.get("/reports/revenue")
def revenue(days: int = 30, user: User = Depends(require("finance:read")), db: Session = Depends(get_db)):
    return analytics.revenue(db, days=min(max(days, 1), 730))


@router.get("/reports/data-completeness")
def completeness(user: User = Depends(require("data:read")), db: Session = Depends(get_db)):
    return analytics.data_completeness(db)


@router.get("/reports/ai-quality")
def ai_quality(days: int = 30, user: User = Depends(require("ai:manage")), db: Session = Depends(get_db)):
    return analytics.ai_quality(db, days=min(max(days, 1), 365))


@router.get("/reports/gst")
def gst_report(financial_year: str, user: User = Depends(require("finance:read")), db: Session = Depends(get_db)):
    from app.models import Invoice

    rows = db.scalars(select(Invoice).where(Invoice.financial_year == financial_year).order_by(Invoice.kind, Invoice.sequence)).all()
    tot = {"taxable": 0, "cgst": 0, "sgst": 0, "igst": 0, "total": 0}
    by_state: dict[str, dict] = {}
    for inv in rows:
        t = inv.totals
        pos = (inv.buyer or {}).get("place_of_supply") or "NA"
        st = by_state.setdefault(pos, {"taxable": 0, "tax": 0})
        for k in ("taxable", "cgst", "sgst", "igst", "total"):
            tot[k] += int(t.get(f"{k}_paise") or 0)
        st["taxable"] += int(t.get("taxable_paise") or 0)
        st["tax"] += int((t.get("cgst_paise") or 0) + (t.get("sgst_paise") or 0) + (t.get("igst_paise") or 0))
    return {"financial_year": financial_year, "documents": len(rows), "totals_paise": tot, "by_place_of_supply": by_state}


# ---------------------------------------------------------------- imports ----
@router.get("/imports/datasets")
def datasets(user: User = Depends(require("data:import"))):
    return [{"key": d.key, "label": d.label, "description": d.description, "natural_key": d.natural_key,
             "fields": [{"name": f.name, "type": f.type, "required": f.required, "choices": f.choices, "ref": f.ref} for f in d.fields]}
            for d in importer.DATASETS.values()]


@router.get("/imports/templates/{dataset}")
def template(dataset: str, user: User = Depends(require("data:import"))):
    if dataset not in importer.DATASETS:
        raise NotFound("Unknown dataset.")
    return Response(importer.template_csv(dataset), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{dataset}-template.csv"'})


@router.post("/imports", status_code=201)
async def upload_import(request: Request, dataset: str = Form(...), source_document_id: int | None = Form(None), update_existing: bool = Form(True),
                        file: UploadFile = File(...), user: User = Depends(require("data:import")), db: Session = Depends(get_db)):
    data = await file.read(200 * 1024 * 1024 + 1)
    if len(data) > 200 * 1024 * 1024:
        raise AppError("Import files are limited to 200 MB.", status_code=413)
    if source_document_id and not db.get(SourceDocument, source_document_id):
        raise AppError("Source document not found.")
    try:
        job = importer.create_job(db, dataset=dataset, filename=file.filename or "import", data=data, actor_id=user.id,
                                  options={"update_existing": update_existing, "source_document_id": source_document_id})
    except ValueError as exc:
        raise AppError(str(exc), code="import_invalid") from exc
    audit(db, "import.upload", actor_id=user.id, entity="import_job", entity_id=job.id, ip=client_ip(request), data={"dataset": dataset})
    db.commit()
    return {**to_dict(job), "preview": importer.preview(db, job)}


def _job(db: Session, jid: int) -> ImportJob:
    j = db.get(ImportJob, jid)
    if not j:
        raise NotFound("Import not found.")
    return j


@router.get("/imports/{jid}")
def import_detail(jid: int, user: User = Depends(require("data:import")), db: Session = Depends(get_db)):
    j = _job(db, jid)
    bg = db.scalar(select(Job).where(Job.kind == "run_import", Job.payload["import_job_id"].as_integer() == jid).order_by(Job.id.desc()))
    return {**to_dict(j), "preview": importer.preview(db, j), "background_job": to_dict(bg) if bg else None}


@router.post("/imports/{jid}/validate")
def validate_import(jid: int, body: dict, user: User = Depends(require("data:import")), db: Session = Depends(get_db)):
    j = _job(db, jid)
    if j.status not in ("uploaded", "validated", "failed"):
        raise Conflict("This import can no longer be re-validated.")
    try:
        importer.validate(db, j, body.get("mapping"))
    except ValueError as exc:
        raise AppError(str(exc), code="mapping_invalid") from exc
    db.commit()
    return to_dict(j)


@router.post("/imports/{jid}/run")
def run_import(jid: int, body: dict, user: User = Depends(require("data:import")), db: Session = Depends(get_db)):
    j = _job(db, jid)
    if j.status != "validated":
        raise Conflict("Validate the import before running it.")
    if j.valid_rows == 0:
        raise AppError("There are no valid rows to import.")
    publish = body.get("publish_status", "draft")
    if publish == "published":
        raise AppError("Imports always land unpublished. Verify records, then publish them.", code="publish_after_verify")
    j.options = {**(j.options or {}), "publish_status": publish if publish in ("draft", "review") else "draft"}
    j.approved_by_id = user.id
    if j.total_rows <= 2000 and not body.get("background"):
        importer.run_import(db, j)
    else:
        enqueue(db, "run_import", {"import_job_id": j.id}, dedupe_key=f"import:{j.id}:{j.updated_at.timestamp()}")
        j.status = "importing"
    audit(db, "import.run", actor_id=user.id, entity="import_job", entity_id=j.id)
    db.commit()
    return to_dict(j)


@router.post("/imports/{jid}/rollback")
def rollback_import(jid: int, user: User = Depends(require("data:import")), db: Session = Depends(get_db)):
    j = _job(db, jid)
    try:
        res = importer.rollback(db, j)
    except ValueError as exc:
        raise AppError(str(exc)) from exc
    audit(db, "import.rollback", actor_id=user.id, entity="import_job", entity_id=j.id, data=res)
    db.commit()
    return {**to_dict(j), "rollback": res}


@router.get("/imports/{jid}/errors.csv")
def import_errors(jid: int, user: User = Depends(require("data:import")), db: Session = Depends(get_db)):
    j = _job(db, jid)
    if not j.error_report_key:
        raise NotFound("No errors for this import.")
    return Response(get_storage().get(j.error_report_key), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="import-{jid}-errors.csv"'})


@router.post("/data/rank-model/train")
def train_model(body: dict, user: User = Depends(require("data:publish")), db: Session = Depends(get_db)):
    mv = rank.train(db, body.get("exam_code", "NEET_UG"))
    audit(db, "rank_model.train", actor_id=user.id, data={"exam": body.get("exam_code", "NEET_UG")})
    db.commit()
    if not mv:
        raise AppError("No published marks-vs-rank data for this exam yet.", code="no_data")
    return to_dict(mv)


# ---------------------------------------------------------------- sources & knowledge ----
@router.post("/sources/{sid}/check")
def check_source_now(sid: int, user: User = Depends(require("data:sources")), db: Session = Depends(get_db)):
    from app.services.collectors import check_source

    if not db.get(DataSource, sid):
        raise NotFound("Source not found.")
    res = check_source(db, sid)
    audit(db, "source.check", actor_id=user.id, entity="data_source", entity_id=sid, data=res)
    db.commit()
    return res


class ArchiveIn(BaseModel):
    url: str = Field(pattern=r"^https?://", max_length=800)
    title: str | None = Field(None, max_length=300)
    source_id: int | None = None
    data_year: int | None = None
    doc_kind: str = Field("notice", pattern="^(notice|seat_matrix|allotment|result|fee|rule)$")


@router.post("/sources/archive", status_code=201)
def archive_url(body: ArchiveIn, user: User = Depends(require("data:sources")), db: Session = Depends(get_db)):
    try:
        data, mime = fetch(body.url)
    except PermissionError as exc:
        raise AppError(str(exc), code="robots_disallowed") from exc
    except Exception as exc:
        raise AppError(f"Could not download: {type(exc).__name__}", code="download_failed", status_code=502) from exc
    doc = archive(db, db.get(DataSource, body.source_id) if body.source_id else None, body.url, data, mime, body.title, body.data_year, body.doc_kind)
    db.commit()
    return to_dict(doc, exclude={"extracted_text"})


@router.post("/sources/upload", status_code=201)
async def upload_source_document(title: str = Form(...), url: str | None = Form(None), data_year: int | None = Form(None),
                                 doc_kind: str = Form("notice"), publication_date: str | None = Form(None), file: UploadFile = File(...),
                                 user: User = Depends(require("data:sources")), db: Session = Depends(get_db)):
    from datetime import date

    data = await file.read(100 * 1024 * 1024)
    mime = file.content_type or "application/octet-stream"
    doc = archive(db, None, url or f"upload:{file.filename}", data, mime, title, data_year, doc_kind)
    if publication_date:
        doc.publication_date = date.fromisoformat(publication_date)
    db.commit()
    return to_dict(doc, exclude={"extracted_text"})


@router.get("/sources/documents/{did}/file")
def source_file(did: int, user: User = Depends(require("data:read")), db: Session = Depends(get_db)):
    d = db.get(SourceDocument, did)
    if not d or not d.storage_key:
        raise NotFound("Document not found.")
    return Response(get_storage().get(d.storage_key), media_type=d.mime or "application/octet-stream")


@router.post("/knowledge/index/{did}")
def index_doc(did: int, body: dict, user: User = Depends(require("ai:manage")), db: Session = Depends(get_db)):
    n = knowledge.index_source_document(db, did, authoritative=bool(body.get("authoritative")), approver_id=user.id if body.get("authoritative") else None)
    audit(db, "knowledge.index", actor_id=user.id, entity="source_document", entity_id=did, data={"chunks": n, "authoritative": bool(body.get("authoritative"))})
    db.commit()
    return {"chunks": n}


@router.post("/knowledge/chunks/{cid}/approve")
def approve_chunk(cid: int, body: dict, user: User = Depends(require("ai:manage")), db: Session = Depends(get_db)):
    ch = db.get(KnowledgeChunk, cid)
    if not ch:
        raise NotFound("Chunk not found.")
    ch.is_authoritative = bool(body.get("authoritative", True))
    ch.approved_by_id = user.id if ch.is_authoritative else None
    db.commit()
    return to_dict(ch, exclude={"tsv"})


@router.get("/knowledge/search")
def knowledge_search(q: str, user: User = Depends(require("ai:manage")), db: Session = Depends(get_db)):
    return knowledge.search(db, q, limit=10)


# ---------------------------------------------------------------- AI providers & eval ----
class ProviderIn(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    kind: str = Field("gemini", pattern="^(anthropic|gemini)$")
    model: str = Field(min_length=3, max_length=80)
    effort: str = Field("medium", pattern="^(low|medium|high|xhigh|max)$")
    api_key: str | None = Field(None, max_length=300)
    base_url: str | None = Field(None, max_length=300)
    priority: int = 100
    is_active: bool = True
    input_cost_per_mtok_usd: float = 0
    output_cost_per_mtok_usd: float = 0


def _prov_out(p: AIProvider) -> dict:
    from app.core.security import decrypt_str

    d = to_dict(p)
    d["api_key_masked"] = mask_secret(decrypt_str(p.api_key_enc)) if p.api_key_enc else None
    return d


@router.get("/ai/providers")
def providers(user: User = Depends(require("ai:manage")), db: Session = Depends(get_db)):
    return {"providers": [_prov_out(p) for p in db.scalars(select(AIProvider).order_by(AIProvider.priority))],
            "env_key_configured": bool(settings.gemini_api_key or settings.anthropic_api_key)}


@router.post("/ai/providers", status_code=201)
def add_provider(body: ProviderIn, user: User = Depends(require("ai:manage")), db: Session = Depends(get_db)):
    data = body.model_dump()
    key = data.pop("api_key")
    p = AIProvider(**data, api_key_enc=encrypt_str(key) if key else None)
    db.add(p)
    audit(db, "ai.provider_create", actor_id=user.id, data={"name": body.name, "model": body.model})
    db.commit()
    return _prov_out(p)


@router.patch("/ai/providers/{pid}")
def edit_provider(pid: int, body: dict, user: User = Depends(require("ai:manage")), db: Session = Depends(get_db)):
    p = db.get(AIProvider, pid)
    if not p:
        raise NotFound("Provider not found.")
    merged = ProviderIn(**{**to_dict(p, include={"name", "kind", "model", "effort", "base_url", "priority", "is_active", "input_cost_per_mtok_usd",
                                                 "output_cost_per_mtok_usd"}), **{k: v for k, v in body.items() if k != "api_key"}})
    for k, v in merged.model_dump(exclude={"api_key"}).items():
        setattr(p, k, v)
    if body.get("api_key"):
        p.api_key_enc = encrypt_str(body["api_key"])
    audit(db, "ai.provider_update", actor_id=user.id, entity="ai_provider", entity_id=pid, data={k: v for k, v in body.items() if k != "api_key"})
    db.commit()
    return _prov_out(p)


@router.delete("/ai/providers/{pid}")
def delete_provider(pid: int, user: User = Depends(require("ai:manage")), db: Session = Depends(get_db)):
    p = db.get(AIProvider, pid)
    if not p:
        raise NotFound("Provider not found.")
    db.delete(p)
    db.commit()
    return {"status": "deleted"}


@router.post("/ai/providers/{pid}/test")
def test_provider(pid: int, user: User = Depends(require("ai:manage")), db: Session = Depends(get_db)):
    import anthropic
    import httpx

    from app.core.security import decrypt_str
    from app.services.rulebook import call_gemini_text

    p = db.get(AIProvider, pid)
    if not p:
        raise NotFound("Provider not found.")
    env_fallback = settings.gemini_api_key if p.kind == "gemini" else settings.anthropic_api_key
    key = decrypt_str(p.api_key_enc) if p.api_key_enc else env_fallback
    if not key:
        raise AppError("No API key configured for this provider.", code="no_key")
    t0 = time.monotonic()
    try:
        if p.kind == "gemini":
            txt = call_gemini_text(key, p.model, system_prompt="Reply briefly.", user_prompt="Reply with the single word OK.", max_tokens=16, base_url=p.base_url)
            ok = bool(txt)
            model_used = p.model
        else:
            client = anthropic.Anthropic(api_key=key, base_url=p.base_url or None, timeout=30, max_retries=0)
            r = client.messages.create(model=p.model, max_tokens=64, messages=[{"role": "user", "content": "Reply with the single word OK."}],
                                       output_config={"effort": "low"})
            ok = r.stop_reason != "refusal"
            model_used = r.model
        p.last_success_at, p.last_error = utcnow(), None
        res = {"ok": ok, "latency_ms": int((time.monotonic() - t0) * 1000), "model": model_used}
    except (anthropic.APIError, httpx.HTTPError, Exception) as exc:
        p.last_error = f"{type(exc).__name__}: {str(exc)[:300]}"
        res = {"ok": False, "error": p.last_error}
    db.commit()
    return res


@router.post("/ai/eval/run")
def run_eval(user: User = Depends(require("ai:manage")), db: Session = Depends(get_db)):
    """Runs evaluation cases through the live orchestrator as the calling admin and scores them."""
    from app.models import AIConversation
    from app.services.ai import orchestrator

    results = []
    for case in db.scalars(select(EvalCase).order_by(EvalCase.id).limit(50)):
        conv = AIConversation(user_id=user.id, title=f"[eval] {case.question[:60]}")
        db.add(conv)
        db.flush()
        msg = orchestrator.ask(db, user, conv, case.question)
        text_l = msg.content.lower()
        tools = [c["name"] for c in msg.tool_calls]
        passed = all(s.lower() in text_l for s in case.must_include) and not any(s.lower() in text_l for s in case.must_not_include) \
            and (not case.expects_tool or case.expects_tool in tools)
        case.last_result = {"passed": passed, "mode": msg.mode, "tools": tools, "at": utcnow().isoformat(), "latency_ms": msg.latency_ms}
        conv.deleted_at = utcnow()
        results.append({"id": case.id, **case.last_result})
    db.commit()
    return {"cases": len(results), "passed": sum(r["passed"] for r in results), "results": results}


# ---------------------------------------------------------------- users & roles ----
@router.get("/users")
def users(params: PageParams = Depends(), q: str | None = None, role: str | None = None, status: str | None = None,
          user: User = Depends(require("users:read")), db: Session = Depends(get_db)):
    stmt = select(User).where(User.deleted_at.is_(None))
    if q:
        like = f"%{q}%"
        stmt = stmt.where((User.full_name.ilike(like)) | (User.email.ilike(like)) | (User.phone.ilike(like)))
    if role:
        stmt = stmt.where(User.role_key == role)
    if status:
        stmt = stmt.where(User.status == status)
    page = paginate(db, stmt.order_by(User.id.desc()), params)
    page["items"] = [to_dict(u, exclude={"token_version", "failed_login_count"}) for u in page["items"]]
    return page


@router.get("/users/{uid}")
def user_detail(uid: int, user: User = Depends(require("users:read")), db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if not u:
        raise NotFound("User not found.")
    return {"user": to_dict(u, exclude={"token_version"}), "profile": to_dict(db.get(StudentProfile, uid)) if db.get(StudentProfile, uid) else None,
            "subscriptions": [to_dict(s) for s in billing.active_subscriptions(db, u)],
            "orders": [to_dict(o) for o in db.scalars(select(Order).where(Order.user_id == uid).order_by(Order.id.desc()).limit(20))],
            "sessions": db.scalar(select(func.count()).select_from(AuthSession).where(AuthSession.user_id == uid, AuthSession.revoked_at.is_(None))),
            "tickets": [to_dict(t) for t in db.scalars(select(Ticket).where(Ticket.user_id == uid).order_by(Ticket.id.desc()).limit(10))]}


class StaffIn(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    phone: str | None = None
    role_key: str
    password: str


@router.post("/users", status_code=201)
def create_user(body: StaffIn, user: User = Depends(require("users:write")), db: Session = Depends(get_db)):
    role = db.scalar(select(Role).where(Role.key == body.role_key))
    if not role:
        raise AppError("Unknown role.")
    if "*" in (role.permissions or []) and "*" not in (user.role.permissions or []):
        raise AppError("Only a super admin can create super admins.", status_code=403)
    if db.scalar(select(User.id).where(User.email == body.email.lower())):
        raise Conflict("Email already in use.")
    problems = password_problems(body.password)
    if problems:
        raise AppError(problems[0], code="weak_password")
    from app.services.auth import normalize_phone

    u = User(full_name=body.full_name, email=body.email.lower(), phone=normalize_phone(body.phone), role_key=body.role_key,
             password_hash=hash_password(body.password), email_verified=True)
    db.add(u)
    audit(db, "user.create", actor_id=user.id, entity="user", data={"email": body.email, "role": body.role_key})
    db.commit()
    return to_dict(u)


@router.patch("/users/{uid}")
def update_user(uid: int, body: dict, user: User = Depends(require("users:write")), db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if not u:
        raise NotFound("User not found.")
    if u.id == user.id and ("role_key" in body or body.get("status") == "suspended"):
        raise AppError("You cannot change your own role or suspend yourself.")
    changes = {}
    if "role_key" in body:
        role = db.scalar(select(Role).where(Role.key == body["role_key"]))
        if not role:
            raise AppError("Unknown role.")
        if ("*" in (role.permissions or []) or "*" in (u.role.permissions or [])) and "*" not in (user.role.permissions or []):
            raise AppError("Only a super admin can grant or remove super admin.", status_code=403)
        u.role_key = role.key
        u.token_version += 1
        changes["role_key"] = role.key
    if body.get("status") in ("active", "suspended"):
        u.status = body["status"]
        changes["status"] = u.status
        if u.status == "suspended":
            u.token_version += 1
    if "full_name" in body:
        u.full_name = str(body["full_name"])[:150]
        changes["full_name"] = u.full_name
    if body.get("unlock"):
        u.locked_until, u.failed_login_count = None, 0
        changes["unlock"] = True
    if "org_id" in body:
        u.org_id = body["org_id"]
        changes["org_id"] = u.org_id
    audit(db, "user.update", actor_id=user.id, entity="user", entity_id=uid, data=changes)
    db.commit()
    return to_dict(u)


@router.post("/users/{uid}/revoke-sessions")
def revoke_user_sessions(uid: int, user: User = Depends(require("users:write")), db: Session = Depends(get_db)):
    u = db.get(User, uid)
    if not u:
        raise NotFound("User not found.")
    for s in db.scalars(select(AuthSession).where(AuthSession.user_id == uid, AuthSession.revoked_at.is_(None))):
        s.revoked_at = utcnow()
    u.token_version += 1
    audit(db, "user.revoke_sessions", actor_id=user.id, entity="user", entity_id=uid)
    db.commit()
    return {"status": "revoked"}


@router.get("/roles")
def roles(user: User = Depends(require("roles:manage")), db: Session = Depends(get_db)):
    return {"roles": [to_dict(r) for r in db.scalars(select(Role).order_by(Role.id))], "permissions": PERMISSIONS}


class RoleIn(BaseModel):
    key: str = Field(pattern="^[a-z_]{3,50}$")
    name: str = Field(min_length=2, max_length=100)
    description: str | None = None
    permissions: list[str]
    is_staff: bool = True


@router.post("/roles", status_code=201)
def create_role(body: RoleIn, user: User = Depends(require("roles:manage")), db: Session = Depends(get_db)):
    bad = [p for p in body.permissions if p not in PERMISSIONS]
    if bad or "*" in body.permissions:
        raise AppError(f"Unknown or disallowed permissions: {', '.join(bad or ['*'])}")
    if db.scalar(select(Role.id).where(Role.key == body.key)):
        raise Conflict("Role key already exists.")
    r = Role(**body.model_dump())
    db.add(r)
    audit(db, "role.create", actor_id=user.id, data=body.model_dump())
    db.commit()
    return to_dict(r)


@router.patch("/roles/{key}")
def update_role(key: str, body: dict, user: User = Depends(require("roles:manage")), db: Session = Depends(get_db)):
    r = db.scalar(select(Role).where(Role.key == key))
    if not r:
        raise NotFound("Role not found.")
    if r.key == "super_admin":
        raise AppError("The super admin role cannot be edited.")
    if "permissions" in body:
        bad = [p for p in body["permissions"] if p not in PERMISSIONS]
        if bad:
            raise AppError(f"Unknown permissions: {', '.join(bad)}")
        r.permissions = body["permissions"]
        for u in db.scalars(select(User).where(User.role_key == key)):
            u.token_version += 1  # permission change takes effect on next sign-in/refresh
    for k in ("name", "description"):
        if k in body:
            setattr(r, k, body[k])
    audit(db, "role.update", actor_id=user.id, entity="role", entity_id=key, data=body)
    db.commit()
    return to_dict(r)


@router.delete("/roles/{key}")
def delete_role(key: str, user: User = Depends(require("roles:manage")), db: Session = Depends(get_db)):
    r = db.scalar(select(Role).where(Role.key == key))
    if not r:
        raise NotFound("Role not found.")
    if r.is_system:
        raise AppError("System roles cannot be deleted.")
    if db.scalar(select(func.count()).select_from(User).where(User.role_key == key)):
        raise Conflict("Reassign users with this role before deleting it.")
    db.delete(r)
    db.commit()
    return {"status": "deleted"}


# ---------------------------------------------------------------- assignments ----
@router.post("/assignments/mentor", status_code=201)
def assign_mentor(body: dict, user: User = Depends(require("mentors:manage")), db: Session = Depends(get_db)):
    m, s = db.get(User, int(body["mentor_id"])), db.get(User, int(body["student_id"]))
    if not m or m.role_key != "mentor" or not s or s.role_key != "student":
        raise AppError("Choose a mentor and a student.")
    a = db.scalar(select(MentorAssignment).where(MentorAssignment.mentor_id == m.id, MentorAssignment.student_id == s.id))
    if a:
        a.status = "active"
    else:
        a = MentorAssignment(mentor_id=m.id, student_id=s.id, assigned_by_id=user.id)
        db.add(a)
    notify(db, s, "mentor_assigned", {"mentor": m.full_name}, title="Mentor assigned", body=f"{m.full_name} is now your mentor.", link="/app/mentor")
    db.commit()
    return to_dict(a)


@router.post("/assignments/counsellor")
def assign_counsellor(body: dict, user: User = Depends(require("cases:manage")), db: Session = Depends(get_db)):
    case = db.get(CounsellingCase, int(body["case_id"]))
    c = db.get(User, int(body["counsellor_id"]))
    if not case or not c or c.role_key != "counsellor":
        raise AppError("Choose a case and a counsellor.")
    case.assigned_counsellor_id = c.id
    audit(db, "case.assign", actor_id=user.id, entity="counselling_case", entity_id=case.id, data={"counsellor": c.id})
    db.commit()
    return to_dict(case)


@router.post("/mentors/{uid}/verify")
def verify_mentor(uid: int, body: dict, user: User = Depends(require("mentors:manage")), db: Session = Depends(get_db)):
    mp = db.get(MentorProfile, uid)
    if not mp:
        raise NotFound("Mentor profile not found.")
    decision = body.get("decision")
    if decision not in ("verified", "rejected"):
        raise AppError("decision must be verified or rejected")
    mp.verification_status, mp.verified_by_id = decision, user.id
    mp.is_listed = decision == "verified" and bool(body.get("list", True))
    if "commission_pct" in body:
        mp.commission_pct = float(body["commission_pct"]) if body["commission_pct"] is not None else None
    notify(db, db.get(User, uid), "mentor_verification", {"status": decision}, title=f"Mentor profile {decision}", body=body.get("note") or "",
           channels=("in_app", "email"))
    audit(db, "mentor.verify", actor_id=user.id, entity="mentor", entity_id=uid, data={"decision": decision})
    db.commit()
    return to_dict(mp, exclude={"payout_details_enc"})


# ---------------------------------------------------------------- finance ----
@router.post("/refunds/{rid}/approve")
def approve_refund(rid: int, user: User = Depends(require("refunds:approve")), db: Session = Depends(get_db)):
    rf = db.get(Refund, rid)
    if not rf:
        raise NotFound("Refund not found.")
    billing.approve_refund(db, rf, user)
    audit(db, "refund.approve", actor_id=user.id, entity="refund", entity_id=rid)
    db.commit()
    return to_dict(rf)


@router.post("/refunds/{rid}/reject")
def reject_refund(rid: int, body: dict, user: User = Depends(require("refunds:approve")), db: Session = Depends(get_db)):
    rf = db.get(Refund, rid)
    if not rf or rf.status != "requested":
        raise NotFound("Refund not awaiting decision.")
    rf.status = "rejected"
    rf.reason += f"\n[rejected] {body.get('note', '')}"
    audit(db, "refund.reject", actor_id=user.id, entity="refund", entity_id=rid)
    db.commit()
    return to_dict(rf)


@router.post("/orders/{oid}/manual-payment")
def manual_payment(oid: int, body: dict, user: User = Depends(require("finance:write")), db: Session = Depends(get_db)):
    o = db.get(Order, oid)
    if not o:
        raise NotFound("Order not found.")
    ref = (body.get("reference") or "").strip()
    if len(ref) < 4:
        raise AppError("Enter the bank/UPI transaction reference.")
    billing.record_manual_payment(db, o, user, ref)
    audit(db, "order.manual_payment", actor_id=user.id, entity="order", entity_id=oid, data={"reference": ref})
    db.commit()
    return to_dict(o)


@router.post("/orders/manual", status_code=201)
def create_manual_order(body: dict, user: User = Depends(require("finance:write")), db: Session = Depends(get_db)):
    """Create an order for a customer who pays offline (institutional invoices, bank transfer)."""
    customer = db.get(User, int(body["user_id"]))
    plan = db.scalar(select(Plan).where(Plan.code == body.get("plan_code"), Plan.deleted_at.is_(None)))
    if not customer or not plan:
        raise AppError("Choose a valid user and plan.")
    q = billing.quote(db, customer, subtotal=plan.price_paise, gst_rate=plan.gst_rate_pct, plan_code=plan.code, coupon_code=body.get("coupon_code"),
                      use_credits=False, place_of_supply=body.get("state_code"))
    o = Order(public_id="ord_" + secrets.token_hex(10), user_id=customer.id, org_id=customer.org_id, plan_id=plan.id, description=plan.name, gateway="manual",
              status="pending", buyer_gstin=body.get("gstin"),
              **{k: q[k] for k in ("subtotal_paise", "discount_paise", "credits_applied_paise", "taxable_paise", "cgst_paise", "sgst_paise", "igst_paise",
                                   "total_paise", "gst_rate_pct", "coupon_id", "place_of_supply")})
    db.add(o)
    audit(db, "order.manual_create", actor_id=user.id, data={"user": customer.id, "plan": plan.code})
    db.commit()
    return to_dict(o)


@router.post("/payouts/generate")
def generate_payouts(user: User = Depends(require("finance:write")), db: Session = Depends(get_db)):
    created = []
    rows = db.execute(select(Commission.beneficiary_id, func.sum(Commission.payable_paise)).where(Commission.status == "approved", Commission.payout_id.is_(None))
                      .group_by(Commission.beneficiary_id)).all()
    for bid, amount in rows:
        p = Payout(beneficiary_id=bid, amount_paise=int(amount), created_by_id=user.id)
        db.add(p)
        db.flush()
        for c in db.scalars(select(Commission).where(Commission.beneficiary_id == bid, Commission.status == "approved", Commission.payout_id.is_(None))):
            c.payout_id = p.id
        created.append(to_dict(p))
    audit(db, "payout.generate", actor_id=user.id, data={"count": len(created)})
    db.commit()
    return {"payouts": created}


@router.post("/payouts/{pid}/mark-paid")
def mark_payout_paid(pid: int, body: dict, user: User = Depends(require("finance:write")), db: Session = Depends(get_db)):
    p = db.get(Payout, pid)
    if not p or p.status != "pending":
        raise NotFound("Pending payout not found.")
    ref = (body.get("reference") or "").strip()
    if len(ref) < 4:
        raise AppError("Enter the bank transfer reference (UTR).")
    p.status, p.reference, p.paid_at = "paid", ref, utcnow()
    for c in db.scalars(select(Commission).where(Commission.payout_id == p.id)):
        c.status = "paid"
    audit(db, "payout.paid", actor_id=user.id, entity="payout", entity_id=pid, data={"reference": ref})
    db.commit()
    return to_dict(p)


@router.post("/referrals/{rid}/decision")
def referral_decision(rid: int, body: dict, user: User = Depends(require("finance:write")), db: Session = Depends(get_db)):
    r = db.get(Referral, rid)
    if not r:
        raise NotFound("Referral not found.")
    if body.get("decision") == "approve":
        billing.approve_referral(db, r, user.id)
    elif body.get("decision") == "reject":
        r.status, r.reviewed_by_id = "rejected", user.id
    else:
        raise AppError("decision must be approve or reject")
    audit(db, "referral.decision", actor_id=user.id, entity="referral", entity_id=rid, data=body)
    db.commit()
    return to_dict(r)


# ---------------------------------------------------------------- support & DPDP ----
@router.get("/tickets/{tid}")
def admin_ticket(tid: int, user: User = Depends(require("support:manage")), db: Session = Depends(get_db)):
    t = db.get(Ticket, tid)
    if not t:
        raise NotFound("Ticket not found.")
    msgs = db.scalars(select(TicketMessage).where(TicketMessage.ticket_id == tid).order_by(TicketMessage.id))
    return {"ticket": to_dict(t), "customer": to_dict(db.get(User, t.user_id), include={"id", "full_name", "email", "phone"}),
            "messages": [{**to_dict(m), "author_name": db.get(User, m.author_id).full_name} for m in msgs]}


@router.post("/tickets/{tid}/reply", status_code=201)
def admin_reply(tid: int, body: dict, user: User = Depends(require("support:manage")), db: Session = Depends(get_db)):
    t = db.get(Ticket, tid)
    if not t:
        raise NotFound("Ticket not found.")
    text_ = (body.get("body") or "").strip()
    if not text_:
        raise AppError("Message cannot be empty.")
    internal = bool(body.get("internal"))
    db.add(TicketMessage(ticket_id=tid, author_id=user.id, body=text_[:5000], is_internal=internal))
    if body.get("status") in ("open", "pending", "resolved", "closed"):
        t.status = body["status"]
        if t.status == "resolved":
            t.resolved_at = utcnow()
    if not t.assignee_id:
        t.assignee_id = user.id
    if not internal:
        notify(db, db.get(User, t.user_id), "ticket_reply", {"subject": t.subject}, channels=("in_app", "email"), link=f"/app/support/{t.id}",
               title=f"Reply on: {t.subject}", body=text_[:300])
    db.commit()
    return {"status": "sent"}


@router.post("/data-requests/{rid}/process")
def process_data_request(rid: int, body: dict, user: User = Depends(require("dpdp:manage")), db: Session = Depends(get_db)):
    r = db.get(DataRequest, rid)
    if not r or r.status in ("completed", "rejected"):
        raise NotFound("Open request not found.")
    action = body.get("action")
    target = db.get(User, r.user_id)
    if action == "complete_export":
        privacy.build_export(db, r.id)
    elif action == "erase":
        if r.request_type != "erasure":
            raise AppError("Erasure can only be performed for an erasure request.")
        res = privacy.erase_user(db, target, user.id)
        r.status, r.resolution, r.completed_at = "completed", f"Erased: {res}", utcnow()
    elif action in ("complete", "reject"):
        r.status = "completed" if action == "complete" else "rejected"
        r.resolution, r.completed_at = (body.get("resolution") or "")[:3000], utcnow()
    else:
        raise AppError("Unknown action.")
    r.handled_by_id = user.id
    audit(db, f"dpdp.{action}", actor_id=user.id, entity="data_request", entity_id=rid)
    if action != "erase":
        notify(db, target, "data_request_update", {"status": r.status}, channels=("in_app", "email"), title="Your data request was updated",
               body=f"Status: {r.status}. {r.resolution or ''}".strip(), link="/app/settings/privacy")
    db.commit()
    return to_dict(r, exclude={"export_file_key"})


# ---------------------------------------------------------------- notifications & system ----
class BroadcastIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    body: str = Field(min_length=3, max_length=2000)
    role: str | None = None
    channels: list[str] = Field(default_factory=lambda: ["in_app"])
    link: str | None = None
    marketing: bool = False


@router.post("/notifications/broadcast")
def broadcast(body: BroadcastIn, user: User = Depends(require("notifications:manage")), db: Session = Depends(get_db)):
    from app.models import NotificationPreference

    stmt = select(User).where(User.status == "active", User.deleted_at.is_(None))
    if body.role:
        stmt = stmt.where(User.role_key == body.role)
    if body.marketing:  # marketing broadcasts only to users who opted in
        stmt = stmt.join(NotificationPreference, NotificationPreference.user_id == User.id).where(NotificationPreference.marketing.is_(True))
    chans = tuple(c for c in body.channels if c in ("in_app", "email", "sms", "whatsapp", "push"))
    key = f"broadcast:{int(time.time())}"
    n = 0
    for u in db.scalars(stmt.limit(100_000)):
        notify(db, u, "broadcast", {}, channels=chans, title=body.title, body=body.body, link=body.link, dedupe_key=f"{key}:{u.id}")
        n += 1
    audit(db, "notification.broadcast", actor_id=user.id, data={"recipients": n, "channels": chans, "title": body.title})
    db.commit()
    return {"recipients": n}


class TestNotificationIn(BaseModel):
    channel: str = Field(pattern="^(in_app|email|sms|whatsapp|push)$")


@router.post("/notifications/test")
def test_notification(body: TestNotificationIn, user: User = Depends(require("notifications:manage")), db: Session = Depends(get_db)):
    """Send a test message to the signed-in admin on one channel, synchronously, and report the real outcome."""
    from app.services.notifications import deliver

    created = notify(db, user, "integration_test", {}, channels=(body.channel,), title="PraveshIQ test notification",
                     body="This is a test message from the PraveshIQ admin panel.", dedupe_key=f"test:{user.id}:{body.channel}:{int(time.time())}")
    if not created:
        raise AppError("Could not create the test notification.", code="not_created")
    n = created[0]
    if n.status == "queued":
        n = deliver(db, n.id)
    audit(db, "notification.test", actor_id=user.id, data={"channel": body.channel, "status": n.status})
    db.commit()
    return {"channel": body.channel, "status": n.status, "error": n.error, "provider_message_id": n.provider_message_id}


@router.post("/jobs/{jid}/retry")
def retry_job(jid: int, user: User = Depends(require("system:manage")), db: Session = Depends(get_db)):
    j = db.get(Job, jid)
    if not j or j.status not in ("dead", "failed"):
        raise NotFound("Dead/failed job not found.")
    retry_dead(db, j)
    audit(db, "job.retry", actor_id=user.id, entity="job", entity_id=jid)
    db.commit()
    return to_dict(j)


@router.post("/jobs/enqueue")
def enqueue_job(body: dict, user: User = Depends(require("system:manage")), db: Session = Depends(get_db)):
    allowed = {"deadline_reminders", "expire_subscriptions", "publish_scheduled_posts", "train_rank_model"}
    if body.get("kind") not in allowed:
        raise AppError(f"Only these jobs can be run manually: {', '.join(sorted(allowed))}")
    j = enqueue(db, body["kind"], body.get("payload") or {})
    db.commit()
    return to_dict(j) if j else {"status": "already_queued"}


def _check_integrations(db: Session) -> list[dict]:
    status = {
        "razorpay": billing.razorpay_configured() and bool(settings.razorpay_webhook_secret),
        "anthropic": bool(settings.gemini_api_key or settings.anthropic_api_key) or bool(db.scalar(select(func.count()).select_from(AIProvider).where(AIProvider.is_active.is_(True), AIProvider.api_key_enc.is_not(None)))),
        "smtp": bool(settings.smtp_host and settings.smtp_from),
        "sms": bool(settings.sms_provider),
        "whatsapp": bool(settings.whatsapp_provider and settings.whatsapp_token),
        "fcm": bool(settings.fcm_project_id and settings.fcm_service_account_json),
        "s3": settings.storage_backend == "s3" and bool(settings.s3_bucket),
        "sentry": bool(settings.sentry_dsn),
    }
    out = []
    for integ in db.scalars(select(Integration).order_by(Integration.key)):
        configured = status.get(integ.key)
        if configured is not None:
            new = "configured" if configured else "not_configured"
            if integ.status not in ("healthy", "failing") or not configured:
                integ.status = new
        out.append(to_dict(integ))
    return out


@router.get("/system/health")
def system_health(user: User = Depends(require("system:manage")), db: Session = Depends(get_db)):
    checks = {}
    t0 = time.monotonic()
    try:
        db.execute(text("SELECT 1"))
        checks["database"] = {"ok": True, "ms": round((time.monotonic() - t0) * 1000, 1),
                              "size": db.scalar(text("SELECT pg_size_pretty(pg_database_size(current_database()))"))}
    except Exception as exc:
        checks["database"] = {"ok": False, "error": str(exc)[:200]}
    t0 = time.monotonic()
    try:
        redis.Redis.from_url(settings.redis_url, socket_timeout=1).ping()
        checks["redis"] = {"ok": True, "ms": round((time.monotonic() - t0) * 1000, 1)}
    except Exception as exc:
        checks["redis"] = {"ok": False, "error": str(exc)[:200]}
    try:
        st = get_storage()
        k = st.put("health/ping.txt", b"ok")
        checks["storage"] = {"ok": st.get(k) == b"ok", "backend": settings.storage_backend}
    except Exception as exc:
        checks["storage"] = {"ok": False, "error": str(exc)[:200]}
    jobs = dict(db.execute(select(Job.status, func.count()).group_by(Job.status)).all())
    oldest = db.scalar(select(func.min(Job.run_at)).where(Job.status == "queued", Job.run_at <= utcnow()))
    stale_workers = db.scalar(select(func.count()).select_from(Job).where(Job.status == "running", Job.heartbeat_at < utcnow() - timedelta(minutes=5)))
    integrations = _check_integrations(db)
    db.commit()
    return {"checks": checks, "jobs": {"by_status": jobs, "queue_lag_seconds": int((utcnow() - oldest).total_seconds()) if oldest else 0,
                                       "stale_running": stale_workers},
            "integrations": integrations, "environment": settings.environment,
            "config_problems": settings.validate_for_production() if settings.is_production_like else []}


@router.post("/integrations/{key}/test")
def test_integration(key: str, user: User = Depends(require("system:manage")), db: Session = Depends(get_db)):
    import httpx

    integ = db.get(Integration, key)
    if not integ:
        raise NotFound("Integration not found.")
    ok, err = False, None
    try:
        if key == "razorpay":
            if not billing.razorpay_configured():
                raise RuntimeError("RAZORPAY_KEY_ID/RAZORPAY_KEY_SECRET not set")
            r = httpx.get(f"{billing.RAZORPAY_API}/orders?count=1", auth=(settings.razorpay_key_id, settings.razorpay_key_secret), timeout=10)
            ok = r.status_code == 200
            err = None if ok else f"HTTP {r.status_code}"
        elif key == "smtp":
            import smtplib

            if not settings.smtp_host:
                raise RuntimeError("SMTP_HOST not set")
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as s:
                s.noop()
            ok = True
        elif key == "anthropic":
            p = db.scalar(select(AIProvider).where(AIProvider.is_active.is_(True)).order_by(AIProvider.priority))
            if not p:
                raise RuntimeError("No active AI provider; add one under AI → Providers")
            res = test_provider(p.id, user, db)
            ok, err = res.get("ok", False), res.get("error")
        else:
            raise RuntimeError("No live test available for this integration; verify via a real message.")
    except Exception as exc:
        err = str(exc)[:300]
    integ.status = "healthy" if ok else "failing"
    if ok:
        integ.last_success_at, integ.last_error = utcnow(), None
    else:
        integ.last_failure_at, integ.last_error = utcnow(), err
    db.commit()
    return {"ok": ok, "error": err}
