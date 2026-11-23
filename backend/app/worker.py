"""Background worker + scheduler.

    python -m app.worker            # process jobs (run N replicas for throughput)
    python -m app.worker --scheduler  # single instance that enqueues periodic jobs

Workers are stateless: kill -9 is safe. Stale running jobs are re-queued by the reaper.
"""
from __future__ import annotations

import argparse
import logging
import signal
import threading
import time
from datetime import timedelta

from sqlalchemy import select

from app.core.db import SessionLocal, utcnow
from app.main import setup_logging
from app.models import DataSource, Job
from app.services import jobs

log = logging.getLogger("app.worker")
STOP = threading.Event()

PERIODIC = [  # (kind, every_seconds, payload)
    ("deadline_reminders", 3600, {}),
    ("expire_subscriptions", 3600, {}),
    ("publish_scheduled_posts", 300, {}),
]


def _sig(*_):
    STOP.set()


def run_worker(poll: float = 1.0) -> None:
    log.info("worker %s started", jobs.WORKER_ID)
    last_reap = 0.0
    while not STOP.is_set():
        with SessionLocal() as db:
            if time.time() - last_reap > 60:
                n = jobs.reap_stale(db)
                if n:
                    log.warning("re-queued %s stale job(s)", n)
                last_reap = time.time()
            worked = jobs.run_one(db)
        if not worked:
            STOP.wait(poll)
    log.info("worker stopped")


def run_scheduler() -> None:
    log.info("scheduler started")
    while not STOP.is_set():
        with SessionLocal() as db:
            for kind, every, payload in PERIODIC:
                if not every:
                    continue
                bucket = int(time.time() // every)
                jobs.enqueue(db, kind, payload, dedupe_key=f"periodic:{kind}:{bucket}", max_attempts=3)
            for src in db.scalars(select(DataSource).where(DataSource.monitor_enabled.is_(True), DataSource.url.is_not(None))):
                due = src.last_checked_at is None or src.last_checked_at < utcnow() - timedelta(hours=src.monitor_interval_hours)
                if due:
                    jobs.enqueue(db, "check_source", {"source_id": src.id}, dedupe_key=f"src:{src.id}:{int(time.time() // 3600)}", max_attempts=3)
            # purge finished jobs older than 30 days to keep the queue table small
            old = utcnow() - timedelta(days=30)
            for j in db.scalars(select(Job).where(Job.status == "succeeded", Job.finished_at < old).limit(1000)):
                db.delete(j)
            db.commit()
        STOP.wait(60)


if __name__ == "__main__":
    setup_logging()
    signal.signal(signal.SIGTERM, _sig)
    signal.signal(signal.SIGINT, _sig)
    ap = argparse.ArgumentParser()
    ap.add_argument("--scheduler", action="store_true")
    args = ap.parse_args()
    run_scheduler() if args.scheduler else run_worker()
