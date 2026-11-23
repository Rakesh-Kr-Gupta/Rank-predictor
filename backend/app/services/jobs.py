"""Durable job queue on PostgreSQL (FOR UPDATE SKIP LOCKED).

- Jobs survive worker crashes: a job whose heartbeat is stale is re-queued by the reaper.
- Failures retry with exponential backoff up to max_attempts, then move to 'dead' (dead-letter)
  for human review from the admin panel.
- Handlers must be idempotent.
"""
from __future__ import annotations

import logging
import os
import socket
import traceback
from datetime import timedelta
from typing import Callable

from sqlalchemy import select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.db import SessionLocal, utcnow
from app.models import Job

log = logging.getLogger("app.jobs")
HANDLERS: dict[str, Callable[[Session, Job], dict | None]] = {}
STALE_AFTER = timedelta(minutes=5)
WORKER_ID = f"{socket.gethostname()}:{os.getpid()}"


def handler(kind: str):
    def deco(fn):
        HANDLERS[kind] = fn
        return fn

    return deco


def enqueue(db: Session, kind: str, payload: dict | None = None, *, delay_seconds: int = 0, max_attempts: int = 5,
            dedupe_key: str | None = None) -> Job | None:
    job = Job(kind=kind, payload=payload or {}, run_at=utcnow() + timedelta(seconds=delay_seconds), max_attempts=max_attempts, dedupe_key=dedupe_key)
    try:
        with db.begin_nested():
            db.add(job)
            db.flush()
    except IntegrityError:
        return None  # identical job already queued
    return job


def claim(db: Session) -> Job | None:
    row = db.execute(
        text("""
        UPDATE jobs SET status='running', locked_by=:w, locked_at=clock_timestamp(), heartbeat_at=clock_timestamp(), attempts=attempts+1
        WHERE id = (SELECT id FROM jobs WHERE status='queued' AND run_at <= clock_timestamp()
                    ORDER BY run_at, id FOR UPDATE SKIP LOCKED LIMIT 1)
        RETURNING id"""),
        {"w": WORKER_ID},
    ).first()
    db.commit()
    return db.get(Job, row[0], populate_existing=True) if row else None


def heartbeat(job_id: int) -> None:
    with SessionLocal() as s:
        s.execute(update(Job).where(Job.id == job_id).values(heartbeat_at=utcnow()))
        s.commit()


def run_one(db: Session) -> bool:
    job = claim(db)
    if not job:
        return False
    fn = HANDLERS.get(job.kind)
    try:
        if fn is None:
            raise RuntimeError(f"no handler registered for '{job.kind}'")
        result = fn(db, job)
        db.commit()
        job.status, job.result, job.finished_at, job.progress, job.last_error = "succeeded", result or {}, utcnow(), 100, None
        db.commit()
    except Exception as exc:
        db.rollback()
        job = db.get(Job, job.id, populate_existing=True)
        job.last_error = "".join(traceback.format_exception_only(type(exc), exc))[-2000:]
        if job.attempts >= job.max_attempts:
            job.status, job.finished_at = "dead", utcnow()
            log.error("job %s (%s) moved to dead-letter: %s", job.id, job.kind, exc)
        else:
            job.status = "queued"
            job.run_at = utcnow() + timedelta(seconds=min(3600, 15 * (2 ** (job.attempts - 1))))
            log.warning("job %s (%s) failed attempt %s: %s", job.id, job.kind, job.attempts, exc)
        job.locked_by = None
        db.commit()
    return True


def reap_stale(db: Session) -> int:
    """Re-queue jobs whose worker died (no heartbeat). Safe because handlers are idempotent."""
    cutoff = utcnow() - STALE_AFTER
    jobs = db.scalars(select(Job).where(Job.status == "running", Job.heartbeat_at < cutoff)).all()
    for j in jobs:
        j.status, j.locked_by, j.last_error = "queued", None, f"re-queued after worker stopped responding ({j.locked_by})"
        if j.attempts >= j.max_attempts:
            j.status = "dead"
    db.commit()
    return len(jobs)


def retry_dead(db: Session, job: Job) -> Job:
    job.status, job.attempts, job.run_at, job.finished_at = "queued", 0, utcnow(), None
    return job


def drain(db: Session, limit: int = 1000) -> int:
    """Run queued jobs synchronously (used by tests and the `manage.py run-jobs` command)."""
    n = 0
    while n < limit and run_one(db):
        n += 1
    return n


# ---------------------------------------------------------------- handlers ----
@handler("deliver_notification")
def _deliver(db: Session, job: Job):
    from app.services.notifications import deliver

    n = deliver(db, job.payload["notification_id"])
    return {"status": n.status if n else "missing"}


@handler("process_document")
def _process_document(db: Session, job: Job):
    from app.services.documents import process_document
    from app.services.notifications import notify
    from app.models import User

    doc = process_document(db, job.payload["document_id"])
    user = db.get(User, doc.user_id)
    notify(db, user, "document_processed", {"doc": doc.filename, "status": doc.status.replace("_", " ")},
           title="Document checked", body=f"{doc.filename}: {doc.status.replace('_', ' ')}", link="/app/documents",
           dedupe_key=f"docproc:{doc.id}:{doc.status}")
    return {"status": doc.status}


@handler("run_import")
def _run_import(db: Session, job: Job):
    from app.models import ImportJob
    from app.services.importer import run_import

    ij = db.get(ImportJob, job.payload["import_job_id"])
    if ij.status == "completed":
        return {"status": "already_completed"}

    def progress(p: int):
        heartbeat(job.id)
        with SessionLocal() as s:
            s.execute(update(Job).where(Job.id == job.id).values(progress=p))
            s.commit()

    try:
        run_import(db, ij, progress=progress)
    except Exception:
        db.rollback()
        ij = db.get(ImportJob, job.payload["import_job_id"])
        ij.status = "validated"  # resumable: next attempt continues idempotently
        db.commit()
        raise
    return {"inserted": ij.inserted_rows, "updated": ij.updated_rows}


@handler("train_rank_model")
def _train(db: Session, job: Job):
    from app.services.rank import train

    mv = train(db, job.payload.get("exam_code", "NEET_UG"))
    return {"model_version_id": mv.id if mv else None, "metrics": mv.metrics if mv else None}


@handler("check_source")
def _check_source(db: Session, job: Job):
    from app.services.collectors import check_source

    return check_source(db, job.payload["source_id"])


@handler("deadline_reminders")
def _deadlines(db: Session, job: Job):
    from app.services.counselling import send_deadline_reminders

    return {"sent": send_deadline_reminders(db)}


@handler("expire_subscriptions")
def _expire(db: Session, job: Job):
    from app.services.billing import expire_subscriptions

    return {"expired": expire_subscriptions(db)}


@handler("publish_scheduled_posts")
def _publish_posts(db: Session, job: Job):
    from app.models import BlogPost

    n = 0
    for p in db.scalars(select(BlogPost).where(BlogPost.status == "scheduled", BlogPost.publish_at <= utcnow())):
        p.status, p.published_at = "published", utcnow()
        n += 1
    return {"published": n}


@handler("data_export")
def _data_export(db: Session, job: Job):
    from app.services.privacy import build_export

    return build_export(db, job.payload["request_id"])


@handler("index_source_document")
def _index(db: Session, job: Job):
    from app.services.knowledge import index_source_document

    return {"chunks": index_source_document(db, job.payload["source_document_id"])}
