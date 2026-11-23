"""Dashboards and reports. Every figure is computed from database records at request time."""
from __future__ import annotations

from datetime import timedelta

from sqlalchemy import Integer, case, cast, distinct, func, select
from sqlalchemy.orm import Session

from app.core.db import utcnow
from app.models import (
    AIMessage,
    College,
    Cutoff,
    DataSource,
    ExamYearStat,
    FeeRecord,
    ImportJob,
    Job,
    MarksRankPoint,
    Order,
    Plan,
    RankPrediction,
    Refund,
    SavedCollege,
    SeatMatrixEntry,
    State,
    StudentDocument,
    Subscription,
    Ticket,
    UsageCounter,
    User,
)


def _count(db: Session, stmt) -> int:
    return int(db.scalar(stmt) or 0)


def overview(db: Session) -> dict:
    now = utcnow()
    d30 = now - timedelta(days=30)
    d7 = now - timedelta(days=7)
    users_by_role = dict(db.execute(select(User.role_key, func.count()).where(User.deleted_at.is_(None)).group_by(User.role_key)).all())
    popular = db.execute(select(College.name, func.count(SavedCollege.id).label("n")).join(SavedCollege, SavedCollege.college_id == College.id)
                         .group_by(College.name).order_by(func.count(SavedCollege.id).desc()).limit(10)).all()
    docs = dict(db.execute(select(StudentDocument.status, func.count()).where(StudentDocument.deleted_at.is_(None)).group_by(StudentDocument.status)).all())
    jobs = dict(db.execute(select(Job.status, func.count()).group_by(Job.status)).all())
    return {
        "generated_at": now.isoformat(),
        "users": {"total": sum(users_by_role.values()), "by_role": users_by_role,
                  "new_30d": _count(db, select(func.count()).select_from(User).where(User.created_at >= d30)),
                  "new_7d": _count(db, select(func.count()).select_from(User).where(User.created_at >= d7)),
                  "active_30d": _count(db, select(func.count()).select_from(User).where(User.last_login_at >= d30))},
        "usage": {"rank_predictions_30d": _count(db, select(func.count()).select_from(RankPrediction).where(RankPrediction.created_at >= d30)),
                  "ai_answers_30d": _count(db, select(func.count()).select_from(AIMessage).where(AIMessage.role == "assistant", AIMessage.created_at >= d30)),
                  "ai_tools_only_30d": _count(db, select(func.count()).select_from(AIMessage).where(AIMessage.mode == "tools_only", AIMessage.created_at >= d30)),
                  "searches_30d": _count(db, select(func.coalesce(func.sum(UsageCounter.count), 0)).where(UsageCounter.metric == "college_search",
                                                                                                       UsageCounter.day >= d30.date().isoformat()))},
        "popular_colleges": [{"name": n, "saves": c} for n, c in popular],
        "documents_by_status": docs,
        "open_tickets": _count(db, select(func.count()).select_from(Ticket).where(Ticket.status.in_(("open", "pending")))),
        "jobs_by_status": jobs,
        "failed_imports_30d": _count(db, select(func.count()).select_from(ImportJob).where(ImportJob.status == "failed", ImportJob.created_at >= d30)),
        "revenue": revenue(db, days=30),
    }


