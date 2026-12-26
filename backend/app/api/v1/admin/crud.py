"""Generic, permission-checked admin CRUD for registered resources.

Supports: server-side pagination/sort/search/filters, create/update with type validation, archive
(soft delete) + restore, hard delete with safeguards, publish/unpublish, verify, bulk actions,
CSV/XLSX export, version history and audit logging.
"""
from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from fastapi import APIRouter, Body, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import ARRAY, Boolean, Date, DateTime, Float, Integer, BigInteger, String, Text, or_, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Session

from app.core.audit import audit, record_version, snapshot
from app.core.db import get_db, utcnow
from app.core.deps import client_ip, current_user, user_perms
from app.core.errors import AppError, Forbidden, NotFound
from app.core.pagination import PageParams, apply_sort, paginate
from app.core.rbac import has_permission
from app.core.serialize import to_dict
from app import models as M

router = APIRouter(prefix="/admin/r", tags=["admin: resources"])

READONLY_ALWAYS = {"id", "created_at", "updated_at", "deleted_at", "version", "import_job_id", "verified_by_id", "verified_at"}


@dataclass
class Resource:
    name: str
    model: Any
    label: str
    read_perm: str
    write_perm: str | None
    search: tuple[str, ...] = ()
    filters: tuple[str, ...] = ()
    list_columns: tuple[str, ...] = ()
    readonly: set[str] = field(default_factory=set)
    hidden: set[str] = field(default_factory=set)
    choices: dict[str, tuple[str, ...]] = field(default_factory=dict)
    publish_perm: str | None = None
    verify_perm: str | None = None
    allow_create: bool = True
    allow_delete: bool = True
    group: str = "Data"


def _pk(model) -> str:
    return list(model.__table__.primary_key.columns)[0].key


V = ("unverified", "verified", "conflict", "rejected")
P = ("draft", "review", "published", "unpublished", "archived")
PROV = {"verification_status": V, "publish_status": P}
DATA_RO = {"verification_status", "publish_status"}

