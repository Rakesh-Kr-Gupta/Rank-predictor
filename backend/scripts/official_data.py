"""Convert official NEET-UG documents into PraveshIQ Import Centre files (data/official/).

    python scripts/official_data.py nta      --src <dir with nta_*.csv>                 --out ../data/official
    python scripts/official_data.py haryana  --src <haryana round-2 allotment .docx>    --out ../data/official
    python scripts/official_data.py bihar    --src <Bihar UGMAC admitted list .docx>    --out ../data/official

Rules (same as the platform's data policy):
  * Nothing is estimated or filled in. A value that is not printed in the source is left empty.
  * Candidate-level data (names, roll numbers, application ids) is never written. Only per-seat-group
    aggregates (opening rank, closing rank, seats allotted) and anonymous (marks, AIR) pairs are kept.
  * Columns are located by their printed header, never by a fixed position.
  * Each reservation category and quota is kept separate. Labels that cannot be mapped with certainty are
    excluded and counted in the manifest instead of being folded into another category.
  * Every output file is registered in manifest.json with its source document (title, URL, publisher,
    reliability, SHA-256 of the file that was converted) so the loader can attach provenance.

The source .docx files contain candidate names and are therefore NOT stored in the repository.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROUND_ORDER = {"R1": 1, "R2": 2, "R3": 3, "MOPUP": 4, "STRAY": 5, "FINAL": 6}


# ---------------------------------------------------------------- helpers ----
def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def clean(v: str | None) -> str:
    return re.sub(r"\s+", " ", (v or "").replace("\n", " ")).strip()


def norm_header(v: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", clean(v).lower())


def institution_type_from_name(name: str) -> str:
    """Only what the printed name itself states. Everything else stays 'unverified' until an admin confirms it."""
    n = name.lower()
    if "esic" in n:
        return "esic"
    if "aiims" in n:
        return "aiims"
    if re.search(r"\bgovt\b|\bgovernment\b", n):
        return "government"
    return "unverified"


def college_ref(name: str, state: str) -> str:
    """Same slug the importer gives the college row, so cutoffs bind to exactly that college (never a namesake)."""
    return re.sub(r"[^a-z0-9]+", "-", f"{name} {state}".lower()).strip("-")[:200]


def write_csv(path: Path, fields: list[str], rows: list[dict]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    return len(rows)


def aggregate_cutoffs(seats: list[dict]) -> list[dict]:
    """seats: one dict per allotted seat with year, college, course_code, authority_code, quota_code, category_code, round, rank."""
    groups: dict[tuple, list[int]] = defaultdict(list)
    for s in seats:
        k = (s["year"], (s["college"], s["state_code"]), s["course_code"], s["authority_code"], s["quota_code"], s["category_code"], s["round"])
        groups[k].append(s["rank"])
    out = []
    for (year, college, course, auth, quota, cat, rnd), ranks in groups.items():
        out.append({"exam_code": "NEET_UG", "year": year, "college": college_ref(*college), "course_code": course, "authority_code": auth,
                    "quota_code": quota, "category_code": cat, "round": rnd, "opening_rank": min(ranks),
                    "closing_rank": max(ranks), "seats_allotted": len(ranks)})
    out.sort(key=lambda r: (r["course_code"], r["college"], r["quota_code"], r["category_code"], ROUND_ORDER[r["round"]]))
    return out


CUTOFF_FIELDS = ["exam_code", "year", "college", "course_code", "authority_code", "quota_code", "category_code", "round",
                 "opening_rank", "closing_rank", "seats_allotted"]
COLLEGE_FIELDS = ["name", "state_code", "institution_type"]
MARKS_FIELDS = ["exam_code", "year", "marks", "rank", "origin"]


class Manifest:
    def __init__(self, out: Path):
        self.path = out / "manifest.json"
        self.data = json.loads(self.path.read_text()) if self.path.exists() else {"files": []}

    def put(self, entry: dict) -> None:
        self.data["files"] = [f for f in self.data["files"] if f["file"] != entry["file"]] + [entry]
        self.data["files"].sort(key=lambda f: (f.get("order", 50), f["file"]))

    def save(self) -> None:
        self.path.write_text(json.dumps(self.data, indent=2, ensure_ascii=False) + "\n")


def docx_tables(path: Path):
    try:
        import docx  # python-docx
    except ImportError:  # pragma: no cover
        sys.exit("python-docx is required: pip install python-docx")
    return docx.Document(str(path)).tables


# ---------------------------------------------------------------- NTA ----
NTA_KEY_POINTS = {"title": "NTA — Key Data Points of NEET (UG) over the years (16 Jul 2026)", "publisher": "National Testing Agency",
                  "url": "https://cdnbbsr.s3waas.gov.in/s37bc1ec1d9c3426357e69acd5bf320061/uploads/2026/07/202607161539405935.pdf",
                  "reliability": "official", "doc_kind": "result"}
NTA_QUAL_SOURCES = [  # (years, source)
    ((2019,), {"title": "PIB press release — NEET (UG) 2019 result (05 Jun 2019)", "publisher": "Press Information Bureau / NTA",
               "url": "https://pib.gov.in/PressReleasePage.aspx?PRID=1573491", "reliability": "official", "doc_kind": "result"}),
    ((2020, 2021), {"title": "NTA press release — NEET (UG) 2021 result (01 Nov 2021)", "publisher": "National Testing Agency",
                    "url": "https://cdnbbsr.s3waas.gov.in/s37bc1ec1d9c3426357e69acd5bf320061/uploads/2022/02/2022021689.pdf",
                    "reliability": "official", "doc_kind": "result"}),
    ((2022, 2023), {"title": "NTA press release — NEET (UG) 2023 result (13 Jun 2023), copy hosted by medicaldialogues.in",
                    "publisher": "National Testing Agency (copy via medicaldialogues.in)",
                    "url": "https://medicaldialogues.in/pdf_upload/neet-ug-2023-results-211822.pdf",
                    "reliability": "secondary", "doc_kind": "result"}),
    ((2024, 2025, 2026), NTA_KEY_POINTS),
]
PERCENTILE = {">=50th": 50.0, "45th-<50th": 45.0, "40th-<50th": 40.0, "40th-<45th": 40.0}


def nta_categories(label: str) -> list[str]:
    """NTA prints 'UR' (2019) or 'UR/EWS' (2020+) as one row with one threshold; PwBD rows carry a '-PwBD' suffix."""
    pwd = label.endswith("-PwBD")
    base = label.removesuffix("-PwBD")
    codes = {"UR": ["GEN"], "UR/EWS": ["GEN", "EWS"], "OBC": ["OBC"], "SC": ["SC"], "ST": ["ST"]}.get(base)
    if codes is None:
        raise ValueError(f"unknown NTA category label {label!r}")
    return [f"{c}_PWD" if pwd else c for c in codes]


def convert_nta(src: Path, out: Path) -> dict:
    summary = list(csv.DictReader((src / "nta_year_summary.csv").open(encoding="utf-8")))
    qual = list(csv.DictReader((src / "nta_qualifying_cutoff.csv").open(encoding="utf-8")))
    qualified_total: dict[int, int] = defaultdict(int)
    for r in qual:
        qualified_total[int(r["year"])] += int(r["qualified_candidates"])
    stats = [{"exam_code": "NEET_UG", "year": int(r["year"]), "registered": int(r["registered"]), "appeared": int(r["appeared"]),
              "qualified": qualified_total.get(int(r["year"])) or "", "max_marks": 720,
              "notes": "Registered/appeared from NTA Key Data Points; qualified = sum of NTA category-wise qualified counts."}
             for r in summary]
    m = Manifest(out)
    n = write_csv(out / "nta_exam_stats.csv", ["exam_code", "year", "registered", "appeared", "qualified", "max_marks", "notes"], stats)
    m.put({"file": "nta_exam_stats.csv", "dataset": "exam_stats", "order": 10, "rows": n, "years": sorted({s["year"] for s in stats}),
           "source": {**NTA_KEY_POINTS, "sha256": None, "data_year": None}})
    for years, source in NTA_QUAL_SOURCES:
        rows = []
        for r in qual:
            y = int(r["year"])
            if y not in years:
                continue
            for i, code in enumerate(nta_categories(r["category"])):
                rows.append({"exam_code": "NEET_UG", "year": y, "category_code": code, "percentile": PERCENTILE[r["percentile_criteria"]],
                             "marks_min": int(r["marks_low"]), "marks_max": int(r["marks_high"]),
                             # a combined UR/EWS count is attached once (to GEN), never duplicated
                             "candidates_qualified": int(r["qualified_candidates"]) if i == 0 else ""})
        name = f"nta_qualifying_cutoffs_{years[0]}" + (f"_{years[-1]}" if len(years) > 1 else "") + ".csv"
        n = write_csv(out / name, ["exam_code", "year", "category_code", "percentile", "marks_min", "marks_max", "candidates_qualified"], rows)
        m.put({"file": name, "dataset": "qualifying_cutoffs", "order": 11, "rows": n, "years": list(years),
               "source": {**source, "sha256": None, "data_year": years[-1]}})
    m.save()
    return {"exam_stats": len(stats), "qualifying_cutoffs": sum(1 for _ in qual)}


# ---------------------------------------------------------------- Haryana ----
HR_CATEGORY = {  # allotted category label -> (quota, category)
    "OPEN_CAT": ("SQ", "GEN"), "OPEN_CAT_PWBD": ("SQ", "GEN_PWD"), "EWS": ("SQ", "EWS"), "EWS_PWBD": ("SQ", "EWS_PWD"),
    "SC": ("SQ", "SC"), "SC_PWBD": ("SQ", "SC_PWD"), "SC_DEPRIVED": ("SQ", "HR_DSC"), "SC_DEPRIVED_PWBD": ("SQ", "HR_DSC_PWD"),
    "BCA": ("SQ", "HR_BCA"), "BCA_PWBD": ("SQ", "HR_BCA_PWD"), "BCB": ("SQ", "HR_BCB"), "BCB_PWBD": ("SQ", "HR_BCB_PWD"),
    "MGT": ("MGMT", "GEN"), "MINORITY": ("MINORITY", "GEN"),
}
HR_COURSE = {"mbbs": "MBBS", "bds": "BDS"}


def hr_category(label: str) -> tuple[str, str] | None:
    lab = clean(label).upper()
    if lab.startswith("NRI CATEGORY"):
        return ("NRI", "GEN")  # NRI sub-categories I–VI are priority tiers inside the NRI quota
    return HR_CATEGORY.get(lab)


def convert_haryana(src: Path, out: Path, year: int = 2024) -> dict:
    tables = docx_tables(src)
    seats, marks_pairs, excluded, rows_read = [], set(), Counter(), 0
    hdr = None  # the header is printed once; later tables continue the same list
    for t in tables:
        for row in t.rows:
            cells = [clean(c.text) for c in row.cells]
            if any(norm_header(c) == "neetrank" for c in cells):
                hdr = [norm_header(c) for c in cells]
                continue
            if hdr is None or not cells[0].isdigit():
                continue
            rows_read += 1
            rank_s, score_s = cells[hdr.index("neetrank")], cells[hdr.index("neetscore")]
            if not rank_s.isdigit():
                excluded["no_rank"] += 1
                continue
            rank = int(rank_s)
            if re.fullmatch(r"-?\d+", score_s):
                marks_pairs.add((int(score_s), rank))
            # each round block is: Institute, Allotted Course Round-n, Allotted Category Round-n, Remark Round-n
            inst_idx = [i for i, h in enumerate(hdr) if h == "institute"]
            for rnd, i in zip(("R1", "R2"), inst_idx):
                inst, course, cat = cells[i], cells[i + 1], cells[i + 2]
                if inst in ("", "-"):
                    continue
                cc = HR_COURSE.get(re.sub(r"[^a-z]", "", course.lower()))
                if not cc:
                    excluded[f"course:{course}"] += 1
                    continue
                qc = hr_category(cat)
                if not qc:
                    excluded[f"category:{cat}"] += 1
                    continue
                seats.append({"year": year, "college": inst, "state_code": "HR", "course_code": cc, "authority_code": "HR_UHSR",
                              "quota_code": qc[0], "category_code": qc[1], "round": rnd, "rank": rank})
    if not rows_read:
        raise SystemExit("No candidate rows found: is this the Haryana round-2 allotment list?")
    cutoffs = aggregate_cutoffs(seats)
    colleges = sorted({s["college"] for s in seats})
    sha = sha256_of(src)
    source = {"title": f"Haryana NEET UG {year} — Round 2 seat allotment result (with Round 1 status)",
              "publisher": "Pt. B.D. Sharma University of Health Sciences, Rohtak", "url": None,
              "reliability": "secondary", "doc_kind": "allotment", "sha256": sha, "data_year": year,
              "note": "Converted from a .docx copy of the published allotment list (received via Google Drive, not fetched "
                      "from uhsr.ac.in). Verify against the original PDF on uhsr.ac.in before publishing."}
    m = Manifest(out)
    write_csv(out / f"hr_{year}_colleges.csv", COLLEGE_FIELDS,
              [{"name": c, "state_code": "HR", "institution_type": institution_type_from_name(c)} for c in colleges])
    m.put({"file": f"hr_{year}_colleges.csv", "dataset": "colleges", "order": 20, "rows": len(colleges), "years": [year], "source": source})
    write_csv(out / f"hr_{year}_cutoffs.csv", CUTOFF_FIELDS, cutoffs)
    m.put({"file": f"hr_{year}_cutoffs.csv", "dataset": "cutoffs", "order": 30, "rows": len(cutoffs), "years": [year], "source": source,
           "seats_counted": len(seats), "excluded": dict(excluded),
           "notes": "R2 = seat held after round 2 (new allotments plus retained round-1 seats)."})
    pairs = sorted(marks_pairs, key=lambda p: (-p[0], p[1]))
    write_csv(out / f"hr_{year}_marks_rank.csv", MARKS_FIELDS,
              [{"exam_code": "NEET_UG", "year": year, "marks": s, "rank": r, "origin": "allotment_list"} for s, r in pairs])
    m.put({"file": f"hr_{year}_marks_rank.csv", "dataset": "marks_rank", "order": 40, "rows": len(pairs), "years": [year], "source": source,
           "notes": "Anonymous (NEET score, NEET AIR) pairs printed for every registered Haryana candidate."})
    m.save()
    return {"candidates": rows_read, "seats": len(seats), "cutoff_rows": len(cutoffs), "colleges": len(colleges),
            "marks_rank_points": len(pairs), "excluded": dict(excluded)}


# ---------------------------------------------------------------- Bihar ----
BR_CATEGORY = {"UR": ("SQ", "GEN"), "EWS": ("SQ", "EWS"), "SC": ("SQ", "SC"), "ST": ("SQ", "ST"), "BC": ("SQ", "BR_BC"),
               "EBC": ("SQ", "BR_EBC"), "RCG": ("SQ", "BR_RCG"), "NRI": ("NRI", "GEN")}
BR_COURSE = {"mbbs": "MBBS", "bds": "BDS", "bvscah": "BVSC"}


def convert_bihar(src: Path, out: Path, year: int = 2024) -> dict:
    tables = docx_tables(src)
    seats, excluded, rows_read = [], Counter(), 0
    for t in tables:
        hdr = None
        for row in t.rows:
            cells = [clean(c.text) for c in row.cells]
            if cells and norm_header(cells[0]) == "ugmacid":
                hdr = [norm_header(c) for c in cells]
                continue
            if hdr is None or len(cells) != len(hdr) or not cells[0].isdigit():
                if hdr is not None and cells and cells[0].isdigit():
                    excluded["row_shape_mismatch"] += 1
                continue
            rows_read += 1
            row_of = dict(zip(hdr, cells))  # duplicated header '' keeps its last cell; only named columns are read
            rank_s = row_of["rank"].replace(",", "")
            i_inst = hdr.index("institute")
            # merged cells: the institute name sits either under INSTITUTE or in the unlabelled column just before it
            inst = cells[i_inst] or (cells[i_inst - 1] if hdr[i_inst - 1] == "" else "")
            course, cat, seat_type = row_of["course"], row_of["allottedcategory"], row_of["seattype"].upper()
            if not rank_s.isdigit() or not inst:
                excluded["missing_rank_or_institute"] += 1
                continue
            cc = BR_COURSE.get(re.sub(r"[^a-z]", "", course.lower()))
            if not cc:
                excluded[f"course:{course}"] += 1
                continue
            if seat_type != "GENERAL SEAT":
                # female-reserved seats have their own (different) closing ranks; the platform has no gender filter yet
                excluded[f"seat_type:{seat_type}"] += 1
                continue
            qc = BR_CATEGORY.get(cat.upper())
            if not qc:
                excluded[f"category:{cat}"] += 1
                continue
            seats.append({"year": year, "college": inst, "state_code": "BR", "course_code": cc, "authority_code": "BR_BCECE",
                          "quota_code": qc[0], "category_code": qc[1], "round": "FINAL", "rank": int(rank_s)})
    if not rows_read:
        raise SystemExit("No candidate rows found: is this the Bihar UGMAC admitted-candidates list?")
    cutoffs = aggregate_cutoffs(seats)
    colleges = sorted({s["college"] for s in seats})
    source = {"title": f"Bihar UGMAC {year} — final admitted candidates list (UGMAC2024_FS_ADCL)",
              "publisher": "Bihar Combined Entrance Competitive Examination Board", "url": None,
              "reliability": "secondary", "doc_kind": "allotment", "sha256": sha256_of(src), "data_year": year,
              "note": "Converted from a .docx copy (received via Google Drive, not fetched from bceceboard.bihar.gov.in). "
                      "Verify against the original PDF before publishing."}
    m = Manifest(out)
    write_csv(out / f"br_{year}_colleges.csv", COLLEGE_FIELDS,
              [{"name": c, "state_code": "BR", "institution_type": institution_type_from_name(c)} for c in colleges])
    m.put({"file": f"br_{year}_colleges.csv", "dataset": "colleges", "order": 20, "rows": len(colleges), "years": [year], "source": source})
    write_csv(out / f"br_{year}_cutoffs.csv", CUTOFF_FIELDS, cutoffs)
    m.put({"file": f"br_{year}_cutoffs.csv", "dataset": "cutoffs", "order": 30, "rows": len(cutoffs), "years": [year], "source": source,
           "seats_counted": len(seats), "excluded": dict(excluded),
           "notes": "Round FINAL = seats held in the final admitted list. Female-reserved seats and the DQ/MM/SM labels are excluded."})
    m.save()
    return {"candidates": rows_read, "seats": len(seats), "cutoff_rows": len(cutoffs), "colleges": len(colleges), "excluded": dict(excluded)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("kind", choices=("nta", "haryana", "bihar"))
    ap.add_argument("--src", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--year", type=int, default=2024)
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    fn = {"nta": lambda: convert_nta(a.src, a.out), "haryana": lambda: convert_haryana(a.src, a.out, a.year),
          "bihar": lambda: convert_bihar(a.src, a.out, a.year)}[a.kind]
    print(json.dumps(fn(), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
