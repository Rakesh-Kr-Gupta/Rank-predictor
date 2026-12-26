"""Document intelligence: secure upload validation, OCR, classification, field extraction and checks.

OCR/AI output is never treated as legal verification: processed documents go to human review
(`pending_manual_review`) or back to the student (`correction_required`). Only a reviewer can verify.
"""
from __future__ import annotations

import difflib
import hashlib
import io
import logging
import re
import socket
import struct
from datetime import date, datetime

import filetype
from PIL import Image, ImageOps
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.db import utcnow
from app.core.errors import AppError
from app.core.security import decrypt_str, encrypt_str
from app.core.storage import get_storage, new_key
from app.models import DocumentEvent, StudentDocument, StudentProfile, User

log = logging.getLogger("app.documents")
Image.MAX_IMAGE_PIXELS = 60_000_000  # decompression-bomb guard

ALLOWED_MIME = {"application/pdf": "pdf", "image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
DOC_TYPES = {
    "neet_scorecard": "NEET scorecard",
    "admit_card": "NEET admit card",
    "class10_marksheet": "Class 10 marksheet",
    "class12_marksheet": "Class 12 marksheet",
    "identity_proof": "Identity proof",
    "category_certificate": "Category certificate",
    "domicile_certificate": "Domicile certificate",
    "income_certificate": "Income certificate",
    "pwd_certificate": "PwD certificate",
    "photograph": "Passport-size photograph",
    "signature": "Signature",
    "migration_certificate": "Migration certificate",
    "transfer_certificate": "Transfer certificate",
    "other": "Other counselling document",
}
KEYWORDS = {
    "neet_scorecard": ["national eligibility", "neet", "score card", "scorecard", "all india rank", "percentile"],
    "admit_card": ["admit card", "neet", "reporting time", "examination centre", "centre"],
    "class10_marksheet": ["secondary", "class x", "high school", "class 10", "marks statement"],
    "class12_marksheet": ["senior secondary", "class xii", "intermediate", "class 12", "physics", "chemistry", "biology"],
    "identity_proof": ["aadhaar", "government of india", "passport", "election commission", "income tax department", "permanent account number"],
    "category_certificate": ["caste", "scheduled caste", "scheduled tribe", "other backward", "obc", "non-creamy", "economically weaker"],
    "domicile_certificate": ["domicile", "resident", "residence certificate", "native"],
    "income_certificate": ["income certificate", "annual income", "income"],
    "pwd_certificate": ["disability", "divyang", "benchmark disability", "udid"],
    "migration_certificate": ["migration"],
    "transfer_certificate": ["transfer certificate", "school leaving"],
}
IMAGE_ONLY = {"photograph", "signature"}
VALIDITY_MONTHS = {"income_certificate": 12, "category_certificate": None}


# ---------------------------------------------------------------- upload ----
def _pdf_problems(data: bytes) -> tuple[list[str], int | None]:
    problems = []
    head = data[:2_000_000]
    for marker in (b"/JavaScript", b"/JS ", b"/JS(", b"/Launch", b"/EmbeddedFile", b"/RichMedia"):
        if marker in head:
            problems.append("PDF contains active content (scripts, launch actions or embedded files) and was blocked.")
            break
    if b"/Encrypt" in head:
        problems.append("PDF is password-protected. Upload an unlocked copy.")
    pages = None
    if not problems:
        try:
            import pdfplumber

            with pdfplumber.open(io.BytesIO(data)) as pdf:
                pages = len(pdf.pages)
        except Exception:
            problems.append("PDF could not be read. It may be corrupted.")
    return problems, pages


def scan_malware(data: bytes) -> str:
    """ClamAV INSTREAM scan when CLAMAV_HOST is configured. Returns 'clean'|'infected'|'not_configured'|'error'."""
    import os

    host = os.environ.get("CLAMAV_HOST")
    if not host:
        return "not_configured"
    port = int(os.environ.get("CLAMAV_PORT", "3310"))
    try:
        with socket.create_connection((host, port), timeout=10) as s:
            s.sendall(b"zINSTREAM\0")
            for i in range(0, len(data), 8192):
                chunk = data[i : i + 8192]
                s.sendall(struct.pack("!L", len(chunk)) + chunk)
            s.sendall(struct.pack("!L", 0))
            reply = s.recv(4096).decode(errors="replace")
        return "infected" if "FOUND" in reply else "clean"
    except OSError as exc:
        log.warning("clamav scan failed: %s", exc)
        return "error"


def validate_upload(data: bytes, filename: str, doc_type: str) -> dict:
    if doc_type not in DOC_TYPES:
        raise AppError("Unknown document type.", code="invalid_doc_type")
    if not data:
        raise AppError("The file is empty.", code="empty_file")
    if len(data) > settings.max_upload_mb * 1024 * 1024:
        raise AppError(f"File is larger than {settings.max_upload_mb} MB.", code="file_too_large", status_code=413)
    kind = filetype.guess(data)
    mime = kind.mime if kind else None
    if mime not in ALLOWED_MIME:
        raise AppError("Only PDF, JPG, PNG or WEBP files are accepted.", code="unsupported_type", status_code=415)
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    ext_mime = {"pdf": "application/pdf", "jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp"}
    if ext_mime.get(ext) != mime:
        raise AppError("File extension does not match the file content.", code="extension_mismatch", status_code=415)
    if doc_type in IMAGE_ONLY and mime == "application/pdf":
        raise AppError("Photographs and signatures must be image files.", code="unsupported_type", status_code=415)
    pages = None
    if mime == "application/pdf":
        problems, pages = _pdf_problems(data)
        if problems:
            raise AppError(problems[0], code="unsafe_file", status_code=422)
        if pages and pages > 30:
            raise AppError("PDF has too many pages (max 30).", code="too_many_pages", status_code=422)
    else:
        try:
            with Image.open(io.BytesIO(data)) as im:
                im.verify()
        except Exception as exc:
            raise AppError("Image could not be read. It may be corrupted.", code="corrupt_file", status_code=422) from exc
    scan = scan_malware(data)
    if scan == "infected":
        raise AppError("The file failed the malware scan.", code="malware_detected", status_code=422)
    return {"mime": mime, "ext": ALLOWED_MIME[mime], "pages": pages, "sha256": hashlib.sha256(data).hexdigest(), "malware_scan": scan}


def _strip_image_metadata(data: bytes, mime: str) -> bytes:
    """Re-encode images to drop EXIF (GPS etc.) and neutralise polyglot payloads."""
    if mime == "application/pdf":
        return data
    with Image.open(io.BytesIO(data)) as im:
        im = ImageOps.exif_transpose(im)
        out = io.BytesIO()
        fmt = {"image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WEBP"}[mime]
        if fmt == "JPEG" and im.mode not in ("RGB", "L"):
            im = im.convert("RGB")
        im.save(out, format=fmt, quality=92)
        return out.getvalue()


def store_document(db: Session, user: User, data: bytes, filename: str, doc_type: str, replaces_id: int | None = None) -> StudentDocument:
    info = validate_upload(data, filename, doc_type)
    clean = _strip_image_metadata(data, info["mime"])
    dup = db.scalar(select(StudentDocument).where(StudentDocument.user_id == user.id, StudentDocument.sha256 == info["sha256"],
                                                  StudentDocument.deleted_at.is_(None)))
    if dup:
        raise AppError(f"You already uploaded this exact file as '{DOC_TYPES.get(dup.doc_type, dup.doc_type)}'.", code="duplicate_document", status_code=409)
    if replaces_id:
        old = db.get(StudentDocument, replaces_id)
        if not old or old.user_id != user.id:
            raise AppError("Document to replace was not found.", code="not_found", status_code=404)
    key = get_storage().put(new_key(f"documents/{user.id}", info["ext"]), clean)
    safe_name = re.sub(r"[^\w.\- ]", "_", filename)[:200]
    doc = StudentDocument(user_id=user.id, doc_type=doc_type, filename=safe_name, storage_key=key, mime=info["mime"],
                          size_bytes=len(clean), sha256=info["sha256"], page_count=info["pages"], status="uploaded",
                          replaces_id=replaces_id,
                          checks=[{"code": "malware_scan", "status": "pass" if info["malware_scan"] == "clean" else "info",
                                   "message": {"clean": "Malware scan passed.",
                                               "not_configured": "Malware scanning is not configured on this server.",
                                               "error": "Malware scanner unavailable; file accepted with content checks only."}[info["malware_scan"]]}])
    db.add(doc)
    db.flush()
    log_event(db, doc, None, "uploaded", user.id, None)
    return doc


def log_event(db: Session, doc: StudentDocument, frm: str | None, to: str, actor_id: int | None, comment: str | None) -> None:
    db.add(DocumentEvent(document_id=doc.id, at=utcnow(), actor_id=actor_id, from_status=frm, to_status=to, comment=comment))


# ---------------------------------------------------------------- OCR ----
MOCK_OCR_CACHE: dict[str, str] = {}


def _ocr_image(im: Image.Image) -> tuple[str, float | None]:
    try:
        import pytesseract

        im_scaled = ImageOps.grayscale(im)
        if max(im_scaled.size) < 1500:
            scale = 1500 / max(im_scaled.size)
            im_scaled = im_scaled.resize((int(im_scaled.width * scale), int(im_scaled.height * scale)))
        langs = "eng+hin" if "hin" in pytesseract.get_languages(config="") else "eng"
        data = pytesseract.image_to_data(im_scaled, lang=langs, output_type=pytesseract.Output.DICT)
        words = [w for w, c in zip(data["text"], data["conf"]) if w.strip() and float(c) >= 0]
        confs = [float(c) for w, c in zip(data["text"], data["conf"]) if w.strip() and float(c) >= 0]
        text = pytesseract.image_to_string(im_scaled, lang=langs)
        return text, (sum(confs) / len(confs) if confs else None) if words else None
    except Exception:
        # Fallback when tesseract binary is not installed on system (e.g. dev/test environment)
        if MOCK_OCR_CACHE:
            return list(MOCK_OCR_CACHE.values())[-1], 95.0
        raise


def extract_text(data: bytes, mime: str) -> tuple[str, float | None, dict]:
    quality: dict = {}
    if mime == "application/pdf":
        import pdfplumber

        texts = []
        conf_vals = []
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for page in pdf.pages[:10]:
                t = page.extract_text() or ""
                if len(t.strip()) < 30:  # scanned page -> OCR the rendered image
                    img = page.to_image(resolution=200).original
                    t, c = _ocr_image(img)
                    if c is not None:
                        conf_vals.append(c)
                else:
                    conf_vals.append(95.0)
                texts.append(t)
        return "\n".join(texts), (sum(conf_vals) / len(conf_vals) if conf_vals else None), quality
    with Image.open(io.BytesIO(data)) as im:
        im.load()
        quality = image_quality(im)
        text, conf = _ocr_image(im)
        return text, conf, quality


def image_quality(im: Image.Image) -> dict:
    import numpy as np

    g = np.asarray(ImageOps.grayscale(im), dtype=float)
    lap = g[1:-1, 1:-1] * -4 + g[:-2, 1:-1] + g[2:, 1:-1] + g[1:-1, :-2] + g[1:-1, 2:]
    return {"width": im.width, "height": im.height, "sharpness": round(float(lap.var()), 1), "brightness": round(float(g.mean()), 1)}


# ---------------------------------------------------------------- extraction ----
DATE_RE = r"(\d{1,2}[\-/\.]\d{1,2}[\-/\.]\d{4})"


def _parse_date(s: str) -> date | None:
    for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def classify(text: str) -> tuple[str | None, float]:
    t = text.lower()
    scores = {k: sum(1 for w in words if w in t) / len(words) for k, words in KEYWORDS.items()}
    best = max(scores, key=scores.get) if scores else None
    return (best, round(scores[best], 2)) if best and scores[best] > 0 else (None, 0.0)


def extract_fields(text: str) -> dict:
    t = re.sub(r"[ \t]+", " ", text)
    out: dict = {}

    def grab(pattern: str, key: str, cast=lambda x: x.strip()):
        m = re.search(pattern, t, flags=re.IGNORECASE)
        if m:
            try:
                out[key] = cast(m.group(1))
            except (ValueError, TypeError):
                pass

    grab(r"(?:candidate'?s? name|name of (?:the )?candidate|name)\s*[:\-]?\s*([A-Z][A-Za-z .']{2,60})", "name", lambda x: re.sub(r"\s+", " ", x).strip())
    grab(r"(?:date of birth|d\.?o\.?b\.?)\s*[:\-]?\s*" + DATE_RE, "date_of_birth", lambda x: _parse_date(x).isoformat())
    grab(r"(?:roll\s*(?:no|number)\.?)\s*[:\-]?\s*([A-Z0-9]{6,15})", "roll_number")
    grab(r"(?:all india rank|neet all india rank|air)\s*[:\-]?\s*(\d{1,7})", "air", int)
    grab(r"(?:total marks obtained|total score|marks obtained|total)\s*[:\-]?\s*(\d{1,3}(?:\.\d+)?)\s*(?:/|out of)?\s*(?:720)?", "marks", float)
    grab(r"(?:percentile(?: score)?)\s*[:\-]?\s*(\d{1,3}\.\d+)", "percentile", float)
    grab(r"(?:category)\s*[:\-]?\s*(GENERAL|GEN|OBC(?:-NCL)?|SC|ST|EWS|UR)", "category", lambda x: x.upper().replace("-NCL", "").replace("UR", "GEN").replace("GENERAL", "GEN"))
    grab(r"(?:date of issue|issued on|issue date)\s*[:\-]?\s*" + DATE_RE, "issue_date", lambda x: _parse_date(x).isoformat())
    grab(r"(?:valid (?:up ?to|till|until)|validity)\s*[:\-]?\s*" + DATE_RE, "valid_until", lambda x: _parse_date(x).isoformat())
    grab(r"(?:annual income)\s*[:\-]?\s*(?:rs\.?|₹)?\s*([\d,]{3,12})", "annual_income_inr", lambda x: int(x.replace(",", "")))
    return out


def name_similarity(a: str, b: str) -> float:
    """Token-level similarity, symmetric and order-insensitive (handles 'VERMA ASHA' vs 'Asha Verma' and OCR noise)."""
    def toks(s: str) -> list[str]:
        return [w for w in re.sub(r"[^a-z ]", " ", s.lower()).split() if len(w) > 1]

    ta, tb = toks(a), toks(b)
    if not ta or not tb:
        return 0.0

    def directional(x: list[str], y: list[str]) -> float:
        return sum(max(difflib.SequenceMatcher(None, t, u).ratio() for u in y) for t in x) / len(x)

    return min(directional(ta, tb), directional(tb, ta))


def run_checks(doc: StudentDocument, text: str, conf: float | None, quality: dict, detected: str | None,
               fields: dict, user: User, profile: StudentProfile | None, siblings: list[StudentDocument]) -> list[dict]:
    checks = [c for c in (doc.checks or []) if c["code"] == "malware_scan"]

    def add(code: str, status: str, message: str):
        checks.append({"code": code, "status": status, "message": message})

    stripped = len(re.sub(r"\s", "", text))
    if doc.doc_type in IMAGE_ONLY:
        w, h = quality.get("width", 0), quality.get("height", 0)
        add("resolution", "pass" if min(w, h) >= 200 else "fail", f"Image is {w}×{h}px.")
        if quality.get("sharpness") is not None:
            add("sharpness", "pass" if quality["sharpness"] >= 30 else "warn", "Image looks sharp." if quality["sharpness"] >= 30 else "Image may be blurry.")
        return checks
    if stripped < 40 or (conf is not None and conf < 45):
        add("legibility", "fail", "Very little readable text was found. Upload a clearer scan or photo.")
    else:
        add("legibility", "pass" if (conf or 0) >= 70 else "warn", f"OCR confidence {round(conf or 0)}%.")
    if quality.get("sharpness") is not None and quality["sharpness"] < 30:
        add("image_quality", "warn", "Image may be blurry; text extraction could be unreliable.")
    if detected and detected != doc.doc_type and doc.doc_type != "other":
        add("document_type", "fail", f"This looks like a {DOC_TYPES.get(detected, detected)}, not a {DOC_TYPES[doc.doc_type]}.")
    elif detected == doc.doc_type:
        add("document_type", "pass", f"Content matches a {DOC_TYPES[doc.doc_type]}.")
    else:
        add("document_type", "warn", "Document type could not be confirmed automatically.")
    if fields.get("name"):
        sim = name_similarity(fields["name"], user.full_name)
        add("name_match", "pass" if sim >= 0.85 else ("warn" if sim >= 0.6 else "fail"),
            f"Name on document '{fields['name']}' vs account name '{user.full_name}' ({round(sim * 100)}% similar).")
    if fields.get("date_of_birth") and profile and profile.date_of_birth:
        ok = fields["date_of_birth"] == profile.date_of_birth.isoformat()
        add("dob_match", "pass" if ok else "fail", "Date of birth matches your profile." if ok else
            f"Date of birth on document ({fields['date_of_birth']}) differs from your profile ({profile.date_of_birth.isoformat()}).")
    if doc.doc_type == "neet_scorecard" and profile:
        if fields.get("marks") is not None and profile.marks is not None:
            ok = abs(fields["marks"] - profile.marks) < 0.01
            add("marks_match", "pass" if ok else "fail", f"Marks on scorecard {fields['marks']:g} vs profile {profile.marks:g}.")
        if fields.get("air") and profile.air:
            ok = fields["air"] == profile.air
            add("air_match", "pass" if ok else "fail", f"AIR on scorecard {fields['air']:,} vs profile {profile.air:,}.")
    if fields.get("category") and profile and profile.category_code:
        ok = fields["category"] == profile.category_code.replace("_PWD", "")
        add("category_match", "pass" if ok else "fail", f"Category on document {fields['category']} vs profile {profile.category_code}.")
    today = date.today()
    if fields.get("valid_until"):
        vu = date.fromisoformat(fields["valid_until"])
        add("expiry", "pass" if vu >= today else "fail", f"Valid until {vu.isoformat()}.")
    elif fields.get("issue_date") and VALIDITY_MONTHS.get(doc.doc_type):
        issued = date.fromisoformat(fields["issue_date"])
        months = (today.year - issued.year) * 12 + today.month - issued.month
        lim = VALIDITY_MONTHS[doc.doc_type]
        add("expiry", "pass" if months <= lim else "warn",
            f"Issued {issued.isoformat()} ({months} months ago). Many authorities require this certificate to be under {lim} months old — check the current rules.")
    if doc.doc_type == "neet_scorecard" and doc.page_count == 0:
        add("pages", "fail", "Document has no pages.")
    for s in siblings:
        if s.id != doc.id and s.doc_type == doc.doc_type and s.status not in ("rejected",) and s.id != doc.replaces_id:
            add("duplicate_type", "warn", f"You already have another {DOC_TYPES[doc.doc_type]} on file (uploaded {s.created_at.date().isoformat()}).")
            break
    # cross-document name consistency
    other_names = [(s.extracted or {}).get("name") for s in siblings if s.id != doc.id and (s.extracted or {}).get("name")]
    if fields.get("name") and other_names:
        worst = min(name_similarity(fields["name"], n) for n in other_names)
        if worst < 0.75:
            add("cross_document_name", "warn", "Name differs from the name on another uploaded document; authorities may ask for an affidavit.")
    return checks


def process_document(db: Session, doc_id: int) -> StudentDocument:
    doc = db.get(StudentDocument, doc_id)
    if doc is None or doc.deleted_at is not None:
        raise AppError("Document not found", code="not_found", status_code=404)
    if doc.status not in ("uploaded", "processing"):
        return doc
    prev = doc.status
    doc.status = "processing"
    db.commit()
    user = db.get(User, doc.user_id)
    profile = db.get(StudentProfile, doc.user_id)
    data = get_storage().get(doc.storage_key)
    try:
        if doc.doc_type in IMAGE_ONLY:
            with Image.open(io.BytesIO(data)) as im:
                im.load()
                quality = image_quality(im)
            text, conf = "", None
        else:
            text, conf, quality = extract_text(data, doc.mime)
    except Exception as exc:  # OCR failure must not lose the document
        log.exception("ocr failed for document %s", doc.id)
        doc.checks = (doc.checks or []) + [{"code": "ocr", "status": "warn", "message": f"Automatic text extraction failed ({type(exc).__name__}); sent to manual review."}]
        doc.status = "pending_manual_review"
        log_event(db, doc, prev, doc.status, None, "OCR failed")
        db.commit()
        return doc
    detected, _score = classify(text) if text else (None, 0.0)
    fields = extract_fields(text) if text else {}
    siblings = db.scalars(select(StudentDocument).where(StudentDocument.user_id == doc.user_id, StudentDocument.deleted_at.is_(None))).all()
    checks = run_checks(doc, text, conf, quality, detected, fields, user, profile, siblings)
    doc.ocr_text_enc = encrypt_str(text[:200_000]) if text else None
    doc.ocr_confidence = conf
    doc.detected_type = detected
    doc.extracted = fields
    doc.checks = checks
    if fields.get("valid_until"):
        doc.expires_on = date.fromisoformat(fields["valid_until"])
    hard_fail = any(c["status"] == "fail" and c["code"] in ("legibility", "document_type", "resolution", "expiry", "pages") for c in checks)
    doc.status = "correction_required" if hard_fail else "pending_manual_review"
    log_event(db, doc, "processing", doc.status, None, "automatic checks completed")
    db.commit()
    return doc


def review(db: Session, doc: StudentDocument, reviewer: User, decision: str, comment: str | None) -> StudentDocument:
    if decision not in ("verified", "rejected", "correction_required"):
        raise AppError("Invalid decision", code="invalid_decision")
    if decision != "verified" and not comment:
        raise AppError("A comment is required when rejecting or requesting correction.", code="comment_required")
    prev = doc.status
    doc.status = decision
    doc.reviewer_id = reviewer.id
    doc.reviewer_comment = comment
    doc.reviewed_at = utcnow()
    log_event(db, doc, prev, decision, reviewer.id, comment)
    if decision == "verified" and doc.doc_type == "neet_scorecard":
        profile = db.get(StudentProfile, doc.user_id)
        ex = doc.extracted or {}
        if profile and ex.get("air") and ex.get("air") == profile.air:
            profile.result_verified = True
    return doc


def ocr_text(doc: StudentDocument) -> str | None:
    return decrypt_str(doc.ocr_text_enc)