RESOURCES: dict[str, Resource] = {r.name: r for r in [
    # ---- admission data
    Resource("colleges", M.College, "Colleges", "data:read", "data:write", ("name", "official_code", "city", "district"),
             ("state_code", "institution_type", "verification_status", "publish_status", "status"),
             ("id", "name", "official_code", "state_code", "city", "institution_type", "verification_status", "publish_status", "updated_at"),
             readonly=DATA_RO, choices={**PROV, "institution_type": ("government", "private", "deemed", "central", "aiims", "jipmer", "esic", "afmc"),
                                        "status": ("active", "closed", "merged", "renamed")}, publish_perm="data:publish", verify_perm="data:verify"),
    Resource("college_courses", M.CollegeCourse, "College intake", "data:read", "data:write", (), ("college_id", "course_code", "year", "verification_status", "publish_status"),
             ("id", "college_id", "course_code", "year", "intake", "verification_status", "publish_status"), readonly=DATA_RO, choices=PROV,
             publish_perm="data:publish", verify_perm="data:verify"),
    Resource("cutoffs", M.Cutoff, "Cutoffs", "data:read", "data:write", (), ("year", "college_id", "course_code", "authority_code", "quota_code", "category_code", "round",
             "verification_status", "publish_status"), ("id", "year", "college_id", "course_code", "authority_code", "quota_code", "category_code", "round",
             "opening_rank", "closing_rank", "verification_status", "publish_status"), readonly=DATA_RO,
             choices={**PROV, "round": ("R1", "R2", "R3", "MOPUP", "STRAY", "FINAL")}, publish_perm="data:publish", verify_perm="data:verify"),
    Resource("seat_matrix", M.SeatMatrixEntry, "Seat matrix", "data:read", "data:write", (), ("year", "round", "college_id", "authority_code", "quota_code", "category_code",
             "matrix_version", "verification_status", "publish_status"), ("id", "year", "round", "matrix_version", "college_id", "quota_code", "category_code",
             "seats", "change_type", "verification_status", "publish_status"), readonly=DATA_RO,
             choices={**PROV, "change_type": ("initial", "added", "withdrawn", "converted", "vacancy", "revised")}, publish_perm="data:publish", verify_perm="data:verify"),
    Resource("fees", M.FeeRecord, "Fees", "data:read", "data:write", (), ("college_id", "course_code", "year", "quota_code", "verification_status", "publish_status"),
             ("id", "college_id", "course_code", "year", "quota_code", "tuition_per_year", "hostel_per_year", "verification_status", "publish_status"),
             readonly=DATA_RO, choices=PROV, publish_perm="data:publish", verify_perm="data:verify"),
    Resource("marks_rank", M.MarksRankPoint, "Marks vs rank", "data:read", "data:write", (), ("exam_code", "year", "category_code", "origin", "verification_status", "publish_status"),
             ("id", "exam_code", "year", "marks", "rank", "category_code", "category_rank", "verification_status", "publish_status"), readonly=DATA_RO,
             choices={**PROV, "origin": ("official_result", "allotment_list", "user_reported")}, publish_perm="data:publish", verify_perm="data:verify"),
    Resource("exam_stats", M.ExamYearStat, "Exam statistics", "data:read", "data:write", (), ("exam_code", "year", "verification_status", "publish_status"),
             ("id", "exam_code", "year", "registered", "appeared", "qualified", "verification_status", "publish_status"), readonly=DATA_RO, choices=PROV,
             publish_perm="data:publish", verify_perm="data:verify"),
    Resource("qualifying_cutoffs", M.QualifyingCutoff, "Qualifying cut-offs", "data:read", "data:write", (), ("exam_code", "year", "category_code", "publish_status"),
             ("id", "exam_code", "year", "category_code", "percentile", "marks_min", "marks_max", "verification_status", "publish_status"),
             readonly=DATA_RO, choices=PROV, publish_perm="data:publish", verify_perm="data:verify"),
    Resource("eligibility_rules", M.EligibilityRule, "Eligibility rules", "data:read", "counselling:write", ("description",),
             ("exam_code", "course_code", "authority_code", "quota_code", "rule_type", "effective_year", "publish_status"),
             ("id", "exam_code", "course_code", "authority_code", "quota_code", "rule_type", "effective_year", "verification_status", "publish_status"),
             readonly=DATA_RO, choices={**PROV, "rule_type": ("qualifying_percentile", "domicile_required", "min_class12_pcb_percent", "min_age",
                                                               "category_allowed", "nationality", "college_type_quota_rule", "round_domicile_rule",
                                                               "nri_sponsorship", "custom_note")},
             publish_perm="data:publish", verify_perm="data:verify", group="Counselling"),
    Resource("state_rule_books", M.StateRuleBook, "State rule books", "data:read", "counselling:write", ("state_code", "summary"),
             ("state_code", "exam_code", "course_code", "authority_code", "state_policy", "effective_year", "publish_status"),
             ("id", "state_code", "exam_code", "course_code", "authority_code", "state_policy", "effective_year", "verification_status", "publish_status"),
             readonly=DATA_RO, choices={**PROV, "state_policy": ("closed_state", "open_state", "round_conditional")},
             publish_perm="data:publish", verify_perm="data:verify", group="Counselling"),
    Resource("counselling_events", M.CounsellingEvent, "Counselling schedule", "data:read", "counselling:write", ("title",),
             ("authority_code", "year", "round", "event_type", "verification_status", "publish_status"),
             ("id", "authority_code", "year", "round", "event_type", "title", "ends_at", "verification_status", "publish_status"),
             readonly=DATA_RO, choices={**PROV, "event_type": ("registration", "fee_payment", "choice_filling", "choice_locking", "result", "reporting",
                                                               "document_verification", "resignation", "other")},
             publish_perm="data:publish", verify_perm="data:verify", group="Counselling"),
    Resource("notices", M.Notice, "Official notices", "data:read", "counselling:write", ("title",), ("authority_code", "publish_status"),
             ("id", "authority_code", "title", "published_on", "verification_status", "publish_status"), readonly=DATA_RO, choices=PROV,
             publish_perm="data:publish", verify_perm="data:verify", group="Counselling"),
    Resource("data_sources", M.DataSource, "Official sources", "data:read", "data:sources", ("name", "url"), ("authority_code", "status", "source_type"),
             ("id", "name", "authority_code", "url", "status", "last_checked_at", "last_success_at"),
             readonly={"last_checked_at", "last_success_at", "last_error", "last_content_hash", "status"},
             choices={"source_type": ("web_page", "pdf", "excel", "csv", "api"), "reliability": ("official", "secondary")}),
    Resource("source_documents", M.SourceDocument, "Archived documents", "data:read", "data:sources", ("title", "url"), ("source_id", "doc_kind", "data_year", "status"),
             ("id", "title", "doc_kind", "data_year", "publication_date", "status", "fetched_at"),
             readonly={"sha256", "storage_key", "fetched_at", "mime", "extracted_text"}, hidden={"extracted_text"}, allow_create=False,
             choices={"doc_kind": ("notice", "seat_matrix", "allotment", "result", "fee", "rule"), "status": ("active", "superseded")}),
    Resource("import_jobs", M.ImportJob, "Import history", "data:import", None, ("filename",), ("dataset", "status"),
             ("id", "dataset", "filename", "status", "total_rows", "valid_rows", "inserted_rows", "updated_rows", "created_at"),
             allow_create=False, allow_delete=False, hidden={"errors"}),
    # ---- reference / academic
    Resource("exams", M.Exam, "Exams", "data:read", "academic:write", ("name", "code"), ("stream", "is_active"), ("code", "name", "stream", "max_marks", "is_active"), group="Academic"),
    Resource("courses", M.Course, "Courses", "data:read", "academic:write", ("name", "code"), ("stream", "level", "exam_code", "is_active"),
             ("code", "name", "level", "stream", "exam_code", "is_active"), group="Academic"),
    Resource("categories", M.Category, "Categories", "data:read", "academic:write", ("name",), (), ("code", "name", "base_category", "is_pwd"), group="Academic"),
    Resource("quotas", M.Quota, "Quotas", "data:read", "counselling:write", ("name",), (), ("code", "name", "requires_domicile"), group="Counselling"),
    Resource("states", M.State, "States & UTs", "data:read", "academic:write", ("name",), ("kind",), ("code", "name", "kind", "gst_code"), group="Academic", allow_delete=False),
    Resource("authorities", M.CounsellingAuthority, "Counselling authorities", "data:read", "counselling:write", ("name",), ("level", "state_code"),
             ("code", "name", "level", "state_code", "website"), group="Counselling"),
    Resource("subjects", M.Subject, "Subjects", "data:read", "academic:write", ("name",), ("exam_code",), ("code", "name", "exam_code"), group="Academic"),
    Resource("chapters", M.Chapter, "Chapters", "data:read", "academic:write", ("name",), ("subject_code", "class_level"), ("id", "subject_code", "name", "class_level", "sort_order"), group="Academic"),
    Resource("questions", M.Question, "Question bank", "data:read", "academic:write", ("stem",), ("chapter_id", "difficulty", "source", "review_status", "pyq_year"),
             ("id", "chapter_id", "difficulty", "source", "review_status", "updated_at"),
             choices={"review_status": ("draft", "in_review", "approved", "rejected"), "source": ("original", "pyq", "licensed")}, group="Academic"),
    Resource("mock_tests", M.MockTest, "Mock tests", "data:read", "academic:write", ("title",), ("kind", "is_published"), ("id", "title", "kind", "duration_minutes", "is_published"),
             choices={"kind": ("chapter", "subject", "full", "pyq", "adaptive")}, group="Academic"),
    # ---- business
    Resource("plans", M.Plan, "Plans & pricing", "finance:read", "finance:write", ("name", "code"), ("kind", "is_active"),
             ("id", "code", "name", "kind", "tier", "price_paise", "billing_period_days", "gst_rate_pct", "is_active"),
             choices={"kind": ("subscription", "one_time", "mentor_package", "institutional")}, group="Finance"),
    Resource("coupons", M.Coupon, "Coupons", "finance:read", "finance:write", ("code", "campaign"), ("is_active", "discount_type", "campaign"),
             ("id", "code", "discount_type", "discount_value", "redemption_count", "max_redemptions", "valid_until", "is_active"),
             readonly={"redemption_count"}, choices={"discount_type": ("percent", "flat")}, group="Finance"),
    Resource("orders", M.Order, "Orders", "finance:read", None, ("public_id", "description", "gateway_order_id"), ("status", "gateway", "user_id", "plan_id"),
             ("id", "public_id", "user_id", "description", "total_paise", "status", "gateway", "paid_at"), allow_create=False, allow_delete=False, group="Finance"),
    Resource("payments", M.Payment, "Payments", "finance:read", None, ("gateway_payment_id",), ("status", "order_id"), ("id", "order_id", "gateway_payment_id", "amount_paise", "status", "method", "created_at"),
             allow_create=False, allow_delete=False, group="Finance"),
    Resource("invoices", M.Invoice, "Invoices & credit notes", "finance:read", None, ("number",), ("financial_year", "kind", "user_id"),
             ("id", "number", "kind", "financial_year", "user_id", "issued_at"), allow_create=False, allow_delete=False, group="Finance"),
    Resource("webhook_events", M.WebhookEvent, "Payment webhook events", "finance:read", None, ("event_id", "event_type"), ("provider", "signature_valid", "event_type"),
             ("id", "provider", "event_type", "signature_valid", "processed_at", "error", "created_at"), hidden={"payload"}, allow_create=False, allow_delete=False, group="Finance"),
    Resource("refunds", M.Refund, "Refunds", "finance:read", None, ("reason",), ("status", "order_id"), ("id", "order_id", "amount_paise", "status", "created_at"),
             allow_create=False, allow_delete=False, group="Finance"),
    Resource("subscriptions", M.Subscription, "Subscriptions", "finance:read", "finance:write", (), ("status", "plan_id", "user_id", "org_id"),
             ("id", "user_id", "org_id", "plan_id", "status", "starts_at", "ends_at", "auto_renew"),
             choices={"status": ("active", "cancelled", "expired", "refunded")}, group="Finance"),
    Resource("commissions", M.Commission, "Commissions", "finance:read", None, (), ("status", "beneficiary_id", "kind"),
             ("id", "beneficiary_id", "order_id", "kind", "gross_paise", "payable_paise", "status"), allow_create=False, allow_delete=False, group="Finance"),
    Resource("payouts", M.Payout, "Payouts", "finance:read", "finance:write", ("reference",), ("status", "beneficiary_id"),
             ("id", "beneficiary_id", "amount_paise", "status", "reference", "paid_at"), allow_create=False, allow_delete=False,
             choices={"status": ("pending", "paid", "failed")}, group="Finance"),
    Resource("referrals", M.Referral, "Referrals", "finance:read", None, ("code",), ("status", "referrer_id"),
             ("id", "referrer_id", "referee_id", "code", "status", "reward_paise", "fraud_flags", "created_at"), allow_create=False, allow_delete=False, group="Finance"),
    Resource("organizations", M.Organization, "Institutions (B2B)", "users:read", "users:write", ("name", "contact_email"), ("org_type", "status"),
             ("id", "name", "org_type", "seat_limit", "contract_end", "status"), choices={"org_type": ("coaching", "school", "consultant", "college", "university", "other"),
                                                                                         "status": ("active", "suspended", "ended")}, group="Users"),
    Resource("leads", M.Lead, "Leads (CRM)", "crm:manage", "crm:manage", ("name", "email", "phone"), ("lead_type", "status", "source", "assigned_to_id"),
             ("id", "name", "email", "phone", "lead_type", "source", "status", "follow_up_at", "created_at"),
             choices={"lead_type": ("student", "parent", "institution", "mentor", "other"), "status": ("new", "contacted", "qualified", "converted", "lost")}, group="Growth"),
    # ---- people
    Resource("mentor_profiles", M.MentorProfile, "Mentor profiles", "mentors:manage", "mentors:manage", ("headline",), ("verification_status", "is_listed"),
             ("user_id", "headline", "experience_years", "session_price_paise", "verification_status", "is_listed", "rating_avg"),
             readonly={"rating_avg", "rating_count"}, hidden={"payout_details_enc"},
             choices={"verification_status": ("pending", "verified", "rejected")}, allow_create=False, group="Users"),
    Resource("bookings", M.Booking, "Mentor bookings", "mentors:manage", "mentors:manage", ("topic",), ("status", "mentor_id", "student_id"),
             ("id", "student_id", "mentor_id", "status", "topic", "created_at"), allow_create=False, allow_delete=False,
             choices={"status": ("pending_payment", "confirmed", "completed", "cancelled", "no_show", "refunded")}, group="Users"),
    Resource("mentor_assignments", M.MentorAssignment, "Mentor assignments", "mentors:manage", "mentors:manage", (), ("mentor_id", "student_id", "status"),
             ("id", "mentor_id", "student_id", "status", "created_at"), choices={"status": ("active", "ended")}, group="Users"),
    Resource("counselling_cases", M.CounsellingCase, "Counselling cases", "cases:manage", "cases:manage", ("registration_no",),
             ("authority_code", "year", "stage", "assigned_counsellor_id", "user_id"),
             ("id", "user_id", "authority_code", "year", "stage", "assigned_counsellor_id", "updated_at"), group="Counselling"),
    Resource("tickets", M.Ticket, "Support tickets", "support:manage", "support:manage", ("subject",), ("status", "priority", "category", "assignee_id"),
             ("id", "user_id", "subject", "category", "priority", "status", "assignee_id", "updated_at"), allow_create=False,
             choices={"status": ("open", "pending", "resolved", "closed"), "priority": ("low", "normal", "high", "urgent")}, group="Support"),
    Resource("data_requests", M.DataRequest, "Data-principal requests (DPDP)", "dpdp:manage", "dpdp:manage", ("details",), ("request_type", "status"),
             ("id", "user_id", "request_type", "status", "created_at", "completed_at"), allow_create=False, allow_delete=False,
             choices={"status": ("open", "in_progress", "completed", "rejected")}, group="Support"),
    Resource("consents", M.Consent, "Consent records", "dpdp:manage", None, (), ("purpose", "granted", "user_id"),
             ("id", "user_id", "purpose", "granted", "policy_version", "created_at"), allow_create=False, allow_delete=False, group="Support"),
    # ---- content
    Resource("blog_posts", M.BlogPost, "Blog & resources", "content:write", "content:write", ("title", "slug"), ("status", "category", "kind"),
             ("id", "title", "slug", "kind", "category", "status", "publish_at", "published_at"),
             choices={"status": ("draft", "review", "scheduled", "published", "unpublished"), "kind": ("blog", "news", "resource", "faq_page")}, group="Content"),
    Resource("faqs", M.Faq, "FAQs", "content:write", "content:write", ("question",), ("topic", "is_published"), ("id", "question", "topic", "sort_order", "is_published"), group="Content"),
    Resource("redirects", M.Redirect, "Redirects", "content:write", "content:write", ("from_path", "to_path"), ("is_active",),
             ("id", "from_path", "to_path", "status_code", "hits", "is_active"), readonly={"hits"}, group="Content"),
    Resource("notification_templates", M.NotificationTemplate, "Notification templates", "notifications:manage", "notifications:manage", ("key", "subject"), ("channel", "is_active"),
             ("id", "key", "channel", "subject", "is_active"), choices={"channel": ("in_app", "email", "sms", "whatsapp", "push")}, group="Content"),
    # ---- AI & system
    Resource("prompt_versions", M.PromptVersion, "Prompt versions", "ai:manage", "ai:manage", ("key",), ("key", "is_active"), ("id", "key", "version", "is_active", "created_at"), group="AI"),
    Resource("ai_tools", M.AITool, "AI tool registry", "ai:manage", "ai:manage", ("name",), ("is_enabled",), ("name", "description", "is_enabled", "allowed_roles"),
             allow_create=False, allow_delete=False, group="AI"),
    Resource("ai_eval_cases", M.EvalCase, "AI evaluation cases", "ai:manage", "ai:manage", ("question",), (), ("id", "question", "expects_tool", "updated_at"), readonly={"last_result"}, group="AI"),
    Resource("knowledge_chunks", M.KnowledgeChunk, "Knowledge base", "ai:manage", "ai:manage", ("title", "text"), ("is_authoritative", "source_document_id", "data_year"),
             ("id", "title", "chunk_index", "data_year", "is_authoritative", "source_document_id"), readonly={"tsv", "text", "approved_by_id"}, hidden={"tsv"},
             allow_create=False, group="AI"),
    Resource("integrations", M.Integration, "Integrations", "system:manage", "system:manage", ("name", "provider"), ("status",),
             ("key", "name", "provider", "status", "last_success_at", "last_failure_at"), readonly={"status", "last_success_at", "last_failure_at", "last_error", "env_vars"},
             allow_create=False, allow_delete=False, group="System"),
    Resource("site_settings", M.SiteSetting, "Settings", "system:manage", "system:manage", ("key",), ("is_public",), ("key", "description", "is_public", "updated_at"), group="System"),
    Resource("jobs", M.Job, "Background jobs", "system:manage", None, ("kind",), ("status", "kind"),
             ("id", "kind", "status", "attempts", "max_attempts", "run_at", "progress", "last_error", "finished_at"), allow_create=False, allow_delete=False, group="System"),
    Resource("audit_logs", M.AuditLog, "Audit log", "audit:read", None, ("action", "entity"), ("action", "entity", "actor_id"),
             ("id", "at", "actor_id", "action", "entity", "entity_id", "ip"), allow_create=False, allow_delete=False, group="System"),
    Resource("record_versions", M.RecordVersion, "Version history", "data:read", None, (), ("entity", "entity_id", "action"),
             ("id", "entity", "entity_id", "version", "action", "actor_id", "at"), allow_create=False, allow_delete=False, group="System"),
]}


