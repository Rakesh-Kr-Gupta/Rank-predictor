"""Load the converted official datasets in data/official/ through the normal Import Centre pipeline.

Each file in manifest.json is imported with create_job -> validate -> run_import, attached to a SourceDocument
that records the document's title, publisher, URL and SHA-256. Rows land as unverified drafts, exactly like an
upload in Admin -> Import Centre. A named reviewer may verify and publish them in the same step (``verify_by``);
that writes the reviewer's id, timestamp and a version entry on every row, as the admin bulk action does.
"""
from __future__ import annotations

import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import audit, record_version, snapshot
from app.core.db import utcnow
from app.core.rbac import has_permission
from app.models import DataSource, SourceDocument, User
from app.services import importer


class LoadError(Exception):
    pass


def _source_document(db: Session, src: dict) -> SourceDocument:
    ds = db.scalar(select(DataSource).where(DataSource.name == src["publisher"], DataSource.reliability == src["reliability"]))
    if ds is None:
        ds = DataSource(name=src["publisher"], url=src.get("url"), source_type="pdf", reliability=src["reliability"],
                        notes="Registered by load-official-data.")
        db.add(ds)
        db.flush()
    q = select(SourceDocument).where(SourceDocument.title == src["title"])
    if src.get("sha256"):
        q = select(SourceDocument).where(SourceDocument.sha256 == src["sha256"])
    doc = db.scalar(q)
    if doc is None:
        doc = SourceDocument(source_id=ds.id, title=src["title"][:300], url=src.get("url"), sha256=src.get("sha256"),
                             data_year=src.get("data_year"), doc_kind=src.get("doc_kind", "result"), fetched_at=utcnow(),
                             extracted_text=src.get("note"))
        db.add(doc)
        db.flush()
    return doc


def _verify_and_publish(db: Session, dataset: str, job_id: int, reviewer: User) -> int:
    model = importer.DATASETS[dataset].model
    n = 0
    for obj in db.scalars(select(model).where(model.import_job_id == job_id)):
        before = snapshot(obj)
        obj.verification_status, obj.verified_by_id, obj.verified_at = "verified", reviewer.id, utcnow()
        obj.publish_status = "published"
        record_version(db, obj, "verify+publish", actor_id=reviewer.id, before=before, reason="load-official-data")
        n += 1
    return n


def load_dir(db: Session, directory: Path, *, verify_by: str | None = None, only: list[str] | None = None) -> list[dict]:
    manifest = json.loads((directory / "manifest.json").read_text())
    reviewer = None
    if verify_by:
        reviewer = db.scalar(select(User).where(User.email == verify_by.lower()))
        perms = (reviewer.role.permissions or []) if reviewer and reviewer.role else []
        if not reviewer or not (has_permission(perms, "data:verify") and has_permission(perms, "data:publish")):
            raise LoadError(f"{verify_by} must be an existing user holding data:verify and data:publish.")
    report = []
    for entry in manifest["files"]:
        if only and entry["file"] not in only:
            continue
        data = (directory / entry["file"]).read_bytes()
        doc = _source_document(db, entry["source"])
        job = importer.create_job(db, dataset=entry["dataset"], filename=entry["file"], data=data,
                                  actor_id=reviewer.id if reviewer else None,
                                  options={"source_document_id": doc.id, "publish_status": "draft", "update_existing": True})
        importer.validate(db, job)
        if job.invalid_rows or job.duplicate_rows:
            db.rollback()
            raise LoadError(f"{entry['file']}: {job.invalid_rows} invalid / {job.duplicate_rows} duplicate rows; "
                            f"first errors: {job.errors[:3]}")
        db.commit()
        importer.run_import(db, job)
        published = _verify_and_publish(db, entry["dataset"], job.id, reviewer) if reviewer else 0
        audit(db, "data.load_official", actor_id=reviewer.id if reviewer else None, entity="import_jobs", entity_id=str(job.id),
              data={"file": entry["file"], "source_document_id": doc.id, "inserted": job.inserted_rows, "updated": job.updated_rows,
                    "published": published})
        db.commit()
        report.append({"file": entry["file"], "dataset": entry["dataset"], "job_id": job.id, "rows": job.total_rows,
                       "inserted": job.inserted_rows, "updated": job.updated_rows, "verified_published": published,
                       "source": entry["source"]["title"], "reliability": entry["source"]["reliability"]})
    return report
