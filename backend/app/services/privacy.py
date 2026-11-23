"""DPDP data-principal rights: export (access), erasure, consent helpers."""
from __future__ import annotations

import json

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.core.audit import snapshot
from app.core.db import utcnow
from app.core.storage import get_storage, new_key
from app.models import (
    AIConversation,
    AIMemory,
    AIMessage,
    AnalyticsEvent,
    AuthSession,
    Booking,
    ChoiceList,
    Consent,
    CounsellingCase,
    DataRequest,
    GuardianLink,
    Invoice,
    MentorAssignment,
    Notification,
    NotificationPreference,
    Order,
    RankPrediction,
    Recommendation,
    SavedCollege,
    StudentDocument,
    StudentProfile,
    StudyPlanItem,
    Task,
    TestAttempt,
    Ticket,
    User,
)

POLICY_VERSION = "2026-11"
REQUIRED_CONSENTS = ("terms", "privacy")


def record_consent(db: Session, user_id: int, purpose: str, granted: bool, ip: str | None, ua: str | None) -> Consent:
    c = Consent(user_id=user_id, purpose=purpose, granted=granted, policy_version=POLICY_VERSION, ip=ip, user_agent=(ua or "")[:300])
    db.add(c)
    return c


def current_consents(db: Session, user_id: int) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for c in db.scalars(select(Consent).where(Consent.user_id == user_id).order_by(Consent.id)):
        out[c.purpose] = {"granted": c.granted, "policy_version": c.policy_version, "at": c.created_at.isoformat()}
    return out


def build_export(db: Session, request_id: int) -> dict:
    req = db.get(DataRequest, request_id)
    user = db.get(User, req.user_id)
    def rows(model, col):
        return [{k: v for k, v in snapshot(r).items() if not k.endswith("_enc") and k != "password_hash"} for r in db.scalars(select(model).where(col == user.id))]

    data = {
        "generated_at": utcnow().isoformat(),
        "account": {k: v for k, v in snapshot(user).items() if k not in ("password_hash", "mfa_secret_enc")},
        "profile": snapshot(db.get(StudentProfile, user.id)) if db.get(StudentProfile, user.id) else None,
        "consents": rows(Consent, Consent.user_id),
        "saved_colleges": rows(SavedCollege, SavedCollege.user_id),
        "choice_lists": rows(ChoiceList, ChoiceList.user_id),
        "counselling_cases": rows(CounsellingCase, CounsellingCase.user_id),
        "documents": rows(StudentDocument, StudentDocument.user_id),
        "ai_memory": rows(AIMemory, AIMemory.user_id),
        "ai_conversations": [
            {"id": c.id, "title": c.title, "messages": [{"role": m.role, "content": m.content, "at": m.created_at.isoformat()}
                                                         for m in db.scalars(select(AIMessage).where(AIMessage.conversation_id == c.id))]}
            for c in db.scalars(select(AIConversation).where(AIConversation.user_id == user.id, AIConversation.deleted_at.is_(None)))
        ],
        "orders": rows(Order, Order.user_id),
        "invoices": rows(Invoice, Invoice.user_id),
        "bookings": rows(Booking, Booking.student_id),
        "tickets": rows(Ticket, Ticket.user_id),
        "notifications": rows(Notification, Notification.user_id),
    }
    key = get_storage().put(new_key(f"exports/{user.id}", "json"), json.dumps(data, default=str, indent=2).encode())
    req.export_file_key, req.status, req.completed_at = key, "completed", utcnow()
    return {"file_key": key}


def erase_user(db: Session, user: User, actor_id: int | None) -> dict:
    """Erase personal data. Tax invoices/orders are retained (anonymised link) as required by tax law."""
    storage = get_storage()
    files = 0
    for d in db.scalars(select(StudentDocument).where(StudentDocument.user_id == user.id)):
        storage.delete(d.storage_key)
        files += 1
    for model, col in ((StudentDocument, StudentDocument.user_id), (AIMemory, AIMemory.user_id), (SavedCollege, SavedCollege.user_id),
                       (ChoiceList, ChoiceList.user_id), (CounsellingCase, CounsellingCase.user_id), (AuthSession, AuthSession.user_id),
                       (Notification, Notification.user_id), (GuardianLink, GuardianLink.student_id), (GuardianLink, GuardianLink.guardian_id),
                       (NotificationPreference, NotificationPreference.user_id), (Task, Task.user_id), (TestAttempt, TestAttempt.user_id),
                       (StudyPlanItem, StudyPlanItem.user_id), (Recommendation, Recommendation.student_id),
                       (MentorAssignment, MentorAssignment.student_id), (Ticket, Ticket.user_id)):  # ticket messages cascade
        db.execute(delete(model).where(col == user.id))
    # Aggregate statistics keep their counts but lose the link to the person.
    db.execute(update(AnalyticsEvent).where(AnalyticsEvent.user_id == user.id).values(user_id=None))
    db.execute(update(RankPrediction).where(RankPrediction.user_id == user.id).values(user_id=None))
    for conv in db.scalars(select(AIConversation).where(AIConversation.user_id == user.id)):
        db.delete(conv)
    prof = db.get(StudentProfile, user.id)
    if prof:
        db.delete(prof)
    user.full_name = "Deleted user"
    user.email = None
    user.phone = None
    user.password_hash = None
    user.mfa_secret_enc = None
    user.mfa_enabled = False
    user.status = "suspended"
    user.deleted_at = utcnow()
    user.token_version += 1
    return {"files_deleted": files, "retained": "orders and tax invoices (legal retention), audit logs"}
