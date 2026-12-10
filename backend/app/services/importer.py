"""Data import engine: parse → map → validate → detect duplicates → import (upsert) → rollback.

Every imported row keeps provenance (import_job_id, source_document_id) and lands as
verification_status='unverified' + publish_status='draft' unless an authorised user chooses otherwise.
Large files are processed by the background worker in batches with progress updates.
"""
from __future__ import annotations

import csv
import difflib
import io
import json
import re
import zipfile
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import snapshot
from app.core.db import utcnow
from app.core.storage import get_storage, new_key
from app.models import (
    Category,
    College,
    CollegeCourse,
    CounsellingAuthority,
    CounsellingEvent,
    Course,
    Cutoff,
    EligibilityRule,
    Exam,
    ExamYearStat,
    FeeRecord,
    ImportChange,
    ImportJob,
    MarksRankPoint,
    Notice,
    QualifyingCutoff,
    Quota,
    SeatMatrixEntry,
    State,
)

MAX_ERRORS_STORED = 500
MAX_ROWS = 500_000
BATCH = 500


@dataclass
class F:
    name: str
    type: str = "str"  # str|int|float|bool|date|datetime|list|json
    required: bool = False
    aliases: tuple[str, ...] = ()
    choices: tuple[str, ...] | None = None
    ref: str | None = None  # reference kind: state|exam|course|category|quota|authority|college


@dataclass
class Dataset:
    key: str
    model: Any
    label: str
    fields: list[F]
    natural_key: tuple[str, ...]
    description: str = ""
    extra_defaults: dict = field(default_factory=dict)


ROUNDS = ("R1", "R2", "R3", "MOPUP", "STRAY", "FINAL")
INST_TYPES = ("government", "private", "deemed", "central", "aiims", "jipmer", "esic", "afmc", "unverified")
COLLEGE_REF = F("college", required=True, ref="college", aliases=("college_code", "institute", "institute_name", "college_name", "college_id"))