def _res(name: str, user: M.User, need: str) -> Resource:
    r = RESOURCES.get(name)
    if not r:
        raise NotFound("Unknown resource.")
    perm = {"read": r.read_perm, "write": r.write_perm, "publish": r.publish_perm or r.write_perm, "verify": r.verify_perm or r.write_perm}[need]
    if perm is None:
        raise Forbidden("This resource is read-only.")
    if not has_permission(user_perms(user), perm):
        raise Forbidden("You do not have permission for this resource.")
    return r


def _col_type(col) -> str:
    t = col.type
    if isinstance(t, Boolean):
        return "bool"
    if isinstance(t, (Integer, BigInteger)):
        return "int"
    if isinstance(t, Float):
        return "float"
    if isinstance(t, DateTime):
        return "datetime"
    if isinstance(t, Date):
        return "date"
    if isinstance(t, JSONB):
        return "json"
    if isinstance(t, ARRAY):
        return "list"
    if isinstance(t, Text):
        return "text"
    if isinstance(t, String):
        return "str"
    return "str"


def fields_meta(r: Resource) -> list[dict]:
    out = []
    pk = _pk(r.model)
    for col in r.model.__table__.columns:
        if col.key in r.hidden or col.key in ("password_hash", "mfa_secret_enc", "api_key_enc", "ocr_text_enc", "payout_details_enc", "tsv"):
            continue
        fk = next(iter(col.foreign_keys), None)
        out.append({"name": col.key, "type": _col_type(col), "nullable": col.nullable,
                    "required": (not col.nullable and col.default is None and col.server_default is None and not (col.key == pk and _col_type(col) == "int")),
                    "readonly": col.key in READONLY_ALWAYS or col.key in r.readonly or (col.key == pk and _col_type(col) == "int"),
                    "max_length": getattr(col.type, "length", None), "choices": r.choices.get(col.key),
                    "references": f"{fk.column.table.name}.{fk.column.key}" if fk else None})
    return out


