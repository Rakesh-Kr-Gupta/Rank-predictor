"""Management CLI.

    python manage.py seed                       # reference data & configuration (idempotent)
    python manage.py create-superadmin --email a@b.c --name "Admin"   # password read from SUPERADMIN_PASSWORD or prompt
    python manage.py run-jobs                   # drain the job queue once (cron-friendly)
    python manage.py train-rank-model --exam NEET_UG
    python manage.py check-config
    python manage.py load-official-data --dir ../data/official [--verify-by reviewer@example.com]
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
    sub.add_parser("seed-rule-books", help="load the draft (unverified) state counselling rule summaries")
    ld = sub.add_parser("load-official-data", help="import data/official/* through the Import Centre pipeline")
    ld.add_argument("--dir", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "official"))
    ld.add_argument("--verify-by", help="email of the reviewer (needs data:verify + data:publish) who checked the files against the sources")
    ld.add_argument("--only", nargs="*", help="limit to these manifest file names")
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
        elif args.cmd == "load-official-data":
            import json
            from pathlib import Path

            from app.services.official_data import LoadError, load_dir
            from app.services.rank import train

            try:
                report = load_dir(db, Path(args.dir), verify_by=args.verify_by, only=args.only)
            except LoadError as exc:
                print("error:", exc)
                return 1
            print(json.dumps(report, indent=2))
            if args.verify_by:
                mv = train(db, "NEET_UG")
                db.commit()
                print("rank model:", mv.metrics if mv else "no published marks-vs-rank data")
            else:
                print("Imported as unverified drafts. Verify and publish them in Admin, or re-run with --verify-by.")
            from app.services.rule_book_seed import seed_rule_books

            print("state rule books (unverified drafts):", seed_rule_books(db))
        elif args.cmd == "seed-rule-books":
            from app.services.rule_book_seed import seed_rule_books

            print("state rule books (unverified drafts):", seed_rule_books(db))
        elif args.cmd == "check-config":
            probs = settings.validate_for_production()
            print("environment:", settings.environment)
            print("\n".join(probs) if probs else "production config OK")
            return 1 if (probs and settings.is_production_like) else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
