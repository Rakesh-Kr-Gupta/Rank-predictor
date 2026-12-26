"""Statistical rank prediction engine.

Method (transparent, documented, evaluated):
 1. For every historical year with published (marks -> AIR) points, build a monotone curve
    log(rank) = f(marks) by linear interpolation between observed points (no extrapolation).
 2. Normalise each year's estimate by that year's appeared-candidate count: fraction = rank / appeared.
 3. Scale fractions to the target year's expected candidate count (provided, or the latest known year
    as an explicitly stated assumption).
 4. Point estimate = recency-weighted median across years; range = min..max across years widened by the
    model's measured leave-one-year-out error for the relevant rank band.
 5. Confidence is derived from number of years covering the score, cross-year spread and data density.

The LLM never produces ranks; it may only explain this engine's output.
"""
from __future__ import annotations

import hashlib
import math
from collections import defaultdict
from dataclasses import dataclass

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import utcnow
from app.models import ExamYearStat, MarksRankPoint, ModelVersion

MODEL_NAME = "rank-interp"
MODEL_VERSION = "1.0.0"
RECENCY_DECAY = 0.6
MIN_REL_BAND = 0.05
COVERAGE_TARGET = 0.8  # ranges are widened until this share of held-out past years falls inside them
BANDS = [(1, 1_000), (1_001, 10_000), (10_001, 50_000), (50_001, 200_000), (200_001, 10**9)]


@dataclass
class YearCurve:
    year: int
    marks: np.ndarray  # ascending
    log_rank: np.ndarray  # descending as marks ascend
    appeared: int | None
    n_points: int

    def covers(self, m: float) -> bool:
        return float(self.marks[0]) <= m <= float(self.marks[-1])

    def rank_at(self, m: float) -> float | None:
        if not self.covers(m):
            return None
        return float(math.exp(np.interp(m, self.marks, self.log_rank)))

    def density_near(self, m: float, window: float = 10.0) -> int:
        return int(np.sum(np.abs(self.marks - m) <= window))


def _build_curve(year: int, pts: list[tuple[float, int]], appeared: int | None) -> YearCurve | None:
    by_marks: dict[float, list[int]] = defaultdict(list)
    for m, r in pts:
        if r > 0:
            by_marks[float(m)].append(int(r))
    if len(by_marks) < 2:
        return None
    marks = np.array(sorted(by_marks))
    ranks = np.array([float(np.median(by_marks[m])) for m in marks])
    # enforce monotonicity: walking from the highest marks down, rank may only stay equal or get worse
    ranks = np.maximum.accumulate(ranks[::-1])[::-1]
    ranks = np.maximum(ranks, 1.0)
    return YearCurve(year=year, marks=marks, log_rank=np.log(ranks), appeared=appeared, n_points=len(marks))


def load_points(db: Session, exam_code: str, *, category_code: str | None = None) -> dict[int, list[tuple[float, int]]]:
    stmt = select(MarksRankPoint).where(
        MarksRankPoint.exam_code == exam_code, MarksRankPoint.publish_status == "published"
    )
    out: dict[int, list[tuple[float, int]]] = defaultdict(list)
    for p in db.scalars(stmt):
        if category_code:
            if p.category_code == category_code and p.category_rank:
                out[p.year].append((p.marks, p.category_rank))
        else:
            out[p.year].append((p.marks, p.rank))
    return dict(out)


def load_appeared(db: Session, exam_code: str) -> dict[int, int]:
    stmt = select(ExamYearStat).where(ExamYearStat.exam_code == exam_code, ExamYearStat.publish_status == "published")
    return {s.year: s.appeared for s in db.scalars(stmt) if s.appeared}


def dataset_version(points: dict[int, list[tuple[float, int]]], appeared: dict[int, int]) -> str:
    h = hashlib.sha256()
    for y in sorted(points):
        for m, r in sorted(points[y]):
            h.update(f"{y}:{m}:{r};".encode())
    for y in sorted(appeared):
        h.update(f"N{y}:{appeared[y]};".encode())
    return h.hexdigest()[:16]


def _weighted_median(values: list[float], weights: list[float]) -> float:
    order = np.argsort(values)
    v = np.array(values)[order]
    w = np.array(weights)[order]
    c = np.cumsum(w) / np.sum(w)
    return float(v[np.searchsorted(c, 0.5)])


