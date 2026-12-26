"""Reference data and verified admission-intelligence data (colleges, cutoffs, seats, fees, rules).

Every factual admission record carries provenance: `source_document_id`, `verification_status`
and `publish_status`. Only rows with publish_status='published' are visible to students.
"""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, SoftDeleteMixin, TimestampMixin

VERIFICATION = ("unverified", "verified", "conflict", "rejected")
PUBLISH = ("draft", "review", "published", "unpublished", "archived")


class ProvenanceMixin:
    source_document_id: Mapped[int | None] = mapped_column(ForeignKey("source_documents.id", ondelete="SET NULL"))
    verification_status: Mapped[str] = mapped_column(String(20), default="unverified", index=True)
    publish_status: Mapped[str] = mapped_column(String(20), default="draft", index=True)
    verified_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    import_job_id: Mapped[int | None] = mapped_column(ForeignKey("import_jobs.id", ondelete="SET NULL"), index=True)
    version: Mapped[int] = mapped_column(Integer, default=1)


# ---------------------------------------------------------------- reference ----
class State(Base):
    __tablename__ = "states"
    code: Mapped[str] = mapped_column(String(4), primary_key=True)
    name: Mapped[str] = mapped_column(String(80), unique=True)
    kind: Mapped[str] = mapped_column(String(10), default="state")  # state|ut
    gst_code: Mapped[str | None] = mapped_column(String(2))
    slug: Mapped[str] = mapped_column(String(80), unique=True)


class Exam(Base, TimestampMixin):
    __tablename__ = "exams"
    code: Mapped[str] = mapped_column(String(30), primary_key=True)  # NEET_UG, NEET_PG, INI_CET, JEE_MAIN...
    name: Mapped[str] = mapped_column(String(150))
    stream: Mapped[str] = mapped_column(String(30))  # medical|dental|ayush|nursing|engineering|management
    conducting_body: Mapped[str | None] = mapped_column(String(150))
    max_marks: Mapped[int | None] = mapped_column(Integer)
    rank_basis: Mapped[str] = mapped_column(String(20), default="marks")  # marks|percentile|score
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    config: Mapped[dict] = mapped_column(JSONB, default=dict)  # exam-specific rules (marking scheme, etc.)


class Course(Base, TimestampMixin):
    __tablename__ = "courses"
    code: Mapped[str] = mapped_column(String(30), primary_key=True)  # MBBS, BDS, BAMS, BHMS, BUMS, BSMS, BSC_NURSING, MD...
    name: Mapped[str] = mapped_column(String(150))
    level: Mapped[str] = mapped_column(String(10), default="UG")
    stream: Mapped[str] = mapped_column(String(30))
    exam_code: Mapped[str | None] = mapped_column(ForeignKey("exams.code"))
    duration_years: Mapped[float | None] = mapped_column(Float)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)


class Category(Base):
    __tablename__ = "categories"
    code: Mapped[str] = mapped_column(String(20), primary_key=True)  # GEN, OBC, SC, ST, EWS, GEN_PWD...
    name: Mapped[str] = mapped_column(String(80))
    base_category: Mapped[str] = mapped_column(String(10))  # GEN|OBC|SC|ST|EWS
    is_pwd: Mapped[bool] = mapped_column(Boolean, default=False)


class Quota(Base):
    __tablename__ = "quotas"
    code: Mapped[str] = mapped_column(String(20), primary_key=True)  # AIQ, SQ, DEEMED, CENTRAL, AIIMS, MGMT, NRI, IP...
    name: Mapped[str] = mapped_column(String(120))
    requires_domicile: Mapped[bool] = mapped_column(Boolean, default=False)
    description: Mapped[str | None] = mapped_column(Text)