def _coerce(meta: dict, v: Any) -> Any:
    if v is None or v == "":
        if meta["required"]:
            raise ValueError("is required")
        return None
    t = meta["type"]
    try:
        if t == "bool":
            if isinstance(v, bool):
                return v
            return str(v).lower() in ("1", "true", "yes", "on")
        if t == "int":
            if isinstance(v, bool):
                raise ValueError
            return int(v)
        if t == "float":
            return float(v)
        if t == "date":
            return v if isinstance(v, date) else date.fromisoformat(str(v)[:10])
        if t == "datetime":
            return v if isinstance(v, datetime) else datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        if t == "list":
            if isinstance(v, str):
                return [x.strip() for x in v.split(",") if x.strip()]
            if not isinstance(v, list):
                raise ValueError
            return v
        if t == "json":
            if not isinstance(v, (dict, list)):
                raise ValueError
            return v
        s = str(v)
        if meta["max_length"] and len(s) > meta["max_length"]:
            raise ValueError(f"must be at most {meta['max_length']} characters")
        return s
    except (TypeError, ValueError) as exc:
        msg = str(exc) or f"must be a valid {t}"
        raise ValueError(msg) from exc


def validate_payload(r: Resource, data: dict, *, creating: bool) -> dict:
    metas = {m["name"]: m for m in fields_meta(r)}
    errors, clean = [], {}
    for k, v in data.items():
        m = metas.get(k)
        if m is None:
            errors.append({"field": k, "message": "unknown field"})
            continue
        if m["readonly"]:
            if creating and k == _pk(r.model) and m["type"] != "int":
                pass  # string primary keys are provided on create
            else:
                continue
        try:
            val = _coerce(m, v)
            if val is not None and m["choices"] and val not in m["choices"]:
                raise ValueError(f"must be one of: {', '.join(m['choices'])}")
            clean[k] = val
        except ValueError as exc:
            errors.append({"field": k, "message": f"{k} {exc}"})
    if r.name == "colleges" and creating and "slug" not in clean and clean.get("name"):
        clean["slug"] = re.sub(r"[^a-z0-9]+", "-", f"{clean['name']} {clean.get('state_code', '')}".lower()).strip("-")[:200]
    if creating:
        for m in metas.values():
            if m["required"] and m["name"] not in clean and not (m["readonly"] and m["name"] != _pk(r.model)):
                errors.append({"field": m["name"], "message": f"{m['name']} is required"})
    if errors:
        raise AppError("Please correct the highlighted fields.", code="validation_error", status_code=422, details=errors)
    return clean