def band_for(rank: float) -> str:
    for lo, hi in BANDS:
        if lo <= rank <= hi:
            return f"{lo}-{hi if hi < 10**9 else 'max'}"
    return "unknown"


def estimate(
    curves: list[YearCurve], marks: float, target_year: int, target_candidates: int | None, band_errors: dict[str, float] | None = None
) -> dict:
    """Pure function: estimate a rank range from curves. Used by predict() and by evaluation."""
    per_year = []
    for c in sorted(curves, key=lambda c: c.year, reverse=True):
        r = c.rank_at(marks)
        if r is None:
            per_year.append({"year": c.year, "covered": False, "reason": "score outside this year's data range"})
            continue
        frac = (r / c.appeared) if c.appeared else None
        scaled = frac * target_candidates if (frac is not None and target_candidates) else r
        per_year.append(
            {
                "year": c.year,
                "covered": True,
                "historical_rank": round(r),
                "fraction_of_candidates": round(frac, 6) if frac is not None else None,
                "scaled_rank": round(scaled),
                "appeared": c.appeared,
                "points_near_score": c.density_near(marks),
            }
        )
    covered = [p for p in per_year if p["covered"]]
    if not covered:
        return {"status": "insufficient_data", "per_year": per_year}

    ages = [max(0, target_year - p["year"] - 1) for p in covered]
    weights = [RECENCY_DECAY**a for a in ages]
    values = [p["scaled_rank"] for p in covered]
    point = _weighted_median(values, weights)
    low, high = min(values), max(values)
    # err = the COVERAGE_TARGET quantile of |ln(estimate / true rank)| seen when each past year was predicted from the
    # others (leave-one-year-out). Widening by it makes the range honest about how much NEET varies year to year
    # (paper difficulty: 652 marks was AIR 68 in 2025, 695 marks was AIR 2,059 in 2024).
    err = (band_errors or {}).get(band_for(point))
    if err:
        low = min(low, point * math.exp(-err))
        high = max(high, point * math.exp(err))
    if len(covered) == 1:  # a single year cannot express year-to-year variation
        low *= 0.85
        high *= 1.15
    # Floor: even perfectly consistent history cannot rule out next-year variation (exam difficulty,
    # candidate mix). Never report a range narrower than +/-MIN_REL_BAND around the point estimate.
    low = min(low, point * (1 - MIN_REL_BAND))
    high = max(high, point * (1 + MIN_REL_BAND))
    spread = high / max(low, 1)
    density = min(p["points_near_score"] for p in covered)
    if err and math.exp(err) > 1.9:
        confidence = "low"  # past years were predicted this badly: say so, whatever the current spread
    elif len(covered) >= 3 and spread <= 1.35 and density >= 2:
        confidence = "high"
    elif len(covered) >= 2 and spread <= 1.9:
        confidence = "medium"
    else:
        confidence = "low"
    r_lo = max(1, round(low))
    r_hi = max(1, round(high))
    if r_hi <= 20:
        r_lo = 1
        r_hi = 20
    return {
        "status": "ok",
        "point_estimate": max(1, round(point)),
        "range_low": r_lo,
        "range_high": r_hi,
        "confidence": confidence,
        "years_used": [p["year"] for p in covered],
        "per_year": per_year,
        "band_error": err,
    }


def build_curves(points: dict[int, list[tuple[float, int]]], appeared: dict[int, int], exclude: int | None = None) -> list[YearCurve]:
    curves = []
    for y, pts in points.items():
        if y == exclude:
            continue
        c = _build_curve(y, pts, appeared.get(y))
        if c:
            curves.append(c)
    return curves


