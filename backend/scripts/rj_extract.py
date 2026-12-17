"""Extract allotted seats from Rajasthan NEET UG Medical & Dental Admission Board allotment PDFs into JSONL.

    python scripts/rj_extract.py <allotment-list.pdf> <out.jsonl>

One line per allotted seat: NEET AIR, NEET score (where printed), course, allotted college with its seat type,
allotted category code (e.g. ``URB``/``OBG``, or the 2023-25 ``GEN URB -`` form), considered category, gender
and domicile/round where printed. The column layout differs by year and round (11, 12, 14, 15 or 19 columns), so
columns are found by their header text. Candidate names, father's names, registration IDs and NEET roll numbers are
never read into the output.
"""
from __future__ import annotations

import argparse
import json
import re
import sys

import pdfplumber


def _cell(c) -> str:
    return re.sub(r"\s+", " ", c or "").strip()


def _key(h: str) -> str:
    """Header text reduced to letters with repeats collapsed; the 2023 combined list prints every letter twice."""
    return re.sub(r"(.)\1+", r"\1", re.sub(r"[^a-z]", "", (h or "").lower()))


# (field, predicate on collapsed header key). First matching column wins, so 'Round 3 Allotted College' is used and
# the later 'Round 2 Allotted College' column of the same row is ignored.
FIELDS = [
    ("sno", lambda k: k in ("sno",)),
    ("college", lambda k: "colege" in k and "previous" not in k),
    ("course", lambda k: k == "course" or (k.startswith("course") and "colege" not in k)),
    ("cat_allotted", lambda k: ("aloted" in k and "category" in k) and "aditional" not in k),
    ("cat_considered", lambda k: "considered" in k and "category" in k and "aditional" not in k and "ad" not in k[:2]),
    ("addl", lambda k: "aditional" in k and "verified" in k or k.startswith("consideredad")),
    ("remarks", lambda k: k == "remarks"),
    ("score", lambda k: k.endswith("score") or (k.endswith("marks") and k != "remarks")),
    ("air", lambda k: "indiarank" in k or k.endswith("airank") or k.endswith("netair")),
    ("gender", lambda k: k == "gender"),
    ("domicile", lambda k: k == "domicile"),
    ("eligibility", lambda k: "eligibility" in k),
    ("round", lambda k: k.startswith("round") and "aloted" in k and "colege" not in k and "category" not in k),
]
KEEP = [f for f, _ in FIELDS if f != "sno"]


def _header_map(row: list[str]) -> dict | None:
    keys = [_key(c) for c in row]
    if not any(k == "sno" for k in keys):
        return None
    m = {}
    for i, k in enumerate(keys):
        for f, pred in FIELDS:
            if f not in m and pred(k):
                m[f] = i
                break
    if "college" not in m or "air" not in m:
        return None
    return m


def extract(path: str) -> tuple[list[dict], dict]:
    rows, stats = [], {"pages": 0, "skipped_no_college": 0, "skipped_bad_rank": 0, "max_sno": 0, "headers": []}
    seen_sno: set[int] = set()
    with pdfplumber.open(path) as pdf:
        hmap, ncols = None, 0
        stats["pages"] = len(pdf.pages)
        for page in pdf.pages:
            for table in page.extract_tables():
                for raw in table:
                    cells = [_cell(c) for c in raw]
                    h = _header_map(cells)
                    if h:
                        hmap, ncols = h, len(cells)
                        if h not in stats["headers"]:
                            stats["headers"].append(h)
                        continue
                    if not hmap or len(cells) != ncols or not cells[hmap["sno"]].isdigit():
                        continue
                    sno = int(cells[hmap["sno"]])
                    rec = {f: cells[hmap[f]] for f in KEEP if f in hmap}
                    if not rec.get("college") or rec["college"] in ("--", "-"):
                        stats["skipped_no_college"] += 1
                        continue
                    air = rec.get("air", "").replace(",", "")
                    if not air.isdigit():
                        stats["skipped_bad_rank"] += 1
                        continue
                    rec["air"] = int(air)
                    sc = rec.get("score", "")
                    rec["score"] = int(sc) if sc.isdigit() else None
                    rec["sno"] = sno
                    seen_sno.add(sno)
                    rows.append(rec)
            page.close()  # release the parsed page; the large lists otherwise hold every page in memory
    stats["rows"] = len(rows)
    stats["max_sno"] = max(seen_sno, default=0)
    stats["missing_sno"] = stats["max_sno"] - len(seen_sno)
    return rows, stats


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("pdf")
    ap.add_argument("out")
    a = ap.parse_args(argv)
    rows, stats = extract(a.pdf)
    with open(a.out, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    stats["headers"] = len(stats["headers"])
    print(json.dumps(stats), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