DATASETS: dict[str, Dataset] = {
    "colleges": Dataset("colleges", College, "College master", [
        F("name", required=True, aliases=("college_name", "institute", "institute_name")),
        F("official_code", aliases=("code", "college_code", "institute_code")),
        F("state_code", required=True, ref="state", aliases=("state",)),
        F("district"), F("city"), F("address"), F("pincode", aliases=("pin",)),
        F("institution_type", required=True, choices=INST_TYPES, aliases=("type", "college_type")),
        F("management"), F("university", aliases=("affiliated_university",)),
        F("recognition_status", aliases=("recognition",)), F("accreditation"),
        F("established_year", "int", aliases=("established", "year_of_establishment")),
        F("hospital_name"), F("hospital_beds", "int", aliases=("beds",)),
        F("hostel_available", "bool", aliases=("hostel",)),
        F("bond_years", "float"), F("bond_penalty_inr", "int", aliases=("bond_penalty",)), F("bond_details"),
        F("website"), F("phone"), F("email"), F("facilities", "list"), F("alt_names", "list"),
        F("latitude", "float"), F("longitude", "float"),
    ], natural_key=("official_code",), description="One row per institution. Matched on official_code, else name+state."),
    "college_courses": Dataset("college_courses", CollegeCourse, "College course intake", [
        COLLEGE_REF, F("course_code", required=True, ref="course", aliases=("course",)), F("year", "int", required=True),
        F("intake", "int", aliases=("seats", "annual_intake")), F("recognition"),
    ], natural_key=("college_id", "course_code", "year")),
    "cutoffs": Dataset("cutoffs", Cutoff, "Cutoffs / allotment closing ranks", [
        F("exam_code", ref="exam", aliases=("exam",)), F("year", "int", required=True), COLLEGE_REF,
        F("course_code", required=True, ref="course", aliases=("course",)),
        F("authority_code", required=True, ref="authority", aliases=("authority", "counselling")),
        F("quota_code", required=True, ref="quota", aliases=("quota",)),
        F("category_code", required=True, ref="category", aliases=("category", "allotted_category")),
        F("round", required=True, choices=ROUNDS),
        F("opening_rank", "int", aliases=("opening",)), F("closing_rank", "int", required=True, aliases=("closing", "closing_air", "last_rank")),
        F("closing_marks", "float"), F("seats_allotted", "int"),
    ], natural_key=("year", "college_id", "course_code", "authority_code", "quota_code", "category_code", "round"),
        extra_defaults={"exam_code": "NEET_UG"}),
    "seat_matrix": Dataset("seat_matrix", SeatMatrixEntry, "Seat matrix", [
        F("year", "int", required=True), F("round", required=True, choices=ROUNDS), F("matrix_version", "int"),
        F("effective_date", "date"), COLLEGE_REF, F("course_code", required=True, ref="course", aliases=("course",)),
        F("authority_code", required=True, ref="authority", aliases=("authority",)),
        F("quota_code", required=True, ref="quota", aliases=("quota",)),
        F("category_code", required=True, ref="category", aliases=("category",)),
        F("seats", "int", required=True, aliases=("total_seats", "seat_count")),
        F("change_type", choices=("initial", "added", "withdrawn", "converted", "vacancy", "revised")), F("change_note"),
    ], natural_key=("year", "round", "matrix_version", "college_id", "course_code", "authority_code", "quota_code", "category_code"),
        extra_defaults={"matrix_version": 1, "change_type": "initial"}),
    "fees": Dataset("fees", FeeRecord, "Fees", [
        COLLEGE_REF, F("course_code", required=True, ref="course", aliases=("course",)), F("year", "int", required=True),
        F("quota_code", required=True, ref="quota", aliases=("quota",)),
        F("tuition_per_year", "int", aliases=("tuition", "tuition_fee")), F("hostel_per_year", "int", aliases=("hostel", "hostel_fee")),
        F("admission_fee", "int"), F("security_deposit", "int"), F("misc_per_year", "int", aliases=("misc", "other_fee")), F("notes"),
    ], natural_key=("college_id", "course_code", "year", "quota_code")),
    "marks_rank": Dataset("marks_rank", MarksRankPoint, "Marks vs rank (official results)", [
        F("exam_code", ref="exam", aliases=("exam",)), F("year", "int", required=True), F("marks", "float", required=True, aliases=("score",)),
        F("rank", "int", required=True, aliases=("air", "all_india_rank")), F("category_code", ref="category", aliases=("category",)),
        F("category_rank", "int"), F("percentile", "float"),
        F("origin", choices=("official_result", "allotment_list", "user_reported")),
    ], natural_key=("exam_code", "year", "marks", "rank"), extra_defaults={"exam_code": "NEET_UG", "origin": "official_result"}),
    "exam_stats": Dataset("exam_stats", ExamYearStat, "Exam year statistics", [
        F("exam_code", ref="exam", aliases=("exam",)), F("year", "int", required=True), F("exam_date", "date"),
        F("registered", "int"), F("appeared", "int"), F("qualified", "int"), F("max_marks", "int"), F("topper_marks", "int"), F("notes"),
    ], natural_key=("exam_code", "year"), extra_defaults={"exam_code": "NEET_UG"}),
    "qualifying_cutoffs": Dataset("qualifying_cutoffs", QualifyingCutoff, "Qualifying cut-offs", [
        F("exam_code", ref="exam", aliases=("exam",)), F("year", "int", required=True),
        F("category_code", required=True, ref="category", aliases=("category",)),
        F("percentile", "float"), F("marks_min", "int", aliases=("min_marks",)), F("marks_max", "int", aliases=("max_marks",)),
        F("candidates_qualified", "int"),
    ], natural_key=("exam_code", "year", "category_code"), extra_defaults={"exam_code": "NEET_UG"}),
    "counselling_events": Dataset("counselling_events", CounsellingEvent, "Counselling schedule", [
        F("authority_code", required=True, ref="authority", aliases=("authority",)), F("exam_code", ref="exam"),
        F("year", "int", required=True), F("round"), F("event_type", required=True, choices=(
            "registration", "fee_payment", "choice_filling", "choice_locking", "result", "reporting", "document_verification", "resignation", "other")),
        F("title", required=True), F("starts_at", "datetime"), F("ends_at", "datetime"), F("notes"),
    ], natural_key=("authority_code", "year", "round", "event_type", "title"), extra_defaults={"exam_code": "NEET_UG"}),
    "eligibility_rules": Dataset("eligibility_rules", EligibilityRule, "Eligibility rules", [
        F("exam_code", ref="exam"), F("course_code", ref="course"), F("authority_code", ref="authority"), F("quota_code", ref="quota"),
        F("rule_type", required=True, choices=("qualifying_percentile", "domicile_required", "min_class12_pcb_percent", "min_age",
                                               "category_allowed", "nationality", "custom_note")),
        F("params", "json"), F("effective_year", "int", required=True), F("description", required=True),
    ], natural_key=("exam_code", "course_code", "authority_code", "quota_code", "rule_type", "effective_year"),
        extra_defaults={"exam_code": "NEET_UG", "params": {}}),
    "notices": Dataset("notices", Notice, "Official notices", [
        F("authority_code", ref="authority"), F("title", required=True), F("url"), F("published_on", "date"), F("summary"),
    ], natural_key=("authority_code", "title", "published_on")),
}