def evaluate(points: dict[int, list[tuple[float, int]]], appeared: dict[int, int]) -> dict:
    """Leave-one-year-out evaluation. Returns MAPE overall, by year and by rank band."""
    logs_by_band: dict[str, list[tuple[float, int, int, int, int]]] = defaultdict(list)
    errs_by_band: dict[str, list[float]] = defaultdict(list)
    errs_by_year: dict[int, list[float]] = defaultdict(list)
    in_range = 0
    total = 0
    for y, pts in points.items():
        curves = build_curves(points, appeared, exclude=y)
        if not curves:
            continue
        for m, true_rank in pts:
            res = estimate(curves, m, y, appeared.get(y))
            total += 1
            if res["status"] != "ok":
                continue
            e = abs(res["point_estimate"] - true_rank) / true_rank
            errs_by_band[band_for(true_rank)].append(e)
            logs_by_band[band_for(res["point_estimate"])].append(
                (abs(math.log(res["point_estimate"] / true_rank)), res["range_low"], res["range_high"], true_rank,
                 res["point_estimate"]))
            errs_by_year[y].append(e)
            if res["range_low"] <= true_rank <= res["range_high"]:
                in_range += 1
    all_errs = [e for v in errs_by_band.values() for e in v]
    if not all_errs:
        return {"status": "insufficient_data", "evaluated_points": 0}
    # band widening (by the band of the *estimate*, which is what predict() knows) and the coverage it gives
    log_q = {b: round(float(np.quantile([x[0] for x in v], COVERAGE_TARGET)), 4) for b, v in logs_by_band.items() if len(v) >= 5}
    cal_in = sum(1 for b, v in logs_by_band.items() for _e, lo, hi, t, pt in v
                 if min(lo, pt * math.exp(-log_q.get(b, 0))) <= t <= max(hi, pt * math.exp(log_q.get(b, 0))))
    return {
        "status": "ok",
        "method": "leave-one-year-out",
        "evaluated_points": len(all_errs),
        "total_points": total,
        "mape": round(float(np.mean(all_errs)), 4),
        "median_ape": round(float(np.median(all_errs)), 4),
        "range_coverage": round(in_range / len(all_errs), 4),
        "calibrated_range_coverage": round(cal_in / len(all_errs), 4),
        "band_log_error_q": log_q,
        "coverage_target": COVERAGE_TARGET,
        "by_band": {b: {"n": len(v), "mape": round(float(np.mean(v)), 4)} for b, v in sorted(errs_by_band.items())},
        "by_year": {str(y): {"n": len(v), "mape": round(float(np.mean(v)), 4)} for y, v in sorted(errs_by_year.items())},
    }


def train(db: Session, exam_code: str) -> ModelVersion | None:
    points = load_points(db, exam_code)
    appeared = load_appeared(db, exam_code)
    if not points:
        return None
    metrics = evaluate(points, appeared)
    dv = dataset_version(points, appeared)
    for old in db.scalars(select(ModelVersion).where(ModelVersion.exam_code == exam_code, ModelVersion.status == "active")):
        old.status = "retired"
    mv = ModelVersion(name=MODEL_NAME, version=MODEL_VERSION, exam_code=exam_code, dataset_version=dv, metrics=metrics, status="active")
    db.add(mv)
    db.flush()
    return mv


