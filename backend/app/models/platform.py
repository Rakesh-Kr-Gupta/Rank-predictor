"""AI, knowledge base, content/SEO, support, notifications, preparation, durable jobs and system config."""
from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, SoftDeleteMixin, TimestampMixin


# ---------------------------------------------------------------- AI ----
class AIProvider(Base, TimestampMixin):
    __tablename__ = "ai_providers"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(60), unique=True)
    kind: Mapped[str] = mapped_column(String(20), default="anthropic")
    model: Mapped[str] = mapped_column(String(80))
    effort: Mapped[str] = mapped_column(String(10), default="medium")
    api_key_enc: Mapped[str | None] = mapped_column(Text)  # encrypted; never returned by the API
    base_url: Mapped[str | None] = mapped_column(String(300))
    priority: Mapped[int] = mapped_column(Integer, default=100)  # lower = tried first; others are fallbacks
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    input_cost_per_mtok_usd: Mapped[float] = mapped_column(Float, default=0)
    output_cost_per_mtok_usd: Mapped[float] = mapped_column(Float, default=0)
    last_error: Mapped[str | None] = mapped_column(Text)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PromptVersion(Base, TimestampMixin):
    __tablename__ = "prompt_versions"
    __table_args__ = (UniqueConstraint("key", "version"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(60))
    version: Mapped[int] = mapped_column(Integer)
    content: Mapped[str] = mapped_column(Text)
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)
    notes: Mapped[str | None] = mapped_column(Text)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class AITool(Base, TimestampMixin):
    """Tool registry: admin can enable/disable tools and restrict them by role."""

    __tablename__ = "ai_tools"
    name: Mapped[str] = mapped_column(String(60), primary_key=True)
    description: Mapped[str] = mapped_column(Text)
    is_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    allowed_roles: Mapped[list[str]] = mapped_column(ARRAY(String(50)), default=list)  # empty = all authenticated


class AIConversation(Base, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "ai_conversations"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(200), default="New conversation")
    language: Mapped[str] = mapped_column(String(10), default="auto")
    escalated: Mapped[bool] = mapped_column(Boolean, default=False)


class AIMessage(Base, TimestampMixin):
    __tablename__ = "ai_messages"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("ai_conversations.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(12))  # user|assistant
    content: Mapped[str] = mapped_column(Text)
    tool_calls: Mapped[list] = mapped_column(JSONB, default=list)  # [{name, input, ok, ms, error}]
    citations: Mapped[list] = mapped_column(JSONB, default=list)  # [{label, source, year, url, updated_at}]
    provider: Mapped[str | None] = mapped_column(String(60))
    model: Mapped[str | None] = mapped_column(String(80))
    mode: Mapped[str] = mapped_column(String(20), default="llm")  # llm|tools_only|error
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    cost_usd: Mapped[float] = mapped_column(Float, default=0)
    latency_ms: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)
    feedback: Mapped[int | None] = mapped_column(Integer)  # +1 / -1
    feedback_note: Mapped[str | None] = mapped_column(Text)


