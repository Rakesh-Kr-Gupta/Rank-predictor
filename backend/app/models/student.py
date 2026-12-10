"""Student profile, saved colleges, predictions, choice lists, counselling tracker, documents."""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import BigInteger, Boolean, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.db import Base, SoftDeleteMixin, TimestampMixin


class StudentProfile(Base, TimestampMixin):
    __tablename__ = "student_profiles"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    date_of_birth: Mapped[date | None] = mapped_column(Date)
    gender: Mapped[str | None] = mapped_column(String(20))
    nationality: Mapped[str] = mapped_column(String(20), default="indian")
    domicile_state: Mapped[str | None] = mapped_column(ForeignKey("states.code"))
    category_code: Mapped[str | None] = mapped_column(ForeignKey("categories.code"))
    state_category_code: Mapped[str | None] = mapped_column(ForeignKey("categories.code"))
    is_pwd: Mapped[bool] = mapped_column(Boolean, default=False)
    board: Mapped[str | None] = mapped_column(String(60))
    class12_year: Mapped[int | None] = mapped_column(Integer)
    class12_pcb_percent: Mapped[float | None] = mapped_column(Float)
    class12_overall_percent: Mapped[float | None] = mapped_column(Float)
    target_exam: Mapped[str] = mapped_column(ForeignKey("exams.code"), default="NEET_UG")
    exam_year: Mapped[int | None] = mapped_column(Integer)
    exam_roll_no: Mapped[str | None] = mapped_column(String(30))
    marks: Mapped[float | None] = mapped_column(Float)
    air: Mapped[int | None] = mapped_column(Integer)
    category_rank: Mapped[int | None] = mapped_column(Integer)
    percentile: Mapped[float | None] = mapped_column(Float)
    result_verified: Mapped[bool] = mapped_column(Boolean, default=False)  # set only from verified scorecard review
    preferred_courses: Mapped[list[str]] = mapped_column(ARRAY(String(30)), default=list)
    preferred_states: Mapped[list[str]] = mapped_column(ARRAY(String(4)), default=list)
    institution_preference: Mapped[str] = mapped_column(String(20), default="any")  # government|private|any
    budget_per_year_inr: Mapped[int | None] = mapped_column(BigInteger)
    goals: Mapped[str | None] = mapped_column(Text)
    guardian_name: Mapped[str | None] = mapped_column(String(150))
    guardian_phone: Mapped[str | None] = mapped_column(String(20))
    profile_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SavedCollege(Base, TimestampMixin):
    __tablename__ = "saved_colleges"
    __table_args__ = (UniqueConstraint("user_id", "college_id"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    college_id: Mapped[int] = mapped_column(ForeignKey("colleges.id", ondelete="CASCADE"))
    note: Mapped[str | None] = mapped_column(Text)


class RankPrediction(Base, TimestampMixin):
    __tablename__ = "rank_predictions"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    exam_code: Mapped[str] = mapped_column(String(30))
    target_year: Mapped[int] = mapped_column(Integer)
    marks: Mapped[float] = mapped_column(Float)
    category_code: Mapped[str | None] = mapped_column(String(20))
    result: Mapped[dict] = mapped_column(JSONB)
    model_version: Mapped[str] = mapped_column(String(40))
    dataset_version: Mapped[str] = mapped_column(String(64))


class ModelVersion(Base, TimestampMixin):
    __tablename__ = "model_versions"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(String(60))
    version: Mapped[str] = mapped_column(String(40))
    exam_code: Mapped[str] = mapped_column(String(30))
    dataset_version: Mapped[str] = mapped_column(String(64))
    metrics: Mapped[dict] = mapped_column(JSONB, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="active")  # active|retired


class ChoiceList(Base, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "choice_lists"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    authority_code: Mapped[str] = mapped_column(ForeignKey("counselling_authorities.code"))
    course_code: Mapped[str] = mapped_column(ForeignKey("courses.code"), default="MBBS")
    year: Mapped[int] = mapped_column(Integer)
    round: Mapped[str] = mapped_column(String(20), default="R1")
    strategy: Mapped[str] = mapped_column(String(30), default="custom")
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft|reviewed|confirmed (confirmation is the student's own, never an official submission)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    validation: Mapped[dict] = mapped_column(JSONB, default=dict)
    reviewed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reviewer_note: Mapped[str | None] = mapped_column(Text)

    items: Mapped[list[ChoiceItem]] = relationship(
        back_populates="choice_list", order_by="ChoiceItem.position", cascade="all, delete-orphan", lazy="selectin"
    )


class ChoiceItem(Base):
    __tablename__ = "choice_items"
    __table_args__ = (UniqueConstraint("list_id", "college_id", "quota_code"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    list_id: Mapped[int] = mapped_column(ForeignKey("choice_lists.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer)
    college_id: Mapped[int] = mapped_column(ForeignKey("colleges.id", ondelete="CASCADE"))
    quota_code: Mapped[str] = mapped_column(ForeignKey("quotas.code"))
    classification: Mapped[str | None] = mapped_column(String(30))
    reason: Mapped[dict] = mapped_column(JSONB, default=dict)

    choice_list: Mapped[ChoiceList] = relationship(back_populates="items")


class CounsellingCase(Base, TimestampMixin):
    """Student's tracker for one counselling process (e.g. MCC NEET UG 2026)."""

    __tablename__ = "counselling_cases"
    __table_args__ = (UniqueConstraint("user_id", "authority_code", "year", "course_code"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    authority_code: Mapped[str] = mapped_column(ForeignKey("counselling_authorities.code"))
    course_code: Mapped[str] = mapped_column(ForeignKey("courses.code"), default="MBBS")
    year: Mapped[int] = mapped_column(Integer)
    stage: Mapped[str] = mapped_column(String(30), default="not_started")
    # not_started|registered|fee_paid|choices_filled|choices_locked|allotted|reported|joined|withdrawn
    registration_no: Mapped[str | None] = mapped_column(String(60))
    registration_fee_paid: Mapped[bool] = mapped_column(Boolean, default=False)
    current_round: Mapped[str | None] = mapped_column(String(20))
    allotted_college_id: Mapped[int | None] = mapped_column(ForeignKey("colleges.id", ondelete="SET NULL"))
    allotted_quota: Mapped[str | None] = mapped_column(String(20))
    allotment_round: Mapped[str | None] = mapped_column(String(20))
    reporting_deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reported: Mapped[bool] = mapped_column(Boolean, default=False)
    joined: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str | None] = mapped_column(Text)
    assigned_counsellor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)


class CaseEvent(Base):
    __tablename__ = "case_events"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    case_id: Mapped[int] = mapped_column(ForeignKey("counselling_cases.id", ondelete="CASCADE"), index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    kind: Mapped[str] = mapped_column(String(30))
    detail: Mapped[dict] = mapped_column(JSONB, default=dict)


class StudentDocument(Base, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "student_documents"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    doc_type: Mapped[str] = mapped_column(String(40))  # neet_scorecard|admit_card|class10|class12|category_cert|...
    filename: Mapped[str] = mapped_column(String(255))
    storage_key: Mapped[str] = mapped_column(String(300))
    mime: Mapped[str] = mapped_column(String(100))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    page_count: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(30), default="uploaded", index=True)
    # uploaded|processing|pending_manual_review|verified|rejected|correction_required
    ocr_text_enc: Mapped[str | None] = mapped_column(Text)  # encrypted at rest
    ocr_confidence: Mapped[float | None] = mapped_column(Float)
    detected_type: Mapped[str | None] = mapped_column(String(40))
    extracted: Mapped[dict] = mapped_column(JSONB, default=dict)
    checks: Mapped[list] = mapped_column(JSONB, default=list)  # [{code, status: pass|warn|fail, message}]
    expires_on: Mapped[date | None] = mapped_column(Date)
    reviewer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    reviewer_comment: Mapped[str | None] = mapped_column(Text)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    replaces_id: Mapped[int | None] = mapped_column(ForeignKey("student_documents.id", ondelete="SET NULL"))
    share_with_mentor: Mapped[bool] = mapped_column(Boolean, default=False)


class DocumentEvent(Base):
    __tablename__ = "document_events"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("student_documents.id", ondelete="CASCADE"), index=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    actor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    from_status: Mapped[str | None] = mapped_column(String(30))
    to_status: Mapped[str] = mapped_column(String(30))
    comment: Mapped[str | None] = mapped_column(Text)


class Task(Base, TimestampMixin):
    """Follow-up task for a student (created by system, mentor or student)."""

    __tablename__ = "student_tasks"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(300))
    detail: Mapped[str | None] = mapped_column(Text)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(String(20), default="open")  # open|done|dismissed
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    source: Mapped[str] = mapped_column(String(20), default="system")