def _norm(h: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", str(h).strip().lower()).strip("_")


# ---------------------------------------------------------------- parsing ----
def parse_file(data: bytes, fmt: str) -> tuple[list[str], list[dict]]:
    fmt = fmt.lower()
    if fmt == "csv":
        text = data.decode("utf-8-sig", errors="replace")
        reader = csv.DictReader(io.StringIO(text))
        rows = []
        for i, r in enumerate(reader):
            if i >= MAX_ROWS:
                raise ValueError(f"File exceeds {MAX_ROWS:,} rows; split it into smaller files.")
            rows.append({k: v for k, v in r.items() if k is not None})
        return list(reader.fieldnames or []), rows
    if fmt == "xlsx":
        from openpyxl import load_workbook

        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        ws = wb.worksheets[0]
        it = ws.iter_rows(values_only=True)
        header = [str(h).strip() if h is not None else f"column_{i + 1}" for i, h in enumerate(next(it, []) or [])]
        rows = []
        for i, r in enumerate(it):
            if i >= MAX_ROWS:
                raise ValueError(f"File exceeds {MAX_ROWS:,} rows.")
            if r is None or all(v is None or str(v).strip() == "" for v in r):
                continue
            rows.append({header[j]: r[j] for j in range(min(len(header), len(r)))})
        return header, rows
    if fmt == "json":
        obj = json.loads(data.decode("utf-8"))
        if isinstance(obj, dict):
            obj = obj.get("rows") or obj.get("data") or []
        if not isinstance(obj, list):
            raise ValueError("JSON must be an array of objects or {\"rows\": [...]}")
        header: list[str] = []
        for r in obj[:1000]:
            for k in r:
                if k not in header:
                    header.append(k)
        return header, obj[:MAX_ROWS]
    if fmt == "pdf":
        import pdfplumber

        header, rows = [], []
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            for page in pdf.pages:
                for table in page.extract_tables():
                    if not table:
                        continue
                    first = [(_c or "").strip() for _c in table[0]]
                    start = 0
                    if not header:
                        header = [h or f"column_{i + 1}" for i, h in enumerate(first)]
                        start = 1
                    elif [_norm(x) for x in first] == [_norm(x) for x in header]:
                        start = 1  # repeated header on subsequent pages
                    for r in table[start:]:
                        if r and any((c or "").strip() for c in r):
                            rows.append({header[j]: (r[j] or "").strip() for j in range(min(len(header), len(r)))})
        if not header:
            raise ValueError("No tables could be extracted from this PDF. Scanned PDFs need OCR before import.")
        return header, rows
    if fmt == "zip":
        header, rows = [], []
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            members = [m for m in zf.infolist() if not m.is_dir() and not m.filename.startswith("__MACOSX")]
            if len(members) > 200:
                raise ValueError("ZIP contains too many files (max 200).")
            for m in members:
                if m.file_size > 50 * 1024 * 1024:
                    raise ValueError(f"{m.filename} is too large inside the ZIP.")
                ext = m.filename.rsplit(".", 1)[-1].lower()
                if ext not in ("csv", "xlsx", "json", "pdf"):
                    continue
                h, r = parse_file(zf.read(m), ext)
                for x in h:
                    if x not in header:
                        header.append(x)
                for row in r:
                    row["__file"] = m.filename
                rows.extend(r)
        return header, rows
    raise ValueError(f"Unsupported format: {fmt}")


def suggest_mapping(dataset: Dataset, headers: list[str]) -> dict[str, str | None]:
    normalized = {_norm(h): h for h in headers}
    mapping: dict[str, str | None] = {}
    for f in dataset.fields:
        cands = (f.name, *f.aliases)
        mapping[f.name] = next((normalized[_norm(c)] for c in cands if _norm(c) in normalized), None)
    return mapping


# ---------------------------------------------------------------- conversion ----
TRUE = {"1", "true", "yes", "y", "available", "t"}
FALSE = {"0", "false", "no", "n", "not available", "f"}


def _convert(f: F, raw: Any) -> Any:
    if raw is None or (isinstance(raw, str) and raw.strip() in ("", "-", "NA", "N/A", "na", "n/a", "--")):
        return None
    if f.type == "str":
        v = str(raw).strip()
        return v
    if f.type == "int":
        if isinstance(raw, (int, float)):
            return int(raw)
        s = re.sub(r"[,\s₹]", "", str(raw))
        if not re.fullmatch(r"-?\d+(\.0+)?", s):
            raise ValueError("must be a whole number")
        return int(float(s))
    if f.type == "float":
        if isinstance(raw, (int, float)):
            return float(raw)
        return float(re.sub(r"[,\s₹%]", "", str(raw)))
    if f.type == "bool":
        s = str(raw).strip().lower()
        if s in TRUE:
            return True
        if s in FALSE:
            return False
        raise ValueError("must be yes/no")
    if f.type == "date":
        if isinstance(raw, datetime):
            return raw.date()
        if isinstance(raw, date):
            return raw
        s = str(raw).strip()
        for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d.%m.%Y"):
            try:
                return datetime.strptime(s, fmt).date()
            except ValueError:
                continue
        raise ValueError("must be a date (YYYY-MM-DD or DD-MM-YYYY)")
    if f.type == "datetime":
        if isinstance(raw, datetime):
            return raw
        s = str(raw).strip()
        try:
            return datetime.fromisoformat(s)
        except ValueError:
            for fmt in ("%d-%m-%Y %H:%M", "%d/%m/%Y %H:%M", "%d-%m-%Y", "%d/%m/%Y"):
                try:
                    return datetime.strptime(s, fmt)
                except ValueError:
                    continue
        raise ValueError("must be a date-time (ISO 8601)")
    if f.type == "list":
        if isinstance(raw, list):
            return [str(x).strip() for x in raw if str(x).strip()]
        return [x.strip() for x in re.split(r"[;|]", str(raw)) if x.strip()]
    if f.type == "json":
        if isinstance(raw, (dict, list)):
            return raw
        return json.loads(str(raw))
    return raw


class RefResolver:
    """Resolves human-friendly references (names/codes) to keys, with caching."""

    def __init__(self, db: Session):
        self.db = db
        self.cache: dict[str, dict[str, Any]] = {}

    def _load(self, kind: str) -> dict[str, Any]:
        if kind in self.cache:
            return self.cache[kind]
        m: dict[str, Any] = {}
        if kind == "state":
            for s in self.db.scalars(select(State)):
                m[_norm(s.code)] = s.code
                m[_norm(s.name)] = s.code
        elif kind == "exam":
            for e in self.db.scalars(select(Exam)):
                m[_norm(e.code)] = e.code
                m[_norm(e.name)] = e.code
        elif kind == "course":
            for c in self.db.scalars(select(Course)):
                m[_norm(c.code)] = c.code
                m[_norm(c.name)] = c.code
        elif kind == "category":
            for c in self.db.scalars(select(Category)):
                m[_norm(c.code)] = c.code
                m[_norm(c.name)] = c.code
            m.setdefault("ur", "GEN")
            m.setdefault("open", "GEN")
            m.setdefault("general", "GEN")
        elif kind == "quota":
            for q in self.db.scalars(select(Quota)):
                m[_norm(q.code)] = q.code
                m[_norm(q.name)] = q.code
        elif kind == "authority":
            for a in self.db.scalars(select(CounsellingAuthority)):
                m[_norm(a.code)] = a.code
                m[_norm(a.name)] = a.code
        elif kind == "college":
            names: dict[str, str] = {}
            for cid, code, name, slug, state, alts in self.db.execute(
                select(College.id, College.official_code, College.name, College.slug, College.state_code, College.alt_names)
                .where(College.deleted_at.is_(None))
            ):
                if code:
                    m[_norm(code)] = cid
                m[_norm(slug)] = cid
                m.setdefault(_norm(name), cid)
                m[_norm(f"{name} {state}")] = cid
                for alt in alts or []:  # official spellings vary between authorities' documents
                    m.setdefault(_norm(alt), cid)
                m[str(cid)] = cid
                names.setdefault(_norm(name), name)
            self.college_names = names
        self.cache[kind] = m
        return m

    def resolve(self, kind: str, value: Any) -> Any:
        if value is None:
            return None
        hit = self._load(kind).get(_norm(str(value)))
        if hit is None and kind == "college" and str(value).isdigit():
            hit = self._load(kind).get(str(value))
        if hit is None:
            hint = ""
            if kind == "college":
                close = difflib.get_close_matches(_norm(str(value)), list(getattr(self, "college_names", {})), n=3, cutoff=0.75)
                if close:
                    hint = " — did you mean: " + "; ".join(self.college_names[c] for c in close) + " (add the spelling to the college's alt_names to match automatically)"
            raise ValueError(f"unknown {kind} '{value}'{hint}")
        return hit


def convert_row(dataset: Dataset, mapping: dict, raw: dict, resolver: RefResolver) -> tuple[dict, list[dict]]:
    out: dict[str, Any] = dict(dataset.extra_defaults)
    errors = []
    for f in dataset.fields:
        col = mapping.get(f.name)
        rawv = raw.get(col) if col else None
        try:
            v = _convert(f, rawv)
            if v is not None and f.choices:
                v = str(v).strip().lower() if all(c.islower() for c in f.choices) else str(v).strip().upper()
                if v not in f.choices:
                    raise ValueError(f"must be one of {', '.join(f.choices)}")
            if v is not None and f.ref:
                v = resolver.resolve(f.ref, v)
            if v is None and f.required:
                raise ValueError("is required")
            if v is not None:
                out["college_id" if f.ref == "college" else f.name] = v
        except (ValueError, json.JSONDecodeError) as exc:
            errors.append({"field": f.name, "column": col, "value": None if rawv is None else str(rawv)[:80], "message": f"{f.name} {exc}"})
    # dataset specific sanity checks
    if not errors and dataset.key == "cutoffs":
        o, c = out.get("opening_rank"), out.get("closing_rank")
        if c is not None and c <= 0:
            errors.append({"field": "closing_rank", "message": "closing_rank must be positive"})
        if o and c and o > c:
            errors.append({"field": "opening_rank", "message": "opening_rank cannot be greater than closing_rank"})
    if not errors and dataset.key == "marks_rank" and out.get("rank", 1) <= 0:
        errors.append({"field": "rank", "message": "rank must be positive"})
    if not errors and dataset.key == "colleges":
        out.setdefault("slug", _slugify(out["name"], out.get("state_code")))
    if not errors and dataset.key == "seat_matrix" and out.get("seats", 0) < 0:
        errors.append({"field": "seats", "message": "seats cannot be negative"})
    return out, errors


def _slugify(name: str, state: str | None) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", f"{name} {state or ''}".lower()).strip("-")
    return s[:200]


def _key_of(dataset: Dataset, row: dict) -> tuple:
    if dataset.key == "colleges" and not row.get("official_code"):
        return ("name_state", _norm(row["name"]), row.get("state_code"))
    return tuple(row.get(k) for k in dataset.natural_key)


def _find_existing(db: Session, dataset: Dataset, row: dict):
    m = dataset.model
    if dataset.key == "colleges":
        if row.get("official_code"):
            hit = db.scalar(select(m).where(m.official_code == row["official_code"], m.deleted_at.is_(None)))
            if hit:
                return hit
        return db.scalar(select(m).where(m.slug == row["slug"]))
    conds = [getattr(m, k) == row.get(k) if row.get(k) is not None else getattr(m, k).is_(None) for k in dataset.natural_key]
    return db.scalar(select(m).where(*conds))


# ---------------------------------------------------------------- job steps ----
def create_job(db: Session, *, dataset: str, filename: str, data: bytes, actor_id: int | None, options: dict | None = None) -> ImportJob:
    if dataset not in DATASETS:
        raise ValueError(f"Unknown dataset '{dataset}'")
    fmt = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if fmt == "xls":
        raise ValueError("Legacy .xls is not supported; save the sheet as .xlsx or .csv.")
    if fmt not in ("csv", "xlsx", "json", "pdf", "zip"):
        raise ValueError("Supported formats: CSV, XLSX, JSON, PDF (tables), ZIP")
    key = get_storage().put(new_key("imports", fmt), data)
    headers, rows = parse_file(data, fmt)
    job = ImportJob(dataset=dataset, filename=filename[:300], file_key=key, file_format=fmt, status="uploaded",
                    total_rows=len(rows), created_by_id=actor_id, options=options or {},
                    mapping=suggest_mapping(DATASETS[dataset], headers))
    db.add(job)
    db.flush()
    return job


def preview(db: Session, job: ImportJob, n: int = 20) -> dict:
    data = get_storage().get(job.file_key)
    headers, rows = parse_file(data, job.file_format)
    ds = DATASETS[job.dataset]
    return {
        "headers": headers,
        "rows": [{k: (str(v) if v is not None else None) for k, v in r.items()} for r in rows[:n]],
        "total_rows": len(rows),
        "mapping": job.mapping,
        "fields": [{"name": f.name, "type": f.type, "required": f.required, "choices": f.choices, "ref": f.ref} for f in ds.fields],
    }


def validate(db: Session, job: ImportJob, mapping: dict | None = None) -> ImportJob:
    ds = DATASETS[job.dataset]
    if mapping is not None:
        unknown = set(mapping) - {f.name for f in ds.fields}
        if unknown:
            raise ValueError(f"Unknown target fields in mapping: {', '.join(sorted(unknown))}")
        job.mapping = mapping
    missing = [f.name for f in ds.fields if f.required and not job.mapping.get(f.name)]
    if missing:
        raise ValueError(f"Map all required fields before validating: {', '.join(missing)}")
    headers, rows = parse_file(get_storage().get(job.file_key), job.file_format)
    resolver = RefResolver(db)
    errors, seen = [], {}
    valid = dup = existing = 0
    report_rows = []
    for i, raw in enumerate(rows, start=2):  # row 1 = header
        row, errs = convert_row(ds, job.mapping, raw, resolver)
        if errs:
            for e in errs:
                if len(errors) < MAX_ERRORS_STORED:
                    errors.append({"row": i, **e})
                report_rows.append({"row": i, "field": e.get("field"), "value": e.get("value"), "message": e["message"]})
            continue
        k = _key_of(ds, row)
        if k in seen:
            dup += 1
            msg = f"duplicate of row {seen[k]} in this file"
            if len(errors) < MAX_ERRORS_STORED:
                errors.append({"row": i, "field": "*", "message": msg})
            report_rows.append({"row": i, "field": "*", "value": None, "message": msg})
            continue
        seen[k] = i
        valid += 1
        if _find_existing(db, ds, row) is not None:
            existing += 1
    job.valid_rows, job.invalid_rows, job.duplicate_rows = valid, len(rows) - valid - dup, dup
    job.total_rows = len(rows)
    job.errors = errors
    job.options = {**(job.options or {}), "existing_matches": existing}
    if report_rows:
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=["row", "field", "value", "message"])
        w.writeheader()
        w.writerows(report_rows)
        job.error_report_key = get_storage().put(new_key("import-errors", "csv"), buf.getvalue().encode())
    job.status = "validated"
    return job


