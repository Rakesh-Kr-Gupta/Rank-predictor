"""Choice-list generation, validation and scenario simulation.

The engine orders options; it never submits or locks choices on an official portal. A student's
"confirm" only marks their own reviewed list as final for export.
"""
from __future__ import annotations

from dataclasses import replace

from sqlalchemy.orm import Session

from app.services.eligibility import CLASS_ORDER, StudentInput, analyse

STRATEGIES = {
    "preference_first": "Your preferred colleges first, then remaining options from most to least competitive.",
    "budget_first": "Options within your budget first (lowest estimated cost first), then the rest.",
    "government_first": "Government/central institutions first, then private and deemed.",
    "location_first": "Colleges in your preferred states first.",
    "historical_rank": "Most competitive (lowest historical closing rank) first, so better options are never placed below safer ones.",
    "broad": "All eligible options, aspirational to strong match, for maximum coverage.",
    "custom": "Your own order exactly as you arrange it.",
}
GOVT = {"government", "central", "aiims", "jipmer", "esic", "afmc"}


def _latest_closing(o: dict) -> int:
    return o["history"][0]["closing_rank"] if o["history"] else 10**9


def _cost(o: dict) -> int:
    f = o.get("fees") or {}
    return f.get("estimated_annual_total") or 10**12


def order_options(options: list[dict], strategy: str, s: StudentInput, preferred_college_ids: list[int] | None = None) -> list[dict]:
    opts = [o for o in options if o["classification"] not in ("not_eligible", "unlikely")]
    by_rank = sorted(opts, key=_latest_closing)
    if strategy == "historical_rank" or strategy == "broad":
        ordered = by_rank
    elif strategy == "preference_first":
        pref = preferred_college_ids or []
        idx = {cid: i for i, cid in enumerate(pref)}
        ordered = sorted(opts, key=lambda o: (0, idx[o["college"]["id"]]) if o["college"]["id"] in idx else (1, _latest_closing(o)))
    elif strategy == "budget_first":
        ordered = sorted(opts, key=lambda o: (0 if o.get("within_budget") else 1, _cost(o), _latest_closing(o)))
    elif strategy == "government_first":
        ordered = sorted(opts, key=lambda o: (0 if o["college"]["institution_type"] in GOVT else 1, _latest_closing(o)))
    elif strategy == "location_first":
        states = s.preferred_states or ([s.domicile_state] if s.domicile_state else [])
        ordered = sorted(opts, key=lambda o: (0 if o["college"]["state_code"] in states else 1, _latest_closing(o)))
    elif strategy == "custom":
        pref = preferred_college_ids or []
        idx = {cid: i for i, cid in enumerate(pref)}
        ordered = [o for o in sorted(opts, key=lambda o: idx.get(o["college"]["id"], 10**6)) if o["college"]["id"] in idx]
    else:
        raise ValueError(f"unknown strategy {strategy}")
    if strategy == "broad":
        return ordered
    # Non-broad strategies cap the list at a manageable size; students can add more manually.
    return ordered[:150]


def explain_item(o: dict, strategy: str, position: int) -> dict:
    why = [f"Position {position} under '{strategy}' strategy.", o["classification_label"] + "."]
    why += o["reasons"][:2]
    if o.get("concerns"):
        why += ["Concern: " + c for c in o["concerns"]]
    return {"why": why, "classification": o["classification"], "latest_closing_rank": _latest_closing(o) if o["history"] else None}


def validate_list(items: list[dict], *, authority_code: str, max_items: int | None = None) -> dict:
    """items: [{college_id, quota_code, authority_code, classification}] in order."""
    errors, warnings = [], []
    seen = set()
    for i, it in enumerate(items, 1):
        key = (it["college_id"], it["quota_code"])
        if key in seen:
            errors.append(f"Choice {i} is a duplicate.")
        seen.add(key)
        if it.get("authority_code") and it["authority_code"] != authority_code:
            errors.append(f"Choice {i} belongs to {it['authority_code']} counselling, not {authority_code}.")
        if it.get("classification") == "not_eligible":
            errors.append(f"Choice {i} is not eligible under verified rules.")
        if it.get("classification") == "eligibility_concern":
            warnings.append(f"Choice {i} has an unresolved eligibility concern — confirm with the official rules or a mentor.")
    if max_items and len(items) > max_items:
        errors.append(f"List has {len(items)} choices; the configured maximum is {max_items}.")
    classes = [it.get("classification") for it in items]
    if items and "strong_match" not in classes:
        warnings.append("No 'strong historical match' option in the list — consider adding safer options.")
    if items and all(c == "aspirational" for c in classes):
        warnings.append("All options are aspirational.")
    # an option placed below a historically much safer one is fine; flag the reverse (better option buried below safer)
    for i in range(1, len(items)):
        a, b = items[i - 1], items[i]
        if a.get("latest_closing_rank") and b.get("latest_closing_rank") and b["latest_closing_rank"] < a["latest_closing_rank"] * 0.5:
            warnings.append(f"Choice {i + 1} historically closed much earlier than choice {i}; if you prefer it, move it up — "
                            "allotment always gives your highest available preference.")
    if not items:
        errors.append("The list is empty.")
    return {"valid": not errors, "errors": errors, "warnings": warnings, "count": len(items)}


def simulate(db: Session, base: StudentInput, variants: list[dict]) -> dict:
    """Run the admission analysis for the base profile and each variant; report what changes."""
    def run(s: StudentInput) -> dict:
        r = analyse(db, s)
        return {"summary": r.get("summary", {}), "status": r["status"],
                "colleges": {(o["college"]["id"], o["quota_code"]): o["classification"] for o in r.get("options", [])}}

    base_res = run(base)
    out = {"base": {"input": _desc(base), "summary": base_res["summary"], "status": base_res["status"]}, "scenarios": []}
    allowed = {"institution_preference", "budget_per_year_inr", "preferred_states", "rank", "category_code", "quotas"}
    for v in variants[:6]:
        changes = {k: v[k] for k in v if k in allowed and k != "label"}
        s2 = replace(base, **changes)
        if "rank_shift_pct" in v and s2.rank:
            s2 = replace(s2, rank=int(s2.rank * (1 + float(v["rank_shift_pct"]) / 100)))
        r = run(s2)
        added = [k for k in r["colleges"] if k not in base_res["colleges"]]
        removed = [k for k in base_res["colleges"] if k not in r["colleges"]]
        changed = [k for k in r["colleges"] if k in base_res["colleges"] and r["colleges"][k] != base_res["colleges"][k]]
        out["scenarios"].append({
            "label": v.get("label") or ", ".join(f"{k}={changes[k]}" for k in changes),
            "input": _desc(s2), "summary": r["summary"], "status": r["status"],
            "added_options": len(added), "removed_options": len(removed), "reclassified": len(changed),
            "explanation": f"{len(added)} option(s) added, {len(removed)} removed and {len(changed)} reclassified compared with your current profile.",
        })
    return out


def _desc(s: StudentInput) -> dict:
    return {"rank": s.rank, "category": s.category_code, "domicile": s.domicile_state, "preference": s.institution_preference,
            "budget_per_year_inr": s.budget_per_year_inr, "preferred_states": s.preferred_states, "quotas": s.quotas}


__all__ = ["STRATEGIES", "order_options", "explain_item", "validate_list", "simulate", "CLASS_ORDER"]
