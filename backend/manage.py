"""Management CLI.

    python manage.py seed                       # reference data & configuration (idempotent)
    python manage.py create-superadmin --email a@b.c --name "Admin"   # password read from SUPERADMIN_PASSWORD or prompt
    python manage.py run-jobs                   # drain the job queue once (cron-friendly)
    python manage.py train-rank-model --exam NEET_UG
    python manage.py check-config
"""
from __future__ import annotations

import argparse
import getpass
import os
import sys

from sqlalchemy import select

from app.core.config import settings
from app.core.db import SessionLocal
from app.core.security import hash_password, password_problems


def main() -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("seed")
    s = sub.add_parser("create-superadmin")
    s.add_argument("--email", required=True)
    s.add_argument("--name", default="Super Admin")
    sub.add_parser("run-jobs")
    t = sub.add_parser("train-rank-model")
    t.add_argument("--exam", default="NEET_UG")
    sub.add_parser("check-config")
    args = ap.parse_args()

    from app import models as M

    with SessionLocal() as db:
        if args.cmd == "seed":
            from app.seeds import seed

            print("seeded:", seed(db))
        elif args.cmd == "create-superadmin":
            pw = os.environ.get("SUPERADMIN_PASSWORD") or getpass.getpass("Password: ")
            probs = password_problems(pw)
            if probs:
                print("error:", "; ".join(probs))
                return 1
            u = db.scalar(select(M.User).where(M.User.email == args.email.lower()))
            if u:
                u.role_key, u.password_hash, u.status = "super_admin", hash_password(pw), "active"
            else:
                db.add(M.User(email=args.email.lower(), full_name=args.name, role_key="super_admin", password_hash=hash_password(pw), email_verified=True))
            db.commit()
            print("super admin ready:", args.email.lower())
        elif args.cmd == "run-jobs":
            from app.services.jobs import drain

            print("jobs processed:", drain(db))
        elif args.cmd == "train-rank-model":
            from app.services.rank import train

            mv = train(db, args.exam)
            db.commit()
            print(mv.metrics if mv else "no published data")
        elif args.cmd == "check-config":
            probs = settings.validate_for_production()
            print("environment:", settings.environment)
            print("\n".join(probs) if probs else "production config OK")
            return 1 if (probs and settings.is_production_like) else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
