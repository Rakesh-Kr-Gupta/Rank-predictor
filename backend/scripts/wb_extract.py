"""Extract allotted seats from West Bengal Medical Counselling Committee (wbmcc.nic.in) UG result PDFs into JSONL.

    python scripts/wb_extract.py <seat-allotment-result.pdf> <out.jsonl>

The lists print no candidate identity: round, NEET AIR, choice number, institute, course, allotted quota, allotted
category, candidate category and status (Fresh Allotment / Retained / Upgraded ...). One line per row.
"""
from __future__ import annotations

import argparse
import json
import re
import sys

import pdfplumber

COLS = {"round": "round", "allindiarank": "air", "institute": "institute", "course": "course",
        "allottedquota": "quota", "allottedcategory": "cat", "candidatecategory": "cand_cat", "status": "status"}


def _cell(c) -> str:
    return re.sub(r"\s+", " ", c or "").strip()


def extract(path: str) -> tuple[list[dict], dict]:
    rows, stats = [], {"skipped_bad_rank": 0}
    with pdfplumber.open(path) as pdf:
        stats["pages"] = len(pdf.pages)
        idx = None
        for page in pdf.pages:
            for table in page.extract_tables():
                for raw in table:
                    cells = [_cell(c) for c in raw]
                    keys = [re.sub(r"[^a-z]", "", c.lower()) for c in cells]
                    if any("allindiarank" in k for k in keys) and "institute" in keys:
                        idx = {}
                        for i, k in enumerate(keys):
                            k = "allindiarank" if "allindiarank" in k else k  # 2023: 'NEET All India Rank'
                            if k in COLS:
                                idx[COLS[k]] = i
                        continue
                    if not idx or len(cells) <= max(idx.values()):
                        continue
                    rec = {f: cells[i] for f, i in idx.items()}
                    if not rec.get("institute"):
                        continue
                    air = rec["air"].replace(",", "")
                    if not air.isdigit():
                        stats["skipped_bad_rank"] += 1
                        continue
                    rec["air"] = int(air)
                    rows.append(rec)
            page.close()
    stats["rows"] = len(rows)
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
    print(json.dumps(stats), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
