"""Extract anonymous data from Uttar Pradesh DGME (upneet.gov.in) NEET UG counselling PDFs into JSONL.

    python scripts/up_extract.py merit  <state-merit-list.pdf> <out.jsonl>
    python scripts/up_extract.py matrix <seat-matrix.pdf>      <out.jsonl>

``merit``: one line per listed candidate with only the NEET marks and NEET AIR (plus the UP category and
sub-category). Roll numbers, names and father's names are never read into the output.
``matrix``: one line per institute heading: DGME institute code, name, Govt./Private as printed.
"""
from __future__ import annotations

import argparse
import json
import re
import sys

import pdfplumber

HEAD = re.compile(r"^\s*\d+\.\s+(.*?),?\s*\((\d{3})\)\s*\[([^\]]+)\]")


def _key(h) -> str:
    return re.sub(r"[^a-z]", "", (h or "").lower())


def extract_merit(path: str) -> tuple[list[dict], dict]:
    rows, stats = [], {"skipped": 0}
    seen: set[int] = set()
    with pdfplumber.open(path) as pdf:
        stats["pages"] = len(pdf.pages)
        idx = None
        for page in pdf.pages:
            for table in page.extract_tables():
                for raw in table:
                    keys = [_key(c) for c in raw]
                    if "neetmarks" in keys and "neetrank" in keys:
                        idx = {"sno": 0, "marks": keys.index("neetmarks"), "rank": keys.index("neetrank"),
                               "cat": keys.index("upcategory"),
                               "sub": next(i for i, k in enumerate(keys) if k.startswith("upsub"))}
                        continue
                    if not idx or len(raw) <= idx["rank"]:
                        continue
                    sno, mk, rk = (re.sub(r"\s+", "", raw[idx[k]] or "") for k in ("sno", "marks", "rank"))
                    if not sno.isdigit():
                        continue
                    if not (mk.isdigit() and rk.isdigit()):
                        stats["skipped"] += 1
                        continue
                    seen.add(int(sno))
                    rows.append({"marks": int(mk), "rank": int(rk), "cat": (raw[idx["cat"]] or "").strip(),
                                 "sub": (raw[idx["sub"]] or "").strip()})
            page.close()
    stats["rows"] = len(rows)
    stats["max_sno"] = max(seen, default=0)
    stats["missing_sno"] = stats["max_sno"] - len(seen)
    return rows, stats


def extract_matrix(path: str) -> tuple[list[dict], dict]:
    rows, seen = [], set()
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            for line in (page.extract_text() or "").splitlines():
                m = HEAD.match(line)
                if m and m.group(2) not in seen:
                    seen.add(m.group(2))
                    rows.append({"code": m.group(2), "name": re.sub(r"\s+", " ", m.group(1)).strip(" ,"),
                                 "type": m.group(3).strip()})
            page.close()
    return rows, {"institutes": len(rows)}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("kind", choices=("merit", "matrix"))
    ap.add_argument("pdf")
    ap.add_argument("out")
    a = ap.parse_args(argv)
    rows, stats = (extract_merit if a.kind == "merit" else extract_matrix)(a.pdf)
    with open(a.out, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(json.dumps(stats), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