class AIMemory(Base, TimestampMixin):
    """Facts the mentor remembers. Student can view, correct, export and delete."""

    __tablename__ = "ai_memory"
    __table_args__ = (UniqueConstraint("user_id", "key"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    key: Mapped[str] = mapped_column(String(80))
    value: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(40))  # profile|conversation|student_edit
    confidence: Mapped[float] = mapped_column(Float, default=1.0)
    history: Mapped[list] = mapped_column(JSONB, default=list)


class EvalCase(Base, TimestampMixin):
    """AI evaluation dataset case (question + expected facts) for regression evaluation."""

    __tablename__ = "ai_eval_cases"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    question: Mapped[str] = mapped_column(Text)
    must_include: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    must_not_include: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    expects_tool: Mapped[str | None] = mapped_column(String(60))
    last_result: Mapped[dict] = mapped_column(JSONB, default=dict)


class KnowledgeChunk(Base, TimestampMixin):
    """RAG chunk from an approved source document. Keyword search via tsvector; optional embedding."""

    __tablename__ = "knowledge_chunks"
    __table_args__ = (Index("ix_knowledge_tsv", "tsv", postgresql_using="gin"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    source_document_id: Mapped[int | None] = mapped_column(ForeignKey("source_documents.id", ondelete="CASCADE"), index=True)
    article_id: Mapped[int | None] = mapped_column(ForeignKey("blog_posts.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(300))
    chunk_index: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    tsv: Mapped[str | None] = mapped_column(TSVECTOR)
    data_year: Mapped[int | None] = mapped_column(Integer)
    is_authoritative: Mapped[bool] = mapped_column(Boolean, default=False)  # only after approval
    approved_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


# ---------------------------------------------------------------- content / SEO ----
class BlogPost(Base, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "blog_posts"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    slug: Mapped[str] = mapped_column(String(200), unique=True)
    title: Mapped[str] = mapped_column(String(250))
    excerpt: Mapped[str | None] = mapped_column(String(500))
    body_md: Mapped[str] = mapped_column(Text)
    category: Mapped[str | None] = mapped_column(String(60), index=True)
    tags: Mapped[list[str]] = mapped_column(ARRAY(String(40)), default=list)
    author_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    author_name: Mapped[str | None] = mapped_column(String(120))
    cover_image_url: Mapped[str | None] = mapped_column(String(500))
    cover_image_alt: Mapped[str | None] = mapped_column(String(200))
    seo_title: Mapped[str | None] = mapped_column(String(70))
    seo_description: Mapped[str | None] = mapped_column(String(170))
    canonical_url: Mapped[str | None] = mapped_column(String(500))
    status: Mapped[str] = mapped_column(String(20), default="draft", index=True)  # draft|review|scheduled|published|unpublished
    publish_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    kind: Mapped[str] = mapped_column(String(20), default="blog")  # blog|news|resource|faq_page


class Faq(Base, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "faqs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    question: Mapped[str] = mapped_column(String(300))
    answer: Mapped[str] = mapped_column(Text)
    topic: Mapped[str] = mapped_column(String(40), default="general")
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    is_published: Mapped[bool] = mapped_column(Boolean, default=False)


class Redirect(Base, TimestampMixin):
    __tablename__ = "redirects"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    from_path: Mapped[str] = mapped_column(String(400), unique=True)
    to_path: Mapped[str] = mapped_column(String(400))
    status_code: Mapped[int] = mapped_column(Integer, default=301)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    hits: Mapped[int] = mapped_column(Integer, default=0)


# ---------------------------------------------------------------- support ----
class Ticket(Base, TimestampMixin):
    __tablename__ = "tickets"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    subject: Mapped[str] = mapped_column(String(200))
    category: Mapped[str] = mapped_column(String(40), default="general")
    priority: Mapped[str] = mapped_column(String(10), default="normal")  # low|normal|high|urgent
    status: Mapped[str] = mapped_column(String(20), default="open", index=True)  # open|pending|resolved|closed
    assignee_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), index=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    csat: Mapped[int | None] = mapped_column(Integer)


class TicketMessage(Base, TimestampMixin):
    __tablename__ = "ticket_messages"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    ticket_id: Mapped[int] = mapped_column(ForeignKey("tickets.id", ondelete="CASCADE"), index=True)
    author_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    body: Mapped[str] = mapped_column(Text)
    is_internal: Mapped[bool] = mapped_column(Boolean, default=False)
    attachment_key: Mapped[str | None] = mapped_column(String(300))


# ---------------------------------------------------------------- notifications ----
class NotificationTemplate(Base, TimestampMixin):
    __tablename__ = "notification_templates"
    __table_args__ = (UniqueConstraint("key", "channel"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    key: Mapped[str] = mapped_column(String(60))
    channel: Mapped[str] = mapped_column(String(12))  # in_app|email|sms|whatsapp|push
    subject: Mapped[str | None] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)  # uses {placeholders}
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    provider_template_id: Mapped[str | None] = mapped_column(String(100))  # DLT / WhatsApp template id


class Notification(Base, TimestampMixin):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_read", "user_id", "read_at"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    channel: Mapped[str] = mapped_column(String(12))
    template_key: Mapped[str | None] = mapped_column(String(60))
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    link: Mapped[str | None] = mapped_column(String(300))
    status: Mapped[str] = mapped_column(String(20), default="queued")  # queued|sent|delivered|failed|skipped
    dedupe_key: Mapped[str | None] = mapped_column(String(160), unique=True)
    scheduled_for: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)
    provider_message_id: Mapped[str | None] = mapped_column(String(100))


class NotificationPreference(Base, TimestampMixin):
    __tablename__ = "notification_preferences"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    email: Mapped[bool] = mapped_column(Boolean, default=True)
    sms: Mapped[bool] = mapped_column(Boolean, default=True)
    whatsapp: Mapped[bool] = mapped_column(Boolean, default=False)  # requires explicit consent
    push: Mapped[bool] = mapped_column(Boolean, default=True)
    marketing: Mapped[bool] = mapped_column(Boolean, default=False)
    device_tokens: Mapped[list[str]] = mapped_column(ARRAY(String(300)), default=list)


# ---------------------------------------------------------------- preparation ----
class Subject(Base):
    __tablename__ = "subjects"
    code: Mapped[str] = mapped_column(String(20), primary_key=True)
    name: Mapped[str] = mapped_column(String(60))
    exam_code: Mapped[str] = mapped_column(ForeignKey("exams.code"))


class Chapter(Base, TimestampMixin):
    __tablename__ = "chapters"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    subject_code: Mapped[str] = mapped_column(ForeignKey("subjects.code"), index=True)
    name: Mapped[str] = mapped_column(String(150))
    class_level: Mapped[str | None] = mapped_column(String(10))  # 11|12
    sort_order: Mapped[int] = mapped_column(Integer, default=0)


class Question(Base, TimestampMixin, SoftDeleteMixin):
    """Question bank item. Only `review_status='approved'` questions are served to students."""

    __tablename__ = "questions"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    chapter_id: Mapped[int] = mapped_column(ForeignKey("chapters.id", ondelete="CASCADE"), index=True)
    stem: Mapped[str] = mapped_column(Text)
    options: Mapped[list[str]] = mapped_column(ARRAY(Text))
    correct_index: Mapped[int] = mapped_column(Integer)
    explanation: Mapped[str | None] = mapped_column(Text)
    difficulty: Mapped[int] = mapped_column(Integer, default=2)  # 1..5
    source: Mapped[str] = mapped_column(String(40), default="original")  # original|pyq|licensed
    pyq_year: Mapped[int | None] = mapped_column(Integer)
    review_status: Mapped[str] = mapped_column(String(20), default="draft", index=True)  # draft|in_review|approved|rejected
    reviewed_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))


class MockTest(Base, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "mock_tests"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(20), default="chapter")  # chapter|subject|full|pyq|adaptive
    duration_minutes: Mapped[int] = mapped_column(Integer, default=60)
    question_ids: Mapped[list[int]] = mapped_column(ARRAY(BigInteger), default=list)
    marks_correct: Mapped[float] = mapped_column(Float, default=4)
    marks_wrong: Mapped[float] = mapped_column(Float, default=-1)
    is_published: Mapped[bool] = mapped_column(Boolean, default=False)
    min_plan_tier: Mapped[int] = mapped_column(Integer, default=0)


class TestAttempt(Base, TimestampMixin):
    __tablename__ = "test_attempts"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    test_id: Mapped[int] = mapped_column(ForeignKey("mock_tests.id", ondelete="CASCADE"))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    answers: Mapped[dict] = mapped_column(JSONB, default=dict)  # {question_id: {"choice": i, "seconds": s}}
    score: Mapped[float | None] = mapped_column(Float)
    analysis: Mapped[dict] = mapped_column(JSONB, default=dict)


class StudyPlanItem(Base, TimestampMixin):
    __tablename__ = "study_plan_items"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    chapter_id: Mapped[int | None] = mapped_column(ForeignKey("chapters.id", ondelete="SET NULL"))
    title: Mapped[str] = mapped_column(String(200))
    planned_for: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    kind: Mapped[str] = mapped_column(String(20), default="study")  # study|revision|test
    status: Mapped[str] = mapped_column(String(20), default="planned")  # planned|done|skipped
    minutes: Mapped[int] = mapped_column(Integer, default=60)


# ---------------------------------------------------------------- jobs & system ----
class Job(Base, TimestampMixin):
    """Durable background job (Postgres queue with SKIP LOCKED). Survives worker crashes."""

    __tablename__ = "jobs"
    __table_args__ = (Index("ix_jobs_ready", "status", "run_at"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    kind: Mapped[str] = mapped_column(String(60), index=True)
    payload: Mapped[dict] = mapped_column(JSONB, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="queued")  # queued|running|succeeded|failed|dead
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, default=5)
    run_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    locked_by: Mapped[str | None] = mapped_column(String(80))
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    heartbeat_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    result: Mapped[dict | None] = mapped_column(JSONB)
    progress: Mapped[int] = mapped_column(Integer, default=0)  # 0..100
    dedupe_key: Mapped[str | None] = mapped_column(String(160), unique=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Integration(Base, TimestampMixin):
    __tablename__ = "integrations"
    key: Mapped[str] = mapped_column(String(40), primary_key=True)  # razorpay|smtp|msg91|twilio|whatsapp|fcm|anthropic|s3|sentry|search_console
    name: Mapped[str] = mapped_column(String(100))
    purpose: Mapped[str] = mapped_column(Text)
    provider: Mapped[str] = mapped_column(String(60))
    docs_url: Mapped[str | None] = mapped_column(String(300))
    config: Mapped[dict] = mapped_column(JSONB, default=dict)  # non-secret config only
    env_vars: Mapped[list[str]] = mapped_column(ARRAY(String(60)), default=list)
    status: Mapped[str] = mapped_column(String(20), default="not_configured")  # not_configured|configured|healthy|failing
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_failure_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(Text)
    retry_policy: Mapped[str] = mapped_column(String(100), default="3 attempts, exponential backoff")


class SiteSetting(Base, TimestampMixin):
    __tablename__ = "site_settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[dict] = mapped_column(JSONB)
    description: Mapped[str | None] = mapped_column(Text)
    is_public: Mapped[bool] = mapped_column(Boolean, default=False)


class UsageCounter(Base):
    """Per-user per-day metered usage (AI questions, comparisons, searches) for plan limits & analytics."""

    __tablename__ = "usage_counters"
    __table_args__ = (UniqueConstraint("user_key", "metric", "day"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    user_key: Mapped[str] = mapped_column(String(60))  # user id or anon fingerprint
    metric: Mapped[str] = mapped_column(String(40))
    day: Mapped[str] = mapped_column(String(10))  # YYYY-MM-DD
    count: Mapped[int] = mapped_column(Integer, default=0)


class AnalyticsEvent(Base):
    """First-party product events (only recorded with analytics consent or for essential metrics)."""

    __tablename__ = "analytics_events"
    __table_args__ = (Index("ix_analytics_name_at", "name", "at"),)
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    name: Mapped[str] = mapped_column(String(60))
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    session_id: Mapped[str | None] = mapped_column(String(64))
    path: Mapped[str | None] = mapped_column(String(300))
    props: Mapped[dict] = mapped_column(JSONB, default=dict)
    utm_source: Mapped[str | None] = mapped_column(String(80))
    utm_campaign: Mapped[str | None] = mapped_column(String(80))