def run_import(db: Session, job: ImportJob, *, progress: Callable[[int], None] | None = None) -> ImportJob:
    """Insert/update valid rows. Idempotent per natural key; safe to resume after a crash."""
    if job.status not in ("validated", "importing"):
        raise ValueError("Job must be validated before import")
    ds = DATASETS[job.dataset]
    opts = job.options or {}
    update_existing = bool(opts.get("update_existing", True))
    src_doc = opts.get("source_document_id")
    publish = opts.get("publish_status", "draft")
    if publish not in ("draft", "review", "published"):
        publish = "draft"
    job.status = "importing"
    db.commit()
    headers, rows = parse_file(get_storage().get(job.file_key), job.file_format)
    resolver = RefResolver(db)
    seen = set()
    inserted = updated = 0
    for i, raw in enumerate(rows):
        row, errs = convert_row(ds, job.mapping, raw, resolver)
        if errs:
            continue
        k = _key_of(ds, row)
        if k in seen:
            continue
        seen.add(k)
        prov = {"import_job_id": job.id, "verification_status": "unverified", "publish_status": publish}
        if src_doc:
            prov["source_document_id"] = src_doc
        obj = _find_existing(db, ds, row)
        if obj is None:
            obj = ds.model(**row, **prov)
            db.add(obj)
            db.flush()
            db.add(ImportChange(job_id=job.id, entity=ds.key, entity_id=obj.id, action="insert", before=None))
            inserted += 1
            if ds.key == "colleges":
                resolver.cache.pop("college", None)
        elif update_existing:
            if getattr(obj, "import_job_id", None) == job.id:
                continue  # already processed in a previous (crashed) attempt
            before = snapshot(obj)
            changed = False
            for kf, v in row.items():
                if ds.key == "colleges" and kf == "alt_names":
                    # several sources spell one college differently: keep every spelling seen so far
                    v = sorted(set(obj.alt_names or []) | set(v or []))
                if ds.key == "colleges" and kf == "institution_type" and v == "unverified":
                    continue  # never downgrade a type another source established
                if kf != "slug" and getattr(obj, kf, None) != v:
                    setattr(obj, kf, v)
                    changed = True
            if changed:
                for kf, v in prov.items():
                    setattr(obj, kf, v)
                obj.version = (obj.version or 1) + 1
                db.add(ImportChange(job_id=job.id, entity=ds.key, entity_id=obj.id, action="update", before=before))
                updated += 1
        if (i + 1) % BATCH == 0:
            job.processed_rows = i + 1
            job.inserted_rows, job.updated_rows = inserted, updated
            db.commit()
            if progress:
                progress(int(100 * (i + 1) / max(1, len(rows))))
    job.processed_rows = len(rows)
    job.inserted_rows, job.updated_rows = inserted, updated
    job.status = "completed"
    job.finished_at = utcnow()
    db.commit()
    return job