def revenue(db: Session, days: int = 30) -> dict:
    now = utcnow()
    start = now - timedelta(days=days)
    paid = select(Order).where(Order.status.in_(("paid", "refunded", "partially_refunded")), Order.paid_at >= start).subquery()
    gross = _count(db, select(func.coalesce(func.sum(paid.c.total_paise), 0)))
    tax = _count(db, select(func.coalesce(func.sum(paid.c.cgst_paise + paid.c.sgst_paise + paid.c.igst_paise), 0)))
    refunds = _count(db, select(func.coalesce(func.sum(Refund.amount_paise), 0)).where(Refund.status == "processed", Refund.processed_at >= start))
    orders = _count(db, select(func.count()).select_from(paid))
    buyers = _count(db, select(func.count(distinct(paid.c.user_id))))
    # MRR from active recurring subscriptions normalised to 30 days
    mrr = 0.0
    rows = db.execute(select(Plan.price_paise, Plan.billing_period_days, func.count(Subscription.id)).join(Subscription, Subscription.plan_id == Plan.id)
                      .where(Subscription.status == "active", Plan.kind.in_(("subscription", "institutional")), Plan.billing_period_days.is_not(None),
                             (Subscription.ends_at.is_(None)) | (Subscription.ends_at > now)).group_by(Plan.price_paise, Plan.billing_period_days)).all()
    for price, period, n in rows:
        mrr += price * 30 / max(1, period) * n
    active_subs = _count(db, select(func.count()).select_from(Subscription).where(Subscription.status == "active"))
    churned = _count(db, select(func.count()).select_from(Subscription).where(Subscription.status.in_(("expired", "cancelled", "refunded")),
                                                                              Subscription.updated_at >= start))
    students = _count(db, select(func.count()).select_from(User).where(User.role_key == "student", User.deleted_at.is_(None)))
    paying = _count(db, select(func.count(distinct(Order.user_id))).where(Order.status == "paid"))
    by_kind = db.execute(select(Plan.kind, func.coalesce(func.sum(Order.taxable_paise), 0)).join(Plan, Plan.id == Order.plan_id, isouter=True)
                         .where(Order.status.in_(("paid", "partially_refunded")), Order.paid_at >= start).group_by(Plan.kind)).all()
    by_day = db.execute(select(func.date(Order.paid_at), func.sum(Order.total_paise)).where(Order.status.in_(("paid", "partially_refunded", "refunded")),
                        Order.paid_at >= start).group_by(func.date(Order.paid_at)).order_by(func.date(Order.paid_at))).all()
    return {
        "period_days": days,
        "gross_paise": gross, "tax_paise": tax, "refunds_paise": refunds, "net_paise": gross - tax - refunds,
        "orders": orders, "paying_customers": buyers, "arpu_paise": round((gross - tax) / buyers) if buyers else 0,
        "mrr_paise": round(mrr), "arr_paise": round(mrr * 12), "active_subscriptions": active_subs,
        "churn_rate": round(churned / (active_subs + churned), 4) if (active_subs + churned) else 0.0,
        "free_to_paid_conversion": round(paying / students, 4) if students else 0.0,
        "refund_rate": round(refunds / gross, 4) if gross else 0.0,
        "by_kind": {(k or "mentor_session"): int(v) for k, v in by_kind},
        "by_day": [{"day": str(d), "total_paise": int(v)} for d, v in by_day],
        "note": "Customer acquisition cost requires marketing spend input (Settings → business.marketing_spend) and is not computed from transactions.",
    }