def _get(db: Session, r: Resource, pk: str):
    m = r.model
    col = getattr(m, _pk(m))
    try:
        key = int(pk) if _col_type(col.property.columns[0]) == "int" else pk
    except ValueError as exc:
        raise NotFound("Record not found.") from exc
    obj = db.scalar(select(m).where(col == key))
    if obj is None:
        raise NotFound("Record not found.")
    return obj


def _query(r: Resource, request: Request, q: str | None, include_archived: bool):
    m = r.model
    stmt = select(m)
    if hasattr(m, "deleted_at") and not include_archived:
        stmt = stmt.where(m.deleted_at.is_(None))
    if q and r.search:
        like = f"%{q.strip()[:100]}%"
        stmt = stmt.where(or_(*[getattr(m, f).ilike(like) for f in r.search]))
    metas = {x["name"]: x for x in fields_meta(r)}
    for f in r.filters:
        v = request.query_params.get(f"filter.{f}")
        if v is None or v == "":
            continue
        try:
            stmt = stmt.where(getattr(m, f) == _coerce({**metas[f], "required": False}, v))
        except ValueError as exc:
            raise AppError(f"Invalid filter value for {f}.", code="invalid_filter") from exc
    return stmt


@router.get("")
def list_resources(user: M.User = Depends(current_user)):
    perms = user_perms(user)
    return [{"name": r.name, "label": r.label, "group": r.group, "can_write": bool(r.write_perm and has_permission(perms, r.write_perm)),
             "can_create": r.allow_create and bool(r.write_perm and has_permission(perms, r.write_perm)),
             "can_delete": r.allow_delete and bool(r.write_perm and has_permission(perms, r.write_perm)),
             "can_publish": bool(r.publish_perm and has_permission(perms, r.publish_perm)),
             "can_verify": bool(r.verify_perm and has_permission(perms, r.verify_perm)),
             "soft_delete": hasattr(r.model, "deleted_at"), "pk": _pk(r.model),
             "search": list(r.search), "filters": list(r.filters), "list_columns": list(r.list_columns), "fields": fields_meta(r)}
            for r in RESOURCES.values() if has_permission(perms, r.read_perm)]