class CounsellingAuthority(Base, TimestampMixin):
    __tablename__ = "counselling_authorities"
    code: Mapped[str] = mapped_column(String(30), primary_key=True)  # MCC, MH_CET_CELL, ...
    name: Mapped[str] = mapped_column(String(200))
    level: Mapped[str] = mapped_column(String(10))  # central|state
    state_code: Mapped[str | None] = mapped_column(ForeignKey("states.code"))
    website: Mapped[str | None] = mapped_column(String(300))
    exams: Mapped[list[str]] = mapped_column(ARRAY(String(30)), default=list)


# ---------------------------------------------------------------- provenance ----
class DataSource(Base, TimestampMixin):
    """Registry of official sources (MCC, NTA, NMC, state authorities, college sites)."""

    __tablename__ = "data_sources"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    authority_code: Mapped[str | None] = mapped_column(String(30))
    url: Mapped[str | None] = mapped_column(String(500))
    source_type: Mapped[str] = mapped_column(String(20), default="web_page")  # web_page|pdf|excel|csv|api
    reliability: Mapped[str] = mapped_column(String(10), default="official")  # official|secondary
    monitor_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    monitor_interval_hours: Mapped[int] = mapped_column(Integer, default=24)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    last_content_hash: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(20), default="not_collected")  # not_collected|ok|error|blocked
    notes: Mapped[str | None] = mapped_column(Text)


