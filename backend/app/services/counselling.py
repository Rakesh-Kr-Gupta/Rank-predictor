"""Counselling tracker helpers and verified-deadline reminders."""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import utcnow
from app.models import CaseEvent, CounsellingCase, CounsellingEvent, User

STAGES = ["not_started", "registered", "fee_paid", "choices_filled", "choices_locked", "allotted", "reported", "joined", "withdrawn"]
STAGE_LABELS = {
    "not_started": "Not started", "registered": "Registered", "fee_paid": "Registration fee paid",
    "choices_filled": "Choices filled", "choices_locked": "Choices locked", "allotted": "Seat allotted",
    "reported": "Reported to college", "joined": "Joined", "withdrawn": "Withdrawn / resigned",
}
# Which events still matter for a case at a given stage
RELEVANT = {
    "registration": {"not_started"},
    "fee_payment": {"not_started", "registered"},
    "choice_filling": {"registered", "fee_paid", "choices_filled"},
    "choice_locking": {"fee_paid", "choices_filled"},
    "result": {"choices_filled", "choices_locked"},
    "reporting": {"allotted"},
    "document_verification": {"allotted", "reported"},
    "resignation": {"allotted", "reported"},
}


def next_actions(case: CounsellingCase) -> list[str]:
    s = case.stage
    return {
        "not_started": ["Register on the official counselling portal and record your registration number here."],
        "registered": ["Pay the registration fee/security deposit on the official portal."],
        "fee_paid": ["Build your choice list in the Choice Filling simulator, review it, then fill it on the official portal."],
        "choices_filled": ["Lock your choices on the official portal before the deadline."],
        "choices_locked": ["Wait for the allotment result and record it here."],
        "allotted": ["Download the allotment letter and report to the college with original documents before the deadline."],
        "reported": ["Confirm joining and keep the fee receipt and joining letter."],
        "joined": [],
        "withdrawn": [],
    }.get(s, [])


def log_case(db: Session, case: CounsellingCase, actor_id: int | None, kind: str, detail: dict) -> None:
    db.add(CaseEvent(case_id=case.id, at=utcnow(), actor_id=actor_id, kind=kind, detail=detail))


def upcoming_events(db: Session, authority_code: str, year: int, *, days: int = 60) -> list[CounsellingEvent]:
    now = utcnow()
    return list(db.scalars(select(CounsellingEvent).where(
        CounsellingEvent.authority_code == authority_code, CounsellingEvent.year == year,
        CounsellingEvent.publish_status == "published", CounsellingEvent.verification_status == "verified",
        CounsellingEvent.deleted_at.is_(None), CounsellingEvent.superseded_by_id.is_(None),
        CounsellingEvent.ends_at >= now, CounsellingEvent.ends_at <= now + timedelta(days=days),
    ).order_by(CounsellingEvent.ends_at)))


def send_deadline_reminders(db: Session, window_hours: int = 48) -> int:
    """Remind students only for VERIFIED, PUBLISHED, non-superseded events relevant to their stage."""
    from app.services.notifications import notify

    now = utcnow()
    events = db.scalars(select(CounsellingEvent).where(
        CounsellingEvent.publish_status == "published", CounsellingEvent.verification_status == "verified",
        CounsellingEvent.superseded_by_id.is_(None), CounsellingEvent.deleted_at.is_(None),
        CounsellingEvent.ends_at > now, CounsellingEvent.ends_at <= now + timedelta(hours=window_hours))).all()
    sent = 0
    for ev in events:
        stages = RELEVANT.get(ev.event_type)
        cases = db.scalars(select(CounsellingCase).where(CounsellingCase.authority_code == ev.authority_code, CounsellingCase.year == ev.year)).all()
        for case in cases:
            if stages and case.stage not in stages:
                continue
            user = db.get(User, case.user_id)
            if not user or user.status != "active":
                continue
            when = ev.ends_at.strftime("%d %b %Y, %I:%M %p UTC")
            created = notify(db, user, "deadline_reminder", {"event": ev.title, "deadline": when},
                             channels=("in_app", "email", "sms", "push"), link="/app/counselling",
                             title=f"Deadline: {ev.title}", body=f"{ev.title} closes on {when} (official schedule). Your tracker stage: {STAGE_LABELS[case.stage]}.",
                             dedupe_key=f"deadline:{ev.id}:{case.user_id}")
            sent += 1 if created else 0
    return sent
