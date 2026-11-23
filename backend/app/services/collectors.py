"""Official source monitoring: fetch → hash → archive on change → discover document links.

Respects robots.txt, uses an identifying User-Agent, never bypasses authentication or CAPTCHAs.
Archived documents feed the import pipeline (PDF tables) and the knowledge base after approval.
"""
from __future__ import annotations

import hashlib
import logging
import re
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import utcnow
from app.core.storage import get_storage, new_key
from app.models import DataSource, SourceDocument

log = logging.getLogger("app.collectors")
DOC_LINK_RE = re.compile(r"""href=["']([^"']+\.(?:pdf|xlsx|xls|csv))["']""", re.IGNORECASE)


def _robots_allows(url: str, client: httpx.Client) -> bool:
    p = urlparse(url)
    rp = RobotFileParser()
    try:
        r = client.get(f"{p.scheme}://{p.netloc}/robots.txt")
        if r.status_code >= 400:
            return True  # no robots.txt => allowed
        rp.parse(r.text.splitlines())
        return rp.can_fetch(settings.collector_user_agent, url)
    except httpx.HTTPError:
        return True


def fetch(url: str) -> tuple[bytes, str]:
    with httpx.Client(headers={"User-Agent": settings.collector_user_agent}, timeout=settings.collector_timeout_seconds,
                      follow_redirects=True) as client:
        if not _robots_allows(url, client):
            raise PermissionError("robots.txt disallows fetching this URL")
        r = client.get(url)
        r.raise_for_status()
        return r.content, r.headers.get("content-type", "application/octet-stream").split(";")[0]


def archive(db: Session, source: DataSource | None, url: str, data: bytes, mime: str, title: str | None = None,
            data_year: int | None = None, doc_kind: str = "notice") -> SourceDocument:
    sha = hashlib.sha256(data).hexdigest()
    existing = db.scalar(select(SourceDocument).where(SourceDocument.sha256 == sha))
    if existing:
        return existing
    ext = {"application/pdf": "pdf", "text/html": "html", "text/csv": "csv",
           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx"}.get(mime, "bin")
    key = get_storage().put(new_key("sources", ext), data)
    prev = db.scalar(select(SourceDocument).where(SourceDocument.url == url, SourceDocument.status == "active").order_by(SourceDocument.id.desc()))
    doc = SourceDocument(source_id=source.id if source else None, title=(title or url)[:300], url=url, storage_key=key, sha256=sha,
                         mime=mime, fetched_at=utcnow(), data_year=data_year, doc_kind=doc_kind, supersedes_id=prev.id if prev else None)
    if prev:
        prev.status = "superseded"
    if mime == "application/pdf":
        try:
            import io

            import pdfplumber

            with pdfplumber.open(io.BytesIO(data)) as pdf:
                doc.extracted_text = "\n".join((p.extract_text() or "") for p in pdf.pages[:200])[:2_000_000]
        except Exception as exc:  # extraction failure keeps the archived file
            log.warning("pdf text extraction failed for %s: %s", url, exc)
    elif mime == "text/html":
        doc.extracted_text = re.sub(r"<[^>]+>", " ", data.decode("utf-8", errors="replace"))[:2_000_000]
    db.add(doc)
    db.flush()
    return doc


def check_source(db: Session, source_id: int) -> dict:
    src = db.get(DataSource, source_id)
    if not src or not src.url:
        return {"status": "skipped", "reason": "no url"}
    src.last_checked_at = utcnow()
    try:
        data, mime = fetch(src.url)
    except PermissionError as exc:
        src.status, src.last_error = "blocked", str(exc)
        return {"status": "blocked", "reason": str(exc)}
    except httpx.HTTPError as exc:
        src.status, src.last_error = "error", f"{type(exc).__name__}: {exc}"[:500]
        return {"status": "error", "reason": src.last_error}
    sha = hashlib.sha256(data).hexdigest()
    changed = sha != src.last_content_hash
    src.last_content_hash, src.status, src.last_success_at, src.last_error = sha, "ok", utcnow(), None
    result = {"status": "ok", "changed": changed}
    if changed:
        doc = archive(db, src, src.url, data, mime, title=src.name)
        result["source_document_id"] = doc.id
        if mime == "text/html":
            links = sorted({urljoin(src.url, m) for m in DOC_LINK_RE.findall(data.decode("utf-8", errors="replace"))})
            result["discovered_documents"] = links[:200]
    return result