@router.get("/{name}")
def list_rows(name: str, request: Request, params: PageParams = Depends(), q: str | None = Query(None, max_length=100),
              include_archived: bool = False, db: Session = Depends(get_db), user: M.User = Depends(current_user)):
    r = _res(name, user, "read")
    stmt = _query(r, request, q, include_archived)
    sortable = {c.key for c in r.model.__table__.columns if c.key not in r.hidden}
    pk = _pk(r.model)
    stmt = apply_sort(stmt, r.model, params.sort, sortable, default=f"-{pk}" if pk == "id" else pk)
    page = paginate(db, stmt, params)
    page["items"] = [to_dict(o, exclude=r.hidden) for o in page["items"]]
    return page


@router.get("/{name}/export")
def export_rows(name: str, request: Request, format: str = Query("csv", pattern="^(csv|xlsx)$"), q: str | None = None,
                include_archived: bool = False, db: Session = Depends(get_db), user: M.User = Depends(current_user)):
    r = _res(name, user, "read")
    stmt = _query(r, request, q, include_archived).limit(100_000)
    cols = [m["name"] for m in fields_meta(r)]
    audit(db, "admin.export", actor_id=user.id, entity=name, data={"format": format, "q": q})
    db.commit()

    def cell(v):
        if isinstance(v, (list, dict)):
            return ";".join(map(str, v)) if isinstance(v, list) else str(v)
        return "" if v is None else v

    if format == "csv":
        def gen():
            buf = io.StringIO()
            w = csv.writer(buf)
            w.writerow(cols)
            yield buf.getvalue()
            for obj in db.scalars(stmt).yield_per(1000):
                buf.seek(0)
                buf.truncate()
                d = to_dict(obj)
                w.writerow([cell(d.get(c)) for c in cols])
                yield buf.getvalue()
        return StreamingResponse(gen(), media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})
    from openpyxl import Workbook

    wb = Workbook(write_only=True)
    ws = wb.create_sheet(name[:30])
    ws.append(cols)
    for obj in db.scalars(stmt).yield_per(1000):
        d = to_dict(obj)
        ws.append([cell(d.get(c)) for c in cols])
    out = io.BytesIO()
    wb.save(out)
    out.seek(0)
    return StreamingResponse(out, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                             headers={"Content-Disposition": f'attachment; filename="{name}.xlsx"'})