def data_completeness(db: Session) -> dict:
    def years(model, extra=None):
        stmt = select(model.year, func.count(), func.sum(cast(model.verification_status == "verified", Integer)),
                      func.sum(cast(model.publish_status == "published", Integer))).group_by(model.year).order_by(model.year)
        if extra is not None:
            stmt = stmt.where(extra)
        return [{"year": y, "records": n, "verified": int(v or 0), "published": int(p or 0)} for y, n, v, p in db.execute(stmt)]

    this_year = utcnow().year
    window = list(range(this_year - 15, this_year + 1))
    datasets = {
        "cutoffs": years(Cutoff, Cutoff.deleted_at.is_(None)),
        "seat_matrix": years(SeatMatrixEntry),
        "fees": years(FeeRecord, FeeRecord.deleted_at.is_(None)),
        "marks_rank": years(MarksRankPoint),
        "exam_stats": years(ExamYearStat),
    }
    out = {}
    for k, rows in datasets.items():
        have = {r["year"] for r in rows}
        out[k] = {"years": rows, "missing_years_last_15": [y for y in window if y not in have]}
    states = db.execute(select(State.code, State.name, func.count(College.id)).join(College, (College.state_code == State.code) & College.deleted_at.is_(None), isouter=True)
                        .group_by(State.code, State.name).order_by(State.name)).all()
    total_colleges = _count(db, select(func.count()).select_from(College).where(College.deleted_at.is_(None)))
    with_cutoffs = _count(db, select(func.count(distinct(Cutoff.college_id))))
    status_counts = {}
    for name, model in (("colleges", College), ("cutoffs", Cutoff), ("seat_matrix", SeatMatrixEntry), ("fees", FeeRecord), ("marks_rank", MarksRankPoint)):
        status_counts[name] = dict(db.execute(select(model.verification_status, func.count()).group_by(model.verification_status)).all())
    last_import = db.scalar(select(func.max(ImportJob.finished_at)).where(ImportJob.status == "completed"))
    sources = db.execute(select(DataSource.status, func.count()).group_by(DataSource.status)).all()
    return {
        "window": [window[0], window[-1]],
        "datasets": out,
        "colleges": {"total": total_colleges, "with_cutoffs": with_cutoffs, "without_cutoffs": total_colleges - with_cutoffs,
                     "published": _count(db, select(func.count()).select_from(College).where(College.publish_status == "published", College.deleted_at.is_(None)))},
        "states": [{"code": c, "name": n, "colleges": k} for c, n, k in states],
        "states_without_colleges": [n for c, n, k in states if k == 0],
        "verification": status_counts,
        "conflicts": sum(v.get("conflict", 0) for v in status_counts.values()),
        "unverified": sum(v.get("unverified", 0) for v in status_counts.values()),
        "last_successful_import": last_import.isoformat() if last_import else None,
        "sources_by_status": dict(sources),
        "note": "Missing years/states are shown exactly as they are. No records are generated to fill gaps.",
    }


def ai_quality(db: Session, days: int = 30) -> dict:
    start = utcnow() - timedelta(days=days)
    q = select(AIMessage).where(AIMessage.role == "assistant", AIMessage.created_at >= start).subquery()
    row = db.execute(select(func.count(), func.avg(q.c.latency_ms), func.sum(q.c.input_tokens), func.sum(q.c.output_tokens), func.sum(q.c.cost_usd),
                            func.sum(case((q.c.feedback == 1, 1), else_=0)), func.sum(case((q.c.feedback == -1, 1), else_=0)),
                            func.sum(case((q.c.mode == "tools_only", 1), else_=0)), func.sum(case((q.c.error.is_not(None), 1), else_=0)))).one()
    n = row[0] or 0
    p95 = db.scalar(select(func.percentile_cont(0.95).within_group(q.c.latency_ms)))
    with_cites = _count(db, select(func.count()).select_from(q).where(func.jsonb_array_length(q.c.citations) > 0))
    return {"answers": n, "avg_latency_ms": round(float(row[1] or 0)), "p95_latency_ms": round(float(p95 or 0)),
            "input_tokens": int(row[2] or 0), "output_tokens": int(row[3] or 0), "cost_usd": round(float(row[4] or 0), 4),
            "thumbs_up": int(row[5] or 0), "thumbs_down": int(row[6] or 0), "tools_only_answers": int(row[7] or 0),
            "provider_errors": int(row[8] or 0), "answers_with_citations": with_cites,
            "citation_rate": round(with_cites / n, 4) if n else 0.0}


def bump_usage(db: Session, user_key: str, metric: str, by: int = 1) -> int:
    from sqlalchemy.dialects.postgresql import insert

    day = utcnow().date().isoformat()
    stmt = insert(UsageCounter).values(user_key=user_key, metric=metric, day=day, count=by).on_conflict_do_update(
        index_elements=["user_key", "metric", "day"], set_={"count": UsageCounter.count + by}).returning(UsageCounter.count)
    return int(db.execute(stmt).scalar_one())


def usage_today(db: Session, user_key: str, metric: str) -> int:
    return int(db.scalar(select(UsageCounter.count).where(UsageCounter.user_key == user_key, UsageCounter.metric == metric,
                                                          UsageCounter.day == utcnow().date().isoformat())) or 0)
