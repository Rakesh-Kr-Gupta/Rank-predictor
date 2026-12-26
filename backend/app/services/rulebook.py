"""Single-page State Rule Book evaluator and smart counselling advisory generator.

Implements deterministic rules per state across the 4 medical college categories:
1. Central Government / Autonomous (MCC) - no state domicile restriction
2. Deemed Universities (MCC) - private universities under central MCC rules, higher fees
3. State Government - 15% AIQ (all India via MCC) + 85% State Quota (domicile-restricted)
4. State Private - governed by state authority, NO 15% AIQ, state domicile & NRI rules apply
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import decrypt_str
from app.models import AIProvider, College, State, StateRuleBook

log = logging.getLogger("app.rulebook")

CENTRAL_TYPES = {"central", "aiims", "jipmer", "esic", "afmc"}
CENTRAL_QUOTAS = {"AIIMS", "CENTRAL", "JIPMER", "AFMC", "ESIC_IP"}


def college_category_group(institution_type: str) -> str:
    if institution_type in CENTRAL_TYPES:
        return "Central Government (MCC)"
    if institution_type == "deemed":
        return "Deemed University (MCC)"
    if institution_type == "government":
        return "State Government"
    return "State Private"


def active_rule_books(
    db: Session,
    *,
    exam_code: str = "NEET_UG",
    course_code: str = "MBBS",
    year: int | None = None,
) -> dict[str, StateRuleBook]:
    """Return latest published StateRuleBook keyed by state_code."""
    stmt = (
        select(StateRuleBook)
        .where(
            StateRuleBook.exam_code == exam_code,
            StateRuleBook.course_code == course_code,
            StateRuleBook.publish_status == "published",
            StateRuleBook.deleted_at.is_(None),
        )
        .order_by(StateRuleBook.effective_year.desc())
    )
    if year:
        stmt = stmt.where(StateRuleBook.effective_year <= year)
    books: dict[str, StateRuleBook] = {}
    for rb in db.scalars(stmt):
        if rb.state_code not in books:
            books[rb.state_code] = rb
    return books


def serialize_rule_book(rb: StateRuleBook, state_name: str | None = None) -> dict[str, Any]:
    return {
        "id": rb.id,
        "state_code": rb.state_code,
        "state_name": state_name or rb.state_code,
        "exam_code": rb.exam_code,
        "course_code": rb.course_code,
        "effective_year": rb.effective_year,
        "authority_code": rb.authority_code,
        "state_policy": rb.state_policy,
        "aiq_percent": rb.aiq_percent,
        "state_quota_percent": rb.state_quota_percent,
        "private_aiq_applicable": rb.private_aiq_applicable,
        "nri_quota_percent": rb.nri_quota_percent,
        "summary": rb.summary,
        "rules_payload": rb.rules_payload or {},
        "verification_status": rb.verification_status,
    }


def evaluate_option_against_rulebook(
    *,
    college: College,
    quota_code: str,
    authority_code: str,
    domicile_state: str | None,
    requested_round: str | None,
    nri_eligible: bool,
    rank: int,
    cutoffs: list[Any],
    rule_book: StateRuleBook | None,
) -> dict[str, Any]:
    """Evaluate college type, quota, domicile, and round rules.

    Returns structured metadata:
      category_group, round_eligibility, eligibility_badge, hard_blocked,
      concerns (list[str]), block_reasons (list[str]), smart_note (str | None)
    """
    cat_group = college_category_group(college.institution_type)
    concerns: list[str] = []
    block_reasons: list[str] = []
    round_eligibility = "All counselling rounds"
    badge = cat_group
    smart_note: str | None = None

    latest = cutoffs[0] if cutoffs else None
    hist_hint = (
        f"Published {latest.year} {latest.round} closing rank was {latest.closing_rank:,} vs your AIR {rank:,}."
        if latest and latest.closing_rank
        else None
    )

    # 1. Central Government / AIIMS / JIPMER / ESIC / AFMC
    if college.institution_type in CENTRAL_TYPES or quota_code in CENTRAL_QUOTAS:
        round_eligibility = "All rounds via MCC (No domicile restriction)"
        badge = "Central · Open to All India"
        smart_note = (
            f"Central institution ({authority_code}): no state domicile required — candidates from any state can apply on AIR merit. "
            + (hist_hint or "")
        ).strip()
        return {
            "category_group": cat_group,
            "round_eligibility": round_eligibility,
            "eligibility_badge": badge,
            "hard_blocked": False,
            "concerns": concerns,
            "block_reasons": block_reasons,
            "smart_note": smart_note,
        }

    # 2. Deemed Universities (MCC governed)
    if college.institution_type == "deemed" or quota_code == "DEEMED":
        round_eligibility = "All rounds via MCC (No domicile restriction)"
        badge = "Deemed · MCC Open"
        smart_note = (
            "Deemed university governed by central MCC rules (not state domicile rules), typically with higher annual tuition than regular state private seats. "
            + (hist_hint or "")
        ).strip()
        return {
            "category_group": cat_group,
            "round_eligibility": round_eligibility,
            "eligibility_badge": badge,
            "hard_blocked": False,
            "concerns": concerns,
            "block_reasons": block_reasons,
            "smart_note": smart_note,
        }

    # 3. Private colleges NEVER have 15% AIQ under state rule books
    if college.institution_type == "private" and quota_code == "AIQ" and rule_book is not None and not rule_book.private_aiq_applicable:
        block_reasons.append("15% All India Quota (AIQ) applies only to Government medical colleges, not private colleges.")
        return {
            "category_group": cat_group,
            "round_eligibility": "Not applicable",
            "eligibility_badge": "No AIQ in Private",
            "hard_blocked": True,
            "concerns": concerns,
            "block_reasons": block_reasons,
            "smart_note": "15% AIQ is restricted to government medical colleges; outside-state seats in private colleges depend on state round/NRI rules.",
        }

    # 4. State Government Colleges
    if college.institution_type == "government":
        if quota_code == "AIQ":
            aiq_pct = rule_book.aiq_percent if rule_book else 15
            round_eligibility = f"{aiq_pct}% AIQ via MCC (All India, R1–Stray)"
            badge = f"{aiq_pct}% AIQ · Open to All"
            smart_note = (
                f"State government college under {aiq_pct}% All India Quota ({authority_code}): open to candidates from every state without {college.state_code} domicile. "
                + (hist_hint or "")
            ).strip()
            return {
                "category_group": cat_group,
                "round_eligibility": round_eligibility,
                "eligibility_badge": badge,
                "hard_blocked": False,
                "concerns": concerns,
                "block_reasons": block_reasons,
                "smart_note": smart_note,
            }

        # State Quota (85%) in Government colleges
        sq_pct = rule_book.state_quota_percent if rule_book else 85
        if not domicile_state:
            badge = f"{sq_pct}% State Quota · {college.state_code} Domicile"
            round_eligibility = f"{sq_pct}% State Quota (Domicile required)"
            concerns.append(f"This {sq_pct}% state quota requires {college.state_code} domicile; set your domicile state to confirm.")
            smart_note = f"{sq_pct}% state quota seats in {college.state_code} government colleges are reserved for {college.state_code} domicile students; outside-state candidates must use the 15% AIQ pool."
        elif domicile_state == college.state_code:
            badge = f"{sq_pct}% State Quota · Domicile Match"
            round_eligibility = "All state rounds (R1, R2, Mop-Up, Stray)"
            smart_note = (
                f"Eligible under {college.state_code} {sq_pct}% state quota with your {domicile_state} domicile across all state rounds. "
                + (hist_hint or "")
            ).strip()
        else:
            badge = f"Blocked · {college.state_code} Domicile Only"
            round_eligibility = f"Restricted to {college.state_code} domicile only"
            msg = (
                f"{sq_pct}% State Quota in {college.state_code} government colleges is strictly reserved for {college.state_code} domicile students "
                f"(your domicile is {domicile_state}). Outside-state students can enter only via 15% AIQ (MCC)."
            )
            if rule_book:
                block_reasons.append(msg)
                smart_note = msg
                return {
                    "category_group": cat_group,
                    "round_eligibility": round_eligibility,
                    "eligibility_badge": badge,
                    "hard_blocked": True,
                    "concerns": concerns,
                    "block_reasons": block_reasons,
                    "smart_note": smart_note,
                }
            concerns.append(msg)
            smart_note = msg

        return {
            "category_group": cat_group,
            "round_eligibility": round_eligibility,
            "eligibility_badge": badge,
            "hard_blocked": False,
            "concerns": concerns,
            "block_reasons": block_reasons,
            "smart_note": smart_note,
        }

    # 5. State Private Colleges (SQ / MGMT / OPEN_STATE / NRI)
    payload = (rule_book.rules_payload or {}) if rule_book else {}
    priv_rules = payload.get("state_private", {})
    non_dom_open_from = priv_rules.get("non_domicile_open_from_round")  # e.g. "MOPUP" or "R3"
    nri_open_non_dom = priv_rules.get("nri_open_to_non_domicile", True)

    if quota_code == "NRI":
        if nri_open_non_dom:
            round_eligibility = "NRI Quota (All rounds if NRI/OCI or foreign-sponsored)"
            badge = "NRI Quota · Non-Domicile Open"
            if not nri_eligible:
                concerns.append(
                    "NRI quota requires NRI/OCI status or sponsorship by an eligible NRI relative abroad; fees are typically ~2x–3x regular private tuition."
                )
            smart_note = (
                f"Outside-{college.state_code} candidates can apply in {college.state_code} private colleges via the NRI quota with valid foreign sponsorship. "
                + (hist_hint or "")
            ).strip()
        else:
            badge = "NRI Quota · State Restricted"
            concerns.append(f"Check {college.state_code} brochure for NRI domicile conditions.")
        return {
            "category_group": cat_group,
            "round_eligibility": round_eligibility,
            "eligibility_badge": badge,
            "hard_blocked": False,
            "concerns": concerns,
            "block_reasons": block_reasons,
            "smart_note": smart_note,
        }

    # Non-NRI private seat (SQ / MGMT / OPEN_STATE)
    if rule_book and rule_book.state_policy == "open_state":
        dom_req_sq = priv_rules.get("domicile_required_for_sq_private", True)
        if quota_code == "SQ" and dom_req_sq and domicile_state and domicile_state != college.state_code:
            badge = f"Blocked · {college.state_code} State Quota Only"
            round_eligibility = f"SQ requires {college.state_code} domicile; use Management/Open seat"
            msg = (
                f"{college.state_code} is an Open State for private Management/Open seats, but private State Quota (SQ) seats "
                f"require {college.state_code} domicile (your domicile is {domicile_state})."
            )
            block_reasons.append(msg)
            return {
                "category_group": cat_group,
                "round_eligibility": round_eligibility,
                "eligibility_badge": badge,
                "hard_blocked": True,
                "concerns": concerns,
                "block_reasons": block_reasons,
                "smart_note": msg,
            }
        badge = "Open State · Non-Domicile Open"
        round_eligibility = "All state rounds (R1–Stray) open nationwide"
        smart_note = (
            f"{college.state_code} is an Open State for private medical seats ({quota_code}): candidates from any Indian state can participate from Round 1 (no 15% AIQ applies). "
            + (hist_hint or "")
        ).strip()
    elif rule_book and rule_book.state_policy in ("closed_state", "round_conditional"):
        if not domicile_state:
            badge = f"Private · {college.state_code} Domicile R1/R2"
            round_eligibility = f"R1 & R2 {college.state_code} domicile only; {non_dom_open_from or 'later round'} leftover check"
            concerns.append(f"{college.state_code} private seats prioritize {college.state_code} domicile in initial rounds; set your domicile state to verify.")
            smart_note = f"{college.state_code} has no 15% AIQ in private colleges. Set your domicile state to see whether Round 1/2 or Mop-Up/NRI routes apply."
        elif domicile_state == college.state_code:
            badge = f"Private · {college.state_code} Domicile Eligible"
            round_eligibility = "All state rounds (R1, R2, Mop-Up, Stray)"
            smart_note = (
                f"With {domicile_state} domicile, you are eligible for regular {college.state_code} state private seats from Round 1 (no 15% AIQ applies). "
                + (hist_hint or "")
            ).strip()
        else:
            # Non-domicile student looking at closed-state private college
            early_rounds = {"R1", "R2"}
            if non_dom_open_from == "MOPUP":
                early_rounds.add("R3")
            if requested_round and requested_round in early_rounds:
                block_reasons.append(
                    f"Not eligible in {requested_round}: {college.state_code} private regular seats require {college.state_code} domicile in {requested_round}. "
                    f"Non-domicile students can apply only from {non_dom_open_from or 'Mop-Up/Stray'} for vacant seats or via NRI quota."
                )
                return {
                    "category_group": cat_group,
                    "round_eligibility": f"Blocked in {requested_round}; {non_dom_open_from or 'Mop-Up/Stray'} or NRI only",
                    "eligibility_badge": f"Blocked in {requested_round}",
                    "hard_blocked": True,
                    "concerns": concerns,
                    "block_reasons": block_reasons,
                    "smart_note": block_reasons[0],
                }
            if non_dom_open_from:
                round_eligibility = f"{non_dom_open_from} & Stray only (unfilled seats) · or NRI"
                badge = f"{non_dom_open_from}+ Only · Non-Domicile"
                concerns.append(
                    f"{college.state_code} is a closed state in R1/R2: with {domicile_state} domicile you are NOT eligible in initial rounds; "
                    f"you can participate only from {non_dom_open_from}/Stray for unfilled private seats (higher security deposit applies) or via NRI quota."
                )
                smart_note = (
                    f"Round-restricted option for {domicile_state} domicile: wait for {non_dom_open_from}/Stray vacancy list or check NRI quota. "
                    + (hist_hint or "")
                ).strip()
            else:
                badge = f"Blocked · {college.state_code} Domicile Only"
                round_eligibility = f"Normal private seats require {college.state_code} domicile; NRI only"
                block_reasons.append(
                    f"{college.state_code} state private seats have no 15% AIQ and require {college.state_code} domicile (outside-state students may apply only via NRI quota)."
                )
                return {
                    "category_group": cat_group,
                    "round_eligibility": round_eligibility,
                    "eligibility_badge": badge,
                    "hard_blocked": True,
                    "concerns": concerns,
                    "block_reasons": block_reasons,
                    "smart_note": block_reasons[0],
                }
    else:
        # Fallback when no rule book is published for that state yet
        smart_note = hist_hint

    return {
        "category_group": cat_group,
        "round_eligibility": round_eligibility,
        "eligibility_badge": badge,
        "hard_blocked": False,
        "concerns": concerns,
        "block_reasons": block_reasons,
        "smart_note": smart_note,
    }


def build_smart_advisory(
    db: Session,
    *,
    domicile_state: str | None,
    rank: int | None,
    marks: float | None,
    category_code: str,
    requested_round: str | None,
    options: list[dict[str, Any]],
    rule_books: dict[str, StateRuleBook],
    state_names: dict[str, str],
    focus_states: list[str] | None = None,
) -> dict[str, Any]:
    """Build deterministic smart counselling advisory from verified rule books and matched options."""
    covered_states = sorted(rule_books.keys())
    highlights: list[str] = []
    by_group: dict[str, int] = {}
    for o in options:
        if o.get("classification") != "not_eligible":
            grp = o.get("category_group") or "Other"
            by_group[grp] = by_group.get(grp, 0) + 1

    relevant = [c for c in (focus_states or []) if c in rule_books]
    if not relevant:
        opt_states = sorted({o["college"]["state_code"] for o in options if o.get("college", {}).get("state_code") in rule_books})
        relevant = opt_states[:5] or ([domicile_state] if domicile_state and domicile_state in rule_books else covered_states[:3])

    for st_code in relevant:
        rb = rule_books[st_code]
        st_name = state_names.get(st_code, st_code)
        if domicile_state == st_code:
            highlights.append(
                f"{st_name} ({st_code}) domicile match: You qualify for {rb.state_quota_percent}% state govt seats, 15% AIQ govt seats, and state private seats from Round 1."
            )
        elif domicile_state:
            priv = (rb.rules_payload or {}).get("state_private", {})
            open_from = priv.get("non_domicile_open_from_round")
            if rb.state_policy == "open_state":
                priv_note = "private Management/Open seats are OPEN to all-India candidates from Round 1 (no 15% AIQ), and NRI seats remain open with sponsorship."
            elif open_from:
                priv_note = f"private normal seats are closed in initial rounds and open only from {open_from}/Stray (vacant seats), while NRI quota remains open with foreign sponsorship."
            else:
                priv_note = "normal private seats require home domicile; check NRI/central/deemed pathways."
            highlights.append(
                f"{st_name} ({st_code}) for {state_names.get(domicile_state, domicile_state)} domicile: Central/AIIMS & {rb.aiq_percent}% AIQ govt seats are open via MCC, "
                f"{rb.state_quota_percent}% state govt seats are blocked, and {priv_note}"
            )
        else:
            highlights.append(
                f"{st_name} ({st_code}) rule book active ({rb.state_policy.replace('_', ' ')}): {rb.aiq_percent}% AIQ (govt only) is open nationwide; select your domicile state for exact R1/R2 vs later-round filtering."
            )

    if len(covered_states) > len(relevant):
        highlights.append(
            f"Rule summaries are available for {len(covered_states)} states/UTs; unverified ones only raise warnings and never exclude a seat."
        )

    if rank is not None:
        elig_opts = [o for o in options if o.get("classification") in ("strong_match", "competitive", "aspirational")]
        round_restricted = [
            o for o in options
            if o.get("classification") == "eligibility_concern"
            and ("Mop-Up" in (o.get("round_eligibility") or "") or "MOPUP" in (o.get("eligibility_badge") or ""))
        ]
        if round_restricted:
            highlights.append(
                f"Round-conditional alert: {len(round_restricted)} private option(s) are blocked in Round 1 & 2 for your domicile but can open in later Mop-Up/Stray vacancy rounds."
            )
        if marks is not None:
            highlights.append(
                f"Analysis evaluated AIR {rank:,} (score {marks:g}, category {category_code}"
                + (f", round {requested_round}" if requested_round else "")
                + f") across {len(elig_opts)} directly eligible match(es)."
            )

    return {
        "mode": "rule_book_deterministic",
        "covered_rule_book_states": covered_states,
        "eligible_by_college_category": by_group,
        "highlights": highlights,
    }


def _provider_chain(db: Session) -> list[dict[str, Any]]:
    chain: list[dict[str, Any]] = []
    for p in db.scalars(select(AIProvider).where(AIProvider.is_active.is_(True)).order_by(AIProvider.priority)):
        key = decrypt_str(p.api_key_enc) if p.api_key_enc else None
        if p.kind == "gemini" and (key or settings.gemini_api_key):
            chain.append({"kind": "gemini", "model": p.model, "api_key": key or settings.gemini_api_key, "base_url": p.base_url})
        elif p.kind == "anthropic" and (key or settings.anthropic_api_key):
            chain.append({"kind": "anthropic", "model": p.model, "api_key": key or settings.anthropic_api_key, "base_url": p.base_url})
    if not chain and settings.gemini_api_key:
        chain.append({"kind": "gemini", "model": settings.gemini_default_model, "api_key": settings.gemini_api_key, "base_url": None})
    if not chain and settings.anthropic_api_key:
        chain.append({"kind": "anthropic", "model": settings.ai_default_model, "api_key": settings.anthropic_api_key, "base_url": None})
    return chain


def call_gemini_text(
    api_key: str,
    model: str,
    *,
    system_prompt: str,
    user_prompt: str,
    max_tokens: int = 600,
    base_url: str | None = None,
) -> str:
    """Call Google Gemini generateContent REST API and return plain text."""
    import httpx

    root = (base_url or "https://generativelanguage.googleapis.com").rstrip("/")
    url = f"{root}/v1beta/models/{model}:generateContent"
    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": {"maxOutputTokens": max(max_tokens, 1500), "temperature": 0.4},
    }
    resp = httpx.post(url, headers={"x-goog-api-key": api_key, "Content-Type": "application/json"}, json=payload, timeout=35.0)
    resp.raise_for_status()
    data = resp.json()
    parts = (((data.get("candidates") or [{}])[0].get("content") or {}).get("parts") or [])
    return "\n".join(p.get("text", "") for p in parts if p.get("text")).strip()


def _call_llm_text(prov: dict[str, Any], *, system_prompt: str, user_prompt: str, max_tokens: int = 600) -> str:
    if prov.get("kind") == "gemini":
        return call_gemini_text(
            prov["api_key"],
            prov["model"],
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            max_tokens=max_tokens,
            base_url=prov.get("base_url"),
        )
    import anthropic

    client = anthropic.Anthropic(api_key=prov["api_key"], base_url=prov.get("base_url") or None, timeout=20.0)
    resp = client.messages.create(
        model=prov["model"],
        max_tokens=max_tokens,
        system=system_prompt,
        messages=[{"role": "user", "content": user_prompt}],
    )
    return "\n".join(b.text for b in resp.content if getattr(b, "type", None) == "text" and getattr(b, "text", None)).strip()


_AMBIGUOUS_CODES = {"AN", "AS", "LA", "OR", "KA", "GA"}
_STATE_ALIASES = {
    "madhya pradesh": "MP", "uttar pradesh": "UP", "andhra pradesh": "AP", "arunachal pradesh": "AR",
    "himachal pradesh": "HP", "west bengal": "WB", "tamil nadu": "TN", "jammu and kashmir": "JK",
    "jammu & kashmir": "JK", "j&k": "JK", "andaman": "AN", "dadra": "DH", "daman": "DH",
    "pondicherry": "PY", "puducherry": "PY", "orissa": "OD", "odisha": "OD", "bengal": "WB",
    "uttarakhand": "UK", "uttaranchal": "UK", "chhattisgarh": "CG", "rajsthan": "RJ", "rajasthan": "RJ",
    "karnataka": "KA", "maharashtra": "MH", "gujarat": "GJ", "haryana": "HR", "bihar": "BR",
    "kerala": "KL", "punjab": "PB", "telangana": "TS", "assam": "AS", "jharkhand": "JH",
    "delhi": "DL", "chandigarh": "CH", "goa": "GA", "sikkim": "SK", "tripura": "TR",
    "manipur": "MN", "meghalaya": "ML", "mizoram": "MZ", "nagaland": "NL", "ladakh": "LA", "lakshadweep": "LD",
}


def extract_state_codes(db: Session, text: str) -> list[str]:
    """Identify Indian state/UT codes mentioned by full name, alias, or unambiguous code in sentence order."""
    q_low = text.lower()
    hits: dict[str, int] = {}
    states = db.scalars(select(State)).all()

    for alias, code in _STATE_ALIASES.items():
        m = re.search(rf"\b{re.escape(alias)}\b", q_low)
        if m:
            hits[code] = min(hits.get(code, m.start()), m.start())
    for st in states:
        idx = q_low.find(st.name.lower())
        if idx != -1:
            hits[st.code] = min(hits.get(st.code, idx), idx)
    for st in states:
        if st.code in hits:
            continue
        # Avoid matching lowercase English/Hinglish words ("an", "as", "la", "ka", "ga", "mop up")
        if st.code in _AMBIGUOUS_CODES:
            m = re.search(rf"\b{st.code}\b", text)
        elif st.code == "UP":
            m = re.search(r"\bUP\b", text) or re.search(r"(?<!\bmop )(?<!\bsign )(?<!\bset )(?<!\bfollow )\bup\b", q_low)
        else:
            m = re.search(rf"\b{st.code.lower()}\b", q_low)
        if m:
            hits[st.code] = m.start()
    return [code for code, _pos in sorted(hits.items(), key=lambda kv: kv[1])]


def generate_ai_rule_advisory(
    db: Session,
    *,
    student_context: dict[str, Any],
    rule_book: dict[str, Any],
    matched_summary: dict[str, Any],
) -> dict[str, Any]:
    """Generate an optional LLM explanation strictly grounded in a published StateRuleBook and engine output.

    Falls back cleanly to deterministic rule-book notes when no AI provider key is configured.
    """
    chain = _provider_chain(db)

    fallback_lines = [
        f"State Rule Book ({rule_book['state_name']} · {rule_book['effective_year']}): {rule_book['summary']}",
        *(matched_summary.get("highlights") or []),
    ]

    if not chain:
        return {
            "mode": "rule_engine_only",
            "state_code": rule_book["state_code"],
            "advisory": "\n".join(fallback_lines),
            "note": "Generated from verified State Rule Book and cutoff engine (live LLM key not configured).",
        }

    for prov in chain:
        try:
            sys_prompt = (
                "You are PraveshIQ Counselling Rule Advisor. Explain the student's eligibility for this state using ONLY the JSON below. "
                "Cover Central/AIIMS, State Govt 15% AIQ vs 85% State Quota, State Private rules (no 15% AIQ), Round 1/2 vs Mop-Up/Stray opening, and NRI quota if relevant. "
                "Keep it concise (4-6 bullet points), factual, never invent rules or cutoffs outside the JSON."
            )
            user_prompt = json.dumps({"student": student_context, "rule_book": rule_book, "analysis_summary": matched_summary}, default=str)[:10000]
            txt = _call_llm_text(prov, system_prompt=sys_prompt, user_prompt=user_prompt, max_tokens=500)
            if txt:
                return {
                    "mode": "ai_grounded",
                    "state_code": rule_book["state_code"],
                    "advisory": txt,
                    "note": f"AI advisory grounded in verified {rule_book['state_code']} Rule Book ({prov['model']}).",
                }
        except Exception as exc:
            log.warning("AI advisory fallback to deterministic rule book: %s", exc)
    return {
        "mode": "rule_engine_only",
        "state_code": rule_book["state_code"],
        "advisory": "\n".join(fallback_lines),
        "note": "Generated from verified State Rule Book and cutoff engine.",
    }


def public_chat_reply(
    db: Session,
    *,
    message: str,
    context_state: str | None = None,
    domicile_state: str | None = None,
    rank_val: int | None = None,
    marks_val: float | None = None,
) -> dict[str, Any]:
    """Answer counselling, 4-category, state rule book, or predictor questions for the chat widget.

    Uses configured LLM when available; otherwise replies deterministically from the 36 published
    StateRuleBooks and database status without hallucinating colleges or cutoffs.
    """
    from app.models import Cutoff
    from app.services import rank as rank_svc

    books = active_rule_books(db)
    states_map = {s.code: s.name for s in db.scalars(select(State))}
    mentioned = extract_state_codes(db, message)
    if not mentioned and context_state and context_state.upper() in books:
        mentioned = [context_state.upper()]

    # Detect numeric marks/rank in message if not passed explicitly
    q_low = message.lower()
    if marks_val is None:
        m = re.search(r"\b(\d{2,3}(?:\.\d+)?)\s*(?:marks?|score|ank|number)\b", q_low)
        if m and float(m.group(1)) <= 720:
            marks_val = float(m.group(1))
    if rank_val is None:
        r = re.search(r"\b(?:rank|air)\s*[:#-]?\s*(\d{2,7})\b", q_low)
        if r:
            rank_val = int(r.group(1))

    # Build grounded context payload for LLM or deterministic response
    matched_books = [serialize_rule_book(books[c], states_map.get(c)) for c in mentioned[:3] if c in books]
    college_count = db.query(College).filter(College.publish_status == "published", College.deleted_at.is_(None)).count()
    cutoff_count = db.query(Cutoff).filter(Cutoff.publish_status == "published", Cutoff.deleted_at.is_(None)).count()
    rank_pred = rank_svc.predict(db, exam_code="NEET_UG", marks=marks_val) if marks_val is not None else None

    chain = _provider_chain(db)
    for prov in chain:
        try:
            ctx_json = json.dumps({
                "question": message,
                "domicile_state": domicile_state,
                "matched_state_rule_books": matched_books,
                "total_rule_books_published": len(books),
                "published_colleges_in_db": college_count,
                "published_cutoffs_in_db": cutoff_count,
                "rank_prediction": rank_pred,
            }, default=str)[:12000]
            sys_txt = (
                "You are PraveshIQ Gemini AI Assistant. You can answer ANY question the user asks (general knowledge, "
                "study guidance, career questions, or Indian NEET medical admissions) clearly and helpfully in the user's "
                "language (Hinglish, Hindi, or English). When answering about NEET state counselling rules, quotas, or "
                "eligibility, rely accurately on the Verified Context JSON (36 State Rule Books). If published_colleges_in_db is 0, "
                "never invent specific college cutoffs; clearly state college/cutoff data is not uploaded yet while giving helpful rule guidance."
            )
            txt = _call_llm_text(prov, system_prompt=sys_txt, user_prompt=f"Question: {message}\n\nVerified Context:\n{ctx_json}", max_tokens=700)
            if txt:
                return {"reply": txt, "mode": "ai_grounded", "provider": prov["kind"], "model": prov["model"], "states": mentioned[:3], "rule_books": matched_books}
        except Exception as exc:
            log.warning("Public chat LLM fallback (%s): %s", prov.get("kind"), exc)

    # Deterministic smart reply using verified rule books & DB counts
    parts: list[str] = []
    if rank_pred is not None:
        if rank_pred.get("status") == "ok":
            parts.append(
                f"**Estimated AIR for {marks_val:g} marks:** {rank_pred['range_low']:,} – {rank_pred['range_high']:,} "
                f"(most likely ~{rank_pred['point_estimate']:,}). _{rank_pred.get('disclaimer', '')}_"
            )
        else:
            parts.append(
                f"**Rank Predictor ({marks_val:g} marks):** Marks-vs-rank dataset is not uploaded in the database yet, so no estimate is available right now."
            )

    if matched_books:
        for rb in matched_books:
            pl = rb["rules_payload"] or {}
            rnds = pl.get("round_rules") or {}
            nri = pl.get("nri_rules") or {}
            lines = [
                f"### {rb['state_name']} ({rb['state_code']}) — {rb['state_policy'].replace('_', ' ').title()}",
                rb["summary"],
                f"- **Central / AIIMS & Deemed:** {pl.get('central_and_aiims', {}).get('note', 'MCC counselling, no domicile restriction.')}",
                f"- **State Govt:** {pl.get('state_government', {}).get('note', '')}",
                f"- **State Private:** {pl.get('state_private', {}).get('note', '')}",
            ]
            if rnds:
                lines.append("- **Rounds:** " + " | ".join(f"{k}: {v}" for k, v in rnds.items()))
            if nri.get("eligibility"):
                lines.append(f"- **NRI Quota:** {nri['eligibility']}")
            if pl.get("official_portal"):
                lines.append(f"- **Official Portal:** {pl['official_portal']}")
            parts.append("\n".join(lines))
    elif re.search(r"\b(hi|hello|hey|namaste|hlo|hlw|good morning|good afternoon|good evening)\b", q_low):
        parts.append(
            "Namaste! Main **PraveshIQ AI Bot** hoon. Aap mujhse NEET UG counselling, kisi bhi state ki 1-page Rule Book (MP, UP, Rajasthan, Karnataka, etc.), "
            "15% AIQ vs 85% State Quota, Private vs Govt vs Deemed vs AIIMS rules, ya NRI quota ke baare me kuch bhi pooch sakte ho."
        )
    elif any(w in q_low for w in ("konsa state", "kaunsa state", "kaun sa state", "special", "best state", "choose", "select state", "state konsa", "kahan apply", "kis state")):
        open_list = sorted(states_map.get(c, c) for c, b in books.items() if b.state_policy == "open_state")
        parts.append(
            "### NEET UG ke baad State kaise choose karein?\n"
            "1. **Apna Home Domicile State (Sabse Pehle):** Apne home state ki state counselling zaroor bharein kyunki wahan **85% State Quota** Govt seats (aur closed-state private seats) sirf home domicile ke liye hoti hain.\n"
            "2. **MCC 15% AIQ, AIIMS & Deemed:** Achhe marks/rank par bina domicile ke **MCC** se AIIMS, Central Universities aur pure India ke Govt colleges ki 15% AIQ seats choose kar sakte ho.\n"
            f"3. **Bahar ke Private Colleges (Open States):** Agar home state se bahar private MBBS lena ho to **Open States** best rehte hain jahan Round 1 se hi non-domicile allow hote hain: {', '.join(open_list)}.\n"
            "4. **Round-Conditional / Closed States:** **Rajasthan** me Round 3 se bahar ke students private seats le sakte hain, aur **Madhya Pradesh** me R1/R2 closed hone ke baad Mop-Up/Stray leftover ya NRI quota se entry milti hai."
        )
    elif any(w in q_low for w in ("open state", "open states", "closed state", "closed states", "which state", "kaunse state", "list of state", "states list")):
        open_list = sorted(states_map.get(c, c) for c, b in books.items() if b.state_policy == "open_state")
        cond_list = sorted(states_map.get(c, c) for c, b in books.items() if b.state_policy == "round_conditional")
        closed_list = sorted(states_map.get(c, c) for c, b in books.items() if b.state_policy == "closed_state")
        parts.append(
            f"### All {len(books)} Published State & UT Rule Books\n"
            f"- **Open States (Private seats open R1+):** {', '.join(open_list)}\n"
            f"- **Round-Conditional (R1/R2 domicile, R3+ open):** {', '.join(cond_list)}\n"
            f"- **Closed / UT Domicile States:** {', '.join(closed_list)}"
        )
    elif any(w in q_low for w in ("categor", "farak", "central", "deemed", "private", "govt", "government", "aiq", "nri", "4 ", "char")):
        parts.append(
            "### 4 Medical College Categories in India\n"
            "- **1. Central Govt / AIIMS (MCC):** Zero state domicile restriction — any Indian student can compete via All India Rank.\n"
            "- **2. Deemed Universities (MCC):** Private deemed institutions under central MCC rules (no state domicile block, higher tuition fees).\n"
            "- **3. State Government:** **15% AIQ** is open nationwide via MCC; **85% State Quota** is strictly reserved for state domicile candidates.\n"
            "- **4. State Private:** Governed by state counselling rules with **NO 15% AIQ**. Depending on the state rule book, seats are either **Open** from Round 1 (e.g., UP, KA, BR), **Round-Conditional** (e.g., RJ opens in R3), or **Closed** (e.g., MP R1/R2 domicile-only, Mop-Up/Stray & NRI open)."
        )
    elif any(w in q_low for w in ("fee", "fees", "kharcha", "budget", "cost", "paisa", "bond")):
        parts.append(
            "### Medical College Fees & Bond Overview\n"
            "- **Central / AIIMS:** Sabse kam fees (lagbhag ₹5,000–₹15,000/yr academic fee).\n"
            "- **State Govt:** Regulated state tuition (state ke hisab se ~₹10,000 se ₹1.5L/yr), kuch states me rural service bond hota hai.\n"
            "- **State Private:** State fee committee (jaise MP AFRC) decide karti hai (~₹7L se ₹18L+/yr state/management ke hisab se).\n"
            "- **Deemed Universities:** Usually ~₹18L se ₹28L+/yr.\n"
            "- **NRI Quota:** Regular private fee ka lagbhag 2x–3x hota hai aur foreign relative sponsorship lagti hai."
        )
    elif any(w in q_low for w in ("document", "documents", "kagaz", "certificate", "verify")):
        parts.append(
            "### Core NEET UG Counselling Documents\n"
            "- NEET UG Scorecard & Admit Card\n"
            "- Class 10 & Class 12 Marksheets + Passing Certificates\n"
            "- Domicile / Nativity Certificate (85% State Quota ke liye zaruri)\n"
            "- Category / EWS / PwD Certificate (agar applicable ho)\n"
            "- Aadhaar / Photo ID, Passport Photos, aur Allotment/Transfer letters\n"
            "- NRI Quota ke liye sponsor ka NRI/OCI proof, embassy certificate & sponsorship affidavit"
        )
    elif any(w in q_low for w in ("process", "kaise hota", "step", "counselling", "counseling", "choice filling", "round", "register")):
        parts.append(
            "### NEET UG Counselling Step-by-Step Process\n"
            "1. **MCC Registration:** AIIMS, Central Universities, Deemed Universities aur har State Govt ki 15% AIQ seats ke liye `mcc.nic.in` par register karein.\n"
            "2. **State DME Registration:** Apne domicile state ki 85% Govt seats aur Open States ki private seats ke liye alag state portal par register karein.\n"
            "3. **Choice Filling & Locking:** Preference order me colleges lock karein (Round 1 me free exit hoti hai; Round 2 me security deposit rules strict hote hain).\n"
            "4. **Round 3 / Mop-Up & Stray:** Bachi hui seats fill hoti hain; Rajasthan (R3) aur MP (Mop-Up/Stray) jaise states me non-domicile private rules yahan change hote hain."
        )
    else:
        parts.append(
            "Abhi main **Verified Rule Book Mode** me chal raha hoon (live external AI API key abhi Admin > AI Management me add nahi hai, isliye random general topics par free chat limited hai).\n\n"
            "Lekin NEET admissions aur sabhi **36 State Rule Books** par aap mujhse ye sab pooch sakte ho:\n"
            "- Kisi bhi state ka rule (jaise *\"MP ka rule\"*, *\"Rajasthan Round 3\"*, *\"UP open state\"*, *\"Gujarat domicile\"*)\n"
            "- NEET ke baad kaunsa state choose karein / Open vs Closed states\n"
            "- Fees, bond, documents, ya counselling process (Round 1, 2, Mop-Up)"
        )

    if college_count == 0 and (rank_val is not None or any(w in q_low for w in ("college list", "cutoff", "milega", "mil sakta"))):
        parts.append("_Note: Abhi database me college aur cutoff data empty rakha gaya hai (sirf 36 State Rule Books live hain). Data upload hone ke baad exact college cutoffs bhi yahin milenge._")

    return {"reply": "\n\n".join(parts), "mode": "rule_book_verified", "states": mentioned[:3], "rule_books": matched_books}