@router.get("/{name}/{pk}")
def get_row(name: str, pk: str, db: Session = Depends(get_db), user: M.User = Depends(current_user)):
    r = _res(name, user, "read")
    return to_dict(_get(db, r, pk), exclude=r.hidden)


@router.get("/{name}/{pk}/history")
def row_history(name: str, pk: str, db: Session = Depends(get_db), user: M.User = Depends(current_user)):
    r = _res(name, user, "read")
    obj = _get(db, r, pk)
    rows = db.scalars(select(M.RecordVersion).where(M.RecordVersion.entity == r.model.__tablename__,
                                                    M.RecordVersion.entity_id == str(getattr(obj, _pk(r.model)))).order_by(M.RecordVersion.id.desc()).limit(200))
    return [to_dict(x) for x in rows]


@router.post("/{name}", status_code=201)
def create_row(name: str, request: Request, data: dict = Body(...), db: Session = Depends(get_db), user: M.User = Depends(current_user)):
    r = _res(name, user, "write")
    if not r.allow_create:
        raise Forbidden("Records of this type cannot be created here.")
    clean = validate_payload(r, data, creating=True)
    for k in ("publish_status", "verification_status"):
        clean.pop(k, None)  # new data always starts as draft/unverified
    obj = r.model(**clean)
    db.add(obj)
    db.flush()
    record_version(db, obj, "create", actor_id=user.id)
    audit(db, "admin.create", actor_id=user.id, entity=name, entity_id=getattr(obj, _pk(r.model)), data=clean, ip=client_ip(request))
    db.commit()
    return to_dict(obj, exclude=r.hidden)


@router.patch("/{name}/{pk}")
def update_row(name: str, pk: str, request: Request, data: dict = Body(...), db: Session = Depends(get_db), user: M.User = Depends(current_user)):
    r = _res(name, user, "write")
    obj = _get(db, r, pk)
    expected = data.pop("_version", None)
    if expected is not None and hasattr(obj, "version") and int(expected) != obj.version:
        raise AppError("This record was changed by someone else. Reload and try again.", code="version_conflict", status_code=409)
    clean = validate_payload(r, data, creating=False)
    before = snapshot(obj)
    changed = {k: v for k, v in clean.items() if getattr(obj, k) != v}
    for k, v in changed.items():
        setattr(obj, k, v)
    if changed and hasattr(obj, "version"):
        obj.version = (obj.version or 1) + 1
        if hasattr(obj, "verification_status") and obj.verification_status == "verified":
            obj.verification_status = "unverified"  # edits require re-verification
    db.flush()
    if changed:
        record_version(db, obj, "update", actor_id=user.id, before=before)
        audit(db, "admin.update", actor_id=user.id, entity=name, entity_id=pk, data=changed, ip=client_ip(request))
    db.commit()
    return to_dict(obj, exclude=r.hidden)


@router.delete("/{name}/{pk}")
def delete_row(name: str, pk: str, request: Request, hard: bool = False, reason: str | None = None,
               db: Session = Depends(get_db), user: M.User = Depends(current_user)):
    r = _res(name, user, "write")
    if not r.allow_delete:
        raise Forbidden("Records of this type cannot be deleted.")
    obj = _get(db, r, pk)
    if hasattr(obj, "deleted_at") and not hard:
        obj.deleted_at = utcnow()
        if hasattr(obj, "publish_status"):
            obj.publish_status = "archived"
        record_version(db, obj, "archive", actor_id=user.id, reason=reason)
        action = "archived"
    else:
        if hasattr(obj, "publish_status") and obj.publish_status == "published":
            raise AppError("Unpublish or archive a published record before deleting it permanently.", code="delete_published", status_code=409)
        record_version(db, obj, "delete", actor_id=user.id, before=snapshot(obj), reason=reason)
        db.delete(obj)
        action = "deleted"
    audit(db, f"admin.{action}", actor_id=user.id, entity=name, entity_id=pk, data={"reason": reason}, ip=client_ip(request))
    db.commit()
    return {"status": action}