def rollback(db: Session, job: ImportJob) -> dict:
    if job.status != "completed":
        raise ValueError("Only completed imports can be rolled back")
    ds = DATASETS[job.dataset]
    changes = db.scalars(select(ImportChange).where(ImportChange.job_id == job.id).order_by(ImportChange.id.desc())).all()
    deleted = restored = skipped = 0
    for ch in changes:
        obj = db.get(ds.model, ch.entity_id)
        if obj is None:
            skipped += 1
            continue
        if ch.action == "insert":
            if getattr(obj, "import_job_id", None) != job.id:
                skipped += 1  # changed by a later import; leave it and report
                continue
            db.delete(obj)
            deleted += 1
        else:
            for k, v in (ch.before or {}).items():
                if k in ("id", "created_at", "updated_at"):
                    continue
                col = ds.model.__table__.columns.get(k)
                if col is None:
                    continue
                try:
                    pytype = col.type.python_type
                except NotImplementedError:
                    pytype = None
                if isinstance(v, str) and pytype in (date, datetime):
                    v = pytype.fromisoformat(v)
                setattr(obj, k, v)
            restored += 1
    job.status = "rolled_back"
    job.rolled_back_at = utcnow()
    db.flush()
    return {"deleted": deleted, "restored": restored, "skipped": skipped}


def template_csv(dataset: str) -> str:
    ds = DATASETS[dataset]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([f.name for f in ds.fields])
    return buf.getvalue()