class SourceDocument(Base, TimestampMixin):
    """An archived copy of an official document (immutable; identified by sha256)."""

    __tablename__ = "source_documents"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    source_id: Mapped[int | None] = mapped_column(ForeignKey("data_sources.id", ondelete="SET NULL"), index=True)
    title: Mapped[str] = mapped_column(String(300))
    url: Mapped[str | None] = mapped_column(String(800))
    storage_key: Mapped[str | None] = mapped_column(String(300))
    sha256: Mapped[str | None] = mapped_column(String(64), index=True)
    mime: Mapped[str | None] = mapped_column(String(100))
    data_year: Mapped[int | None] = mapped_column(Integer, index=True)
    publication_date: Mapped[date | None] = mapped_column(Date)
    fetched_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    doc_kind: Mapped[str] = mapped_column(String(30), default="notice")  # notice|seat_matrix|allotment|result|fee|rule
    supersedes_id: Mapped[int | None] = mapped_column(ForeignKey("source_documents.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(20), default="active")  # active|superseded
    extracted_text: Mapped[str | None] = mapped_column(Text)


class RecordVersion(Base):
    """Append-only version history for every versioned entity (before/after snapshot + diff)."""

    __tablename__ = "record_versions"
    __table_args__ = (Index("ix_record_versions_entity", "entity", "entity_id"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    entity: Mapped[str] = mapped_column(String(60))
    entity_id: Mapped[str] = mapped_column(String(64))
    version: Mapped[int] = mapped_column(Integer)
    action: Mapped[str] = mapped_column(String(20))  # create|update|archive|restore|delete|publish|unpublish|rollback
    snapshot: Mapped[dict | None] = mapped_column(JSONB)
    diff: Mapped[dict | None] = mapped_column(JSONB)
    reason: Mapped[str | None] = mapped_column(Text)
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


# ---------------------------------------------------------------- colleges ----
class College(Base, TimestampMixin, SoftDeleteMixin, ProvenanceMixin):
    __tablename__ = "colleges"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    slug: Mapped[str] = mapped_column(String(220), unique=True)
    name: Mapped[str] = mapped_column(String(300), index=True)
    alt_names: Mapped[list[str]] = mapped_column(ARRAY(String(300)), default=list)
    official_code: Mapped[str | None] = mapped_column(String(40), index=True)
    state_code: Mapped[str] = mapped_column(ForeignKey("states.code"), index=True)
    district: Mapped[str | None] = mapped_column(String(100))
    city: Mapped[str | None] = mapped_column(String(100), index=True)
    address: Mapped[str | None] = mapped_column(Text)
    pincode: Mapped[str | None] = mapped_column(String(10))
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)
    institution_type: Mapped[str] = mapped_column(String(30), index=True)  # government|private|deemed|central|aiims|jipmer|esic|afmc
    management: Mapped[str | None] = mapped_column(String(60))
    university: Mapped[str | None] = mapped_column(String(300))
    recognition_status: Mapped[str | None] = mapped_column(String(60))
    accreditation: Mapped[str | None] = mapped_column(String(120))
    established_year: Mapped[int | None] = mapped_column(Integer)
    hospital_name: Mapped[str | None] = mapped_column(String(300))
    hospital_beds: Mapped[int | None] = mapped_column(Integer)
    facilities: Mapped[list[str]] = mapped_column(ARRAY(String(80)), default=list)
    hostel_available: Mapped[bool | None] = mapped_column(Boolean)
    bond_years: Mapped[float | None] = mapped_column(Float)
    bond_penalty_inr: Mapped[int | None] = mapped_column(BigInteger)
    bond_details: Mapped[str | None] = mapped_column(Text)
    website: Mapped[str | None] = mapped_column(String(300))
    phone: Mapped[str | None] = mapped_column(String(60))
    email: Mapped[str | None] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), default="active")  # active|closed|merged|renamed
    merged_into_id: Mapped[int | None] = mapped_column(ForeignKey("colleges.id", ondelete="SET NULL"))
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    is_sponsored: Mapped[bool] = mapped_column(Boolean, default=False)  # sponsored listings are labelled, never ranked higher
    description: Mapped[str | None] = mapped_column(Text)

    courses: Mapped[list[CollegeCourse]] = relationship(back_populates="college", lazy="selectin")


class CollegeCourse(Base, TimestampMixin, ProvenanceMixin):
    """Year-specific intake for a course at a college (keeps history when intake changes)."""

    __tablename__ = "college_courses"
    __table_args__ = (UniqueConstraint("college_id", "course_code", "year"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    college_id: Mapped[int] = mapped_column(ForeignKey("colleges.id", ondelete="CASCADE"), index=True)
    course_code: Mapped[str] = mapped_column(ForeignKey("courses.code"))
    year: Mapped[int] = mapped_column(Integer)
    intake: Mapped[int | None] = mapped_column(Integer)
    recognition: Mapped[str | None] = mapped_column(String(80))

    college: Mapped[College] = relationship(back_populates="courses")


# ---------------------------------------------------------------- exam data ----
class ExamYearStat(Base, TimestampMixin, ProvenanceMixin):
    __tablename__ = "exam_year_stats"
    __table_args__ = (UniqueConstraint("exam_code", "year"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    exam_code: Mapped[str] = mapped_column(ForeignKey("exams.code"))
    year: Mapped[int] = mapped_column(Integer, index=True)
    exam_date: Mapped[date | None] = mapped_column(Date)
    registered: Mapped[int | None] = mapped_column(Integer)
    appeared: Mapped[int | None] = mapped_column(Integer)
    qualified: Mapped[int | None] = mapped_column(Integer)
    max_marks: Mapped[int | None] = mapped_column(Integer)
    topper_marks: Mapped[int | None] = mapped_column(Integer)
    notes: Mapped[str | None] = mapped_column(Text)


class QualifyingCutoff(Base, TimestampMixin, ProvenanceMixin):
    __tablename__ = "qualifying_cutoffs"
    __table_args__ = (UniqueConstraint("exam_code", "year", "category_code"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    exam_code: Mapped[str] = mapped_column(ForeignKey("exams.code"))
    year: Mapped[int] = mapped_column(Integer)
    category_code: Mapped[str] = mapped_column(ForeignKey("categories.code"))
    percentile: Mapped[float | None] = mapped_column(Float)
    marks_min: Mapped[int | None] = mapped_column(Integer)
    marks_max: Mapped[int | None] = mapped_column(Integer)
    candidates_qualified: Mapped[int | None] = mapped_column(Integer)


class MarksRankPoint(Base, TimestampMixin, ProvenanceMixin):
    """Official/observed (marks -> AIR) pair used to fit the rank model. Never synthesised."""

    __tablename__ = "marks_rank_points"
    __table_args__ = (Index("ix_mrp_exam_year", "exam_code", "year"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    exam_code: Mapped[str] = mapped_column(ForeignKey("exams.code"))
    year: Mapped[int] = mapped_column(Integer)
    marks: Mapped[float] = mapped_column(Float)
    rank: Mapped[int] = mapped_column(Integer)
    category_code: Mapped[str | None] = mapped_column(ForeignKey("categories.code"))
    category_rank: Mapped[int | None] = mapped_column(Integer)
    percentile: Mapped[float | None] = mapped_column(Float)
    origin: Mapped[str] = mapped_column(String(30), default="official_result")  # official_result|allotment_list|user_reported


class Cutoff(Base, TimestampMixin, SoftDeleteMixin, ProvenanceMixin):
    __tablename__ = "cutoffs"
    __table_args__ = (
        UniqueConstraint("year", "college_id", "course_code", "authority_code", "quota_code", "category_code", "round"),
        Index("ix_cutoffs_lookup", "course_code", "year", "quota_code", "category_code"),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    exam_code: Mapped[str] = mapped_column(ForeignKey("exams.code"), default="NEET_UG")
    year: Mapped[int] = mapped_column(Integer, index=True)
    college_id: Mapped[int] = mapped_column(ForeignKey("colleges.id", ondelete="CASCADE"), index=True)
    course_code: Mapped[str] = mapped_column(ForeignKey("courses.code"))
    authority_code: Mapped[str] = mapped_column(ForeignKey("counselling_authorities.code"))
    quota_code: Mapped[str] = mapped_column(ForeignKey("quotas.code"))
    category_code: Mapped[str] = mapped_column(ForeignKey("categories.code"))
    round: Mapped[str] = mapped_column(String(20))  # R1|R2|R3|MOPUP|STRAY|FINAL
    opening_rank: Mapped[int | None] = mapped_column(Integer)
    closing_rank: Mapped[int | None] = mapped_column(Integer)
    closing_marks: Mapped[float | None] = mapped_column(Float)
    seats_allotted: Mapped[int | None] = mapped_column(Integer)

    college: Mapped[College] = relationship(lazy="joined")


class SeatMatrixEntry(Base, TimestampMixin, ProvenanceMixin):
    """Seat counts per (year, round, matrix_version). New official versions are new rows."""

    __tablename__ = "seat_matrix"
    __table_args__ = (
        UniqueConstraint(
            "year", "round", "matrix_version", "college_id", "course_code", "authority_code", "quota_code", "category_code"
        ),
    )
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    year: Mapped[int] = mapped_column(Integer, index=True)
    round: Mapped[str] = mapped_column(String(20))
    matrix_version: Mapped[int] = mapped_column(Integer, default=1)
    effective_date: Mapped[date | None] = mapped_column(Date)
    college_id: Mapped[int] = mapped_column(ForeignKey("colleges.id", ondelete="CASCADE"), index=True)
    course_code: Mapped[str] = mapped_column(ForeignKey("courses.code"))
    authority_code: Mapped[str] = mapped_column(ForeignKey("counselling_authorities.code"))
    quota_code: Mapped[str] = mapped_column(ForeignKey("quotas.code"))
    category_code: Mapped[str] = mapped_column(ForeignKey("categories.code"))
    seats: Mapped[int] = mapped_column(Integer)
    change_type: Mapped[str] = mapped_column(String(20), default="initial")  # initial|added|withdrawn|converted|vacancy|revised
    change_note: Mapped[str | None] = mapped_column(Text)

    college: Mapped[College] = relationship(lazy="joined")


class FeeRecord(Base, TimestampMixin, SoftDeleteMixin, ProvenanceMixin):
    """Year-specific fee schedule. Never shown as current unless year matches the current cycle."""

    __tablename__ = "fee_records"
    __table_args__ = (UniqueConstraint("college_id", "course_code", "year", "quota_code"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    college_id: Mapped[int] = mapped_column(ForeignKey("colleges.id", ondelete="CASCADE"), index=True)
    course_code: Mapped[str] = mapped_column(ForeignKey("courses.code"))
    year: Mapped[int] = mapped_column(Integer, index=True)
    quota_code: Mapped[str] = mapped_column(ForeignKey("quotas.code"))
    tuition_per_year: Mapped[int | None] = mapped_column(BigInteger)
    hostel_per_year: Mapped[int | None] = mapped_column(BigInteger)
    admission_fee: Mapped[int | None] = mapped_column(BigInteger)
    security_deposit: Mapped[int | None] = mapped_column(BigInteger)
    misc_per_year: Mapped[int | None] = mapped_column(BigInteger)
    other_charges: Mapped[dict] = mapped_column(JSONB, default=dict)
    currency: Mapped[str] = mapped_column(String(3), default="INR")
    notes: Mapped[str | None] = mapped_column(Text)


class EligibilityRule(Base, TimestampMixin, SoftDeleteMixin, ProvenanceMixin):
    """Configurable rule evaluated by the eligibility engine.

    rule_type examples and params:
      qualifying_percentile     {}                         -> uses qualifying_cutoffs table
      domicile_required         {"state_code": "MH"}
      min_class12_pcb_percent   {"GEN": 50, "OBC": 40, "SC": 40, "ST": 40, "GEN_PWD": 45}
      min_age                   {"years": 17, "as_of": "12-31"}
      category_allowed          {"categories": ["GEN","OBC"]}
      nationality               {"allowed": ["indian","oci"]}
      college_type_quota_rule   {"state_code": "MP", "institution_type": "private", "quota_code": "SQ", "allow_non_domicile": false, "open_from_round": "MOPUP", "no_aiq": true}
      round_domicile_rule       {"state_code": "MP", "round_access": {"R1": "domicile_only", "R2": "domicile_only", "MOPUP": "open_private_leftover"}}
      nri_sponsorship           {"state_code": "MP", "quota_code": "NRI", "requires_foreign_sponsor": true, "open_to_non_domicile": true}
      custom_note               {"text": "..."}            -> informational only
    """

    __tablename__ = "eligibility_rules"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    exam_code: Mapped[str] = mapped_column(ForeignKey("exams.code"))
    course_code: Mapped[str | None] = mapped_column(ForeignKey("courses.code"))
    authority_code: Mapped[str | None] = mapped_column(ForeignKey("counselling_authorities.code"))
    quota_code: Mapped[str | None] = mapped_column(ForeignKey("quotas.code"))
    rule_type: Mapped[str] = mapped_column(String(40))
    params: Mapped[dict] = mapped_column(JSONB, default=dict)
    effective_year: Mapped[int] = mapped_column(Integer)
    description: Mapped[str] = mapped_column(Text)


class StateRuleBook(Base, TimestampMixin, SoftDeleteMixin, ProvenanceMixin):
    """Single-page counselling rule book per (state, exam, course, year).

    Captures quota percentages, domicile policy (closed/open/round-conditional), private-college
    rules (no 15% AIQ), NRI sponsorship rules, and round-wise access before document checklists.
    """

    __tablename__ = "state_rule_books"
    __table_args__ = (UniqueConstraint("state_code", "exam_code", "course_code", "effective_year"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    state_code: Mapped[str] = mapped_column(ForeignKey("states.code"), index=True)
    exam_code: Mapped[str] = mapped_column(ForeignKey("exams.code"), default="NEET_UG")
    course_code: Mapped[str] = mapped_column(ForeignKey("courses.code"), default="MBBS")
    effective_year: Mapped[int] = mapped_column(Integer, index=True)
    authority_code: Mapped[str | None] = mapped_column(ForeignKey("counselling_authorities.code"))
    state_policy: Mapped[str] = mapped_column(String(30), default="closed_state")  # closed_state|open_state|round_conditional
    aiq_percent: Mapped[int] = mapped_column(Integer, default=15)
    state_quota_percent: Mapped[int] = mapped_column(Integer, default=85)
    private_aiq_applicable: Mapped[bool] = mapped_column(Boolean, default=False)
    nri_quota_percent: Mapped[int] = mapped_column(Integer, default=15)
    summary: Mapped[str] = mapped_column(Text)
    rules_payload: Mapped[dict] = mapped_column(JSONB, default=dict)


class CounsellingEvent(Base, TimestampMixin, SoftDeleteMixin, ProvenanceMixin):
    """Official schedule entry. Alerts are sent only for verified + published events."""

    __tablename__ = "counselling_events"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    authority_code: Mapped[str] = mapped_column(ForeignKey("counselling_authorities.code"), index=True)
    exam_code: Mapped[str] = mapped_column(ForeignKey("exams.code"), default="NEET_UG")
    year: Mapped[int] = mapped_column(Integer, index=True)
    round: Mapped[str | None] = mapped_column(String(20))
    event_type: Mapped[str] = mapped_column(String(40))  # registration|fee_payment|choice_filling|choice_locking|result|reporting|document_verification|resignation
    title: Mapped[str] = mapped_column(String(300))
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    superseded_by_id: Mapped[int | None] = mapped_column(ForeignKey("counselling_events.id", ondelete="SET NULL"))
    notes: Mapped[str | None] = mapped_column(Text)


class Notice(Base, TimestampMixin, SoftDeleteMixin, ProvenanceMixin):
    __tablename__ = "notices"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    authority_code: Mapped[str | None] = mapped_column(ForeignKey("counselling_authorities.code"))
    title: Mapped[str] = mapped_column(String(400))
    url: Mapped[str | None] = mapped_column(String(800))
    published_on: Mapped[date | None] = mapped_column(Date, index=True)
    summary: Mapped[str | None] = mapped_column(Text)
    superseded_by_id: Mapped[int | None] = mapped_column(ForeignKey("notices.id", ondelete="SET NULL"))


class ImportJob(Base, TimestampMixin):
    __tablename__ = "import_jobs"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    dataset: Mapped[str] = mapped_column(String(40))  # colleges|cutoffs|seat_matrix|fees|marks_rank|exam_stats|...
    filename: Mapped[str] = mapped_column(String(300))
    file_key: Mapped[str] = mapped_column(String(300))
    file_format: Mapped[str] = mapped_column(String(10))  # csv|xlsx|json|pdf|zip
    status: Mapped[str] = mapped_column(String(20), default="uploaded")  # uploaded|previewed|validating|validated|importing|completed|failed|rolled_back
    mapping: Mapped[dict] = mapped_column(JSONB, default=dict)
    options: Mapped[dict] = mapped_column(JSONB, default=dict)  # {"update_existing": true, "source_document_id": 1, "publish": false}
    total_rows: Mapped[int] = mapped_column(Integer, default=0)
    valid_rows: Mapped[int] = mapped_column(Integer, default=0)
    invalid_rows: Mapped[int] = mapped_column(Integer, default=0)
    duplicate_rows: Mapped[int] = mapped_column(Integer, default=0)
    inserted_rows: Mapped[int] = mapped_column(Integer, default=0)
    updated_rows: Mapped[int] = mapped_column(Integer, default=0)
    processed_rows: Mapped[int] = mapped_column(Integer, default=0)
    errors: Mapped[list] = mapped_column(JSONB, default=list)  # [{row, field, message}] (capped)
    error_report_key: Mapped[str | None] = mapped_column(String(300))
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    approved_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    rolled_back_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class ImportChange(Base):
    """Per-row change made by an import (enables exact rollback)."""

    __tablename__ = "import_changes"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("import_jobs.id", ondelete="CASCADE"), index=True)
    entity: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[int] = mapped_column(BigInteger)
    action: Mapped[str] = mapped_column(String(10))  # insert|update
    before: Mapped[dict | None] = mapped_column(JSONB)