@router.post("/{name}/{pk}/restore")
def restore_row(name: str, pk: str, db: Session = Depends(get_db), user: M.User = Depends(current_user)):
    r = _res(name, user, "write")
    obj = _get(db, r, pk)
    if not hasattr(obj, "deleted_at") or obj.deleted_at is None:
        raise AppError("Record is not archived.", code="not_archived")
    obj.deleted_at = None
    if hasattr(obj, "publish_status"):
        obj.publish_status = "draft"
    record_version(db, obj, "restore", actor_id=user.id)
    audit(db, "admin.restore", actor_id=user.id, entity=name, entity_id=pk)
    db.commit()
    return to_dict(obj, exclude=r.hidden)


def _set_status(db: Session, r: Resource, obj, user: M.User, *, publish: str | None = None, verify: str | None = None, reason: str | None = None):
    before = snapshot(obj)
    if publish:
        if publish == "published" and hasattr(obj, "verification_status") and obj.verification_status != "verified":
            raise AppError("Only verified records can be published. Verify it first.", code="not_verified", status_code=409)
        if publish == "published" and getattr(obj, "deleted_at", None):
            raise AppError("Restore the record before publishing.", code="archived")
        obj.publish_status = publish
    if verify:
        obj.verification_status = verify
        obj.verified_by_id, obj.verified_at = user.id, utcnow()
    record_version(db, obj, publish or verify, actor_id=user.id, before=before, reason=reason)


@router.post("/{name}/{pk}/status")
def change_status(name: str, pk: str, body: dict = Body(...), db: Session = Depends(get_db), user: M.User = Depends(current_user)):
    publish, verify = body.get("publish_status"), body.get("verification_status")
    r = _res(name, user, "publish" if publish else "verify")
    if publish and publish not in P or verify and verify not in V:
        raise AppError("Invalid status.", code="invalid_status")
    obj = _get(db, r, pk)
    if not hasattr(obj, "publish_status"):
        raise AppError("This resource has no publication workflow.")
    if verify:
        _res(name, user, "verify")
    _set_status(db, r, obj, user, publish=publish, verify=verify, reason=body.get("reason"))
    audit(db, "admin.status", actor_id=user.id, entity=name, entity_id=pk, data=body)
    db.commit()
    return to_dict(obj, exclude=r.hidden)


@router.post("/{name}/bulk")
def bulk_action(name: str, body: dict = Body(...), db: Session = Depends(get_db), user: M.User = Depends(current_user)):
    """body: {ids: [...], action: update|archive|restore|publish|unpublish|verify|reject, values?: {...}}"""
    ids = body.get("ids") or []
    action = body.get("action")
    if not ids or len(ids) > 1000:
        raise AppError("Select between 1 and 1000 records.", code="bulk_size")
    need = {"publish": "publish", "unpublish": "publish", "verify": "verify", "reject": "verify", "conflict": "verify"}.get(action, "write")
    r = _res(name, user, need)
    values = validate_payload(r, body.get("values") or {}, creating=False) if action == "update" else {}
    done, failed = 0, []
    for pk in ids:
        try:
            with db.begin_nested():
                obj = _get(db, r, str(pk))
                if action == "update":
                    before = snapshot(obj)
                    for k, v in values.items():
                        setattr(obj, k, v)
                    if hasattr(obj, "version"):
                        obj.version += 1
                    record_version(db, obj, "update", actor_id=user.id, before=before, reason="bulk")
                elif action == "archive" and hasattr(obj, "deleted_at"):
                    obj.deleted_at = utcnow()
                    if hasattr(obj, "publish_status"):
                        obj.publish_status = "archived"
                    record_version(db, obj, "archive", actor_id=user.id, reason="bulk")
                elif action == "restore" and hasattr(obj, "deleted_at"):
                    obj.deleted_at = None
                    if hasattr(obj, "publish_status"):
                        obj.publish_status = "draft"
                elif action in ("publish", "unpublish"):
                    _set_status(db, r, obj, user, publish="published" if action == "publish" else "unpublished", reason="bulk")
                elif action in ("verify", "reject", "conflict"):
                    _set_status(db, r, obj, user, verify={"verify": "verified", "reject": "rejected", "conflict": "conflict"}[action], reason="bulk")
                else:
                    raise AppError("Unsupported bulk action.")
                done += 1
        except AppError as exc:
            failed.append({"id": pk, "error": exc.message})
    audit(db, "admin.bulk", actor_id=user.id, entity=name, data={"action": action, "count": done, "failed": len(failed)})
    db.commit()
    return {"done": done, "failed": failed}
