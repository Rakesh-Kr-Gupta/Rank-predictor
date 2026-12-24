"""Convert official NEET-UG documents into PraveshIQ Import Centre files (data/official/).

    python scripts/official_data.py nta      --src <dir with nta_*.csv>                 --out ../data/official
    python scripts/official_data.py haryana  --src <haryana round-2 allotment .docx>    --out ../data/official
    python scripts/official_data.py haryana-pdf --src <dir: DMER Haryana allotment PDFs + sources.json> --out ../data/official
    python scripts/official_data.py bihar    --src <Bihar UGMAC admitted list .docx>    --out ../data/official
    python scripts/official_data.py bihar-oc --src <dir: UGMAC opening/closing PDFs + sources.json> --out ../data/official
    python scripts/official_data.py mcc      --src <dir: MCC result PDFs, their .jsonl extracts + selection.json> --out ../data/official
    python scripts/official_data.py mp|rj|up|wb|mh|gj|od|cg|tg --src <dir: state PDFs, their .jsonl extracts + sources.json> --out ../data/official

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
    # compare letters only: 2026 lists print 'OPEN CAT', earlier ones 'OPEN_CAT', and PDF text can split a word ('P WBD')
    lab = re.sub(r"[^A-Z]", "", clean(label).upper())
    if lab.startswith("NRICATEGORY"):
        return ("NRI", "GEN")  # NRI sub-categories I–VI are priority tiers inside the NRI quota
    return {re.sub(r"[^A-Z]", "", k): v for k, v in HR_CATEGORY.items()}.get(lab)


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


def convert_haryana_pdf(src: Path, out: Path) -> dict:
    """DMER Haryana round-wise allotment PDFs (2023 onwards). ``src`` holds the PDFs and a sources.json naming, per file,
    its year, round, title, URL and reliability. Single-round lists and the two-block 'previous round / this round' lists
    are both read by their printed headers; only the current round's block is used. Names, father's names, registration
    numbers and login ids are never read into the output."""
    import pdfplumber

    spec = json.loads((src / "sources.json").read_text())["files"]
    m = Manifest(out)
    report, pairs_by_year, colleges_by_year = {}, defaultdict(set), defaultdict(set)
    for e in spec:
        seats, excluded, rows_read = [], Counter(), 0
        with pdfplumber.open(src / e["file"]) as pdf:
            lay = None
            for page in pdf.pages:
                for table in page.extract_tables():
                    for r in table:
                        cells = [clean(c) for c in r]
                        h = [norm_header(c) for c in cells]
                        if h and h[0] in ("srno",):
                            inst = [i for i, x in enumerate(h) if x.startswith("allottedinstitute")]
                            if not inst:
                                continue
                            i = inst[-1]  # current-round block
                            def find(pred, start=0, h=h):
                                return next((j for j in range(start, len(h)) if pred(h[j])), None)
                            lay = {"n": len(h), "rank": find(lambda x: x.endswith("rank") or x.endswith("air")),
                                   "score": find(lambda x: "score" in x), "inst": i,
                                   "course": find(lambda x: "course" in x, i + 1) if len(inst) > 1 else find(lambda x: "course" in x),
                                   "cat": find(lambda x: x.startswith("allottedcat"), i + 1) if len(inst) > 1 else find(lambda x: x.startswith("allottedcat"))}
                            if None in lay.values():
                                raise SystemExit(f"{e['file']}: unrecognised header {h}")
                            continue
                        if lay is None or len(cells) != lay["n"] or not cells[0].isdigit():
                            continue
                        rows_read += 1
                        rank_s, score_s = cells[lay["rank"]].replace(",", ""), cells[lay["score"]]
                        if not rank_s.isdigit():
                            excluded["no_rank"] += 1
                            continue
                        rank = int(rank_s)
                        if re.fullmatch(r"-?\d+", score_s):
                            pairs_by_year[e["year"]].add((int(score_s), rank))
                        inst, course, cat = cells[lay["inst"]], cells[lay["course"]], cells[lay["cat"]]
                        if inst in ("", "-") or not course or course == "-":
                            continue  # nothing allotted in this round
                        cc = HR_COURSE.get(re.sub(r"[^a-z]", "", course.lower()))
                        if not cc:
                            excluded[f"course:{course}"] += 1
                            continue
                        qc = hr_category(cat)
                        if not qc:
                            excluded[f"category:{cat}"] += 1
                            continue
                        seats.append({"year": e["year"], "college": inst, "state_code": "HR", "course_code": cc, "authority_code": "HR_UHSR",
                                      "quota_code": qc[0], "category_code": qc[1], "round": e["round"], "rank": rank})
                        colleges_by_year[e["year"]].add(inst)
        if not rows_read:
            raise SystemExit(f"{e['file']}: no candidate rows found")
        source = {"title": e["title"], "publisher": "Department of Medical Education and Research, Haryana", "url": e.get("url"),
                  "reliability": e["reliability"], "doc_kind": "allotment", "sha256": sha256_of(src / e["file"]),
                  "data_year": e["year"], "note": e.get("note")}
        cutoffs = aggregate_cutoffs(seats)
        name = f"hr_{e['year']}_{e['round'].lower()}_cutoffs.csv"
        write_csv(out / name, CUTOFF_FIELDS, cutoffs)
        m.put({"file": name, "dataset": "cutoffs", "order": 31, "rows": len(cutoffs), "years": [e["year"]], "source": source,
               "seats_counted": len(seats), "excluded": dict(excluded),
               "notes": "Seats allotted in this round (single-round lists) or held after this round (two-block lists)."})
        report[name] = {"candidates": rows_read, "seats": len(seats), "cutoff_rows": len(cutoffs), "excluded": dict(excluded)}
        e["_source"] = source
    for year in sorted(colleges_by_year):
        first = next(x for x in spec if x["year"] == year)
        cname = f"hr_{year}_pdf_colleges.csv"
        write_csv(out / cname, COLLEGE_FIELDS, [{"name": c, "state_code": "HR", "institution_type": institution_type_from_name(c)}
                                                for c in sorted(colleges_by_year[year])])
        m.put({"file": cname, "dataset": "colleges", "order": 21, "rows": len(colleges_by_year[year]), "years": [year], "source": first["_source"]})
        pairs = sorted(pairs_by_year[year], key=lambda p: (-p[0], p[1]))
        mname = f"hr_{year}_pdf_marks_rank.csv"
        write_csv(out / mname, MARKS_FIELDS, [{"exam_code": "NEET_UG", "year": year, "marks": sc, "rank": rk, "origin": "allotment_list"}
                                             for sc, rk in pairs])
        m.put({"file": mname, "dataset": "marks_rank", "order": 40, "rows": len(pairs), "years": [year], "source": first["_source"],
               "notes": f"Anonymous (NEET score, NEET AIR) pairs printed in the {year} Haryana allotment lists "
                        f"({', '.join(x['file'] for x in spec if x['year'] == year)})."})
        report[mname] = len(pairs)
    m.save()
    return report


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


BR_OC_COURSE = {"mbbs": "MBBS", "bds": "BDS", "bvscah": "BVSC"}


# Printed spellings of one institute that differ by more than spacing/punctuation. Only corrections that are
# unambiguous from the documents themselves (same course, same city, one-letter difference) are listed.
BR_NAME_ALIASES = {"buddhainstofdentalsciencehospital": "budhainstofdentalsciencehospital"}


def _name_key(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def _br_oc_header(h: str) -> str:
    """The same columns are labelled differently between rounds: 'NEET-AIR OPENING RANK', 'NEET OPENING RANK',
    'NEET ALL INDIA RANK / OPENING RANK', 'NEET RANK / OPENING RANK'; 'CATEGORTY' is printed in the 2024 stray list."""
    h = re.sub(r"^neet(allindia|air)?(rank)?(opening|closing)rank$", r"neetair\3rank", h)
    return "category" if h == "categorty" else h


def convert_bihar_oc(src: Path, out: Path) -> dict:
    """Bihar UGMAC round-wise 'opening and closing rank' PDFs (one row per institute/course/seat type/category).

    ``src`` is a directory holding the PDFs and a sources.json that names, for each file, its year, round, title,
    URL and reliability. The NEET AIR opening/closing columns are used; the state-merit columns are not.
    """
    import pdfplumber

    spec = json.loads((src / "sources.json").read_text())["files"]
    m = Manifest(out)
    report = {}
    # names already registered (admitted-list conversion) win, so both datasets bind to the same college row
    known: dict[str, str] = {}
    for f in sorted(out.glob("br_*_colleges.csv")):
        if "_oc_" not in f.name:
            for r in csv.DictReader(f.open(encoding="utf-8")):
                known.setdefault(_name_key(r["name"]), r["name"])
    variants: dict[str, Counter] = defaultdict(Counter)
    colleges_by_year: dict[int, set[str]] = defaultdict(set)

    def key_of(name: str) -> str:
        k = _name_key(name)
        return BR_NAME_ALIASES.get(k, k)

    pending: list[tuple[dict, list[dict], Counter]] = []
    for e in spec:
        path = src / e["file"]
        rows, excluded = [], Counter()
        with pdfplumber.open(path) as pdf:
            for page in pdf.pages:
                for table in page.extract_tables():
                    hdr, top = None, None
                    for r in table:
                        cells = [clean(c) for c in r]
                        h = [_br_oc_header(norm_header(c)) for c in cells]
                        if h and h[0] in ("institute", "institutename"):
                            if "neetairclosingrank" in h:  # one-line header (2026)
                                hdr, top = h, None
                            else:  # two-line header (2024): 'NEET ALL INDIA RANK' spans OPENING RANK / CLOSING RANK
                                top = []
                                for x in h:
                                    top.append(x or (top[-1] if top else ""))
                            continue
                        if top is not None and "openingrank" in h:
                            hdr = [_br_oc_header(t + b) if b else t for t, b in zip(top, h)]
                            top = None
                            continue
                        if hdr is None or len(cells) != len(hdr) or not cells[0]:
                            continue
                        row = dict(zip(hdr, cells))
                        inst = row.get("institute") or row.get("institutename", "")
                        course, seat, cat = row.get("course") or row.get("coursename", ""), row["seattype"], row["category"]
                        o, c = row["neetairopeningrank"].replace(",", ""), row["neetairclosingrank"].replace(",", "")
                        cc = BR_OC_COURSE.get(re.sub(r"[^a-z]", "", course.lower()))
                        if not cc:
                            excluded[f"course:{course}"] += 1
                            continue
                        if seat.upper() != "GENERAL":
                            excluded[f"seat_type:{seat}"] += 1  # female-reserved seats: the platform has no gender filter yet
                            continue
                        qc = BR_CATEGORY.get(cat.upper())
                        if not qc:
                            excluded[f"category:{cat}"] += 1
                            continue
                        if not (o.isdigit() and c.isdigit()):
                            excluded["missing_rank"] += 1
                            continue
                        variants[key_of(inst)][inst] += 1
                        rows.append({"exam_code": "NEET_UG", "year": e["year"], "college": key_of(inst), "course_code": cc,
                                     "authority_code": "BR_BCECE", "quota_code": qc[0], "category_code": qc[1], "round": e["round"],
                                     "opening_rank": int(o), "closing_rank": int(c), "seats_allotted": ""})
                        colleges_by_year[e["year"]].add(key_of(inst))
        if not rows:
            raise SystemExit(f"{e['file']}: no opening/closing rows found")
        pending.append((e, rows, excluded))
    canon = {k: known.get(k) or v.most_common(1)[0][0] for k, v in variants.items()}
    for e, rows, excluded in pending:
        path = src / e["file"]
        for r in rows:
            r["college"] = college_ref(canon[r["college"]], "BR")
        keys = Counter((r["college"], r["course_code"], r["quota_code"], r["category_code"]) for r in rows)
        dupes = [k for k, n in keys.items() if n > 1]
        if dupes:
            raise SystemExit(f"{e['file']}: {len(dupes)} duplicate seat groups, e.g. {dupes[:2]}")
        name = f"br_{e['year']}_oc_{e['round'].lower()}_cutoffs.csv"
        write_csv(out / name, CUTOFF_FIELDS, sorted(rows, key=lambda r: (r["course_code"], r["college"], r["quota_code"], r["category_code"])))
        source = {"title": f"BCECE Board — {e['title']}", "publisher": "Bihar Combined Entrance Competitive Examination Board",
                  "url": e.get("url"), "reliability": e["reliability"], "doc_kind": "cutoff", "sha256": sha256_of(path),
                  "data_year": e["year"], "note": e.get("note")}
        m.put({"file": name, "dataset": "cutoffs", "order": 31, "rows": len(rows), "years": [e["year"]], "source": source,
               "excluded": dict(excluded),
               "notes": "NEET AIR opening/closing rank per seat group as printed. Female-reserved seats and the DQ/minority/ward "
                        "labels are excluded. Seat counts are not printed in this document."})
        report[name] = {"rows": len(rows), "excluded": dict(excluded)}
    for year, names in colleges_by_year.items():
        first = next(x for x in spec if x["year"] == year)
        cname = f"br_{year}_oc_colleges.csv"
        write_csv(out / cname, COLLEGE_FIELDS + ["alt_names"],
                  [{"name": canon[k], "state_code": "BR", "institution_type": institution_type_from_name(canon[k]),
                    "alt_names": "|".join(sorted(v for v in variants[k] if v != canon[k]))} for k in sorted(names, key=lambda k: canon[k])])
        m.put({"file": cname, "dataset": "colleges", "order": 21, "rows": len(names), "years": [year],
               "source": {"title": f"BCECE Board — {first['title']}", "publisher": "Bihar Combined Entrance Competitive Examination Board",
                          "url": first.get("url"), "reliability": first["reliability"], "doc_kind": "cutoff",
                          "sha256": sha256_of(src / first["file"]), "data_year": year, "note": first.get("note")}})
    m.save()
    return report


# ---------------------------------------------------------------- MCC (All India counselling) ----
# Quota labels exactly as printed in MCC UG result PDFs (2019/2020 use the abbreviations from each PDF's legend,
# 2021 onwards print full names). Values are platform quota codes; "OPEN" is resolved per institute below.
MCC_QUOTA = {
    "aiq": "AIQ", "all india": "AIQ", "b.sc nursing all india": "AIQ",
    "open seat quota": "OPEN", "ams": "AIIMS", "jno": "JIPMER", "aon": "CENTRAL", "bon": "CENTRAL", "jon": "CENTRAL",
    "mng": "DEEMED", "deemed/paid seats quota": "DEEMED",
    # 2026 prints 'Self-Financed Merit Seat' for the deemed universities' paid seats (the 2026 lists have no
    # 'Deemed/Paid Seats Quota' label; the same institutes, Open category only)
    "self-financed merit seat": "DEEMED",
    "nri": "NRI", "non-resident indian": "NRI", "anr": "NRI", "jnr": "NRI", "non-resident indian(amu)quota": "NRI",
    "mm": "MINORITY", "jm": "MINORITY", "jmq": "MINORITY", "mw": "MINORITY", "muslim minority quota": "MINORITY",
    "jain minority quota": "MINORITY", "jamia muslim quota": "MINORITY", "jamia muslim women quota": "MINORITY",
    "muslim quota": "MINORITY", "muslim obc quota": "MINORITY", "muslim women quota": "MINORITY",
    "du": "INTERNAL", "ip": "INTERNAL", "amu": "INTERNAL", "bhu": "INTERNAL", "ji": "INTERNAL", "jei": "INTERNAL",
    "delhi university quota": "INTERNAL", "ip university quota": "INTERNAL", "aligarh muslim university (amu) quota": "INTERNAL",
    "internal -puducherry ut domicile": "INTERNAL", "b.sc nursing delhi ncr": "INTERNAL",
    "cw": "CW", "delhi ncr children/widows of personnel of the armed forces (cw) quota": "CW", "b.sc nursing delhi ncr cw quota": "CW", "b.sc nursing ip cw quota": "CW",
    "jamia internal quota": "INTERNAL", "(amu)self finance internal": "INTERNAL", "muslim st quota": "MINORITY",
    "non-resident indian(jamia)quota": "NRI",
    "delhi ncr children/widows of personnel of the armed forces (cw) du quota": "CW",
    "delhi ncr children/widows of personnel of the armed forces (cw) ip quota": "CW",
    "esi": "ESIC_IP", "employees state insurance scheme(esi)": "ESIC_IP",
    "employees state insurance scheme nursing quota (esi- ip quota nursing)": "ESIC_IP",
}
_MCC_QUOTA_KEYS: dict = {}  # filled below from MCC_QUOTA (letters only: PDF text can split words, 'Pai d')
MCC_CATEGORY = {"gn": "GEN", "open": "GEN", "obc": "OBC", "sc": "SC", "st": "ST", "ew": "EWS", "ewno": "EWS", "ews": "EWS"}
_MCC_QUOTA_KEYS.update({re.sub(r"[^a-z]", "", k): v for k, v in MCC_QUOTA.items()})
MCC_COURSE = {"mbbs": "MBBS", "bds": "BDS", "bscnursing": "BSC_NURSING"}
MCC_ROUND = {"R1": "R1", "R2": "R2", "R3": "R3", "MOPUP": "MOPUP", "MOPUPa": "MOPUP", "STRAY": "STRAY", "MOPUP2": "STRAY"}
STATE_NAMES = {
    "andaman and nicobar islands": "AN", "andhra pradesh": "AP", "arunachal pradesh": "AR", "assam": "AS", "bihar": "BR",
    "chandigarh": "CH", "chhattisgarh": "CG", "dadra and nagar haveli": "DH", "daman and diu": "DH",
    "dadra and nagar haveli and daman and diu": "DH", "delhi": "DL", "delhi (nct)": "DL", "new delhi": "DL", "goa": "GA",
    "gujarat": "GJ", "haryana": "HR", "himachal pradesh": "HP", "jammu and kashmir": "JK", "jammu & kashmir": "JK",
    "jharkhand": "JH", "karnataka": "KA", "kerala": "KL", "ladakh": "LA", "lakshadweep": "LD", "madhya pradesh": "MP",
    "maharashtra": "MH", "manipur": "MN", "meghalaya": "ML", "mizoram": "MZ", "nagaland": "NL", "odisha": "OD", "orissa": "OD",
    "puducherry": "PY", "pondicherry": "PY", "punjab": "PB", "rajasthan": "RJ", "sikkim": "SK", "tamil nadu": "TN",
    "telangana": "TS", "tripura": "TR", "uttar pradesh": "UP", "uttarakhand": "UK", "west bengal": "WB",
}
_FEMALE = re.compile(r"\(\s*female seats? only\s*\)\s*$", re.I)
_ADDR = re.compile(r"^(?P<body>.*?),\s*(?P<state>[A-Za-z &().]+?)\s*,\s*(?P<pin>\d{5,6})\s*$")
_STATE_KEYS = {re.sub(r"[^a-z]", "", k): v for k, v in STATE_NAMES.items()}


def mcc_category(label: str) -> str | None:
    lab = re.sub(r"\(\s*priority\s*:[^)]*\)", "", label, flags=re.I).strip().lower()  # CW priority tier, not a category
    pwd = re.sub(r"[^a-z]", "", lab).endswith("pwd")
    base = re.sub(r"[^a-z]", "", lab)
    base = base[:-3] if pwd else base
    code = MCC_CATEGORY.get(base)
    return (f"{code}_PWD" if pwd else code) if code else None


def _parse_institute(raw: str):
    """-> (state_code|None, pin|None, name, rest). Addressed strings (2022+) are '<name>,<address>, <State>, <PIN>' where
    the name/address separator is a comma without a following space or a comma with a space before it; commas inside
    the name look like 'KGMC, LUCKNOW'. PDF text can split words ('Karnatak a'), so the state is matched on letters only."""
    s = re.sub(r"\s+", " ", raw).strip()
    m = _ADDR.match(s)
    if not m:
        return None, None, s, ""
    st = _STATE_KEYS.get(re.sub(r"[^a-z]", "", m.group("state").lower()))
    segs = re.split(r"\s+,\s*|,(?=\S)", m.group("body"), maxsplit=1)
    return st, m.group("pin"), segs[0].strip(" ,"), (segs[1].strip(" ,") if len(segs) > 1 else "")


_GENERIC = {"govt", "government", "medical", "dental", "college", "hospital", "hosp", "and", "institute", "inst", "instt",
            "of", "sciences", "science", "research", "autonomous", "state", "the", "centre", "center", "mc", "sci"}


# Cities printed in MCC institute strings that carry no state/PIN (2019-2021 short names, 2026 '<name>,<address>').
# Each is unambiguous within India; a string naming places of two different states is left unidentified.
MCC_CITY_STATE = {
    "mangalore": "KA", "mangaluru": "KA", "manipal": "KA", "mysuru": "KA", "mysore": "KA", "bangalore": "KA",
    "bengaluru": "KA", "banglore": "KA", "kolar": "KA", "gulbarga": "KA", "kalaburagi": "KA", "vijayapura": "KA",
    "bijapur": "KA", "hubballi": "KA", "hubli": "KA", "bellary": "KA", "ballari": "KA", "belagavi": "KA", "belgaum": "KA",
    "davangere": "KA", "tumkur": "KA", "kodagu": "KA", "karwar": "KA", "chamarajanagar": "KA", "mandya": "KA",
    "shimoga": "KA", "raichur": "KA", "hassan": "KA", "bidar": "KA", "koppal": "KA", "gadag": "KA",
    "wardha": "MH", "sevagram": "MH", "nagpur": "MH", "pune": "MH", "mumbai": "MH", "navi mumbai": "MH",
    "panvel": "MH", "vashi": "MH", "nerul": "MH", "loni": "MH", "kolhapur": "MH", "sangli": "MH", "karad": "MH",
    "aurangabad": "MH", "ahmednagar": "MH", "nashik": "MH", "sawangi": "MH", "juhu": "MH",
    "chennai": "TN", "kancheepuram": "TN", "kanchipuram": "TN", "hosur": "TN", "trichy": "TN", "tiruchirapalli": "TN",
    "perambalur": "TN", "madurai": "TN", "coimbatore": "TN", "salem": "TN", "maduranthagam": "TN", "chengalpattu": "TN",
    "pondicherry": "PY", "puducherry": "PY", "pondycherry": "PY",
    "kolkata": "WB", "darjeeling": "WB", "burdwan": "WB", "bankura": "WB", "midnapore": "WB",
    "berhampur": "OD", "bhubaneswar": "OD", "cuttack": "OD", "burla": "OD",
    "hyderabad": "TS", "secunderabad": "TS", "warangal": "TS", "bibinagar": "TS",
    "faridkot": "PB", "patiala": "PB", "amritsar": "PB", "ludhiana": "PB",
    "ghaziabad": "UP", "aligarh": "UP", "varanasi": "UP", "lucknow": "UP", "saifai": "UP", "etawah": "UP",
    "kasna": "UP", "greater noida": "UP", "badaun": "UP", "gorakhpur": "UP", "meerut": "UP",
    "thiruvananthapuram": "KL", "kollam": "KL", "kochi": "KL", "kozhikode": "KL", "thrissur": "KL",
    "patna": "BR", "gwalior": "MP", "indore": "MP", "bhopal": "MP", "jabalpur": "MP", "ambikapur": "CG", "raipur": "CG",
    "rewari": "HR", "faridabad": "HR", "rohtak": "HR", "alwar": "RJ", "jaipur": "RJ", "jodhpur": "RJ",
    "hamirpur": "HP", "shimla": "HP", "anantapuramu": "AP", "ananthapuram": "AP", "vijayawada": "AP", "tirupati": "AP",
    "srinagar garhwal": "UK", "dehradun": "UK", "rishikesh": "UK", "guwahati": "AS", "silchar": "AS",
    "jammu": "JK", "agartala": "TR", "imphal": "MN", "shillong": "ML", "ranchi": "JH", "goa": "GA",
    "new delhi": "DL", "delhi": "DL", "chandigarh": "CH",
}


def _place_state(text: str) -> str | None:
    """The one state named in ``text`` by a state name or a known city; None when none or several are named."""
    t = " " + re.sub(r"[^a-z]+", " ", text.lower()) + " "
    found = {v for k, v in {**STATE_NAMES, **MCC_CITY_STATE}.items()
             if f" {re.sub(r'[^a-z]+', ' ', k).strip()} " in t}
    if "UK" in found and "srinagar" in t and "garhwal" not in t:
        found.discard("UK")
    return found.pop() if len(found) == 1 else None


def _generic_name(key_or_name: str) -> bool:
    words = re.findall(r"[a-z]+", key_or_name.lower())
    if len(words) == 1:  # a letters-only key: generic if it can be spelled from generic words alone
        w = words[0]
        ok = [True] + [False] * len(w)
        for i in range(len(w)):
            if ok[i]:
                for g in _GENERIC:
                    if w.startswith(g, i):
                        ok[i + len(g)] = True
        return ok[-1]
    return all(x in _GENERIC for x in words)


def _after_letters(text: str, n: int) -> str:
    """The part of ``text`` after its first ``n`` letters/digits."""
    seen = 0
    for i, ch in enumerate(text):
        if seen == n:
            return text[i:]
        if ch.isalnum():
            seen += 1
    return ""


def _mcc_institutes(raws: Counter):
    """Group printed institute strings into institutes. Returns (ident_of_raw, name_of, variants, unmatched).

    Addressed strings group by (state, name). One name printed with several PIN codes is one institute that moved or
    re-typed its address (AIIMS Rajkot's temporary/permanent campus), unless the name is made only of generic words
    ('GOVT. DENTAL COLLEGE & HOSP.,NAGPUR' / ',MUMBAI'): those are separate institutes named after the printed place.
    Strings printed without an address (2019-2021) bind to the one institute whose name has exactly the same letters."""
    groups: dict[tuple, dict[str, Counter]] = defaultdict(lambda: defaultdict(Counter))
    parsed = {}
    for raw in raws:
        st, pin, name, rest = _parse_institute(raw)
        if st and pin:
            parsed[raw] = (st, pin, name, rest)
    # split words ('T.V.Tow er road') can hide the name/address separator, leaving part of the address in the name.
    # At one state+PIN, a name whose letters start with another printed name's letters is that institute.
    names_at: dict[tuple, set] = defaultdict(set)
    for st, pin, name, _rest in parsed.values():
        names_at[(st, pin)].add(_name_key(name))
    for raw, (st, pin, name, rest) in list(parsed.items()):
        k = _name_key(name)
        shorter = [x for x in names_at[(st, pin)] if x != k and len(x) >= 8 and k.startswith(x)
                   and _after_letters(name, len(x)).lstrip().startswith(",")]  # the extra text is an address
        if shorter:
            base = min(shorter, key=len)
            keep = next(v[2] for v in parsed.values() if v[0] == st and v[1] == pin and _name_key(v[2]) == base)
            parsed[raw] = (st, pin, keep, rest)
    for raw, (st, pin, name, rest) in parsed.items():
        groups[(st, _name_key(name))][pin][_name_key(rest)] += raws[raw]
    # a name made only of generic words ('GOVT. MEDICAL COLLEGE', 'Autonomous State Medical College') is a different
    # institute at each PIN and is told apart by the place printed after it; any other name is one institute
    split_sub: dict[tuple, dict[str, str]] = {}
    place_of: dict[tuple, dict[str, str]] = {}
    for g in groups:
        if _generic_name(g[1]):  # generic names always carry their place, even when printed with one PIN only
            split_sub[g] = {}
            place_of[g] = {}
    places: dict[tuple, Counter] = defaultdict(Counter)
    for raw, (st, pin, name, rest) in parsed.items():
        g = (st, _name_key(name))
        if g in split_sub:
            places[(g, pin)][re.split(r"\s+,\s*|,", rest)[0].strip(" .")] += raws[raw]
    for (g, pin), c in places.items():
        place = c.most_common(1)[0][0]  # the most printed spelling ('NAGPUR', not the split 'NAGP UR')
        split_sub[g][pin] = _name_key(place) or pin
        place_of[g][pin] = place
    ident_of_raw, variants = {}, defaultdict(Counter)
    for raw, (st, pin, name, _rest) in parsed.items():
        g = (st, _name_key(name))
        sub = split_sub[g][pin] if g in split_sub else ""
        ident = (st, g[1], sub)
        ident_of_raw[raw] = ident
        variants[ident][f"{name}, {place_of[g][pin]}" if sub else name] += raws[raw]
    by_letters: dict[str, set] = defaultdict(set)
    for ident in variants:
        by_letters[ident[1] + ident[2]].add(ident)
    by_address: dict[str, set] = defaultdict(set)
    for raw, (_st, _pin, _name, rest) in parsed.items():
        if len(_name_key(rest)) >= 12:
            by_address[_name_key(rest)].add(ident_of_raw[raw])
    unmatched = Counter()
    for raw, n in raws.items():
        if raw in parsed:
            continue
        # (a) the whole string is a known institute name; (b) '<name>,<address>' without state/PIN (2026): the name part
        # is a known name; (c) the institute was renamed but its printed address is unchanged
        text = re.sub(r"\s+", " ", raw).strip()
        chunks = [c for c in re.split(r"\s*,\s*", text) if c]
        name_part = chunks[0] if chunks else text
        hits = by_letters.get(_name_key(raw), set())
        alt = text
        # the name may run over several comma chunks ('Kasturba Medical College, Mangalore, <address>'): longest first
        for i in range(len(chunks) - 1, 0, -1):
            if len(hits) == 1:
                break
            hits = by_letters.get(_name_key(" ".join(chunks[:i])), set())
            alt = ", ".join(chunks[:i])
        # (c) the institute was renamed but its printed address is unchanged
        for i in range(1, len(chunks)):
            if len(hits) == 1:
                break
            if len(_name_key(" ".join(chunks[i:]))) >= 12:
                hits = by_address.get(_name_key(" ".join(chunks[i:])), set())
                alt = ", ".join(chunks[:i])
        # (d) a distinctive (non-generic) name that one institute's name starts with, or that starts with it
        nk = _name_key(name_part)
        if len(hits) != 1 and len(nk) >= 15 and not _generic_name(nk):
            alt = name_part
            hits = {i for i in variants if len(i[1]) >= 15 and not i[2] and (i[1].startswith(nk) or nk.startswith(i[1]))}
        if len(hits) == 1:
            ident = next(iter(hits))
            ident_of_raw[raw] = ident
            if len(alt) <= 120:
                variants[ident][alt.strip(" ,")] += 0  # keep as an alternative spelling
        else:
            # (e) no known institute: keep it as its own institute when its text names exactly one state or city
            st = _place_state(text)
            # keep the place printed right after the name ('Kasturba Medical College, Mangalore' vs ', Manipal')
            two = len(chunks) > 1 and len(chunks[1]) <= 30 and _place_state(chunks[1])
            nm = ", ".join(chunks[:2]) if two or _generic_name(_name_key(name_part)) else name_part
            if st and len(_name_key(nm)) >= 6:
                ident = (st, _name_key(nm), "")
                ident_of_raw[raw] = ident
                variants[ident][nm.strip(" ,")] += n
            else:
                unmatched[text] += n
    name_of = {}
    for ident, v in variants.items():
        best = max(v.items(), key=lambda kv: (kv[1], -len(kv[0])))[0]
        name_of[ident] = best
    taken = Counter((i[0], _name_key(n)) for i, n in name_of.items())
    for ident, n in list(name_of.items()):
        if taken[(ident[0], _name_key(n))] > 1:
            name_of[ident] = f"{n} ({ident[2] or ident[1]})"
    return ident_of_raw, name_of, variants, unmatched


def convert_mcc(src: Path, out: Path) -> dict:
    """MCC UG allotment result PDFs, pre-extracted to one JSONL per PDF by scripts/mcc_extract.py.

    ``src`` holds selection.json ({key: {title, url, posted}}), <key>.pdf and <key>.jsonl, key = '<year>_<round>'.
    Each output row aggregates the seats allotted in that round to one institute/course/quota/category group."""
    sel = json.loads((src / "selection.json").read_text())
    keys = sorted(k for k in sel if (src / f"{k}.jsonl").exists())
    data = {k: [json.loads(line) for line in (src / f"{k}.jsonl").open(encoding="utf-8")] for k in keys}
    raws: Counter = Counter()
    for rows in data.values():
        for r in rows:
            raws[_FEMALE.sub("", r["institute"]).strip()] += 1
    ident_of_raw, name_of, variants, unmatched_short = _mcc_institutes(raws)

    # 4. seats
    m = Manifest(out)
    report, all_types, used = {}, defaultdict(set), set()
    for k in keys:
        year, rkey = int(k[:4]), k[5:]
        rnd = MCC_ROUND[rkey]
        seats, excluded = [], Counter()
        for r in data[k]:
            raw = r["institute"]
            if _FEMALE.search(raw):
                excluded["female_only_seat"] += 1  # the platform has no gender filter yet
                continue
            ident = ident_of_raw.get(_FEMALE.sub("", raw).strip())
            if not ident:
                excluded["institute_not_identified"] += 1
                continue
            cc = MCC_COURSE.get(re.sub(r"[^a-z]", "", r["course"].lower()))
            if not cc:
                excluded[f"course:{r['course']}"] += 1
                continue
            q = _MCC_QUOTA_KEYS.get(re.sub(r"[^a-z]", "", r["quota"].lower()))
            if not q:
                excluded[f"quota:{r['quota']}"] += 1
                continue
            name = name_of[ident]
            if q == "OPEN":
                q = "AIIMS" if "aiims" in name.lower() else "JIPMER" if "jipmer" in name.lower() else "CENTRAL"
            cat = mcc_category(r["alloted_cat"])
            if not cat:
                excluded[f"category:{r['alloted_cat']}"] += 1
                continue
            rank_m = re.match(r"\d+", r["rank"])
            if not rank_m:
                excluded["no_rank"] += 1
                continue
            all_types[ident].add(q)
            used.add(ident)
            seats.append({"year": year, "college": name, "state_code": ident[0], "course_code": cc, "authority_code": "MCC",
                          "quota_code": q, "category_code": cat, "round": rnd, "rank": int(rank_m.group())})
        cutoffs = aggregate_cutoffs(seats)
        s = sel[k]
        provisional = "provisional" in s["title"].lower()
        source = {"title": f"MCC — {s['title']}", "publisher": "Medical Counselling Committee (DGHS, MoHFW)", "url": s["url"],
                  "reliability": "official", "doc_kind": "allotment", "sha256": sha256_of(src / f"{k}.pdf"), "data_year": year,
                  "note": ("Fetched from the MCC UG archive (mcc.nic.in)."
                           + (" MCC labels this result PROVISIONAL; a final version was not posted at conversion time." if provisional else "")
                           + (" 2nd mop-up round for BDS only; stored as STRAY (the last round of 2019)." if rkey == "MOPUP2" else ""))}
        name_out = f"mcc_{year}_{rnd.lower()}_cutoffs.csv"
        write_csv(out / name_out, CUTOFF_FIELDS, cutoffs)
        m.put({"file": name_out, "dataset": "cutoffs", "order": 32, "rows": len(cutoffs), "years": [year], "source": source,
               "seats_counted": len(seats), "excluded": dict(excluded), "provisional": provisional,
               "notes": "Opening/closing rank = lowest/highest AIR among seats allotted in this round (fresh allotments and "
                        "upgrades; seats retained from an earlier round are not repeated). Ranks printed with a tie-break "
                        "suffix (e.g. '1(A)', '1.01') use the integer AIR."})
        report[name_out] = {"seats": len(seats), "cutoff_rows": len(cutoffs), "excluded": dict(excluded)}

    def inst_type(ident):
        n = name_of[ident].lower()
        if "DEEMED" in all_types[ident]:
            return "deemed"
        if "aiims" in n or "all india institute of medical" in n:
            return "aiims"
        if "jipmer" in n:
            return "jipmer"
        if re.search(r"\besic?\b|employees state insurance", n):
            return "esic"
        return institution_type_from_name(name_of[ident])

    cols = []
    for ident in sorted(used, key=lambda i: (i[0], name_of[i])):
        alts = sorted({a for a in variants[ident] if a != name_of[ident] and _name_key(a) != _name_key(name_of[ident])})
        cols.append({"name": name_of[ident], "state_code": ident[0], "institution_type": inst_type(ident),
                     "alt_names": "|".join(a for a in alts if len(a) <= 300)})
    write_csv(out / "mcc_colleges.csv", COLLEGE_FIELDS + ["alt_names"], cols)
    newest = max(keys)
    m.put({"file": "mcc_colleges.csv", "dataset": "colleges", "order": 22, "rows": len(cols), "years": sorted({int(k[:4]) for k in keys}),
           "source": {"title": "MCC UG allotment results 2019-2026 — institute names, states and PIN codes as printed",
                      "publisher": "Medical Counselling Committee (DGHS, MoHFW)", "url": "https://mcc.nic.in/archive-ug/",
                      "reliability": "official", "doc_kind": "allotment", "sha256": sha256_of(src / f"{newest}.pdf"),
                      "data_year": int(newest[:4]),
                      "note": "State and PIN come from the address MCC prints after each institute (2022 onwards). Names "
                              "printed without an address (2019-2021) are bound to the one institute whose name has the same "
                              "letters; names that match none or several institutes are excluded and counted."},
           "unidentified_institutes": dict(unmatched_short.most_common())})
    m.save()
    report["colleges"] = len(cols)
    report["unidentified_institute_names"] = len(unmatched_short)
    return report


# --- Madhya Pradesh DME state counselling (dme.mponline.gov.in), pre-extracted by scripts/mp_extract.py -------------
MP_CATEGORY = {"UR": "GEN", "OBC": "OBC", "SC": "SC", "ST": "ST", "EWS": "EWS"}
# horizontal reservations that need a personal certificate the platform does not model: excluded and counted
MP_EXCLUDED_CLASS = {"GS": "MP government-school students (GS)", "SN": "Sainik / ex-servicemen wards (SN)",
                     "FF": "Freedom-fighter wards (FF)"}


def _mp_seat_groups(rec: dict) -> tuple[str, str] | str:
    """(quota, category) for one printed category/class, or the reason it is excluded."""
    cat = rec["cat"]
    if cat == "NRI" or cat.split("/")[1:2] == ["NRI"]:
        return ("NRI", "GEN")
    base, cls, *_ = cat.split("/")
    if cls in MP_EXCLUDED_CLASS:
        return f"class:{cls}"
    if base not in MP_CATEGORY or cls not in ("X", "PH"):
        return f"category:{cat}"
    quota = "SQ" if rec.get("domicile", "Y") in ("Y", "") else "OPEN_STATE"
    return (quota, MP_CATEGORY[base] + ("_PWD" if cls == "PH" else ""))


def convert_mp(src: Path, out: Path) -> dict:
    """``src`` holds sources.json ({files: [{file, year, round, kind (oc|allot), title, url, note}]}), the PDFs and
    one <file>.jsonl per PDF. Writes per-round cutoffs, one college list and one marks-rank file per year."""
    files = json.loads((src / "sources.json").read_text())["files"]
    data = {f["file"]: [json.loads(line) for line in (src / (f["file"][:-4] + ".jsonl")).open(encoding="utf-8")] for f in files}
    # institutes are numbered by DME; one code is one institute across years. Its name = the most recent printed name.
    names: dict[str, Counter] = defaultdict(Counter)
    latest: dict[str, int] = {}
    types: dict[str, Counter] = defaultdict(Counter)
    for f in files:
        for r in data[f["file"]]:
            if f["kind"] == "oc" and r["code"] and r["name"]:
                if f["year"] >= latest.get(r["code"], 0):
                    if f["year"] > latest.get(r["code"], 0):
                        names[r["code"]] = Counter()
                    latest[r["code"]] = f["year"]
                    names[r["code"]][re.sub(r"\s+", " ", r["name"]).strip()] += 1
                if r["type"]:
                    types[r["code"]][r["type"]] += 1
    all_names: dict[str, set] = defaultdict(set)
    for f in files:
        for r in data[f["file"]]:
            if f["kind"] == "oc" and r["code"] and r["name"]:
                all_names[r["code"]].add(re.sub(r"\s+", " ", r["name"]).strip())
    name_of = {c: v.most_common(1)[0][0] for c, v in names.items()}
    courses: dict[str, set] = defaultdict(set)  # a course cell that ran together is read from the institute's other lists
    for f in files:
        for r in data[f["file"]]:
            if f["kind"] == "oc" and r["code"] and r["course"] in ("MBBS", "BDS"):
                courses[r["code"]].add(r["course"])
    # the 2026 round-1 allotment list prints names, not codes: bind each to the code whose name has the same letters
    key_code = {}
    for c, ns in all_names.items():
        for n in ns:
            key_code.setdefault(_name_key(n), set()).add(c)
    # use the MCC spelling for an institute MCC also lists, so both authorities' cutoffs land on one college
    mcc = {}
    mcc_file = out / "mcc_colleges.csv"
    if mcc_file.exists():
        for row in csv.DictReader(mcc_file.open(encoding="utf-8")):
            if row["state_code"] == "MP":
                for n in [row["name"]] + [a for a in (row.get("alt_names") or "").split("|") if a]:
                    mcc.setdefault(_name_key(n), set()).add(row["name"])
    display = {}
    for c, n in name_of.items():
        hits = set().union(*(mcc.get(_name_key(x), set()) for x in all_names[c]))
        display[c] = next(iter(hits)) if len(hits) == 1 else n

    m = Manifest(out)
    report = {}
    points: dict[int, set] = defaultdict(set)
    used: set[str] = set()
    by_round: dict[tuple, list] = defaultdict(list)  # 2018 round 1 was printed as four lists (govt/private x MBBS/BDS)
    for f in files:
        by_round[(f["year"], f["round"])].append(f)
    for (year, rnd), parts in sorted(by_round.items(), key=lambda kv: (kv[0][0], ROUND_ORDER[kv[0][1]])):
        excluded: Counter = Counter()
        groups: dict[tuple, dict] = {}
        for f in parts:
            for r in data[f["file"]]:
                if f["kind"] == "allot":
                    codes = key_code.get(_name_key(r["college"]), set())
                    if len(codes) != 1:
                        excluded["institute_not_identified"] += 1
                        continue
                    code = next(iter(codes))
                    points[year].add((r["score"], r["rank"]))
                    lo, hi, sc, n = r["rank"], r["rank"], r["score"], 1
                else:
                    code = r["code"]
                    points[year].add((r["open_score"], r["open_rank"]))
                    points[year].add((r["close_score"], r["close_rank"]))
                    lo, hi, sc, n = r["open_rank"], r["close_rank"], r["close_score"], r["seats"] or 0
                if code not in display:
                    excluded["institute_not_identified"] += 1
                    continue
                course = r["course"] if r["course"] in ("MBBS", "BDS") else (
                    next(iter(courses[code])) if len(courses[code]) == 1 else "")
                if not course:
                    excluded["course_not_readable"] += r.get("seats") or 1
                    continue
                g = _mp_seat_groups(r)
                if isinstance(g, str):
                    excluded[g] += r.get("seats") or 1
                    continue
                o = groups.setdefault((code, course, *g), {"open": None, "close": None, "score": None, "seats": 0})
                if o["open"] is None or lo < o["open"]:
                    o["open"] = lo
                if o["close"] is None or hi > o["close"]:
                    o["close"], o["score"] = hi, sc
                o["seats"] += n
                used.add(code)
        rows = [{"exam_code": "NEET_UG", "year": year, "college": college_ref(display[c], "MP"), "course_code": crs,
                 "authority_code": "MP_DME", "quota_code": q, "category_code": cat, "round": rnd, "opening_rank": o["open"],
                 "closing_rank": o["close"], "closing_marks": o["score"], "seats_allotted": o["seats"] or ""}
                for (c, crs, q, cat), o in sorted(groups.items())]
        name_out = f"mp_{year}_{rnd.lower()}_cutoffs.csv"
        write_csv(out / name_out, CUTOFF_FIELDS + ["closing_marks"], rows)
        f = parts[0]
        title = f["title"] if len(parts) == 1 else f"{len(parts)} lists: " + "; ".join(p["title"] for p in parts)
        m.put({"file": name_out, "dataset": "cutoffs", "order": 33, "rows": len(rows), "years": [year],
               "source": {"title": f"DME Madhya Pradesh — {title}"[:480], "publisher": "Directorate of Medical Education, Madhya Pradesh",
                          "url": f["url"], "reliability": "official", "doc_kind": "allotment", "sha256": sha256_of(src / f["file"]),
                          "data_year": year,
                          "note": "Fetched from dme.mponline.gov.in." + (" " + f["note"] if f.get("note") else "")
                                  + (" Other lists of this round: " + ", ".join(p["url"] for p in parts[1:]) if len(parts) > 1 else "")},
               "excluded": dict(excluded),
               "notes": ("Opening/closing AIR, closing NEET score and seats as printed in DME's opening-closing list. "
                         if f["kind"] == "oc" else
                         "Aggregated from the provisional allotment list (DME did not post an opening-closing list for this "
                         "round): lowest/highest AIR and the NEET score of the last seat. ")
                        + "MP-domicile seats -> SQ, seats open to non-domicile candidates -> OPEN_STATE; PH -> PwD category; "
                          "NRI -> quota NRI. GS, SN and FF horizontal seats are excluded."})
        report[name_out] = {"rows": len(rows), "excluded": dict(excluded)}

    def itype(c):
        t = types[c].most_common(1)[0][0] if types[c] else ""
        return "government" if t == "GOVT" else "private" if t == "Private" else institution_type_from_name(display[c])

    cols = [{"name": display[c], "state_code": "MP", "institution_type": itype(c), "official_code": f"MP-DME-{c}",
             "alt_names": "|".join(sorted(n for n in all_names[c] if _name_key(n) != _name_key(display[c])))}
            for c in sorted(used, key=lambda c: display[c])]
    write_csv(out / "mp_colleges.csv", COLLEGE_FIELDS + ["official_code", "alt_names"], cols)
    newest = max(files, key=lambda f: (f["year"], ROUND_ORDER[f["round"]]))
    m.put({"file": "mp_colleges.csv", "dataset": "colleges", "order": 21, "rows": len(cols),
           "years": sorted({f["year"] for f in files}),
           "source": {"title": "DME Madhya Pradesh UG opening-closing lists 2018-2026 — institute codes, names and types as printed",
                      "publisher": "Directorate of Medical Education, Madhya Pradesh",
                      "url": "https://dme.mponline.gov.in/Portal/Services/DMEMP/DMEUG/NotificationPage.aspx",
                      "reliability": "official", "doc_kind": "allotment", "sha256": sha256_of(src / newest["file"]),
                      "data_year": newest["year"],
                      "note": "One DME institute code is one college across years; the name is the latest printed one, or "
                              "MCC's spelling when exactly one MCC college has the same name."}})
    # marks -> AIR: every printed opening/closing pair (and each 2026 round-1 seat) is a real (score, AIR) pair.
    # Pairs that contradict the year's order (a higher score with a worse rank) are dropped and counted.
    for year, pts in sorted(points.items()):
        srt = sorted(pts, key=lambda p: (p[1], -p[0]))
        keep, dropped, best = [], 0, None
        for sc, rk in srt:
            if best is not None and sc > best + 1e-9:
                dropped += 1
                continue
            keep.append((sc, rk))
            best = sc if best is None else min(best, sc)
        rows = [{"exam_code": "NEET_UG", "year": year, "marks": f"{sc:g}", "rank": rk, "origin": "allotment_list"}
                for sc, rk in sorted(keep, key=lambda p: p[1])]
        name_out = f"mp_{year}_marks_rank.csv"
        write_csv(out / name_out, MARKS_FIELDS, rows)
        m.put({"file": name_out, "dataset": "marks_rank", "order": 41, "rows": len(rows), "years": [year],
               "source": {"title": f"DME Madhya Pradesh opening-closing lists {year} — (NEET score, AIR) pairs",
                          "publisher": "Directorate of Medical Education, Madhya Pradesh",
                          "url": "https://dme.mponline.gov.in/Portal/Services/DMEMP/DMEUG/NotificationPage.aspx",
                          "reliability": "official", "doc_kind": "allotment",
                          "sha256": sha256_of(src / next(f["file"] for f in files if f["year"] == year)), "data_year": year},
               "dropped_out_of_order": dropped})
        report[name_out] = {"points": len(rows), "dropped_out_of_order": dropped}
    m.save()
    report["colleges"] = len(cols)
    return report


# --- Rajasthan NEET UG Medical & Dental Admission Board (ug.neetrajasthan.com), pre-extracted by scripts/rj_extract.py
# Each college: (name printed in the 2026 lists, MCC's spelling when MCC lists the same college, other printed names).
# The 2023-25 lists abbreviate ('SMS MC, Jaipur'); the table binds every spelling to one college by hand, because short
# forms like 'GMC, Kota' cannot be matched to a full name safely by text alone.
RJ_COLLEGES = [
    ("SMS Medical College, Jaipur", "S.M.S. MEDICAL COLLEGE, JAIPUR", ["SMS MC, Jaipur"]),
    ("Dr SN Medical College, Jodhpur", "DR.S.N. MEDICAL COLLEGE, JODHPUR", ["SN MC, Jodhpur"]),
    ("Sardar Patel Medical College, Bikaner", "SARDAR PATEL MEDICAL COLLEGE, BIKANER", ["SP MC, Bikaner"]),
    ("Jawaharlal Nehru Medical College, Ajmer", "JAWAHAR LAL NEHRU MEDICAL, AJMER", ["JLN MC, Ajmer"]),
    ("R N T Medical College, Udaipur", "R.N.T. MEDICAL COLLEGE, UDAIPUR", ["RNT MC, Udaipur"]),
    ("Government Medical College, Kota", "GOVT.MEDICAL COLLEGE, KOTA", ["GMC, Kota"]),
    ("Jhalawar Medical College, Jhalawar", "JHALAWAR MEDICAL COLLEGE, Jhalawar", ["JMC, Jhalawar"]),
    ("RUHS College of Medical Sciences, Jaipur", "RUHS College of Medical Sciences", ["RUHS CMS, Jaipur"]),
    ("Shri Kalyan Govt. Medical College, Sikar", "SHRI KALYAN GOVT MEDICAL COLLEGE SIKAR", ["S.K. GMC, Sikar"]),
    # renamed: the 2023-25 lists print 'GMC, Bharatpur', the 2026 lists only the new name
    ("Shri jagannath Pahadiya Medical College, Bharatpur", "SJP Medical College, Bharatpur", ["GMC, Bharatpur"]),
    ("Government Medical College, Alwar", "College Government Medical College Alwar", ["GMC, Alwar"]),
    ("Government Medical College, Banswara", "Government Medical College, Banswara, Rajasthan", ["GMC, Banswara"]),
    ("Government Medical College, Baran", "GOVERNMENT MEDICAL COLLEGE, BARAN, RAJASTHAN", ["GMC, Baran"]),
    ("Government Medical College, Barmer", "Govt Medical College Barmer Rajasthan", ["GMC, Barmer"]),
    ("Government Medical College, Bhilwara", "Government Medical College, Bhilwara", ["GMC, Bhilwara"]),
    ("Government Medical College, Bundi", "GOVERNMENT MEDICAL COLLEGE, BUNDI", ["GMC, Bundi"]),
    ("Government Medical College, Chittorgarh", "Government Medical College Chittorgarh", ["GMC, Chittorgarh"]),
    ("Government Medical College, Churu", "Govt Medical College, Churu", ["GMC, Churu"]),
    ("Government Medical College, Dausa", "GMC DAUSA RAJASTHAN", ["GMC, Dausa"]),
    ("Government Medical College, Dholpur", "Government Medical College, Dholpur", ["GMC, Dholpur"]),
    ("Government Medical College, Dungarpur", "Govt Medical College, Dungarpur", ["GMC, Dungarpur"]),
    ("Government Medical College, Hanumangarh", "Government Medical College, Hanumangarh", ["GMC, Hanumangarh"]),
    ("Government Medical College, Jaisalmer", None, ["GMC, Jaisalmer"]),
    ("Government Medical College, Jhunjhunu", "Government Medical College, Jhunjhunu, Rajasthan", ["GMC, Jhunjhunu"]),
    ("Government Medical College, Karauli", "GMC KARAULI", ["GMC, Karauli"]),
    ("Government Medical College, Nagaur", "Govt Medical College, Nagaur Bikaner Road, Nagaur", ["GMC, Nagaur"]),
    ("Government Medical College, Pali", "Government Medical College, Pali", ["GMC, Pali"]),
    ("Government Medical College, Sawai Madhopur", "Government Medical College, Sawai Madhopur", ["GMC, Sawai Madhopur"]),
    ("Government Medical College, Sirohi", "Govt. Medical College, Sirohi (rajasthan)", ["GMC, Sirohi"]),
    ("Government Medical College, Sri Ganganagar", "GOVERNMENT MEDICAL COLLEGE, SRIGANGANAGAR, RAJASTHAN",
     ["GMC, Sriganganagar"]),
    ("Government Medical College, Tonk", "Government medical college, tonk", ["GMC, Tonk"]),
    ("Employees State Insurance Corporation Medical College, Alwar",
     "Employees State Insurance Corporation Medical College, Alwar", ["ESIC Medical College, Alwar"]),
    ("ESIC Medical College and Hospital, Jaipur", None, []),
    ("Government Dental College, Jodhpur", "Government Dental College, Jodhpur", []),
    ("RUHS College of Dental Sciences, Jaipur", "RUHS College of Dental Science, Jaipur", []),
    ("American Int. Inst. of Med. Sc., Udaipur", None, []),
    ("Ananta Institute of Medical Sciences & Research Centre, Rajsamand", None, ["Ananta Institute of Med. Sc., Rajsamand"]),
    ("Arya Medical College and Hospital, Jaipur", None, []),
    ("Balvir Singh Tomar Institute of Medical Sciences and Research, Science Tech City, Jaipur", None,
     ["Balvir Singh Tomar institute of Medical Sciences and research,Jaipur",
      "Balvir Singh Tomar Institute of Medical Sciences and Research, Science Tech City,"]),
    ("Dr B. S. Tomar Institute of Medical Sciences and Research, Jagatpura, Jaipur", None, []),
    ("Bharat Vikas Institute of Medical Sciences, Kota", None, []),
    ("Dr S S Tantia Medical College Hospital & Research Centre, Sri Ganganagar", None,
     ["Dr.SS Tantia Medical College,Hospital and Research Center, Sriganganagar"]),
    ("Geetanjali Institute of Medical Sciences, Jaipur", None, []),
    ("Geetanjali Medical College & Hospital, Udaipur", None, ["Geetanjali MC, Udaipur"]),
    ("JIET Medical College and Hospital, Jodhpur", None, ["JIET Medical College, Jodhpur"]),
    ("JNU Institute for Medical Sciences & Research Centre, Jaipur", None, ["JNU Institute for Med. Sc. & RC, Jaipur"]),
    ("Mahatma Gandhi Medical College and Hospital, Sitapura, Jaipur", None, ["MG MC, Jaipur"]),
    ("National Institute of Medical Sciences & Research (NIMS), Jaipur", None, ["NIMS, Jaipur"]),
    ("Pacific Institute of Medical Sciences, Umarda, Udaipur", None, ["Pacific Insti. of MS, Udaipur"]),
    ("Pacific Medical College & Hospital, Bhilo Ka Bedla, Udaipur", None, ["Pacific MC & Hospital, Udaipur"]),
    ("Prince Medical College & Hospital, Sikar", None, []),
    ("Sudha Medical College, Kota", None, ["Sudha Medical College and Hospital, Kota"]),
    ("Vyas Medical College & Hospital, Jodhpur", None, []),
    ("Darshan Dental College & Hospital, Udaipur", None, ["Darshan Dental College, Udaipur"]),
    ("Daswani Dental College and Research Centre, Kota", None, ["Daswani Dental College, Kota"]),
    ("Dr. S. S. Tantia Dental College, Hospital & Research Centre Sri Ganganagar", None,
     ["Dr.SS Tantia Dental College, Hospital and Research Center, Sriganganagar"]),
    ("Eklavya Dental College, Kotputli", None, []),
    ("Geetanjali Dental And Research Institute, Udaipur", None, ["Geetanjali Dental College, Udaipur"]),
    ("Jaipur Dental College, Jaipur", None, []),
    ("Maharaja Ganga Singh Dental College & Research Centre, Sri Ganganagar", None, ["Maharaja Gangasingh DC, Ganganagar"]),
    ("Mahatma Gandhi Dental College and Hospital, Jaipur", None, ["MG Dental College, Jaipur"]),
    ("NIMS Dental College and Hospital, Jaipur", None, ["NIMS Dental College, Jaipur"]),
    ("Pacific Dental College and Hospital, Udaipur", None, ["Pacific Dental College & Hospital, Udaipur"]),
    ("Pacific Dental College and Research Centre, Udaipur", None, ["Pacific Dental College & RC, Udaipur"]),
    ("R.R. Dental College & Hospital, Udaipur", None, ["RR Dental College, Udaipur"]),
    ("Rajasthan Dental College, Jaipur", None, []),
    ("SURENDERA DENTAL COLLEGE & RESEARCH INSTITUTE, SRI GANGANAGAR", None, ["Surendra Dental College, Ganganagar"]),
    ("Vyas Dental College, Jodhpur", None, []),
]
# seat-category code = 2 letters + B (open to all) / G (reserved for women). 'EB' (2026) and 'EW' (2023-25) are EWS.
RJ_CATEGORY = {"UR": "GEN", "OB": "OBC", "SC": "SC", "ST": "ST", "EW": "EWS", "EB": "EWS", "MB": "RJ_MBC", "SA": "RJ_SA"}
RJ_SEAT = {"govt": "Government", "government": "Government", "gen": "General", "general": "General",
           "mgmt": "Management", "management": "Management", "nri": "NRI"}


def _undouble(s: str) -> str:
    """'GGMMCC, KKoottaa' -> 'GMC, Kota': some rows of the 2023 combined list print every character twice."""
    return " ".join(t[::2] if len(t) > 1 and len(t) % 2 == 0 and t[::2] == t[1::2] else t for t in s.split())


def _rj_seat(rec: dict) -> tuple[str, str, str] | str:
    """(course, college text, seat type) from the 2026 columns or the 2023-25 'MBBS, SMS MC, Jaipur (Govt. Seat)' cell."""
    text = re.sub(r"\s*-\s*Court Order\s*$", "", rec["college"])
    if text != rec["college"]:
        return "court_order"
    course = rec.get("course") or ""
    if not course:
        m = re.match(r"^(MBBS|BDS)\s*[,-]\s*(.*)$", text)
        if not m:
            return "course_not_readable"
        course, text = m.group(1), m.group(2)
    m = re.match(r"^(.*?)\s*\(([^()]*)\)\s*$", text)
    if not m:
        return "seat_type_not_printed"
    seat = RJ_SEAT.get(re.sub(r"[^a-z]", "", m.group(2).lower().replace("seat", "")))
    if not seat:
        return f"seat_type:{m.group(2)}"
    return course, m.group(1).strip(), seat


def _rj_group(rec: dict) -> tuple[str, str] | str:
    """(quota, category) for one allotted seat, or the reason it is excluded."""
    code = (rec.get("cat_allotted") or "").split()
    code = code[1] if len(code) >= 2 else code[0] if code else ""
    if len(code) != 3 or code[:2] not in RJ_CATEGORY or code[2] not in "BG":
        return f"category:{rec.get('cat_allotted')}"
    if code[2] == "G":
        return "women_reserved_seat"
    # 2026 prints the verified additional category in its own column; 2023-25 print it as the second token of the
    # considered category ('OBC PwD -')
    considered = (rec.get("cat_considered") or "").split()
    addl = rec.get("addl") or (considered[1] if len(considered) == 3 else "")
    if addl not in ("", "-", "--") and not addl.startswith("NRI"):
        return "horizontal_reservation_holder"  # PwBD / ex-servicemen / sports: may hold a horizontally reserved seat
    return RJ_CATEGORY[code[:2]], code


def convert_rj(src: Path, out: Path) -> dict:
    """``src`` holds sources.json ({files: [{file, year, round, use (cutoffs|marks), title, url}]}), the PDFs and
    one <file>.jsonl per PDF from scripts/rj_extract.py. Writes per-round cutoffs, one college list and one
    marks-rank file per year that prints NEET scores."""
    files = json.loads((src / "sources.json").read_text())["files"]
    data = {f["file"]: [json.loads(line) for line in (src / (f["file"][:-4] + ".jsonl")).open(encoding="utf-8")]
            for f in files}
    canon: dict[str, str] = {}
    for printed, _mcc, alts in RJ_COLLEGES:
        for n in [printed, *alts]:
            canon[_name_key(n)] = printed
    display = {p: (mcc or p) for p, mcc, _ in RJ_COLLEGES}
    printed_names: dict[str, set] = defaultdict(set)
    seat_types: dict[str, set] = defaultdict(set)

    m = Manifest(out)
    report: dict = {}
    points: dict[int, set] = defaultdict(set)
    points_src: dict[int, list] = defaultdict(list)
    by_round: dict[tuple, list] = defaultdict(list)
    for f in files:
        if f["use"] == "cutoffs":
            by_round[(f["year"], f["round"])].append(f)
        # every row with a printed NEET score is a real (score, AIR) pair
        sno_prev = 0
        for r in data[f["file"]]:
            score, air = r.get("score"), r["air"]
            if str(r["sno"]) != str(sno_prev + 1) and _undouble(str(r["sno"])) == str(sno_prev + 1):
                score = int(_undouble(str(score))) if score is not None else None  # row printed twice over
                air = int(_undouble(str(air)))
            sno_prev += 1
            if score is not None and 0 < score <= 720:
                points[f["year"]].add((score, air))
                if f["file"] not in points_src[f["year"]]:
                    points_src[f["year"]].append(f["file"])
    used: set[str] = set()
    for (year, rnd), parts in sorted(by_round.items(), key=lambda kv: (kv[0][0], ROUND_ORDER[kv[0][1]])):
        excluded: Counter = Counter()
        groups: dict[tuple, dict] = {}
        for f in parts:
            rows_f = data[f["file"]]
            for r in rows_f:
                s = _rj_seat(r)
                if isinstance(s, str):
                    excluded[s] += 1
                    continue
                course, college, seat = s
                c = canon.get(_name_key(college))
                if not c:
                    excluded["college_not_identified"] += 1
                    continue
                printed_names[c].add(college)
                seat_types[c].add(seat)
                g = _rj_group(r)
                if isinstance(g, str):
                    excluded[g] += 1
                    continue
                cat, _code = g
                if seat == "NRI":
                    quota, cat = "NRI", "GEN"
                elif seat == "Management":
                    quota = "MGMT"
                else:  # Government / General (private college state-fee) seats; non-Rajasthan domicile -> open seat
                    dom = r.get("domicile") or "Rajasthan"
                    quota = "SQ" if dom.startswith("Rajasthan") else "OPEN_STATE"
                o = groups.setdefault((c, course, quota, cat), {"open": None, "close": None, "score": None, "seats": 0})
                if o["open"] is None or r["air"] < o["open"]:
                    o["open"] = r["air"]
                if o["close"] is None or r["air"] > o["close"]:
                    o["close"], o["score"] = r["air"], r.get("score")
                o["seats"] += 1
                used.add(c)
        rows = [{"exam_code": "NEET_UG", "year": year, "college": college_ref(display[c], "RJ"), "course_code": crs,
                 "authority_code": "RJ_NEETUG", "quota_code": q, "category_code": cat, "round": rnd,
                 "opening_rank": o["open"], "closing_rank": o["close"],
                 "closing_marks": o["score"] if o["score"] is not None else "", "seats_allotted": o["seats"]}
                for (c, crs, q, cat), o in sorted(groups.items())]
        name_out = f"rj_{year}_{rnd.lower()}_cutoffs.csv"
        write_csv(out / name_out, CUTOFF_FIELDS + ["closing_marks"], rows)
        f = parts[0]
        title = f["title"] if len(parts) == 1 else " + ".join(p["title"] for p in parts)
        m.put({"file": name_out, "dataset": "cutoffs", "order": 34, "rows": len(rows), "years": [year],
               "source": {"title": f"Rajasthan NEET UG Medical & Dental Admission Board — {title}"[:480],
                          "publisher": "NEET UG Medical & Dental Admission/Counselling Board, Rajasthan (SMS Medical College, Jaipur)",
                          "url": f["url"], "reliability": "secondary", "doc_kind": "allotment",
                          "sha256": sha256_of(src / f["file"]), "data_year": year,
                          "note": "Copy of the board's PDF kept in a Google Drive archive; the board publishes at "
                                  "https://ug.neetrajasthan.com, which was not reachable from the build environment, so "
                                  "the copy is not yet hash-checked against the original."
                                  + (" Other lists merged into this round: " + ", ".join(p["url"] for p in parts[1:])
                                     if len(parts) > 1 else "")},
               "excluded": dict(excluded),
               "notes": "Aggregated from the allotment list (seats held after this round): lowest/highest AIR, seats "
                        "allotted and, where printed, the NEET score of the highest AIR. Government and General (private "
                        "state-fee) seats -> SQ (OPEN_STATE when the list prints a non-Rajasthan domicile), Management -> "
                        "MGMT, NRI -> NRI. MBC -> RJ_MBC, SA (ST of the Scheduled Area) -> RJ_SA. Seats reserved for women "
                        "(codes ending G) and holders of a PwD/ex-servicemen/WPP additional category (they may hold a "
                        "horizontally reserved seat far below the category's closing rank) are excluded and counted."})
        report[name_out] = {"rows": len(rows), "excluded": dict(excluded)}

    def itype(c):
        t = institution_type_from_name(display[c])
        if t != "unverified":
            return t
        return "government" if "Government" in seat_types[c] else "private"

    cols = [{"name": display[c], "state_code": "RJ", "institution_type": itype(c),
             "alt_names": "|".join(sorted({n for n in printed_names[c] | {c}
                                           if _name_key(n) != _name_key(display[c])}))}
            for c in sorted(used, key=lambda c: display[c])]
    write_csv(out / "rj_colleges.csv", COLLEGE_FIELDS + ["alt_names"], cols)
    newest = max((f for f in files if f["use"] == "cutoffs"), key=lambda f: (f["year"], ROUND_ORDER[f["round"]]))
    m.put({"file": "rj_colleges.csv", "dataset": "colleges", "order": 22, "rows": len(cols),
           "years": sorted({f["year"] for f in files}),
           "source": {"title": "Rajasthan NEET UG allotment lists 2023-2026 — college names and seat types as printed",
                      "publisher": "NEET UG Medical & Dental Admission/Counselling Board, Rajasthan",
                      "url": "https://ug.neetrajasthan.com", "reliability": "secondary", "doc_kind": "allotment",
                      "sha256": sha256_of(src / newest["file"]), "data_year": newest["year"],
                      "note": "Each college's short (2023-25) and full (2026) printed names are bound by hand; MCC's "
                              "spelling is used when MCC lists the same college. Type: from the name, else government "
                              "when the college has 'Government' seats, else private."}})
    for year, pts in sorted(points.items()):
        srt = sorted(pts, key=lambda p: (p[1], -p[0]))
        keep, dropped, best = [], 0, None
        for sc, rk in srt:
            if best is not None and sc > best:
                dropped += 1
                continue
            keep.append((sc, rk))
            best = sc if best is None else min(best, sc)
        rows = [{"exam_code": "NEET_UG", "year": year, "marks": sc, "rank": rk, "origin": "allotment_list"}
                for sc, rk in sorted(keep, key=lambda p: p[1])]
        name_out = f"rj_{year}_marks_rank.csv"
        write_csv(out / name_out, MARKS_FIELDS, rows)
        first = next(f for f in files if f["file"] == points_src[year][0])
        m.put({"file": name_out, "dataset": "marks_rank", "order": 42, "rows": len(rows), "years": [year],
               "source": {"title": f"Rajasthan NEET UG allotment lists {year} — (NEET score, AIR) of allotted candidates",
                          "publisher": "NEET UG Medical & Dental Admission/Counselling Board, Rajasthan",
                          "url": first["url"], "reliability": "secondary", "doc_kind": "allotment",
                          "sha256": sha256_of(src / first["file"]), "data_year": year,
                          "note": "Lists used: " + ", ".join(points_src[year])},
               "dropped_out_of_order": dropped})
        report[name_out] = {"points": len(rows), "dropped_out_of_order": dropped}
    m.save()
    report["colleges"] = len(cols)
    return report


# --- Uttar Pradesh DGME (upneet.gov.in) state merit lists, pre-extracted by scripts/up_extract.py ---------------------
def convert_up(src: Path, out: Path) -> dict:
    """``src`` holds sources.json ({files: [{file, year, title, url}]}), the merit-list PDFs and one <file>.jsonl per
    PDF. UP publishes registered candidates' (NEET marks, NEET AIR); these become marks -> rank points. The merit list
    names no college, so it yields no cutoffs."""
    files = json.loads((src / "sources.json").read_text())["files"]
    m = Manifest(out)
    report: dict = {}
    by_year: dict[int, list] = defaultdict(list)
    for f in files:
        by_year[f["year"]].append(f)
    for year, parts in sorted(by_year.items()):
        pts = set()
        for f in parts:
            for line in (src / (f["file"][:-4] + ".jsonl")).open(encoding="utf-8"):
                r = json.loads(line)
                if 0 < r["marks"] <= 720 and r["rank"] > 0:
                    pts.add((r["marks"], r["rank"]))
        srt = sorted(pts, key=lambda p: (p[1], -p[0]))
        keep, dropped, best = [], 0, None
        for sc, rk in srt:
            if best is not None and sc > best:
                dropped += 1
                continue
            keep.append((sc, rk))
            best = sc if best is None else min(best, sc)
        rows = [{"exam_code": "NEET_UG", "year": year, "marks": sc, "rank": rk, "origin": "allotment_list"} for sc, rk in keep]
        name_out = f"up_{year}_marks_rank.csv"
        write_csv(out / name_out, MARKS_FIELDS, rows)
        f = parts[0]
        m.put({"file": name_out, "dataset": "marks_rank", "order": 43, "rows": len(rows), "years": [year],
               "source": {"title": f"UP DGME — {f['title']}"[:480],
                          "publisher": "Directorate General of Medical Education and Training, Uttar Pradesh",
                          "url": f["url"], "reliability": "secondary", "doc_kind": "allotment",
                          "sha256": sha256_of(src / f["file"]), "data_year": year,
                          "note": "Copy of DGME's PDF kept in a Google Drive archive; upneet.gov.in sends an incomplete "
                                  "TLS certificate chain, so the original could not be fetched and hash-checked from "
                                  "the build environment. Only NEET marks and AIR are kept."},
               "dropped_out_of_order": dropped})
        report[name_out] = {"points": len(rows), "dropped_out_of_order": dropped}
    m.save()
    return report


# --- West Bengal Medical Counselling Committee (wbmcc.nic.in), pre-extracted by scripts/wb_extract.py --------------
# WBMCC institute name -> MCC's spelling of the same college, so state and all-India cutoffs land on one college.
WB_MCC_NAMES = {
    "BANKURA SAMMILANI MEDICAL COLLEGE, BANKURA": "BANKURA SAMMILANI MED COLL",
    "BARASAT GOVERNMENT MEDICAL COLLEGE AND HOSPITAL": "Barasat Government Medical College & Hospital, West Bengal",
    "BURDWAN DENTAL COLLEGE AND HOSPITAL, BURDWAN": "Burdwan Dental College & Hospital, Burdwan",
    "BURDWAN MEDICAL COLLEGE, BURDWAN": "BURDWAN MEDICAL COLLEGE",
    "CALCUTTA NATIONAL MEDICAL COLLEGE, KOLKATA": "CALCUTTA NATIONAL MED COLL",
    "COLLEGE OF MEDICINE AND JNM HOSPITAL, KALYANI": "COLLEGE OF MEDICINE and JNM HOSPITAL, KALYANI",
    "COLLEGE OF MEDICINE AND SAGORE DUTTA HOSPITAL, KAMARHATI": "Sagar Dutta Medical College & Hospital, Kolkata",
    "DEBEN MAHATA GOVERNMENT MEDICAL COLLEGE AND HOSPITAL": "Deben Mahata Government Medical College & Hospital",
    "DIAMOND HARBOUR GOVT MEDICAL COLLEGE AND HOSPITAL": "Diamond Harbour Govt Medical College",
    "DR. R. AHMED DENTAL COLLEGE AND HOSPITAL, KOLKATA": "DR. R. AHMED DENT.COLL & HOSP",
    "ESI PGI MSR AND ESIC MEDICAL COLLEGE JOKA KOLKATA": "ESIC PGIMSR, Joka, Kolkata, WB",
    "INSTITUTE OF PG MEDICAL EDUCATION AND RESEARCH, KOLKATA": "INST OF PG MED EDU & RESEARCH",
    "JALPAIGURI GOVERNMENT MEDICAL COLLEGE AND HOSPITAL": "Government Medical College & Hospital, Jalpaiguri",
    "JHARGRAM GOVERNMENT MEDICAL COLLEGE AND HOSPITAL": "Jhargram Government Medical College and Hospital, West Bengal",
    "MAHARAJA JITENDRA NARAYAN MEDICAL COLLEGE AND HOSPITAL, COOCHBEHAR":
        "Maharaja Jitendra Narayan Medical College and Hospital Coochbehar",
    "MALDA MEDICAL COLLEGE AND HOSPITAL, MALDA": "MALDA MED. COLLEGE, MALDA",
    "MEDICAL COLLEGE, KOLKATA": "MEDICAL COLLEGE, KOLKATA",
    "MIDNAPORE MEDICAL COLLEGE, MIDNAPUR": "MIDNAPORE MEDICAL COLLEGE, MIDNAPUR",
    "MURSHIDABAD MEDICAL COLLEGE AND HOSPITAL, MURSHIDABAD": "Mursidabad M C & Hospital, Mursidabad",
    "NILRATAN SIRCAR MEDICAL COLLEGE, KOLKATA": "NILRATAN SIRKAR MEDICAL COLLEGE, KOLKATA",
    "NILRATAN SIRKAR MEDICAL COLLEGE, KOLKATA": "NILRATAN SIRKAR MEDICAL COLLEGE, KOLKATA",
    "NORTH BENGAL DENTAL COLLEGE": "NORTH BENGAL DENT.COLL",
    "NORTH BENGAL MEDICAL COLLEGE AND HOSPITAL, DARJEELING": "NORTH BENGAL MED.COLL",
    "PRAFULLA CHANDRA SEN GOVERNMENT MEDICAL COLLEGE":
        "Prafulla Chandra Sen Government Medical College & Hospital, Arambagh",
    "R.G. KAR MEDICAL COLLEGE, KOLKATA": "R.G. KAR MEDICAL COLLEGE",
    "RAIGANJ GOVT MEDICAL COLLEGE AND HOSPITAL": "Raiganj Government Medical College",
    "RAMPURHAT GOVT MEDICAL COLLEGE AND HOSPITAL": "RAMPURHAT GOVT MEDICAL COLLEGE RAMPURHAT",
    "SARAT CHANDRA CHATTOPADHYAY GOVERNMENT MEDICAL COLLEGE AND HOSPITAL":
        "Sarat Chandra Chattopadhyay Govt. Medical College & Hospital, Uluberia",
    "TAMRALIPTO GOVERNMENT MEDICAL COLLEGE AND HOSPITAL": "Tamralipto Government Medical College & Hospital, West Bengal",
}
WB_QUOTA = {"State Quota": "SQ", "Private Management Quota": "MGMT", "NRI Quota": "NRI"}


def _wb_category(cat: str, institute: str, year: int) -> str | None:
    """Central/state category code for a printed allotted category, or None if unknown."""
    pwd = cat.endswith(" PwD")
    base = re.sub(r"\s*\(.*$", "", cat[:-4] if pwd else cat).strip()
    if base == "OBC":
        # ESIC Joka follows the central OBC list in every year; from 2026 WBMCC prints one West Bengal OBC list
        base_code = "OBC" if "ESIC" in institute or year < 2026 else "WB_OBC"
    else:
        base_code = {"UR": "GEN", "SC": "SC", "ST": "ST", "EWS": "EWS", "OBC-A": "WB_OBCA", "OBC-B": "WB_OBCB"}.get(base)
    if not base_code:
        return None
    return base_code + ("_PWD" if pwd else "")


def convert_wb(src: Path, out: Path) -> dict:
    """``src`` holds sources.json ({files: [{file, year, round, title, url, reliability}]}), the PDFs and one
    <file>.jsonl per PDF. Every list holds all seats held after that round, so a round's cutoff row is the lowest and
    highest AIR per institute / course / quota / category."""
    files = json.loads((src / "sources.json").read_text())["files"]
    m = Manifest(out)
    report: dict = {}
    display = lambda n: WB_MCC_NAMES.get(n, n)  # noqa: E731
    printed: dict[str, set] = defaultdict(set)
    quotas_seen: dict[str, set] = defaultdict(set)
    by_round: dict[tuple, list] = defaultdict(list)
    for f in files:
        by_round[(f["year"], f["round"])].append(f)
    for (year, rnd), parts in sorted(by_round.items(), key=lambda kv: (kv[0][0], ROUND_ORDER[kv[0][1]])):
        excluded: Counter = Counter()
        groups: dict[tuple, dict] = {}
        for f in parts:
            for line in (src / (f["file"][:-4] + ".jsonl")).open(encoding="utf-8"):
                r = json.loads(line)
                inst = r["institute"]
                quota = WB_QUOTA.get(r["quota"])
                cat = _wb_category(r["cat"], inst, year)
                if r["course"] not in ("MBBS", "BDS") or not quota or not cat:
                    excluded[f"label:{r['course']}/{r['quota']}/{r['cat']}"] += 1
                    continue
                if quota == "NRI":
                    cat = "GEN"
                c = display(inst)
                printed[c].add(inst)
                quotas_seen[c].add(quota)
                o = groups.setdefault((c, r["course"], quota, cat), {"open": None, "close": None, "seats": 0})
                o["open"] = r["air"] if o["open"] is None else min(o["open"], r["air"])
                o["close"] = r["air"] if o["close"] is None else max(o["close"], r["air"])
                o["seats"] += 1
        rows = [{"exam_code": "NEET_UG", "year": year, "college": college_ref(c, "WB"), "course_code": crs,
                 "authority_code": "WB_MCC", "quota_code": q, "category_code": cat, "round": rnd,
                 "opening_rank": o["open"], "closing_rank": o["close"], "seats_allotted": o["seats"]}
                for (c, crs, q, cat), o in sorted(groups.items())]
        name_out = f"wb_{year}_{rnd.lower()}_cutoffs.csv"
        write_csv(out / name_out, CUTOFF_FIELDS, rows)
        f = parts[0]
        official = all(p["reliability"] == "official" for p in parts)
        m.put({"file": name_out, "dataset": "cutoffs", "order": 35, "rows": len(rows), "years": [year],
               "source": {"title": f"WBMCC UG Medical & Dental — {' + '.join(p['title'] for p in parts)}"[:480],
                          "publisher": "West Bengal Medical Counselling Committee",
                          "url": f["url"], "reliability": "official" if official else "secondary",
                          "doc_kind": "allotment", "sha256": sha256_of(src / f["file"]), "data_year": year,
                          "note": ("Fetched from wbmcc.nic.in (cdnbbsr.s3waas.gov.in)." if official else
                                   "Includes copies of WBMCC's PDFs from a Google Drive archive; the copies of the "
                                   "2024 lists matched the files on wbmcc.nic.in byte for byte in size.")
                                  + (" Other lists merged into this round: " + ", ".join(p["url"] for p in parts[1:])
                                     if len(parts) > 1 else "")},
               "excluded": dict(excluded),
               "notes": "Aggregated from the seat-allotment result (seats held after this round, including retained "
                        "seats): lowest/highest AIR and seats. State Quota -> SQ, Private Management Quota -> MGMT, "
                        "NRI Quota -> NRI. OBC-A/OBC-B -> WB_OBCA/WB_OBCB; from 2026 one West Bengal OBC list -> "
                        "WB_OBC (ESIC Joka's OBC seats follow the central list -> OBC). PwD seats -> the _PWD category."})
        report[name_out] = {"rows": len(rows), "excluded": dict(excluded)}

    def itype(c):
        t = institution_type_from_name(c)
        if t != "unverified":
            return t
        return "private" if "MGMT" in quotas_seen[c] else "government"

    cols = [{"name": c, "state_code": "WB", "institution_type": itype(c),
             "alt_names": "|".join(sorted(n for n in printed[c] if _name_key(n) != _name_key(c)))}
            for c in sorted(printed)]
    write_csv(out / "wb_colleges.csv", COLLEGE_FIELDS + ["alt_names"], cols)
    newest = max(files, key=lambda f: (f["year"], ROUND_ORDER[f["round"]]))
    m.put({"file": "wb_colleges.csv", "dataset": "colleges", "order": 23, "rows": len(cols),
           "years": sorted({f["year"] for f in files}),
           "source": {"title": "WBMCC UG seat-allotment results 2023-2026 — institute names as printed",
                      "publisher": "West Bengal Medical Counselling Committee", "url": "https://wbmcc.nic.in",
                      "reliability": "secondary", "doc_kind": "allotment", "sha256": sha256_of(src / newest["file"]),
                      "data_year": newest["year"],
                      "note": "MCC's spelling is used for the colleges MCC also lists. Type: from the name, else "
                              "private when the college has Private Management Quota seats, else government."}})
    m.save()
    report["colleges"] = len(cols)
    return report


# --- Maharashtra State CET Cell (NEET-UG MBBS/BDS CAP), pre-extracted by scripts/mh_extract.py ----------------------
# CET Cell college code -> MCC's spelling of the same college, so state and all-India cutoffs land on one college.
# Only colleges whose identity is unambiguous are bound; the rest keep the name the CET Cell prints.
MH_MCC_NAMES = {
    "1101": "GRANT MEDICAL COLL & SIR J.J.HOSP", "1102": "LOKMANYA TILAK MUNICIPAL M C",
    "1103": "SETH G.S. MEDICAL COLLEGE, MUMBAI", "1104": "TOPIWALA NATIONAL MEDICAL COLLEGE",
    "1109": "RAJIV GANDHI MEDICAL COLLEGE, THANE", "1110": "B.J. Government Medical College, Pune",
    "1114": "DR. VAISHAMPAYAM MEMORIAL M.C.", "1115": "GOVERNMENT MEDICAL COLLEGE, MIRAJ",
    "1119": "SHRI BHAUSAHEB HIRE GOVT. M.C., DHULE",
    "1132": "Rajarshee Chhatrapati Shahu Maharaj Government Medical College Kolhapur",
    "1140": "Hinduhridayasamrat Balasaheb Thackeray Medical College and Dr. R. N. Cooper Municipal General Hospital, "
            "Maharashtra",
    "1149": "Goverment Medical College And Hospital Jalgaon", "1150": "Govt Medical College Baramati",
    "1151": "GOVERMENT MEDICAL COLLEGE NANDURBAR MAHARARASTRA",
    "1153": "Government Medical College & Hospital, Alibag-Raigad", "1154": "Government Medical College, Sindhudurg",
    "1155": "GOVERNMENT MEDICAL COLLEGE AND GENERAL HOSPITAL, SATARA",
    "1163": "Government Medical College, Mumbai, Maharashtra", "1164": "Government Medical College, Nashik",
    "1166": "Government Medical college, Ambernath", "1221": "GOVT. MEDICAL COLLEGE, NAGPUR",
    "1222": "INDIRA GANDHI GOVT.MEDICAL COLL., NAGPUR", "1226": "SH VASANT RAO NAIK GOVT.M.C.",
    "1234": "GOVERNMENT MEDICAL COLLEGE, AKOLA", "1241": "Govt. Medical College and Hospital, Chandrapur",
    "1242": "Government Medcial College, Gondia", "1248": "MG Inst. of Medical Sciences",
    "1267": "Government Medical College, Amravati", "1268": "Government Medical College, Bhandara",
    "1269": "Government Medical College, BULDHANA", "1270": "Government Medical College, Washim",
    "1327": "GOVT. MEDICAL COLLEGE, AURANGABAD", "1328": "DR.S.C.GOVT MEDICAL COLLEGE",
    "1329": "SWAMI RAMANAND TiRTH RURAL M.C", "1333": "GOVERNMENT MEDICAL COLLEGE, LATUR",
    "1358": "GOVERNMENT MEDICAL COLLEGE, OSMANABAD", "1360": "Government Medical College, Parbhani",
    "1371": "Government Medical College, Hingoli", "1372": "Government Medical College, Jalna",
    "1373": "Goverment Medical College, Gadchiroli",
    "2101": "GOVT. DENTAL COLLEGE & HOSP., MUMBAI", "2102": "NAIR HOSP DENTAL COLLEGE & HOSP",
    "2136": "Goverment Dental College & Hospital, Jalgaon", "2207": "GOVT. DENTAL COLLEGE & HOSP., NAGPUR",
    "2313": "GOVT. DENTAL COLLEGE & HOSP., AURANGABAD",
}
# Government colleges the CET Cell lists that MCC does not list under an unambiguous name (GMC / GDC names are typed below)
MH_GOVT_CODES = {"1159"}  # GMC Ratnagiri: MCC's "Government Medical College and District General Hospital" names no town
MH_CATEGORY = {"OPEN": "GEN", "SC": "SC", "ST": "ST", "OBC": "OBC", "EWS": "EWS", "SEBC": "MH_SEBC", "VJA": "MH_VJA",
               "NTB": "MH_NTB", "NTC": "MH_NTC", "NTD": "MH_NTD"}
MH_STATUS = re.compile(r"\s*\((?:Auto Ret|Ret|No)\b[^)]*\)?\s*$")  # "(Ret.)", "(Auto Ret.)", "(No Pref)", cut "(No"
MH_ROUND = {1: "R1", 2: "R2", 3: "R3"}  # CAP rounds; every later (stray / special stray) list -> STRAY


def _mh_seat(quota: str) -> tuple[str, str] | str:
    """(quota, category) for a printed seat type, or the reason the seat is left out.

    Women-only, defence, hilly-area, orphan, Maharashtra-Karnataka-border and the EM-/PEM- (EMR) seat types are
    horizontal or special reservations the predictor does not model, so they never set a category's cutoff."""
    q = re.sub(r"\s+", " ", quota).strip()
    q = re.sub(r"\s*\(EMD\)$", "", q)  # reserved-category candidate holding an OPEN seat on merit: still an OPEN seat
    if not q:
        return "seat_type_not_printed"
    if q.startswith(("DEF",)):
        return "defence_seat"
    if q.startswith("ORPHAN"):
        return "orphan_seat"
    if q.startswith("MKB"):
        return "border_area_seat"
    if q.endswith(("(EMR)", "(EMR")):
        return "emr_seat_type"
    if q.startswith("AIQ"):
        return "aiq_reverted_seat"  # all-India-quota seats handed back to the state, filled on a separate merit basis
    if " Against " in q or "Inter-se" in q:
        return "converted_seat"  # a seat moved from another category / PH pool, or an inter-se NT/VJ transfer
    if q.split()[0] == "NRI":
        return "NRI", "GEN"
    if q == "I.Q.":
        return "MGMT", "GEN"
    if q == "OPEN MINO":
        return "MINORITY", "GEN"
    if "MINO" in q:
        return "minority_institutional_seat"
    if re.search(r"\(W\)|W$", q.replace(" ", "")):
        return "women_reserved_seat"
    m = re.fullmatch(r"PWD-([A-Z]+) PH", q)
    if m and m.group(1) in MH_CATEGORY:
        return "SQ", MH_CATEGORY[m.group(1)] + "_PWD"
    if q in ("PWD-OPEN", "PWD PH", "PWD"):  # 2023 lists print the open PwD pool as plain "PWD"
        return "SQ", "GEN_PWD"
    if q in MH_CATEGORY:
        return "SQ", MH_CATEGORY[q]
    if q.startswith("H") and q[1:] in MH_CATEGORY:
        return "hilly_area_seat"
    return "unknown_seat_type"


def convert_mh(src: Path, out: Path) -> dict:
    """``src`` holds sources.json ({files: [{file, year, round_no, title, url, reliability}]}), the PDFs and one
    <file>.jsonl per PDF. CAP round 1 lists every allotted seat; later lists reprint only the candidates taking part
    in that round (new allotments, upgrades and retained seats), so each round's opening/closing AIR and seat count
    cover the seats that list prints."""
    files = json.loads((src / "sources.json").read_text())["files"]
    m = Manifest(out)
    report: dict = {}
    names: dict[str, Counter] = defaultdict(Counter)
    quotas_seen: dict[str, set] = defaultdict(set)
    by_round: dict[tuple, list] = defaultdict(list)
    for f in files:
        by_round[(f["year"], MH_ROUND.get(f["round_no"], "STRAY"))].append(f)
    for (year, rnd), parts in sorted(by_round.items(), key=lambda kv: (kv[0][0], ROUND_ORDER[kv[0][1]])):
        excluded: Counter = Counter()
        seats: dict[int, tuple] = {}
        for f in sorted(parts, key=lambda p: p["round_no"]):
            for line in (src / (f["file"][:-4] + ".jsonl")).open(encoding="utf-8"):
                r = json.loads(line)
                code = r["code"].lstrip("0")
                course = {"1": "MBBS", "2": "BDS"}.get(code[:1])
                seat = _mh_seat(r["quota"])
                if course is None:
                    excluded["course_not_mbbs_bds"] += 1
                    continue
                if isinstance(seat, str):
                    excluded[seat] += 1
                    continue
                names[code][MH_STATUS.sub("", r["college"])] += 1
                quotas_seen[code].add(seat[0])
                # merged stray lists: a candidate (AIR) reprinted in a later list keeps only the latest seat
                seats[r["air"]] = (code, course, *seat)
        groups: dict[tuple, dict] = {}
        for air, key in seats.items():
            o = groups.setdefault(key, {"open": air, "close": air, "seats": 0})
            o["open"], o["close"], o["seats"] = min(o["open"], air), max(o["close"], air), o["seats"] + 1
        rows = [{"exam_code": "NEET_UG", "year": year, "college": None, "course_code": crs, "authority_code": "MH_CET",
                 "quota_code": q, "category_code": cat, "round": rnd, "opening_rank": o["open"],
                 "closing_rank": o["close"], "seats_allotted": o["seats"], "_code": code}
                for (code, crs, q, cat), o in sorted(groups.items())]
        by_round[(year, rnd)] = {"parts": parts, "rows": rows, "excluded": excluded}

    def display(code: str) -> str:
        return MH_MCC_NAMES.get(code) or names[code].most_common(1)[0][0]

    for (year, rnd), d in sorted(by_round.items(), key=lambda kv: (kv[0][0], ROUND_ORDER[kv[0][1]])):
        rows = d["rows"]
        for r in rows:
            r["college"] = college_ref(display(r.pop("_code")), "MH")
        name_out = f"mh_{year}_{rnd.lower()}_cutoffs.csv"
        write_csv(out / name_out, CUTOFF_FIELDS, rows)
        parts = sorted(d["parts"], key=lambda p: p["round_no"])
        f = parts[0]
        m.put({"file": name_out, "dataset": "cutoffs", "order": 36, "rows": len(rows), "years": [year],
               "source": {"title": f"Maharashtra State CET Cell NEET(UG) MBBS/BDS — {' + '.join(p['title'] for p in parts)}"[:480],
                          "publisher": "State Common Entrance Test Cell, Maharashtra",
                          "url": f["url"], "reliability": f["reliability"], "doc_kind": "allotment",
                          "sha256": sha256_of(src / f["file"]), "data_year": year,
                          "note": "Copies of the CET Cell's provisional selection lists from a Google Drive archive; "
                                  "every page carries the CET Cell's own heading. The CET Cell's health-science site "
                                  "was not reachable from here to compare the files."
                                  + (" Other lists merged into this round: " + ", ".join(p["url"] for p in parts[1:])
                                     if len(parts) > 1 else "")},
               "excluded": dict(d["excluded"]),
               "notes": "Aggregated from the provisional selection list: lowest/highest AIR and seats per college / "
                        "course / seat type. Round 1 lists every allotted seat; later lists print only the candidates "
                        "in that round (new, upgraded and retained seats), so seats frozen earlier are not counted "
                        "again. Seat types: OPEN (incl. EMD) -> SQ GEN; SC/ST/OBC/EWS -> SQ central codes; SEBC, VJ-A, "
                        "NT-B, NT-C, NT-D -> MH_SEBC, MH_VJA, MH_NTB, MH_NTC, MH_NTD; PWD-x PH -> the _PWD category; "
                        "I.Q. (institutional quota) -> MGMT; OPEN MINO -> MINORITY. Women-only, defence, hilly-area, "
                        "orphan, border-area, EM/PEM (EMR), institutional-minority, AIQ-reverted and converted ('against' / "
                        "inter-se) seats are left out. NRI -> NRI."})
        report[name_out] = {"rows": len(rows), "excluded": dict(d["excluded"])}

    def itype(code: str) -> str:
        if code in MH_MCC_NAMES or code in MH_GOVT_CODES:
            return "government"
        t = institution_type_from_name(display(code))
        if t != "unverified":
            return t
        if re.match(r"G[MD]C\b", display(code)):
            return "government"
        return "private" if "MGMT" in quotas_seen[code] else "unverified"

    cols = [{"name": display(c), "state_code": "MH", "institution_type": itype(c), "official_code": f"MH-{c}",
             "alt_names": "|".join(sorted(n for n in names[c]  # skip names a line break cut short
                                          if not _name_key(display(c)).startswith(_name_key(n))))}
            for c in sorted(names)]
    write_csv(out / "mh_colleges.csv", COLLEGE_FIELDS + ["official_code", "alt_names"], cols)
    newest = max(files, key=lambda f: (f["year"], f["round_no"]))
    m.put({"file": "mh_colleges.csv", "dataset": "colleges", "order": 24, "rows": len(cols),
           "years": sorted({f["year"] for f in files}),
           "source": {"title": "Maharashtra State CET Cell NEET(UG) selection lists 2023-2026 — college codes and names",
                      "publisher": "State Common Entrance Test Cell, Maharashtra", "url": newest["url"],
                      "reliability": "secondary", "doc_kind": "allotment", "sha256": sha256_of(src / newest["file"]),
                      "data_year": newest["year"],
                      "note": "MCC's spelling is used for the government colleges MCC also lists; other colleges keep "
                              "the CET Cell's printed short name, with its code as official_code. Type: government "
                              "for government/corporation colleges, private when the college has institutional-quota "
                              "seats, else unverified."}})
    m.save()
    report["colleges"] = len(cols)
    return report

# --- Gujarat (ACPUGMEC) -------------------------------------------------------------------------------------------
# College codes and names as printed in the ACPUGMEC final institute-wise admitted lists 2023-2026.
GJ_COLLEGES = {
    "AMED": "B. J Medical College Ahmedabad", "BMED": "Government Medical College Vadodara",
    "JMED": "Shri M.P.Shah Government Medical College Jamnagar", "SMED": "Government Medical College Surat",
    "RMED": "Pandit Deendayal Upadhyay Medical College Rajkot", "BHMED": "Government Medical College Bhavnagar",
    "SOLMED": "GMERS Medical College Sola Ahmedabad", "GOTMED": "GMERS Medical College Gotri Vadodara",
    "GMED": "GMERS Medical College Gandhinagar", "PATMED": "GMERS Medical College Dharpur Patan",
    "VALMED": "GMERS Medical College Valsad", "JUMED": "GMERS Medical College Junagadh",
    "HIMMED": "GMERS Medical College Himmatnagar", "VADMED": "GMERS Medical College Vadnagar",
    "PORMED": "GMERS Medical College Porbandar", "GODHMED": "GMERS Medical College Godhra",
    "RAJMED": "GMERS Medical College Rajpipla", "MORMED": "GMERS Medical College Morbi",
    "NAVMED": "GMERS Medical College Navsari", "NHL": "Smt. NHL Municipal Medical College Ahmedabad",
    "NAMOMED": "Narendra Modi Medical College Ahmedabad",
    "SMC": "Surat Municipal Institute of Medical Education & Research (SMIMER) Surat",
    "KMED": "Pramukhswami Medical College Karamsad", "CUMED": "C. U. Shah Medical College Surendranagar",
    "BHUMED": "Gujarat Adani Institute of Medical Sciences Bhuj", "GCSMED": "GCS Medical College Ahmedabad",
    "PRMED": "Parul Institute Of Medical Sciences & Research Post. Limda Dist. Vadodara",
    "PLMED": "Banas Medical College & Research Institute Palanpur", "ZYMED": "Zydus Medical College and Hospital Dahod",
    "NDMED": "Dr. N. D. Desai Faculty of Medical Science and Research Nadiad",
    "VISMED": "Nootan Medical College & Research Centre Visnagar",
    "MKMED": "Dr. M. K. Shah Medical College And Research Centre Ahmedabad", "AMRMED": "Shantabaa Medical College Amreli",
    "BHARMED": "Dr. Kiran C. Patel Medical College & Research Institute Bharuch",
    "SALMED": "SAL Institute of Medical Sciences", "ANAMED": "Ananya College of Medicine and Research",
    "SWAMED": "Swaminarayan Institute of Medical Sciences and Research", "KIRMED": "Kiran Medical College Surat",
    "BHAGMED": "Bhagyoday Medical College Station Road Kadi District Mehsana",
    "ESICMED": "ESIC Medical College Naroda Bapunagar Ahmedabad",
    "MPKBMED": "Matushri Prabhaben Khodabhai Boghara Medical College & Research Centre Atkot Rajkot",
    "SILMED": "National Modern Medical Medical Education and research Institute (Government Medical college)",
    "AD": "Government Dental College And Hospital Ahmedabad", "JD": "Government Dental College and Hospital Jamnagar",
    "MPD": "Manubhai Patel Dental College & Hospital Vadodara", "AHD": "Ahmedabad Dental College And Hospital Bhadaj Ahmedabad",
    "UKD": "Karnavati School of Dentistry Uvarsad Gandhinagar", "ND": "Dharamsinh Desai Institute of Dental Sciences Nadiad",
    "VD": "Narsinhbhai Patel Dental College & Hospital Visnagar",
    "BOPD": "College of Dental Sciences & Research Centre Bopal Manipur Ahmedabad",
    "AMCD": "A.M.C Dental College And Hospital Ahmedabad", "DAMD": "Vaidik Dental College & Research Centre Daman",
    "AMRD": "College of Dental Science and Hospital Amargadh Dist. Bhavnagar",
    "GD": "Goenka Research Institute of Dental Science Piplaj Dist. Gandhinagar",
    "SD": "Siddhpur Dental College and Hospital Siddhpur",
}
GJ_BDS = {"AD", "JD", "MPD", "AHD", "UKD", "ND", "VD", "BOPD", "AMCD", "DAMD", "AMRD", "GD", "SD"}
GJ_STATE = {"DAMD": "DH", "SILMED": "DH"}  # Daman and Silvassa colleges take part in Gujarat counselling
# Colleges MCC also lists (AIQ): MCC's spelling, so both quotas land on one college.
GJ_MCC_NAMES = {
    "AMED": "B.J. MEDICAL COLLEGE, AHMEDABAD", "BMED": "MEDICAL COLLEGE, BARODA",
    "JMED": "M.P. SHAH MEDICAL COLLEGE, JAMNAGAR", "SMED": "GOVERNMENT MEDICAL COLLEGE, SURAT",
    "RMED": "Pt. D.D.U MEDICAL COLLEGE, RAJKOT", "BHMED": "MEDICAL COLLEGE, BHAVNAGAR",
    "MORMED": "GMERS Medical College, Morbi", "NAVMED": "GMERS Medical College, Navsari",
    "GODHMED": "GMERS Medical College, Panchmahal Godhra", "PORMED": "GMERS Medical College, Porbandar",
    "RAJMED": "GMERS Medical College, Rajpipla", "AD": "GOVT. DENTAL COLLEGE & HOSP, AHMEDABAD",
    "JD": "GOVT. DENTAL COLL.& HOSP., JAMNAGAR",
}
# Starred "* Indicate Government Colleges" in the ACPUGMEC last-merit tables.
GJ_GOVT = {"AD", "AMED", "BHMED", "BMED", "JD", "JMED", "RMED", "SMED"}
GJ_CATEGORY = {"OP": "GEN", "SC": "SC", "ST": "ST", "SE": "GJ_SEBC", "EW": "EWS"}
GJ_ROUND = {1: "R1", 2: "R2", 3: "R3"}


def _gj_seat(quota: str, cat: str) -> tuple[str, str] | str:
    """(quota_code, category_code) for an allotted seat, or the reason it is left out."""
    if quota == "MQ" and cat == "MQ":
        return "MGMT", "GEN"
    if quota == "NQ" and cat == "NRI":
        return "NRI", "GEN"
    if quota == "AQ":
        return "aiq_ayush_seat"
    base, pwd = (cat[:-2], True) if cat.endswith("PH") else (cat, False)
    if quota not in ("GQ", "LQ") or base not in GJ_CATEGORY:
        return "unknown_seat_type"
    if quota == "LQ" and pwd:
        return "unknown_seat_type"
    return ("SQ" if quota == "GQ" else "INTERNAL"), GJ_CATEGORY[base] + ("_PWD" if pwd else "")


def convert_gj(src: Path, out: Path) -> dict:
    """``src`` holds sources.json ({files: [{file, year, round_no, title, url, reliability}]}), the PDFs and one
    <file>.jsonl per PDF (scripts/gj_extract.py). The round 1-3 merit-wise lists reprint every seat held after that
    round (retained seats keep their first round), so each of those rounds covers all seats held then. Rounds 4-6
    (stray / special stray) list only the new allotments and are merged into one STRAY round."""
    files = json.loads((src / "sources.json").read_text())["files"]
    m = Manifest(out)
    report: dict = {}
    by_round: dict[tuple, list] = defaultdict(list)
    seen: set = set()
    for f in files:
        by_round[(f["year"], GJ_ROUND.get(f["round_no"], "STRAY"))].append(f)
    for (year, rnd), parts in sorted(by_round.items(), key=lambda kv: (kv[0][0], ROUND_ORDER[kv[0][1]])):
        excluded: Counter = Counter()
        seats: dict[int, tuple] = {}
        for f in sorted(parts, key=lambda p: p["round_no"]):
            for line in (src / (f["file"][:-4] + ".jsonl")).open(encoding="utf-8"):
                r = json.loads(line)
                if r["code"] not in GJ_COLLEGES:
                    excluded["course_not_mbbs_bds"] += 1
                    continue
                seat = _gj_seat(r["quota"], r["cat"])
                if isinstance(seat, str):
                    excluded[seat] += 1
                    continue
                seen.add((r["code"], seat[0]))
                seats[r["air"]] = (r["code"], "BDS" if r["code"] in GJ_BDS else "MBBS", *seat)
        groups: dict[tuple, dict] = {}
        for air, key in seats.items():
            o = groups.setdefault(key, {"open": air, "close": air, "seats": 0})
            o["open"], o["close"], o["seats"] = min(o["open"], air), max(o["close"], air), o["seats"] + 1
        rows = [{"exam_code": "NEET_UG", "year": year, "college": college_ref(_gj_display(code), _gj_state(code)),
                 "course_code": crs, "authority_code": "GJ_ACPUGMEC", "quota_code": q, "category_code": cat,
                 "round": rnd, "opening_rank": o["open"], "closing_rank": o["close"], "seats_allotted": o["seats"]}
                for (code, crs, q, cat), o in sorted(groups.items())]
        name_out = f"gj_{year}_{rnd.lower()}_cutoffs.csv"
        write_csv(out / name_out, CUTOFF_FIELDS, rows)
        parts = sorted(parts, key=lambda p: p["round_no"])
        f = parts[0]
        m.put({"file": name_out, "dataset": "cutoffs", "order": 36, "rows": len(rows), "years": [year],
               "source": {"title": f"Gujarat ACPUGMEC NEET-UG MBBS/BDS — {' + '.join(p['title'] for p in parts)}"[:480],
                          "publisher": "Admission Committee for Professional Under Graduate Medical Educational "
                                       "Courses (ACPUGMEC), Gandhinagar",
                          "url": f["url"], "reliability": f["reliability"], "doc_kind": "allotment",
                          "sha256": sha256_of(src / f["file"]), "data_year": year,
                          "note": "Copies of ACPUGMEC's merit-wise allotment lists from a Google Drive archive; every "
                                  "page carries ACPUGMEC's own heading. The files were not compared with "
                                  "medadmgujarat.org."
                                  + (" Other lists merged into this round: " + ", ".join(p["url"] for p in parts[1:])
                                     if len(parts) > 1 else "")},
               "excluded": dict(excluded),
               "notes": "Aggregated from the merit-wise allotment list: lowest/highest AIR and seats per college / "
                        "course / seat type. Rounds 1-3 reprint every seat held after the round; the stray rounds "
                        "(4-6) list only new allotments. Seat types: GQ (government seat, state quota) OP/SC/ST/EW -> "
                        "SQ GEN/SC/ST/EWS, SE (SEBC) -> GJ_SEBC, xxPH -> the _PWD category; LQ (municipal college "
                        "local seats, NHL Ahmedabad / SMIMER Surat) -> INTERNAL; MQ -> MGMT; NQ -> NRI. AYUSH "
                        "colleges and 15% AIQ AYUSH seats (AQ) are left out."})
        report[name_out] = {"rows": len(rows), "excluded": dict(excluded)}

    def itype(code: str) -> str:
        if code in GJ_GOVT:
            return "government"
        t = institution_type_from_name(GJ_COLLEGES[code])
        if t != "unverified":
            return t
        if code.endswith(("MED", "D")) and not GJ_COLLEGES[code].startswith("GMERS") and code != "NAMOMED" \
                and (code, "MGMT") in seen:
            return "private"
        return "unverified"

    codes = sorted({c for c, _ in seen})
    cols = [{"name": _gj_display(c), "state_code": _gj_state(c), "institution_type": itype(c),
             "official_code": f"GJ-{c}",
             "alt_names": GJ_COLLEGES[c] if _gj_display(c) != GJ_COLLEGES[c] else ""} for c in codes]
    write_csv(out / "gj_colleges.csv", COLLEGE_FIELDS + ["official_code", "alt_names"], cols)
    newest = max(files, key=lambda f: (f["year"], f["round_no"]))
    m.put({"file": "gj_colleges.csv", "dataset": "colleges", "order": 24, "rows": len(cols),
           "years": sorted({f["year"] for f in files}),
           "source": {"title": "Gujarat ACPUGMEC NEET-UG allotment lists 2023-2026 — college codes and names",
                      "publisher": "Admission Committee for Professional Under Graduate Medical Educational Courses "
                                   "(ACPUGMEC), Gandhinagar", "url": newest["url"],
                      "reliability": "secondary", "doc_kind": "allotment", "sha256": sha256_of(src / newest["file"]),
                      "data_year": newest["year"],
                      "note": "Names from ACPUGMEC's final institute-wise admitted lists; MCC's spelling is used for "
                              "the colleges MCC also lists. Type: government for the colleges ACPUGMEC stars as "
                              "government, esic/government when the name says so, private for other colleges with "
                              "management seats; GMERS society and municipal colleges stay unverified."}})
    m.save()
    report["colleges"] = len(cols)
    return report


def _gj_display(code: str) -> str:
    return GJ_MCC_NAMES.get(code) or GJ_COLLEGES[code]


def _gj_state(code: str) -> str:
    return GJ_STATE.get(code, "GJ")

# --- Odisha (OJEE) ------------------------------------------------------------------------------------------------
# OJEE prints institutes by abbreviation ("SCB MCH, CUTTACK"). Key: the printed name with spacing/case/'&'-vs-'and'
# folded (see _od_key). Value: (canonical code, course). Spelling variants seen in 2023-2026 lists map to one code.
OD_PRINTED = {
    "SCB MCH, CUTTACK": ("SCB", "MBBS"), "MKCG MCH, BERHAMPUR": ("MKCG", "MBBS"), "VIMSAR, BURLA": ("VIMSAR", "MBBS"),
    "SLN MCH, KORAPUT": ("SLN", "MBBS"), "PRM MCH, BARIPADA": ("PRM", "MBBS"), "BB MCH, BALANGIR": ("BB", "MBBS"),
    "FM MCH, BALASORE": ("FM", "MBBS"), "SJMCH, PURI": ("SJ", "MBBS"), "GMCH, KEONJHAR": ("KEONJHAR", "MBBS"),
    "GMCH, SUNDERGARH": ("SUNDERGARH", "MBBS"), "JKMCH, JAJPUR": ("JAJPUR", "MBBS"),
    "Government Medical College, Bhawanipatna": ("BHAWANIPATNA", "MBBS"),
    "Government Medical College Bhawanipatna": ("BHAWANIPATNA", "MBBS"),
    "PABITRA MOHAN PRADHAN MEDICAL COLLEGE, TALCHER": ("TALCHER", "MBBS"),
    "GOVERNMENT MEDICAL COLLEGE , PHULBANI, KANDHAMAL": ("PHULBANI", "MBBS"),
    "HITECH MCH, BHUBANESWAR": ("HITECH_BBSR", "MBBS"), "HITECH MCH, ROURKELA": ("HITECH_RKL", "MBBS"),
    "DRIEMS Institute of Health Sciences & Hospital, Hairapari": ("DRIEMS", "MBBS"),
    "DRIEMS Institute of Health Sciences and Hospital, Hairapari": ("DRIEMS", "MBBS"),
    "DRIEMS Institute of Health Sciences and Hospital, Kairapari": ("DRIEMS", "MBBS"),
    "SCB DENTAL COLLEGE, CUTTACK": ("SCB_DENTAL", "BDS"), "HITECH DENTAL COLLEGE, BHUBANESWAR": ("HITECH_DENTAL", "BDS"),
}
# Display name: MCC's spelling where MCC also lists the college (so AIQ and state quota land on one college),
# otherwise OJEE's printed name with "MCH" written out.
OD_NAMES = {
    "SCB": "S.C.B. MEDICAL COLLEGE, CUTTACK", "MKCG": "MAHARAJA K.C. GAJAPATI M.C.",
    "VIMSAR": "V.S.S. MEDICAL COLLEGE, BURLA", "SLN": "Saheed Laxman Nayak Med. College and Hos., Koraput",
    "PRM": "Pt. Raghunath Murmu Med. College, Baripada", "BB": "Bhima Bhoi Medical College and Hospital",
    "FM": "Government of Medical College and Hospital, Balasore", "SJ": "Sri Jagannath Medical College & Hospital, Puri",
    "KEONJHAR": "Government Medical College and Hospital, Keonjhar", "SUNDERGARH": "Government Medical College, Sundargarh",
    "JAJPUR": "Government Medical College and Hospital, Jajpur, Odisha (Renamed as Jajati Keshari Medical College and "
              "Hospital, Jajpur)",
    "BHAWANIPATNA": "Saheed Rendo Majhi Medical College & Hospital, Bhawanipatna, Kalahandi",
    "TALCHER": "PABITRA MOHAN PRADHAN MEDICAL COLLEGE & HOSPITAL", "SCB_DENTAL": "S.C.B. MEDICAL COLL(DENTAL)",
    "PHULBANI": "Government Medical College, Phulbani, Kandhamal",
    "HITECH_BBSR": "Hi-Tech Medical College & Hospital, Bhubaneswar",
    "HITECH_RKL": "Hi-Tech Medical College & Hospital, Rourkela",
    "HITECH_DENTAL": "Hi-Tech Dental College, Bhubaneswar",
    "DRIEMS": "DRIEMS Institute of Health Sciences & Hospital",
}
# OJEE 2025 round-1 seat matrix (No. OJEE/0390) groups colleges under "GOVT." and "PVT." totals. Talcher and
# Phulbani are not in that matrix; Phulbani's printed name says Government, Talcher stays unverified.
OD_GOVT = {"SCB", "MKCG", "FM", "SJ", "BB", "KEONJHAR", "SUNDERGARH", "BHAWANIPATNA", "JAJPUR", "VIMSAR", "PRM", "SLN",
           "SCB_DENTAL", "PHULBANI"}
OD_PRIVATE = {"HITECH_BBSR", "HITECH_RKL", "DRIEMS", "HITECH_DENTAL"}
OD_CATEGORY = {"OP": "GEN", "SC": "SC", "ST": "ST", "EW": "EWS", "EB": "OD_SEBC"}
OD_ROUND = {"R1": "R1", "R2": "R2", "R3": "R3", "STRAY": "STRAY"}


def _od_key(name: str) -> str:
    return re.sub(r"[^a-z]", "", name.lower().replace("&", "and"))


_OD_KEYS = {_od_key(k): v for k, v in OD_PRINTED.items()}


def _od_seat(quota: str, seat: str) -> tuple[str, str] | str:
    """(quota_code, category_code) for an OJEE allotted category (OPNO, SCPH, ...), or the reason it is left out."""
    base, sub = seat[:2], seat[2:]
    if quota == "SGS":
        return "sgs_govt_school_quota"
    if base not in OD_CATEGORY or sub not in ("NO", "PH", "GC", "EX"):
        return "unknown_seat_type"
    if sub == "GC":
        return "green_card_horizontal"
    if sub == "EX":
        return "ex_servicemen_horizontal"
    if quota == "NRI":
        return ("NRI", "GEN") if seat == "OPNO" else "unknown_seat_type"
    return "SQ", OD_CATEGORY[base] + ("_PWD" if sub == "PH" else "")


def convert_od(src: Path, out: Path) -> dict:
    """``src`` holds sources.json ({files: [{file, year, round, title, url, reliability, merit_list?}]}), the PDFs and
    one <file>.jsonl per allotment PDF (scripts/od_extract.py, AIR already joined from the state merit list for
    2023-2025). Every round-1/2/3 list reprints all seats held after that round; the 2026 stray list holds only the
    seats filled in that round."""
    files = json.loads((src / "sources.json").read_text())["files"]
    m = Manifest(out)
    report: dict = {}
    seen: set = set()
    for f in sorted(files, key=lambda f: (f["year"], ROUND_ORDER[OD_ROUND[f["round"]]])):
        year, rnd = f["year"], OD_ROUND[f["round"]]
        excluded: Counter = Counter()
        groups: dict[tuple, dict] = {}
        for line in (src / (f["file"][:-4] + ".jsonl")).open(encoding="utf-8"):
            r = json.loads(line)
            inst = _OD_KEYS.get(_od_key(r["institute"]))
            if inst is None or inst[1] != r["course"]:
                excluded["unknown_institute"] += 1
                continue
            seat = _od_seat(r["quota"], r["seat"])
            if isinstance(seat, str):
                excluded[seat] += 1
                continue
            seen.add(inst[0])
            o = groups.setdefault((*inst, *seat), {"open": r["air"], "close": r["air"], "seats": 0})
            o["open"], o["close"], o["seats"] = min(o["open"], r["air"]), max(o["close"], r["air"]), o["seats"] + 1
        rows = [{"exam_code": "NEET_UG", "year": year, "college": college_ref(OD_NAMES[code], "OD"),
                 "course_code": crs, "authority_code": "OD_OJEE", "quota_code": q, "category_code": cat,
                 "round": rnd, "opening_rank": o["open"], "closing_rank": o["close"], "seats_allotted": o["seats"]}
                for (code, crs, q, cat), o in sorted(groups.items())]
        name_out = f"od_{year}_{rnd.lower()}_cutoffs.csv"
        write_csv(out / name_out, CUTOFF_FIELDS, rows)
        merit = f.get("merit_list")
        m.put({"file": name_out, "dataset": "cutoffs", "order": 37, "rows": len(rows), "years": [year],
               "source": {"title": f"Odisha OJEE NEET-UG MBBS/BDS — {f['title']}"[:480],
                          "publisher": "Odisha Joint Entrance Examination (OJEE) Committee, Bhubaneswar",
                          "url": f["url"], "reliability": f["reliability"], "doc_kind": "allotment",
                          "sha256": sha256_of(src / f["file"]), "data_year": year,
                          "note": "Copy of OJEE's allotment list from a Google Drive archive; every page carries "
                                  "OJEE's heading and notice number. Not compared with ojee.nic.in."
                                  + (f" This list prints the OJEE state rank only; NEET AIR is taken from the OJEE "
                                     f"state merit list '{merit['title']}' ({merit['url']}, sha256 "
                                     f"{sha256_of(src / merit['file'])}), matched on state rank. Rows whose state "
                                     f"rank is not in that merit list are left out ({f.get('unmatched', 0)})."
                                     if merit else "")},
               "excluded": dict(excluded),
               "notes": "Aggregated from the allotment list: lowest/highest NEET AIR and seats per college / course / "
                        "seat type. HS (home state, 85% state quota) OPNO/SCNO/STNO/EWNO/EBNO -> SQ GEN/SC/ST/EWS/"
                        "OD_SEBC, xxPH -> the _PWD category, NRI OPNO -> NRI GEN. Left out: SGS (7% government-school "
                        "students' quota), GC (green card) and EX (ex-servicemen) horizontal seats."})
        report[name_out] = {"rows": len(rows), "excluded": dict(excluded)}

    def itype(code: str) -> str:
        if code in OD_GOVT:
            return "government"
        if code in OD_PRIVATE:
            return "private"
        return institution_type_from_name(OD_NAMES[code])

    codes = sorted(seen)
    printed = defaultdict(list)
    for k, v in OD_PRINTED.items():
        printed[v[0]].append(k)
    cols = [{"name": OD_NAMES[c], "state_code": "OD", "institution_type": itype(c), "official_code": f"OD-{c}",
             "alt_names": "|".join(printed[c])} for c in codes]
    write_csv(out / "od_colleges.csv", COLLEGE_FIELDS + ["official_code", "alt_names"], cols)
    newest = max(files, key=lambda f: (f["year"], ROUND_ORDER[OD_ROUND[f["round"]]]))
    m.put({"file": "od_colleges.csv", "dataset": "colleges", "order": 25, "rows": len(cols),
           "years": sorted({f["year"] for f in files}),
           "source": {"title": "Odisha OJEE NEET-UG allotment lists 2023-2026 and 2025 round-1 seat matrix — institutes",
                      "publisher": "Odisha Joint Entrance Examination (OJEE) Committee, Bhubaneswar",
                      "url": newest["url"], "reliability": "secondary", "doc_kind": "allotment",
                      "sha256": sha256_of(src / newest["file"]), "data_year": newest["year"],
                      "note": "MCC's spelling is used for colleges MCC also lists; the OJEE printed names are kept as "
                              "alternative names. Type from the GOVT./PVT. grouping of OJEE seat matrix "
                              "No. OJEE/0390 (2025); Talcher (not in that matrix) stays unverified."}})
    m.save()
    report["colleges"] = len(cols)
    return report

# --- Chhattisgarh (DME CG) ----------------------------------------------------------------------------------------
# The allotment lists wrap institute names over several lines, so an institute is recognised by a distinctive part
# of its printed name (case-insensitive) within the row's band. (code, course, pattern, display name, type).
# Names as printed in the CG NEET-UG 2026 round-1 OR-CR list; type from "Government" in the name or the college
# being a private society/trust college (management and NRI seats in the same lists).
CG_INSTITUTES = [  # (code, course, name pattern, place pattern or None, display name, type)
    ("JNM", "MBBS", r"jawahar|nehru", None, "Pt. Jawahar Lal Nehru Memorial Medical College, Raipur", "government"),
    ("CIMS", "MBBS", r"\bcims\b|chhattisgarh(?:\s+\S+){0,8}?\s+institute", r"bilaspur",
     "Chhattisgarh Institute of Medical Sciences (CIMS), Bilaspur", "government"),
    ("RAJNANDGAON", "MBBS", r"vajpayee|atal(?:\s+\S+){0,8}?\s+bihari|\bmgmc\b", r"rajnandgaon",
     "Bharat Ratna Late Shree Atal Bihari Vajpayee Memorial Medical College, Rajnandgaon", "government"),
    ("DURG", "MBBS", r"chandulal|chandrakar", r"kachandur",
     "Chandulal Chandrakar Memorial Government Medical College, Durg", "government"),
    ("RAIGARH", "MBBS", r"lakhi ?ram|lakhi(?:\s+\S+){0,8}?\s+ram", r"raigarh",
     "Late Shri Lakhi Ram Agrawal Memorial Government Medical College, Raigarh", "government"),
    ("AMBIKAPUR", "MBBS", r"singhdeo", r"ambikapur",
     "Rajmata Smt. Devendra Kumari Singhdeo Government Medical College, Ambikapur", "government"),
    ("JAGDALPUR", "MBBS", r"baliram|kashyap", r"jagdalpur",
     "Late Shri Baliram Kashyap Memorial Medical College, Jagdalpur", "government"),
    ("KORBA", "MBBS", r"bisahu|mahant", r"korba", "Late Bisahu Das Mahant Memorial Medical College, Korba", "government"),
    ("KANKER", "MBBS", r"indira(?:\s+\S+){0,8}?\s+gandhi", r"kanker",
     "Late Smt. Indira Gandhi Memorial Government Medical College, Kanker", "government"),
    ("MAHASAMUND", "MBBS", r"mahasamund", None, "Government Medical College, Mahasamund", "government"),
    ("GEEDAM", "MBBS", r"geedam|dantewada", None, "Government Medical College, Geedam, Dantewada", "government"),
    ("JANJGIR", "MBBS", r"janjgir", None, "Government Medical College, Janjgir-Champa", "government"),
    ("KABIRDHAM", "MBBS", r"kabirdham|kawardha", None, "Government Medical College, Kabirdham", "government"),
    ("JASHPUR", "MBBS", r"kunkuri|jashpur", None, "Government Medical College, Kunkuri-Jashpur", "government"),
    ("MANENDRAGARH", "MBBS", r"manendragarh", None, "Government Medical College, Manendragarh", "government"),
    ("GDC_RAIPUR", "BDS", r"(?:government|govt\.?)(?:\s+\S+){0,8}?\s+dental", None, "Government Dental College, Raipur", "government"),
    ("SSIMS", "MBBS", r"shankaracharya", r"science, junwani|\bims\b",
     "Shri Shankaracharya Institute of Medical Sciences, Junwani, Bhilai", "private"),
    ("RIMS", "MBBS", r"raipur institute", r"sciences, ?raipur",
     "Raipur Institute of Medical Sciences, Raipur", "private"),
    ("BALAJI", "MBBS", r"balaji", r"mowa|science, raipur", "Shri Balaji Institute of Medical Science, Mowa, Raipur",
     "private"),
    ("AIMMCR", "MBBS", r"abhishek|mishra", r"college (?:&|and) research",
     "Abhishek I Mishra Memorial Medical College & Research, Junwani, Bhilai", "private"),
    ("RAWATPURA", "MBBS", r"rawatpura", r"nava raipur|naya raipur",
     "Shri Rawatpura Sarkar Institute of Medical Sciences and Research, Nava Raipur", "private"),
    ("PADMAWATI", "MBBS", r"padmawati", r"pacheda", "Maa Padmawati Institute of Medical Sciences, Pacheda, Raipur",
     "private"),
    ("CGDENTAL", "BDS", r"chhattisgarh(?:\s+\S+){0,8}?\s+dental", r"rajnandgaon",
     "Chhattisgarh Dental College and Research Institute, Rajnandgaon", "private"),
    ("MAITRI", "BDS", r"maitri", r"durg", "Maitri College of Dentistry and Research Center, Durg", "private"),
    ("HORIZON", "BDS", r"horizon", None, "New Horizon Dental College and Research Institute, Bilaspur", "private"),
    ("RUNGTA", "BDS", r"rungta", r"bhilai", "Rungta College of Dental Sciences & Research, Bhilai", "private"),
    ("TRIVENI", "BDS", r"triveni", None, "Triveni Institute of Dental Sciences, Hospital & Research Centre, Bilaspur",
     "private"),
    ("BALAJI_DENTAL", "BDS", r"balaji", None, "Shri Balaji Institute of Dental Sciences, Raipur", "private"),
]
_CG_NAME = [(c[0], c[1], re.compile(c[2], re.I)) for c in CG_INSTITUTES]
_CG_PLACE = [(c[0], c[1], re.compile(c[3], re.I)) for c in CG_INSTITUTES if c[3]]
CG_BY_CODE = {c[0]: c for c in CG_INSTITUTES}


def cg_institute(texts: list[str], course: str) -> str | None:
    """Code of the CG institute offering ``course`` named in the row's text. ``texts`` go from the row's own ruled
    cell outwards. On each window an institute name is tried first, then (on the two closest windows only) a place
    name such as "... COLLEGE, AMBIKAPUR"; the first window naming exactly one institute wins, two or more stop."""
    for i, text in enumerate(texts):
        for table in ((_CG_NAME, _CG_PLACE) if i < 2 else (_CG_NAME,)):
            hits = {code for code, crs, pat in table if crs == course and pat.search(text)}
            if len(hits) == 1:
                return hits.pop()
            if len(hits) > 1:
                return None
    return None

# MCC's spelling for the CG colleges MCC also lists (AIQ seats), so both quotas land on one college.
CG_MCC_NAMES = {
    "JNM": "Pt. J N M MEDICAL COLLEGE, RAIPUR", "CIMS": "CHHATTISGARH INSTITUTE OF MEDICAL SCIENCES, BILASP",
    "DURG": "Chandulal Chandrakar Memorial Government Medical College, Durg", "GDC_RAIPUR": "GOVT. DENTAL COLLEGE, RAIPUR",
    "GEEDAM": "Government Medical College Dantewada", "MAHASAMUND": "Government Medical College Mahasamund Chhattisgarh",
    "KANKER": "Government Medical College, Kanker, Chhattisgarh", "KORBA": "Government Medical College, Korba(C.G.)",
    "RAJNANDGAON": "Government Medical College, Rajnandgaon", "JAGDALPUR": "Lt. B R K Government Medical College, Jagdalpur",
    "RAIGARH": "Lt. L A M Govt. Medical College, Raigarh",
    "AMBIKAPUR": "Rajmata shrimati devendra kumari singhdeo government medical college, ambikapur",
}
CG_CATEGORY = {"UR": "GEN", "OBC": "OBC", "SC": "SC", "ST": "ST", "EWS": "EWS", "EW": "EWS"}
CG_QUOTA = {"GQ": "SQ", "Mgmt": "MGMT", "NRI": "NRI", "NR": "NRI", "Minority": "MINORITY"}


def _cg_seat(quota: str, seat: str) -> tuple[str, str] | str:
    """(quota_code, category_code) for a CG allotted quota + category (GQ + OBC-NC ...), or why it is left out."""
    base, _, sub = seat.partition("-")
    if base == "SST":
        return "special_st_seat"
    if sub == "F":
        return "female_horizontal"
    if sub == "EX":
        return "ex_servicemen_horizontal"
    if sub == "FF":
        return "freedom_fighter_horizontal"
    if quota not in CG_QUOTA or base not in CG_CATEGORY or sub not in ("NC", "PH"):
        return "unknown_seat_type"
    q = CG_QUOTA[quota]
    if q in ("NRI", "MINORITY") and seat != "UR-NC":
        return "unknown_seat_type"
    return q, CG_CATEGORY[base] + ("_PWD" if sub == "PH" else "")


def _cg_display(code: str) -> str:
    return CG_MCC_NAMES.get(code) or CG_BY_CODE[code][4]


def convert_cg(src: Path, out: Path) -> dict:
    """``src`` holds sources.json ({files: [{file, year, round, title, url, reliability}]}; round R1 | R2 | MOPUP |
    STRAY, several files may share one STRAY round), the PDFs and one <file>.jsonl per PDF (scripts/cg_extract.py).
    Round 1 lists every seat. Round 2 and mop-up lists print full seat details only for fresh allotments and
    upgrades; seats retained from an earlier round carry no seat (2024: not even the AIR), so those rounds hold
    the seats allotted in that round. Stray / special stray lists hold only new allotments."""
    files = json.loads((src / "sources.json").read_text())["files"]
    m = Manifest(out)
    report: dict = {}
    seen: set = set()
    by_round: dict[tuple, list] = defaultdict(list)
    for f in files:
        by_round[(f["year"], f["round"])].append(f)
    for (year, rnd), parts in sorted(by_round.items(), key=lambda kv: (kv[0][0], ROUND_ORDER[kv[0][1]])):
        excluded: Counter = Counter()
        groups: dict[tuple, dict] = {}
        for f in parts:
            for line in (src / (f["file"][:-4] + ".jsonl")).open(encoding="utf-8"):
                r = json.loads(line)
                if r["seat"] is None:
                    excluded["retained_from_earlier_round"] += 1
                    continue
                if r["seat_gender"] == "F":
                    excluded["female_horizontal"] += 1
                    continue
                seat = _cg_seat(r["quota"], r["seat"])
                if isinstance(seat, str):
                    excluded[seat] += 1
                    continue
                code = r["institute"]
                seen.add(code)
                o = groups.setdefault((code, r["course"], *seat), {"open": r["air"], "close": r["air"], "seats": 0})
                o["open"], o["close"], o["seats"] = min(o["open"], r["air"]), max(o["close"], r["air"]), o["seats"] + 1
        rows = [{"exam_code": "NEET_UG", "year": year, "college": college_ref(_cg_display(code), "CG"),
                 "course_code": crs, "authority_code": "CG_DME", "quota_code": q, "category_code": cat,
                 "round": rnd, "opening_rank": o["open"], "closing_rank": o["close"], "seats_allotted": o["seats"]}
                for (code, crs, q, cat), o in sorted(groups.items())]
        name_out = f"cg_{year}_{rnd.lower()}_cutoffs.csv"
        write_csv(out / name_out, CUTOFF_FIELDS, rows)
        f = parts[0]
        held = "every seat allotted in round 1" if rnd == "R1" else "seats allotted in this round only (fresh " \
            "allotments and upgrades; seats retained from an earlier round are not counted again)"
        m.put({"file": name_out, "dataset": "cutoffs", "order": 38, "rows": len(rows), "years": [year],
               "source": {"title": f"Chhattisgarh DME NEET-UG MBBS/BDS — {' + '.join(p['title'] for p in parts)}"[:480],
                          "publisher": "Directorate of Medical Education, Chhattisgarh (CG NEET-UG counselling)",
                          "url": f["url"], "reliability": f["reliability"], "doc_kind": "allotment",
                          "sha256": sha256_of(src / f["file"]), "data_year": year,
                          "note": "Copies of the CG NEET-UG provisional allotment lists from a Google Drive archive; "
                                  "every page carries the counselling heading. Not compared with cgdme.in."
                                  + (" Other lists merged into this round: " + ", ".join(p["url"] for p in parts[1:])
                                     if len(parts) > 1 else "")},
               "excluded": dict(excluded),
               "notes": f"Aggregated from the allotment list ({held}): lowest/highest NEET AIR and seats per "
                        "college / course / seat type. GQ (government quota) UR/OBC/SC/ST/EWS-NC -> SQ GEN/OBC/SC/ST/"
                        "EWS, xx-PH -> the _PWD category; Mgmt -> MGMT with its printed category (management seats "
                        "converted from another quota included); NRI and Jain-minority UR-NC -> NRI / MINORITY. Left "
                        "out: female (xx-F), ex-servicemen (EX) and freedom-fighter (FF) horizontal seats and "
                        "Special ST (SST) seats."})
        report[name_out] = {"rows": len(rows), "excluded": dict(excluded)}

    codes = sorted(seen)
    cols = [{"name": _cg_display(c), "state_code": "CG", "institution_type": CG_BY_CODE[c][5],
             "official_code": f"CG-{c}",
             "alt_names": CG_BY_CODE[c][4] if _cg_display(c) != CG_BY_CODE[c][4] else ""} for c in codes]
    write_csv(out / "cg_colleges.csv", COLLEGE_FIELDS + ["official_code", "alt_names"], cols)
    newest = max(files, key=lambda f: (f["year"], ROUND_ORDER[f["round"]]))
    m.put({"file": "cg_colleges.csv", "dataset": "colleges", "order": 26, "rows": len(cols),
           "years": sorted({f["year"] for f in files}),
           "source": {"title": "Chhattisgarh NEET-UG allotment and round-1 OR-CR lists 2024-2026 — institutes",
                      "publisher": "Directorate of Medical Education, Chhattisgarh (CG NEET-UG counselling)",
                      "url": newest["url"], "reliability": "secondary", "doc_kind": "allotment",
                      "sha256": sha256_of(src / newest["file"]), "data_year": newest["year"],
                      "note": "MCC's spelling is used for colleges MCC also lists; the counselling list's name is kept "
                              "as an alternative name. Type: government when the college is named Government or is a "
                              "state government medical college of the CG list; private for the society/trust colleges "
                              "with management seats."}})
    m.save()
    report["colleges"] = len(cols)
    return report

# ---- Telangana (KNRUHS) ---------------------------------------------------------------------------------------
# KNRUHS college code -> MCC's spelling, for the colleges MCC also lists (AIQ seats), so both quotas share a row.
TG_MCC_NAMES = {
    "OMCH": "Osmania Medical College Koti", "GAND": "Gandhi Medical College Musheerabad Secunderabad",
    "KKTI": "Kakatiya Medical College Warangal", "RADL": "Rajiv Gandhi Institute Medical Sce of Adilabad",
    "GVNZ": "Government Medical College Khaleelwadi", "GMCM": "Government Medical College, Mahabubangar",
    "ESIM": "ESIC Medical College, Hyderbad", "SGMC": "Government Medical College Siddipet",
    "GMSR": "Government Medical College Suryapet", "GMNL": "Govt Medical College Nalgonda",
    "GMBK": "Government Medical College, Bhadradri, Kothagudem", "GMHB": "Government Medical College, Mahabubabad",
    "SIMS": "Government Medical College, Ramagundam", "GWNP": "GOVT MEDICAL COLLEGE, WANAPARTHY",
    "GNGK": "Government Medical College, Nagarkurnool", "GSGR": "GOVERNMENT MEDICAL COLLEGE, SANGAREDDY",
    "GJTL": "Government Medical College, Jagtial", "GMCL": "Government Medical College, Mancherial",
    "GJGN": "GMC Jangaon", "GJBP": "Govt. Medical College Jayashankar Bhupalpally", "GKMR": "GMC Kamareddy",
    "GKRM": "GOVERNMENT MEDICAL COLLEGE Karimnagar Telangana", "GKHM": "Government Medical College, Khammam",
    "GASF": "Govt. Medical College, Kumuram Bheem Asifabad", "GNRM": "Government Medical College Nirmal",
    "GSRC": "Govt. Medical College Rajanna Sircilla", "GVKB": "Govt Medical College Vikarabad",
    "GNRS": "Government Medical College Narsampet, Telangana", "GMUL": "Govt Medical College, Mulugu, Telangana",
    "GNRN": "Government Medical College, Narayanpet, Telangana", "GGWL": "Govt Medical College, Jogulamba, Gadwal",
    "GMHR": "Government Medical College, Maheshwaram", "GMDK": "GOVERNMENT MEDICAL COLLEGE, MEDAK",
    "GQTB": "Government Medical College, Quthbullapur", "GYDT": "Government Medical College, Yadadri",
    "GKDL": "GOVERNMENT MEDICAL COLLEGE, KODANGAL", "GDHD": "Government Dental College Hyderabad",
}
TG_GOVT = set(TG_MCC_NAMES) - {"ESIM"}
TG_CATEGORY = {"OPEN": "GEN", "BCA": "TS_BCA", "BCB": "TS_BCB", "BCC": "TS_BCC", "BCD": "TS_BCD", "BCE": "TS_BCE",
               "SC": "SC", "SC1": "TS_SC1", "SC2": "TS_SC2", "SC3": "TS_SC3", "ST": "ST", "EWS": "EWS"}
TG_ROUND = {1: "R1", 2: "R2", 3: "MOPUP"}


def _tg_seat(seat: str) -> tuple[str, str] | str:
    """(quota_code, category_code) for a KNRUHS "Adm Details" seat without its phase tag, or why it is left out.
    CQ seats: CAT-GENDER[-flags] (OPEN-GEN, BCB-GEN-MRC, MIN-GEN-MSM, ST-GEN-PHO). Management seats:
    CTB|NRI-LOC|UNR-CAT-GENDER[-flags] (CTB-LOC-OPEN-GEN). MRC marks a meritorious reserved-category candidate on
    a seat of that category, so the seat is still the category's."""
    t = seat.split("-")
    kind, area = ("CQ", None) if t[0] not in ("CTB", "NRI", "REG") else (t[0], t[1])
    rest = t if kind == "CQ" else t[2:]
    if kind == "REG":  # 2023 competent-authority seats: REG-LOC (Telangana local) or REG-UNR (15% unreserved)
        if area not in ("LOC", "UNR"):
            return "regional_local_area_seat"  # AU / OU / SVU area seats under the old local-area rules
        kind = "CQ"
    if len(rest) < 2:
        return "unknown_seat_type"
    cat, gender, flags = rest[0], rest[1], set(rest[2:]) - {"MRC"}
    if gender == "FEM":
        return "female_horizontal"
    if gender != "GEN":
        return "unknown_seat_type"
    minority = "MSM" in flags
    flags.discard("MSM")
    if minority != (cat == "MIN"):
        return "unknown_seat_type"
    pwd = "PHO" in flags
    flags.discard("PHO")
    if flags:  # CAP (armed forces), SCL (sports), ANG (Anglo-Indian), NCC, PMC
        return f"{sorted(flags)[0].lower()}_horizontal"
    suffix = "_PWD" if pwd else ""
    if kind == "CQ":
        if minority:
            return ("MINORITY", "GEN" + suffix) if area != "UNR" else "minority_unreserved_seat"
        if cat not in TG_CATEGORY:
            return "unknown_seat_type"
        # REG-UNR: the 15% unreserved seats, open to candidates from outside Telangana as well (OPEN); their
        # reserved-category share goes to Telangana's own reserved categories
        return ("OPEN_STATE" if area == "UNR" else "SQ"), TG_CATEGORY[cat] + suffix
    if kind == "NRI":
        return ("NRI", "GEN" + suffix) if cat == "OPEN" else "nri_minority_seat"
    if minority:
        return ("MINORITY", "GEN" + suffix) if area == "LOC" else "minority_unreserved_seat"
    if cat != "OPEN":
        return "unknown_seat_type"
    return ("MGMT_LOCAL" if area == "LOC" else "MGMT"), "GEN" + suffix


def convert_tg(src: Path, out: Path) -> dict:
    """``src`` holds sources.json ({files: [{file, year, list, phase, title, url, reliability}]}; list MBBS_CQ |
    BDS_CQ | MQ, phase the KNRUHS phase number), the PDFs and one <file>.jsonl per PDF (scripts/tg_extract.py).
    KNRUHS lists are cumulative: each phase prints every candidate holding a seat after it. Phase 1 -> R1, 2 -> R2,
    3 (mop-up) -> MOPUP; the stray phases (4+) give STRAY: the last cumulative list, plus the later stray lists
    that print only their new allotments."""
    files = json.loads((src / "sources.json").read_text())["files"]
    m = Manifest(out)
    report: dict = {}
    names: dict[str, Counter] = defaultdict(Counter)
    seen: set = set()
    lists: dict[tuple, dict[int, list]] = defaultdict(lambda: defaultdict(list))
    for f in files:
        rows = [json.loads(x) for x in (src / (f["file"][:-4] + ".jsonl")).open(encoding="utf-8")]
        lists[(f["year"], f["list"])][f["phase"]].append((f, rows))
        for code, name in json.loads((src / (f["file"][:-4] + ".colleges.json")).read_text()).items():
            names[code][name] += len(rows)
    rounds: dict[tuple, list] = defaultdict(list)  # (year, round) -> [(file, rows)]
    for (year, _lst), phases in lists.items():
        size = {p: sum(len(r) for _, r in parts) for p, parts in phases.items()}
        for p, parts in phases.items():
            if p in TG_ROUND:
                rounds[(year, TG_ROUND[p])] += parts
        stray = sorted(p for p in phases if p >= 4)
        if stray:
            full = [p for p in phases if p >= 3 and size[p] >= 0.9 * size.get(3, 0)]
            base = max(full) if full else None
            for p in ([base] if base else []) + [p for p in stray if base is None or p > base]:
                rounds[(year, "STRAY")] += phases[p]
    for (year, rnd), parts in sorted(rounds.items(), key=lambda kv: (kv[0][0], ROUND_ORDER[kv[0][1]])):
        excluded: Counter = Counter()
        groups: dict[tuple, dict] = {}
        for _f, rows in parts:
            for r in rows:
                flags = set(r.get("flags", ()))
                if r["college"] == "ACDS" or "YES" in flags:
                    excluded["army_wards_seat"] += 1  # Army College of Dental Sciences: wards of army personnel
                    continue
                if flags & {"NCC", "PMC"}:
                    excluded["ncc_pmc_candidate"] += 1  # NCC / PMC seats print as plain category seats
                    continue
                seat = _tg_seat(r["seat"])
                if isinstance(seat, str):
                    excluded[seat] += 1
                    continue
                seen.add(r["college"])
                o = groups.setdefault((r["college"], r["course"], *seat), {"open": r["rank"], "close": r["rank"], "n": 0})
                o["open"], o["close"], o["n"] = min(o["open"], r["rank"]), max(o["close"], r["rank"]), o["n"] + 1
        rows_out = [{"exam_code": "NEET_UG", "year": year, "college": college_ref(_tg_display(c, names), "TS"),
                     "course_code": crs, "authority_code": "TS_KNRUHS", "quota_code": q, "category_code": cat,
                     "round": rnd, "opening_rank": o["open"], "closing_rank": o["close"], "seats_allotted": o["n"]}
                    for (c, crs, q, cat), o in sorted(groups.items())]
        name_out = f"tg_{year}_{rnd.lower()}_cutoffs.csv"
        write_csv(out / name_out, CUTOFF_FIELDS, rows_out)
        first = parts[0][0]
        m.put({"file": name_out, "dataset": "cutoffs", "order": 39, "rows": len(rows_out), "years": [year],
               "source": {"title": f"KNRUHS Telangana MBBS/BDS college-wise allotment lists {year}, {rnd} "
                                   f"({len(parts)} lists: " + ", ".join(sorted({p[0]['title'] for p in parts})) + ")",
                          "publisher": "Kaloji Narayana Rao University of Health Sciences (KNRUHS), Warangal",
                          "url": first["url"], "reliability": first["reliability"], "doc_kind": "allotment",
                          "sha256": sha256_of(src / first["file"]), "data_year": year,
                          "note": "Copies of the KNRUHS college-wise allotment lists from a Google Drive archive (the "
                                  "university's heading on every page). Not compared with knruhs.telangana.gov.in. "
                                  "Other lists in this round: " + ", ".join(p[0]["url"] for p in parts[1:])},
               "excluded": dict(excluded),
               "notes": "Aggregated from the cumulative allotment lists (every candidate holding a seat after the "
                        "phase): lowest/highest NEET all-India rank and seats per college / course / seat. Competent "
                        "authority quota (Telangana local candidates; in 2023 REG-LOC, with the 15% REG-UNR unreserved "
                        "seats -> OPEN_STATE with the printed category) -> SQ with OPEN/BC-A..E/SC (SC-I..III from "
                        "2025)/ST/EWS, PHO -> the _PWD category, Muslim-minority seats (MIN-MSM) -> MINORITY GEN. "
                        "Management: B category local (CTB-LOC) -> MGMT_LOCAL, B category unreserved (CTB-UNR) -> "
                        "MGMT, C category (NRI) -> NRI, B category local minority -> MINORITY. Left out: women's "
                        "(FEM), armed-forces (CAP), sports (SCL) and Anglo-Indian seats, unreserved-minority and "
                        "NRI-minority seats, rows of NCC / PMC candidates (their special seats print as plain category seats) and "
                        "the Army College of Dental Sciences (wards of army personnel)."})
        report[name_out] = {"rows": len(rows_out), "excluded": dict(excluded)}

    cols = []
    for c in sorted(seen):
        printed = names[c].most_common(1)[0][0]
        disp = _tg_display(c, names)
        cols.append({"name": disp, "state_code": "TS",
                     "institution_type": "esic" if c == "ESIM" else "government" if c in TG_GOVT else "private",
                     "official_code": f"TS-{c}", "alt_names": printed if printed != disp else ""})
    write_csv(out / "tg_colleges.csv", COLLEGE_FIELDS + ["official_code", "alt_names"], cols)
    newest = max(files, key=lambda f: (f["year"], f["phase"]))
    m.put({"file": "tg_colleges.csv", "dataset": "colleges", "order": 27, "rows": len(cols),
           "years": sorted({f["year"] for f in files}),
           "source": {"title": "KNRUHS Telangana MBBS/BDS allotment lists — colleges (code and printed name)",
                      "publisher": "Kaloji Narayana Rao University of Health Sciences (KNRUHS), Warangal",
                      "url": newest["url"], "reliability": "secondary", "doc_kind": "allotment",
                      "sha256": sha256_of(src / newest["file"]), "data_year": newest["year"],
                      "note": "MCC's spelling is used for colleges MCC also lists, with the KNRUHS name as an "
                              "alternative. Government: the state government medical/dental colleges (GMC, "
                              "Osmania, Gandhi, Kakatiya, RIMS Adilabad, Singareni IMS = GMC Ramagundam); ESIC "
                              "Sanathnagar: esic; the rest (societies, trusts, minority colleges): private."}})
    m.save()
    report["colleges"] = len(cols)
    return report


def _tg_display(code: str, names: dict) -> str:
    return TG_MCC_NAMES.get(code) or names[code].most_common(1)[0][0]

# ---- Andhra Pradesh (Dr. NTR UHS) ------------------------------------------------------------------------------
# NTRUHS college code -> MCC's spelling, for the colleges MCC also lists (AIQ seats), so both quotas share a row.
AP_MCC_NAMES = {
    "ACSR": "ACSR Govt Medical College, Nellore", "AMCV": "Andhra Medical College, Visakhapatnam",
    "GMCR": "GMC, Rajamahendravaram", "GMCM": "GOVERNMENT MEDICAL COLLEGE MACHILIPATNAM",
    "GMCN": "GOVERNMENT MEDICAL COLLEGE NANDYAL", "GMCV": "GOVT MEDICAL COLLEGE VIZIANAGARAM",
    "GMCA": "Government Medical College, Ananthapuram", "GMCG": "GUNTUR MEDICAL COLLEGE, GUNTUR",
    "GMCE": "Government Medical College, Eluru", "GMCP": "Government medical College, Thalarasingi village, Paderu",
    "KMCK": "KURNOOL MEDICAL COLLEGE, KURNOOL", "GMCK": "RAJIV GANDHI INSTITUTE OF MEDICAL SCIENCES, KADAPA",
    "GMCS": "RIMS Srikakulam", "GMCO": "RIMS, Ongole", "RMCK": "Rangaraya Medical College, Kakinada",
    "PADT": "SVIMS - Sri Padmavathi Medical College for Women, Tirupati",
    "SMCV": "Siddartha Medical College, Vijayawada", "SVMC": "Sri Venkateswara Medical College, Tirupati",
}
AP_GOVT = set(AP_MCC_NAMES) | {"GMPD"}
AP_CATEGORY = {"OC": "GEN", "BCA": "AP_BCA", "BCB": "AP_BCB", "BCC": "AP_BCC", "BCD": "AP_BCD", "BCE": "AP_BCE",
               "SC": "SC", "SC1": "AP_SC1", "SC2": "AP_SC2", "SC3": "AP_SC3", "ST": "ST", "EWS": "EWS"}
AP_ROUND = {1: "R1", 2: "R2", 3: "MOPUP", 4: "STRAY"}
AP_AREA = {"AU": "SQ_AU", "SVU": "SQ_SVU", "UR": "OPEN_STATE", "APUR": "OPEN_STATE"}


def _ap_seat(seat: str) -> tuple[str, str] | str:
    """(quota_code, category_code) for an NTRUHS allotment seat, or why it is left out. Competent-authority seats:
    AREA-CAT[-special]-G|F[-MRC][-CON] (AU-BCD-G-MRC, SVU-OC-PH-G); management seats: B1, B2, C and the CA-*
    codes. MRC marks a meritorious reserved-category candidate on a seat of that category (still the category's)."""
    t = re.sub(r"\b(BC|SC)-([A-E]|[1-3])\b", r"\1\2", seat).split("-")  # 2024 phase I/II print BC_B, SC_1
    if len(t) == 2 and t[1] == "MINORITY":  # 2024 phase I/II minority seats print no gender
        t.append("G")
    if t[0] in ("B1", "B2", "C") and len(t) == 1:
        # B2 seats went only to candidates of Andhra Pradesh local areas, B1 and C seats to local and other-state
        # candidates alike (checked over every 2026 management row) -> B2 local management, B1 management, C NRI
        return {"B1": ("MGMT", "GEN"), "B2": ("MGMT_LOCAL", "GEN"), "C": ("NRI", "GEN")}[t[0]]
    if t[0] in ("B1", "B2", "C", "CA"):
        return "unexplained_management_code"  # C-L, CA-SF, CA-NRI(-L): not explained in the lists
    if t[0] == "OU":
        return "ou_area_seat"  # 2023: Osmania University (Telangana) local-area seats, ended in 2024
    if t[0] == "APL":
        return "unexplained_area_code"  # 2024 phase III only; the list does not say which pool APL is
    if t[0] not in AP_AREA or len(t) < 3:
        return "unknown_seat_type"
    if t[1] == "ANGLO":
        return "anglo_horizontal"  # Anglo-Indian seats print no caste category
    flags = set(t[2:]) - {"MRC"}
    if "CON" in flags:
        return "converted_seat"  # a special-category seat printed as converted; its rule is not given in the list
    if "F" in flags:
        return "female_horizontal"
    if "G" not in flags:
        return "unknown_seat_type"
    flags -= {"G"}
    pwd = "PH" in flags
    flags.discard("PH")
    if flags:  # CAP (armed forces), NCC, BSG (scouts & guides), SG (sports), PMC, ANGLO (Anglo-Indian)
        return f"{sorted(flags)[0].lower()}_horizontal"
    suffix = "_PWD" if pwd else ""
    if t[1] == "MINORITY":
        return ("MINORITY", "GEN" + suffix) if t[0] != "UR" and t[0] != "APUR" else "minority_unreserved_seat"
    if t[1] not in AP_CATEGORY:
        return "unknown_seat_type"
    return AP_AREA[t[0]], AP_CATEGORY[t[1]] + suffix


def convert_ap(src: Path, out: Path) -> dict:
    """``src`` holds sources.json ({files: [{file, year, list: CQ | MQ, phase, title, url, reliability}]}), the
    PDFs and one <file>.jsonl + <file>.colleges.json per PDF (scripts/ap_extract.py). NTRUHS lists of phases 1-3
    are cumulative (every candidate holding a seat after the phase): phase 1 -> R1, 2 -> R2, 3 -> MOPUP; STRAY is
    the phase-3 list plus the stray-phase lists, which print only their new allotments. A list's MBBS rows only:
    the files carry no BDS seats."""
    files = json.loads((src / "sources.json").read_text())["files"]
    m = Manifest(out)
    report: dict = {}
    names: dict[str, Counter] = defaultdict(Counter)
    seen: set = set()
    rounds: dict[tuple, list] = defaultdict(list)  # (year, round) -> [(file, rows)]
    last: dict[tuple, list] = {}  # (year, list) -> rows of its latest phase
    for f in sorted(files, key=lambda f: (f["year"], f["list"], f["phase"])):
        rows = [json.loads(x) for x in (src / (f["file"][:-4] + ".jsonl")).open(encoding="utf-8")]
        if f.get("carry"):
            # 2023 mop-up: the list prints only the phase's allotments, so the holdings are the previous phase's
            # (a candidate is keyed by NEET rank, unique per candidate) with this phase's allotments replacing
            # the earlier seat of the same candidate
            new = {r["rank"] for r in rows}
            rows = [r for r in last[(f["year"], f["list"])] if r["rank"] not in new] + rows
        last[(f["year"], f["list"])] = rows
        for code, heads in json.loads((src / (f["file"][:-4] + ".colleges.json")).read_text()).items():
            for h, n in heads.items():
                if h and "NEET" not in h and "RANK" not in h:
                    names[code][re.sub(rf"^{code} - | - \d - (?:Private|Govt|Minority)$", "", h).strip()] += n
        rounds[(f["year"], AP_ROUND[f["phase"]])].append((f, rows))
        if f["phase"] == 3:
            rounds[(f["year"], "STRAY")].append((f, rows))
    for (year, rnd), parts in sorted(rounds.items(), key=lambda kv: (kv[0][0], ROUND_ORDER[kv[0][1]])):
        if rnd == "STRAY" and all(p[0]["phase"] == 3 for p in parts):
            continue  # no stray list that year
        excluded: Counter = Counter()
        groups: dict[tuple, dict] = {}
        done: set = set()
        for _f, rows in parts:
            for r in rows:
                key = (r["college"], r["rank"], r["seat"])
                if key in done:  # a candidate printed in two lists of the round (the 2026 NRI list and the MQ list)
                    continue
                done.add(key)
                seat = _ap_seat(r["seat"])
                if isinstance(seat, str):
                    excluded[seat] += 1
                    continue
                seen.add(r["college"])
                o = groups.setdefault((r["college"], r["course"], *seat), {"open": r["rank"], "close": r["rank"], "n": 0})
                o["open"], o["close"], o["n"] = min(o["open"], r["rank"]), max(o["close"], r["rank"]), o["n"] + 1
        rows_out = [{"exam_code": "NEET_UG", "year": year, "college": college_ref(_ap_display(c, names), "AP"),
                     "course_code": crs, "authority_code": "AP_NTRUHS", "quota_code": q, "category_code": cat,
                     "round": rnd, "opening_rank": o["open"], "closing_rank": o["close"], "seats_allotted": o["n"]}
                    for (c, crs, q, cat), o in sorted(groups.items())]
        name_out = f"ap_{year}_{rnd.lower()}_cutoffs.csv"
        write_csv(out / name_out, CUTOFF_FIELDS, rows_out)
        first = parts[0][0]
        m.put({"file": name_out, "dataset": "cutoffs", "order": 40, "rows": len(rows_out), "years": [year],
               "source": {"title": f"Dr. NTR UHS Andhra Pradesh MBBS college-wise allotment lists {year}, {rnd} ("
                                   + ", ".join(p[0]["title"] for p in parts) + ")",
                          "publisher": "Dr. N.T.R. University of Health Sciences, Vijayawada",
                          "url": first["url"], "reliability": first["reliability"], "doc_kind": "allotment",
                          "sha256": sha256_of(src / first["file"]), "data_year": year,
                          "note": "Copies of the NTRUHS college-wise allotment lists from a Google Drive archive (the "
                                  "university's heading on every page). Not compared with drntr.uhsap.in. Other "
                                  "lists in this round: " + ", ".join(p[0]["url"] for p in parts[1:])},
               "excluded": dict(excluded),
               "notes": "Aggregated from the allotment lists: lowest/highest NEET all-India rank and seats per "
                        "college / quota / category. Competent authority quota: Andhra University (AU) and Sri "
                        "Venkateswara University (SVU) local-area seats -> SQ_AU / SQ_SVU, unreserved seats (UR, "
                        "APUR) -> OPEN_STATE, with OC/BC-A..E/SC (SC-I..III)/ST/EWS, PH -> the _PWD category, "
                        "local-area minority seats -> MINORITY GEN. Management: B2 (given only to Andhra Pradesh "
                        "local candidates) -> MGMT_LOCAL, B1 -> MGMT, C (NRI) -> NRI. Left out: women's (F) seats, "
                        "CAP / NCC / sports / scouts & guides / PMC / Anglo-Indian seats, seats printed as "
                        "converted (CON), unreserved-minority seats and the management codes the lists do not "
                        "explain (C-L, CA-SF, CA-NRI) or the APL area code (2024 phase III)."})
        report[name_out] = {"rows": len(rows_out), "excluded": dict(excluded)}

    cols = []
    for c in sorted(seen):
        disp = _ap_display(c, names)
        printed = names[c].most_common(1)[0][0] if names[c] else disp
        cols.append({"name": disp, "state_code": "AP", "institution_type": "government" if c in AP_GOVT else "private",
                     "official_code": f"AP-{c}", "alt_names": printed if printed != disp else ""})
    write_csv(out / "ap_colleges.csv", COLLEGE_FIELDS + ["official_code", "alt_names"], cols)
    newest = max(files, key=lambda f: (f["year"], f["phase"]))
    m.put({"file": "ap_colleges.csv", "dataset": "colleges", "order": 28, "rows": len(cols),
           "years": sorted({f["year"] for f in files}),
           "source": {"title": "Dr. NTR UHS Andhra Pradesh MBBS allotment lists — colleges (code and printed name)",
                      "publisher": "Dr. N.T.R. University of Health Sciences, Vijayawada",
                      "url": newest["url"], "reliability": "secondary", "doc_kind": "allotment",
                      "sha256": sha256_of(src / newest["file"]), "data_year": newest["year"],
                      "note": "MCC's spelling is used for colleges MCC also lists, with the NTRUHS name as an "
                              "alternative. Government: the state government medical colleges (marked Govt in the "
                              "management-quota headings or named Government / listed by MCC); the rest: private."}})
    m.save()
    report["colleges"] = len(cols)
    return report


def _ap_display(code: str, names: dict) -> str:
    return AP_MCC_NAMES.get(code) or (names[code].most_common(1)[0][0] if names[code] else code)


# ---- Himachal Pradesh (AMRU) ------------------------------------------------------------------------------------
# (pattern on the printed institute name, MCC's spelling or the printed name, course, type)
HP_INSTITUTES = [
    (r"indira gandhi medical", "INDIRA GANDHI MEDICAL COLL., SHIMLA", "government"),
    (r"rajendra prasad", "DR.RAJENDRA PRASAD MC, TANDA", "government"),
    (r"yashwant parmar", "Dr. YS Parmar Govt. Medical College, Nahan", "government"),
    (r"radha ?krish", "Dr.Radhakrishnan Government Medical College, Hamirpur", "government"),
    (r"jawahar lal nehru", "Pt. Jawahar Lal Nehru Govt. Med. College, Chamba", "government"),
    (r"lal bahadur shastri", "SLBS Govt. Medical College, Mandi", "government"),
    (r"government dental college", "GOVT. DENTAL COLLEGE, SHIMLA", "government"),
    (r"maharishi markandeshwar", "Maharishi Markandeshwar Medical College, Kumarhatti, Solan", "private"),
    (r"bhojia dental", "Bhojia Dental College and Hospital, Nalagarh", "private"),
    (r"himachal dental college", "Himachal Dental College, Sunder Nagar", "private"),
    (r"himachal institute of dental", "Himachal Institute of Dental Sciences, Paonta Sahib", "private"),
]
HP_QUOTA = {"hpquota": "SQ", "managementquota": "MGMT", "manageme": "MGMT", "nriquota": "NRI"}
HP_CATEGORY = {"general": "GEN", "sc": "SC", "st": "ST", "obc": "OBC", "ews": "EWS",
               "economicalyweakersections": "EWS", "physicallyhandicapped": "GEN_PWD"}


def _hp_institute(printed: str) -> tuple[str, str] | None:
    low = printed.lower()
    hits = [(d, t) for pat, d, t in HP_INSTITUTES if re.search(pat, low)]
    return hits[0] if len(hits) == 1 else None


def _hp_seat(quota: str, category: str) -> tuple[str, str] | str:
    """(quota_code, category_code) of an AMRU allotted seat, or why it is left out."""
    q = HP_QUOTA.get(re.sub(r"\s+", "", quota).lower())
    if q is None:
        return "unknown_quota"
    if q != "SQ":
        return q, "GEN"  # management and NRI seats are not reserved by category
    cat = re.sub(r"\s+", "", category).lower()
    if cat in HP_CATEGORY:
        return q, HP_CATEGORY[cat]
    if re.fullmatch(r"[a-z/]+", cat) and len(cat) > 6 and cat not in ("nrisponsered", "nrisponsored"):
        # Backward Area, Single Girl Child, defence / ex-servicemen wards, J&K migrants, Tibetan refugees,
        # freedom fighters, IRDP/BPL: HP's special-category seats
        return "special_category_seat"
    return "unknown_category"


def convert_hp(src: Path, out: Path) -> dict:
    """``src`` holds sources.json ({years: {year: {jsonl, files: [{file, kind: allotment | merit, round, title,
    url, reliability}]}}}), the PDFs and the per-year JSONL of seat holdings after each round written by
    scripts/hp_extract.py (which follows every candidate through the round lists by application number in memory
    and takes the all-India rank from the year's merit lists)."""
    years = json.loads((src / "sources.json").read_text())["years"]
    m = Manifest(out)
    report: dict = {}
    seen: dict = {}
    for year, y in sorted(years.items()):
        year = int(year)
        rows = [json.loads(x) for x in (src / y["jsonl"]).open(encoding="utf-8")]
        for rnd in ("R1", "R2", "R3", "STRAY"):
            excluded: Counter = Counter()
            groups: dict[tuple, dict] = {}
            for r in (r for r in rows if r["round"] == rnd):
                printed = r["college"].split(" - ")[0].strip()
                inst = _hp_institute(printed)
                if inst is None:
                    excluded["unknown_institute"] += 1
                    continue
                seat = _hp_seat(r["quota"], r["category"])
                if isinstance(seat, str):
                    excluded[seat] += 1
                    continue
                course = "BDS" if "dental" in (printed + r["course"]).lower() else "MBBS"
                seen.setdefault(inst, Counter())[printed] += 1
                o = groups.setdefault((inst[0], course, *seat), {"open": r["rank"], "close": r["rank"], "n": 0})
                o["open"], o["close"], o["n"] = min(o["open"], r["rank"]), max(o["close"], r["rank"]), o["n"] + 1
            if not groups:
                continue
            rows_out = [{"exam_code": "NEET_UG", "year": year, "college": college_ref(c, "HP"), "course_code": crs,
                         "authority_code": "HP_AMRU", "quota_code": q, "category_code": cat, "round": rnd,
                         "opening_rank": o["open"], "closing_rank": o["close"], "seats_allotted": o["n"]}
                        for (c, crs, q, cat), o in sorted(groups.items())]
            name_out = f"hp_{year}_{rnd.lower()}_cutoffs.csv"
            write_csv(out / name_out, CUTOFF_FIELDS, rows_out)
            used = [f for f in y["files"] if f["kind"] == "merit" or ROUND_ORDER[f["round"]] <= ROUND_ORDER[rnd]]
            first = next(f for f in used if f["kind"] == "allotment" and f["round"] == rnd)
            m.put({"file": name_out, "dataset": "cutoffs", "order": 41, "rows": len(rows_out), "years": [year],
                   "source": {"title": f"AMRU Himachal Pradesh MBBS/BDS seat allocation lists {year} up to {rnd}, "
                                       "with the merit lists for all-India ranks",
                              "publisher": "Atal Medical and Research University, Himachal Pradesh",
                              "url": first["url"], "reliability": first["reliability"], "doc_kind": "allotment",
                              "sha256": sha256_of(src / first["file"]), "data_year": year,
                              "note": "Copies of the AMRU allocation and merit lists from a Google Drive archive (the "
                                      "university's heading on every page). Not compared with amruhp.ac.in. Lists "
                                      "used: " + "; ".join(f"{f['title']} {f['url']}" for f in used)},
                   "excluded": dict(excluded),
                   "notes": "Seat holdings after the round (each round list prints only its own allotments, so "
                            "every candidate's latest allotment is kept), aggregated as lowest/highest NEET "
                            "all-India rank and seats per college / course / quota / category; the rank comes "
                            "from the list or, when the list prints none, from the year's merit lists. HP Quota "
                            "-> SQ with General/SC/ST/OBC/EWS and Physically Handicapped -> GEN_PWD; Management "
                            "Quota -> MGMT; NRI Quota -> NRI. Left out: HP's special-category seats (Backward "
                            "Area, Single Girl Child, defence / ex-servicemen wards, J&K migrants, Tibetan "
                            "refugees, freedom fighters, IRDP/BPL), rows whose category cell cannot be read, and "
                            "candidates missing from the merit lists."})
            report[name_out] = {"rows": len(rows_out), "excluded": dict(excluded)}
    cols = []
    for (disp, typ), printed in sorted(seen.items()):
        alt = printed.most_common(1)[0][0]
        cols.append({"name": disp, "state_code": "HP", "institution_type": typ, "official_code": "",
                     "alt_names": alt if alt != disp else ""})
    write_csv(out / "hp_colleges.csv", COLLEGE_FIELDS + ["official_code", "alt_names"], cols)
    newest = max(years)
    f0 = next(f for f in years[newest]["files"] if f["kind"] == "allotment")
    m.put({"file": "hp_colleges.csv", "dataset": "colleges", "order": 29, "rows": len(cols),
           "years": sorted(int(y) for y in years),
           "source": {"title": "AMRU Himachal Pradesh MBBS/BDS seat allocation lists — colleges",
                      "publisher": "Atal Medical and Research University, Himachal Pradesh", "url": f0["url"],
                      "reliability": "secondary", "doc_kind": "allotment", "sha256": sha256_of(src / f0["file"]),
                      "data_year": int(newest),
                      "note": "MCC's spelling is used for the government colleges MCC also lists, with the AMRU "
                              "name as an alternative; the four private colleges keep the AMRU name."}})
    m.save()
    report["colleges"] = len(cols)
    return report


# ---- Uttarakhand (HNBUMU) ----------------------------------------------------------------------------------------
# (pattern on the printed college name, MCC's spelling or a clean name, course, type)
UK_INSTITUTES = [
    (r"doon medical", "Government Doon Medcial College, Dehradun", "MBBS", "government"),
    (r"haldwani", "UTTARANCHAL F HOSP TRUST MC", "MBBS", "government"),
    (r"medical college, haridwar", "Government Medical college, Haridwar", "MBBS", "government"),
    (r"soban singh jeena", "SOBAN SINGH JEENA GOVERNMENT INSTITUTE OF MEDICAL SCIENCE & RESEARCH, ALMORA", "MBBS",
     "government"),
    (r"veer chandra singh garhwali", "Veer Chandra Singh Garhwali Govt. Institute of Medical Science & Research",
     "MBBS", "government"),
    (r"jagjivan ram", "Late Jagjivan Ram Goverment medical College", "MBBS", "government"),
    (r"himalayan institute", "Himalayan Institute of Medical Sciences, Jolly Grant, Dehradun", "MBBS", "private"),
    (r"guru ram rai", "Shri Guru Ram Rai Institute of Medical & Health Sciences, Dehradun", "MBBS", "private"),
    (r"gautam buddha", "Gautam Buddha Chikitsa Mahavidyalaya (dental), Dehradun", "BDS", "private"),
    (r"seema dental", "Seema Dental College, Rishikesh", "BDS", "private"),
    (r"uttaranchal dental", "Uttaranchal Dental College, Dehradun", "BDS", "private"),
]
# All-India seats of the private colleges: "ALL INDIA - MANAGEMENT QUOTA" (2023), "ALL INDIA QUOTA SEATS" (2024),
# "ALL INDIA OPEN QUOTA SEATS" (2025-26) -- open to candidates from any state.
UK_QUOTA = {"statequotaseats": "SQ", "statequota": "SQ", "allindiaopenquotaseats": "OPEN_STATE",
            "allindiaquotaseats": "OPEN_STATE", "allindia-managementquota": "OPEN_STATE", "nriquotaseats": "NRI",
            "nriquota": "NRI"}
UK_CATEGORY = {"UR": "GEN", "SC": "SC", "ST": "ST", "OBC(NCL)": "OBC", "EWS": "EWS"}


def _uk_institute(printed: str) -> tuple[str, str, str] | None:
    low = printed.lower()
    hits = [(d, c, t) for pat, d, c, t in UK_INSTITUTES if re.search(pat, low)]
    return hits[0] if len(hits) == 1 else None


def _uk_seat(quota: str, category: str) -> tuple[str, str] | str:
    """(quota_code, category_code) of an HNBUMU allotted seat, or why it is left out. Categories print as
    BASE(SUB): UR(OPEN), SC(WOMEN), OBC(NCL)(PWD); a bare base is a seat open to every category of the quota."""
    q = UK_QUOTA.get(re.sub(r"\s+", "", quota).lower())
    if q is None:
        return "unknown_quota"
    m = re.fullmatch(r"(UR|SC|ST|OBC\(NCL\)|EWS)(?:\((\w+)\))?", re.sub(r"\s+", "", category).upper())
    if not m:
        return "unknown_category"
    base, sub = UK_CATEGORY[m.group(1)], m.group(2) or "OPEN"
    if q != "SQ":
        return q, "GEN"  # all-India open and NRI seats in private colleges are not reserved
    if sub == "OPEN":
        return q, base
    if sub == "PWD":
        return q, base + "_PWD"
    # WOMEN, DPW (dependants of freedom fighters / defence), FF, WKM, ORPHAN: Uttarakhand's horizontal seats
    return f"{sub.lower()}_horizontal"


def convert_uk(src: Path, out: Path) -> dict:
    """``src`` holds sources.json ({years: {year: {jsonl, files: [{file, round, title, url, reliability}]}}}),
    the PDFs and the per-year JSONL of seat holdings after each round (scripts/uk_extract.py)."""
    years = json.loads((src / "sources.json").read_text())["years"]
    m = Manifest(out)
    report: dict = {}
    seen: dict = {}
    for year, y in sorted(years.items()):
        year = int(year)
        rows = [json.loads(x) for x in (src / y["jsonl"]).open(encoding="utf-8")]
        for rnd in ("R1", "R2", "R3", "STRAY"):
            excluded: Counter = Counter()
            groups: dict[tuple, dict] = {}
            for r in (r for r in rows if r["round"] == rnd):
                inst = _uk_institute(r["college"])
                if inst is None:
                    excluded["unknown_institute"] += 1
                    continue
                seat = _uk_seat(r["quota"], r["category"])
                if isinstance(seat, str):
                    excluded[seat] += 1
                    continue
                seen.setdefault((inst[0], inst[2]), Counter())[r["college"]] += 1
                o = groups.setdefault((inst[0], inst[1], *seat), {"open": r["rank"], "close": r["rank"], "n": 0})
                o["open"], o["close"], o["n"] = min(o["open"], r["rank"]), max(o["close"], r["rank"]), o["n"] + 1
            if not groups:
                continue
            rows_out = [{"exam_code": "NEET_UG", "year": year, "college": college_ref(c, "UK"), "course_code": crs,
                         "authority_code": "UK_HNBUMU", "quota_code": q, "category_code": cat, "round": rnd,
                         "opening_rank": o["open"], "closing_rank": o["close"], "seats_allotted": o["n"]}
                        for (c, crs, q, cat), o in sorted(groups.items())]
            name_out = f"uk_{year}_{rnd.lower()}_cutoffs.csv"
            write_csv(out / name_out, CUTOFF_FIELDS, rows_out)
            used = [f for f in y["files"] if ROUND_ORDER[f["round"]] <= ROUND_ORDER[rnd]]
            first = next(f for f in used if f["round"] == rnd)
            m.put({"file": name_out, "dataset": "cutoffs", "order": 42, "rows": len(rows_out), "years": [year],
                   "source": {"title": f"HNBUMU Uttarakhand NEET-UG allotment broadsheets {year} up to {rnd}",
                              "publisher": "Hemwati Nandan Bahuguna Uttarakhand Medical Education University",
                              "url": first["url"], "reliability": first["reliability"], "doc_kind": "allotment",
                              "sha256": sha256_of(src / first["file"]), "data_year": year,
                              "note": "Copies of the HNBUMU provisional allotment broadsheets from a Google Drive "
                                      "archive. Not compared with hnbumu.ac.in. Lists used: "
                                      + "; ".join(f"{f['title']} {f['url']}" for f in used)},
                   "excluded": dict(excluded),
                   "notes": "Seat holdings after the round (a round list prints only the candidates taking part, "
                            "so every candidate's latest allotment is kept), aggregated as lowest/highest NEET "
                            "all-India rank and seats per college / course / quota / category. State quota seats "
                            "-> SQ with UR/SC/ST/OBC(NCL)/EWS (OPEN sub-category) and PwD -> _PWD; all-India open "
                            "quota seats of the private colleges -> OPEN_STATE; NRI quota -> NRI. Left out: "
                            "Uttarakhand's horizontal seats (women, dependants of freedom fighters / defence "
                            "personnel, WKM, orphans)."})
            report[name_out] = {"rows": len(rows_out), "excluded": dict(excluded)}
    cols = []
    for (disp, typ), printed in sorted(seen.items()):
        alt = printed.most_common(1)[0][0]
        cols.append({"name": disp, "state_code": "UK", "institution_type": typ, "official_code": "",
                     "alt_names": alt if alt != disp else ""})
    write_csv(out / "uk_colleges.csv", COLLEGE_FIELDS + ["official_code", "alt_names"], cols)
    newest = max(years)
    f0 = years[newest]["files"][0]
    m.put({"file": "uk_colleges.csv", "dataset": "colleges", "order": 30, "rows": len(cols),
           "years": sorted(int(y) for y in years),
           "source": {"title": "HNBUMU Uttarakhand NEET-UG allotment broadsheets — colleges",
                      "publisher": "Hemwati Nandan Bahuguna Uttarakhand Medical Education University",
                      "url": f0["url"], "reliability": "secondary", "doc_kind": "allotment",
                      "sha256": sha256_of(src / f0["file"]), "data_year": int(newest),
                      "note": "MCC's spelling is used for the government colleges MCC also lists (Haldwani = "
                              "MCC's Uttaranchal Forest Hospital Trust MC), with the printed name as an "
                              "alternative."}})
    m.save()
    report["colleges"] = len(cols)
    return report


# ---- Puducherry (CENTAC) -----------------------------------------------------------------------------------------
# (pattern on the printed college name, MCC's spelling or the printed name, type)
PY_INSTITUTES = [
    (r"indira gandhi medical college", "Indira Gandhi Medical College & RI, Puducherry", "government"),
    (r"pondicherry institute of medical", "Pondicherry Institute of Medical Sciences, Puducherry", "private"),
    (r"manakula vinayagar", "Sri Manakula Vinayagar Medical College and Hospital, Puducherry", "private"),
    (r"venkateshwaraa medical", "Sri Venkateshwaraa Medical College and Research Institute, Puducherry", "private"),
    (r"mahatma gandhi post graduate institute of dental", "M.G.D.C. & HOSPITAL, PUDUCHERRY", "government"),
    (r"mahe institute of dental", "Mahe Institute of Dental Sciences, Mahe", "private"),
    (r"venkateswara dental", "Sri Venkateswara Dental College, Puducherry", "private"),
]
PY_COURSE = {"M.B.B.S.": "MBBS", "B.D.S.": "BDS"}
PY_CATEGORY = {"GE": "GEN", "OB": "OBC", "SC": "SC", "ST": "ST", "EW": "EWS", "MB": "PY_MBC", "EB": "PY_EBC",
               "BM": "PY_BCM", "BT": "PY_BT"}
PY_REGION = {"K": "karaikal", "M": "mahe", "Y": "yanam"}


def _py_seat(quota: str, category: str, college: str) -> tuple[str, str] | str:
    """(quota_code, category_code) of a CENTAC allotment, or why it is left out. Government (U.T.) quota
    categories print region + category [/ horizontal]: U = open to residents of the whole U.T., K / M / Y = seats
    reserved for the Karaikal / Mahe / Yanam regions; GE OB SC ST EW MB EB BM BT; /GSS (government school
    students), /FF, /ESM, /MSP are horizontal. Management and NRI seats print AGE (all candidates, general)."""
    if college.upper().startswith("TELUGU MINORITY"):
        return "linguistic_minority_seat"
    cat = re.sub(r"\s+", "", category).upper()
    if quota.startswith("GOVERNMENT"):
        m = re.fullmatch(r"([UKMY])(GE|OB|SC|ST|EW|MB|EB|BM|BT)(?:/(\w+))?", cat)
        if not m:
            return "unknown_category"
        if m.group(1) != "U":
            return f"{PY_REGION[m.group(1)]}_region_seat"
        if m.group(3):
            return f"{m.group(3).lower()}_horizontal"
        return "SQ", PY_CATEGORY[m.group(2)]
    q = "MGMT" if quota.startswith("MANAGEMENT") else "NRI"
    return (q, "GEN") if cat == "AGE" else "unexplained_category"


def convert_py(src: Path, out: Path) -> dict:
    """``src`` holds sources.json ({years: {year: {jsonl, files: [{file, round, title, url, reliability}]}}}),
    the PDFs and the per-year JSONL of seat holdings after each round (scripts/py_extract.py)."""
    years = json.loads((src / "sources.json").read_text())["years"]
    m = Manifest(out)
    report: dict = {}
    seen: dict = {}
    for year, y in sorted(years.items()):
        year = int(year)
        rows = [json.loads(x) for x in (src / y["jsonl"]).open(encoding="utf-8")]
        for rnd in ("R1", "R2", "R3", "STRAY"):
            excluded: Counter = Counter()
            groups: dict[tuple, dict] = {}
            for r in (r for r in rows if r["round"] == rnd):
                course = PY_COURSE.get(r["course"].split(" ")[0])
                if course is None:
                    continue  # B.A.M.S. / B.V.Sc. lists
                low = r["college"].lower()
                inst = [(d, t) for pat, d, t in PY_INSTITUTES if re.search(pat, low)]
                if len(inst) != 1:
                    excluded["unknown_institute"] += 1
                    continue
                seat = _py_seat(r["quota"], r["category"], r["college"])
                if isinstance(seat, str):
                    excluded[seat] += 1
                    continue
                disp, typ = inst[0]
                seen.setdefault((disp, typ), Counter())[re.sub(r"^TELUGU MINORITY - ", "", r["college"])] += 1
                o = groups.setdefault((disp, course, *seat), {"open": r["rank"], "close": r["rank"], "n": 0})
                o["open"], o["close"], o["n"] = min(o["open"], r["rank"]), max(o["close"], r["rank"]), o["n"] + 1
            if not groups:
                continue
            rows_out = [{"exam_code": "NEET_UG", "year": year, "college": college_ref(c, "PY"), "course_code": crs,
                         "authority_code": "PY_CENTAC", "quota_code": q, "category_code": cat, "round": rnd,
                         "opening_rank": o["open"], "closing_rank": o["close"], "seats_allotted": o["n"]}
                        for (c, crs, q, cat), o in sorted(groups.items())]
            name_out = f"py_{year}_{rnd.lower()}_cutoffs.csv"
            write_csv(out / name_out, CUTOFF_FIELDS, rows_out)
            used = [f for f in y["files"] if ROUND_ORDER[f["round"]] <= ROUND_ORDER[rnd]]
            first = next(f for f in used if f["round"] == rnd)
            m.put({"file": name_out, "dataset": "cutoffs", "order": 42, "rows": len(rows_out), "years": [year],
                   "source": {"title": f"CENTAC Puducherry UG NEET provisional allotment lists {year} up to {rnd}",
                              "publisher": "Centralised Admission Committee (CENTAC), Puducherry",
                              "url": first["url"], "reliability": first["reliability"], "doc_kind": "allotment",
                              "sha256": sha256_of(src / first["file"]), "data_year": year,
                              "note": "Provisional allotment lists linked from centacpuducherry.in (UG NEET page; "
                                      "CENTAC hosts the PDFs on Google Drive). Lists used: "
                                      + "; ".join(f"{f['title']} {f['url']}" for f in used)},
                   "excluded": dict(excluded),
                   "notes": "Seat holdings after the round (a round's list prints only that round's allotments, "
                            "so every candidate's latest allotment is kept), aggregated as lowest/highest NEET "
                            "all-India rank and seats per college / course / quota / category. MBBS and BDS "
                            "only. Government (U.T.) quota seats open to the whole U.T. (U) -> SQ with GEN / OBC "
                            "/ SC / ST / EWS and Puducherry's MBC / EBC / BCM / BT; management quota -> MGMT, "
                            "NRI / NRI-sponsored / OCI / PIO / foreign national -> NRI. Left out: seats reserved "
                            "for the Karaikal, Mahe and Yanam regions, the horizontal seats (government school "
                            "students, freedom fighters, ex-servicemen, sports persons) and the Telugu "
                            "linguistic-minority seats."})
            report[name_out] = {"rows": len(rows_out), "excluded": dict(excluded)}
    cols = []
    for (disp, typ), printed in sorted(seen.items()):
        alt = printed.most_common(1)[0][0]
        cols.append({"name": disp, "state_code": "PY", "institution_type": typ, "official_code": "",
                     "alt_names": alt if alt != disp else ""})
    write_csv(out / "py_colleges.csv", COLLEGE_FIELDS + ["official_code", "alt_names"], cols)
    newest = max(years)
    f0 = years[newest]["files"][0]
    m.put({"file": "py_colleges.csv", "dataset": "colleges", "order": 30, "rows": len(cols),
           "years": sorted(int(y) for y in years),
           "source": {"title": "CENTAC Puducherry UG NEET allotment lists — colleges",
                      "publisher": "Centralised Admission Committee (CENTAC), Puducherry",
                      "url": f0["url"], "reliability": f0["reliability"], "doc_kind": "allotment",
                      "sha256": sha256_of(src / f0["file"]), "data_year": int(newest),
                      "note": "MCC's spelling is used for the colleges MCC also lists, with the CENTAC name as an "
                              "alternative."}})
    m.save()
    report["colleges"] = len(cols)
    return report


TN_COMMUNITY = {"OC": "GEN", "BC": "OBC", "BCM": "TN_BCM", "MBC&DNC": "TN_MBC", "SC": "SC", "SCA": "TN_SCA", "ST": "ST"}
TN_TYPE = {"Govt. Colleges": "government", "SF Colleges": "private", "Private": "private"}
TN_HORIZONTAL = re.compile(r"PWD|SPORTS|EXSERVICEMEN|EX-SERVICEMEN|FREEDOM", re.I)
TN_MINORITY = re.compile(r"MINORITY|NETWORK|CMC|IRT|WARD", re.I)


def _tn_seat(r: dict) -> tuple | str:
    cat = " ".join(re.sub(r"\b(?:R|Re|Ret|Reta|Retai|Retain|Retained)\b", " ", r["category"] or "").split())
    if r["quota"] == "A1":
        return "esic_insured_persons_quota"
    if TN_HORIZONTAL.search(cat):
        return "horizontal_seat"
    if TN_MINORITY.search(cat):
        return "minority_or_institution_seat"
    if r["quota"] == "NRI" or re.search(r"\bNRI\b", cat):
        return ("NRI", "GEN")
    if r["quota"] == "MQ":
        return ("MGMT", "GEN") if cat in ("", "Quota", "OPEN", "Management Quota") else "unexplained_category"
    if r["quota"] == "GQ" and r["list"] == "GQ":
        if cat:
            return "unexplained_category"
        c = TN_COMMUNITY.get(r["community"] or "")
        return ("SQ", c) if c else "community_not_read"
    return "other_quota"


def tn_air_table(out: Path, year: int) -> dict[int, int]:
    """Largest NEET all-India rank seen at each NEET mark in the same year's official (mark, AIR) points."""
    by_mark: dict[int, list] = defaultdict(list)
    for f in sorted(out.glob(f"*_{year}*marks_rank.csv")):
        for row in csv.DictReader(f.open(encoding="utf-8")):
            by_mark[int(float(row["marks"]))].append(int(row["rank"]))
    return {mk: max(v) for mk, v in by_mark.items()} | {-mk - 1: min(v) for mk, v in by_mark.items()}


def _tn_air(table: dict[int, int], mark: int) -> int | None:
    if mark in table:
        return table[mark]
    lower = [mk for mk in table if 0 <= mk < mark]
    higher = [mk for mk in table if mk > mark]
    if not lower or not higher:
        return None  # outside the marks the year's (mark, AIR) points cover
    return table[-max(lower) - 1] - 1  # every candidate with this mark ranks ahead of the next lower mark seen


TN_GENERIC = {"MEDICAL", "COLLEGE", "COLL", "HOSPITAL", "HOSPITALS", "GOVT", "GOVERNMENT", "AND", "INSTITUTE",
              "RESEARCH", "OF", "THE", "SCIENCES", "MC", "M", "C", "DENTAL", "TN", "CHENNAI"}


def _tn_tokens(n: str) -> set[str]:
    return {t for t in re.findall(r"[A-Z]+", n.upper()) if t not in TN_GENERIC and len(t) > 2}


def _tn_token_match(name: str, mcc_names: list[str]) -> set[str]:
    """MCC prints some TN colleges truncated or abbreviated: match when the distinctive words agree and the
    course kind (dental or not) is the same."""
    tn = _tn_tokens(name)
    dental = "DENTAL" in name.upper()
    inst = "INSTITUTE" in name.upper()
    hits = {m for m in mcc_names if ("DENTAL" in m.upper()) == dental and ("INSTITUTE" in m.upper()) == inst and _tn_tokens(m)
            and (tn <= _tn_tokens(m) or (_tn_tokens(m) <= tn and len(_tn_tokens(m)) >= 2 and "GOV" in m.upper()))}
    return hits if len(hits) == 1 else set()


def _tn_clean(n: str) -> str:
    n = re.sub(r"\s*\(PRIVATE UNIVERSITY\)|,\s*TAMIL NADU\b", "", n)
    return re.sub(r"\s+", " ", re.sub(r"\s*,\s*", ", ", n)).strip(" .,")


def _tn_canon(names: Counter) -> dict[str, str]:
    """Spelling of each printed college name to use: a row's wrapped name can lose its last line or pick up a
    stray word, and the lists spell a few colleges differently between years. Names printed at least 20 times
    are the candidates; a variant joins the most-printed candidate whose letters start with it (or the other way
    round) or that differs by a letter or two. Anything else stays unmatched (left out as college_not_read)."""
    import difflib

    full = [n for n, c in names.most_common() if c >= 20 and len(n) >= 12]
    target: dict[str, str] = {}
    for n in full:
        k = _name_key(n)
        for t in list(dict.fromkeys(target.values())):
            kt = _name_key(t)
            if ("dental" in k) != ("dental" in kt):
                continue
            if kt.startswith(k) or k.startswith(kt) or difflib.SequenceMatcher(None, k, kt).ratio() >= 0.93:
                target[n] = t if ("," in t or "," not in n) else n
                if target[n] == n:
                    for v, tt in list(target.items()):
                        if tt == t:
                            target[v] = n
                break
        else:
            target[n] = n
    for n in names:
        if n in target or len(n) < 12:
            continue
        k = _name_key(n)
        hits = {t for v, t in target.items() if (_name_key(v).startswith(k) or _name_key(v).endswith(k))
                and ("dental" in k) == ("dental" in _name_key(v))}
        if len(hits) == 1:
            target[n] = hits.pop()
    return target


def convert_tn(src: Path, out: Path) -> dict:
    """``src`` holds sources.json ({years: {year: {jsonl, files: [{file, round, title, url, reliability}]}}}) and
    the per-year JSONL from scripts/tn_extract.py. TN lists print the NEET mark, not the AIR: each candidate's AIR
    is the largest AIR the same year's (mark, AIR) points show for that mark (see tn_air_table)."""
    years = json.loads((src / "sources.json").read_text())["years"]
    m = Manifest(out)
    report: dict = {}
    mcc = {}
    mcc_file = out / "mcc_colleges.csv"
    if mcc_file.exists():
        for row in csv.DictReader(mcc_file.open(encoding="utf-8")):
            if row["state_code"] == "TN":
                for n in [row["name"]] + [a for a in (row.get("alt_names") or "").split("|") if a]:
                    mcc.setdefault(_name_key(n), set()).add(row["name"])
    mcc_names = sorted({n for v in mcc.values() for n in v})
    every = Counter(_tn_clean(json.loads(x)["college"]) for y in years.values()
                    for x in (src / y["jsonl"]).open(encoding="utf-8") if json.loads(x)["quota"])
    canon = _tn_canon(every)
    colleges: dict[str, dict] = {}
    for year, y in sorted(years.items()):
        year = int(year)
        table = tn_air_table(out, year)
        rows = [json.loads(x) for x in (src / y["jsonl"]).open(encoding="utf-8")]
        snap = canon.get
        for rnd in ("R1", "R2", "R3", "STRAY"):
            excluded: Counter = Counter()
            groups: dict[tuple, dict] = {}
            for r in (r for r in rows if r["round"] == rnd):
                if not r["quota"]:
                    continue  # not allotted / discontinued
                seat = _tn_seat(r)
                if isinstance(seat, str):
                    excluded[seat] += 1
                    continue
                name = snap(_tn_clean(r["college"]))
                if name is None:
                    excluded["college_not_read"] += 1
                    continue
                air = _tn_air(table, r["mark"]) if r["mark"] is not None else None
                if air is None:
                    excluded["mark_outside_air_points"] += 1
                    continue
                hits = mcc.get(_name_key(name), set()) or mcc.get(_name_key(name.rsplit(",", 1)[0]), set()) \
                    or _tn_token_match(name, mcc_names)
                disp = next(iter(hits)) if len(hits) == 1 else name.title()
                info = colleges.setdefault(disp, {"types": Counter(), "printed": Counter()})
                info["types"][TN_TYPE.get(r["ctype"], "unverified")] += 1
                info["printed"][name] += 1
                o = groups.setdefault((disp, r["course"], *seat), {"open": air, "close": air, "n": 0, "marks": []})
                o["open"], o["close"], o["n"] = min(o["open"], air), max(o["close"], air), o["n"] + 1
                o["marks"].append(r["mark"])
            if not groups:
                continue
            rows_out = [{"exam_code": "NEET_UG", "year": year, "college": college_ref(c, "TN"), "course_code": crs,
                         "authority_code": "TN_DME", "quota_code": q, "category_code": cat, "round": rnd,
                         "opening_rank": o["open"], "closing_rank": o["close"], "seats_allotted": o["n"],
                         "closing_marks": min(o["marks"])}
                        for (c, crs, q, cat), o in sorted(groups.items())]
            name_out = f"tn_{year}_{rnd.lower()}_cutoffs.csv"
            write_csv(out / name_out, CUTOFF_FIELDS + ["closing_marks"], rows_out)
            used = [f for f in y["files"] if f["round"] == rnd]
            m.put({"file": name_out, "dataset": "cutoffs", "order": 42, "rows": len(rows_out), "years": [year],
                   "source": {"title": f"Tamil Nadu MBBS/BDS provisional allotment lists {year}, {rnd}",
                              "publisher": "Selection Committee, Directorate of Medical Education, Tamil Nadu",
                              "url": used[0]["url"], "reliability": used[0]["reliability"], "doc_kind": "allotment",
                              "sha256": sha256_of(src / used[0]["file"]), "data_year": year,
                              "note": "Lists used: " + "; ".join(f"{f['title']} {f['url']}" for f in used)},
                   "excluded": dict(excluded),
                   "notes": "TN lists print the state merit rank and NEET mark, not the NEET AIR. closing_marks is the "
                            "lowest NEET mark allotted (as printed); opening/closing ranks are NEET AIRs DERIVED from "
                            "the marks: the largest AIR that the same year's (mark, AIR) points (MP / Rajasthan / "
                            "Haryana / UP lists in this data centre) show for that mark, so they are accurate to "
                            "the width of one mark's tie band (about 1-2%). The lists do not print the reserved "
                            "category a seat was filled under, so government-quota rows are grouped by the "
                            "candidate's community (OC -> GEN, BC -> OBC, BCM, MBC & DNC, SC, SCA, ST): the closing "
                            "rank is the last rank of that community allotted (on an open or a reserved seat). "
                            + (f"The {rnd} lists print every seat holder after the round (retained and newly "
                               "allotted). " if rnd in ("R2", "R3") else "")
                            + ("STRAY holds only the allotments made in the stray / special stray rounds. "
                               if rnd == "STRAY" else "")
                            + "Management -> MGMT, NRI -> NRI. Left out: the 7.5% government-school quota, ESIC "
                              "insured-persons seats, PwD / sports / ex-servicemen seats, and minority / CMC / "
                              "IRT-ward seats."})
            report[name_out] = {"rows": len(rows_out), "excluded": dict(excluded)}
    cols = [{"name": d, "state_code": "TN", "institution_type": i["types"].most_common(1)[0][0], "official_code": "",
             "alt_names": i["printed"].most_common(1)[0][0] if i["printed"].most_common(1)[0][0] != d else ""}
            for d, i in sorted(colleges.items())]
    write_csv(out / "tn_colleges.csv", COLLEGE_FIELDS + ["official_code", "alt_names"], cols)
    newest = max(years)
    f0 = years[newest]["files"][0]
    m.put({"file": "tn_colleges.csv", "dataset": "colleges", "order": 30, "rows": len(cols),
           "years": sorted(int(y) for y in years),
           "source": {"title": "Tamil Nadu MBBS/BDS allotment lists — colleges",
                      "publisher": "Selection Committee, Directorate of Medical Education, Tamil Nadu",
                      "url": f0["url"], "reliability": f0["reliability"], "doc_kind": "allotment",
                      "sha256": sha256_of(src / f0["file"]), "data_year": int(newest),
                      "note": "MCC's spelling is used for the colleges MCC also lists. Type from the list's column "
                              "(Govt. Colleges -> government; self-financing and private-university -> private)."}})
    m.save()
    report["colleges"] = len(cols)
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("kind", choices=("nta", "haryana", "haryana-pdf", "bihar", "bihar-oc", "mcc", "mp", "rj", "up", "wb", "mh", "gj", "od", "cg", "tg", "ap", "hp", "uk", "py", "tn"))
    ap.add_argument("--src", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--year", type=int, default=2024)
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    fn = {"nta": lambda: convert_nta(a.src, a.out), "haryana": lambda: convert_haryana(a.src, a.out, a.year),
          "haryana-pdf": lambda: convert_haryana_pdf(a.src, a.out),
          "bihar": lambda: convert_bihar(a.src, a.out, a.year), "bihar-oc": lambda: convert_bihar_oc(a.src, a.out),
          "mcc": lambda: convert_mcc(a.src, a.out), "mp": lambda: convert_mp(a.src, a.out),
          "rj": lambda: convert_rj(a.src, a.out),
          "up": lambda: convert_up(a.src, a.out),
          "wb": lambda: convert_wb(a.src, a.out),
          "mh": lambda: convert_mh(a.src, a.out),
          "gj": lambda: convert_gj(a.src, a.out),
          "od": lambda: convert_od(a.src, a.out),
          "cg": lambda: convert_cg(a.src, a.out),
          "tg": lambda: convert_tg(a.src, a.out), "ap": lambda: convert_ap(a.src, a.out),
          "hp": lambda: convert_hp(a.src, a.out),
          "uk": lambda: convert_uk(a.src, a.out),
          "py": lambda: convert_py(a.src, a.out),
          "tn": lambda: convert_tn(a.src, a.out)}[a.kind]
    print(json.dumps(fn(), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