def predict(
    db: Session,
    *,
    exam_code: str,
    marks: float,
    target_year: int | None = None,
    expected_candidates: int | None = None,
    category_code: str | None = None,
) -> dict:
    points = load_points(db, exam_code)
    appeared = load_appeared(db, exam_code)
    dv = dataset_version(points, appeared)
    assumptions: list[str] = []
    limitations: list[str] = []
    years_available = sorted(points)
    if target_year is None:
        target_year = (max(years_available) + 1) if years_available else utcnow().year
    if not expected_candidates:
        known = [y for y in appeared if y < target_year]
        if known:
            ly = max(known)
            expected_candidates = appeared[ly]
            assumptions.append(
                f"Expected candidates for {target_year} assumed equal to {ly} appeared count ({appeared[ly]:,}). "
                "Change this assumption if official figures are announced."
            )
        else:
            limitations.append("No official appeared-candidate counts are loaded, so ranks are not normalised across years.")
    mv = db.scalar(
        select(ModelVersion).where(ModelVersion.exam_code == exam_code, ModelVersion.status == "active").order_by(ModelVersion.id.desc())
    )
    band_errors = None
    if mv and mv.dataset_version == dv and mv.metrics.get("status") == "ok":
        band_errors = mv.metrics.get("band_log_error_q")
        if band_errors is None:  # metrics from an older model version: retrain to calibrate
            limitations.append("Model evaluation predates range calibration; ranges are not error-adjusted. Retrain the model.")
    elif mv is None or mv.dataset_version != dv:
        limitations.append("Model evaluation is not current for the loaded dataset; ranges are not error-adjusted.")

    curves = build_curves(points, appeared)
    base = {
        "exam_code": exam_code,
        "marks": marks,
        "target_year": target_year,
        "expected_candidates": expected_candidates,
        "model": {"name": MODEL_NAME, "version": MODEL_VERSION, "dataset_version": dv,
                  "evaluation": mv.metrics if mv and mv.dataset_version == dv else None},
        "data_availability": {
            "years_with_marks_rank_data": years_available,
            "points_per_year": {str(y): len(points[y]) for y in years_available},
            "years_with_candidate_counts": sorted(appeared),
        },
        "is_official": False,
        "disclaimer": "This is a statistical estimate from published historical data, not an official rank. "
        "Your official AIR is published only by the examination authority.",
        "assumptions": assumptions,
        "limitations": limitations,
        "generated_at": utcnow().isoformat(),
    }
    if not curves:
        base.update(status="insufficient_data", explanation="No verified historical marks-vs-rank data is published yet for this exam, so no estimate can be made.")
        return base

    res = estimate(curves, marks, target_year, expected_candidates, band_errors)
    base.update(res)
    if res["status"] != "ok":
        lo = min(float(c.marks[0]) for c in curves)
        hi = max(float(c.marks[-1]) for c in curves)
        base["explanation"] = (
            f"The score {marks} is outside the range covered by published data ({lo:g}–{hi:g}). "
            "The engine does not extrapolate beyond observed data."
        )
        return base

    # Easy / medium / hard paper scenarios: the same score's rank in the best, median and worst past year (derived)
    covered_ranks = [p for p in res.get("per_year", []) if p.get("covered") and p.get("rank")]
    if covered_ranks:
        sorted_by_rank = sorted(covered_ranks, key=lambda x: x["rank"])
        best = sorted_by_rank[0]
        worst = sorted_by_rank[-1]
        mid = sorted_by_rank[len(sorted_by_rank) // 2]
        base["scenarios"] = {
            "hard_paper": {"label": "Hard paper (best rank)", "rank": best["rank"], "reference_year": best["year"]},
            "medium_paper": {"label": "Medium paper (likely)", "rank": mid["rank"], "reference_year": mid["year"]},
            "easy_paper": {"label": "Easy paper (worst rank)", "rank": worst["rank"], "reference_year": worst["year"]},
        }

    # Difficulty index per year: marks at ~1,000th rank, ~10,000th rank, and 650+ points count
    diff_index = {}
    for c in curves:
        ranks_arr = np.exp(c.log_rank)
        idx_1k = int(np.argmin(np.abs(ranks_arr - 1000)))
        idx_10k = int(np.argmin(np.abs(ranks_arr - 10000)))
        count_650_plus = sum(1 for m, _r in points.get(c.year, []) if m >= 650)
        diff_index[str(c.year)] = {
            "marks_at_1k_rank": float(c.marks[idx_1k]),
            "marks_at_10k_rank": float(c.marks[idx_10k]),
            "points_650_plus": count_650_plus,
        }
    base["difficulty_index"] = diff_index

    if expected_candidates:
        pl = 100.0 * (1 - res["range_high"] / expected_candidates)
        ph = 100.0 * (1 - res["range_low"] / expected_candidates)
        base["percentile_range"] = [round(max(0.0, pl), 4), round(min(100.0, ph), 4)]
        base["percentile_note"] = "Approximate percentile = share of candidates ranked below this estimate; official NTA percentile is computed differently."
    uncovered = [p["year"] for p in res["per_year"] if not p["covered"]]
    if uncovered:
        limitations.append(f"Years {uncovered} do not cover this score and were excluded.")
    base["explanation"] = (
        f"Using {len(res['years_used'])} year(s) of published data ({', '.join(map(str, res['years_used']))}), "
        f"a score of {marks:g} historically corresponded to ranks that, scaled to the expected candidate count, "
        f"fall between {res['range_low']:,} and {res['range_high']:,}. "
        f"Recent years are weighted more heavily. Confidence is {res['confidence']}."
    )

    if category_code:
        cpts = load_points(db, exam_code, category_code=category_code)
        ccurves = build_curves(cpts, {}, None)
        if ccurves:
            cres = estimate(ccurves, marks, target_year, None)
            base["category_rank"] = cres if cres["status"] == "ok" else {"status": "insufficient_data"}
        else:
            base["category_rank"] = {"status": "insufficient_data", "note": f"No published category-rank data for {category_code}."}
    return base
