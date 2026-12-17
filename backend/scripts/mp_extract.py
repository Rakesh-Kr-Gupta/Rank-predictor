"""Extract rows from Madhya Pradesh DME UG counselling PDFs (dme.mponline.gov.in) into JSONL.

    python scripts/mp_extract.py oc    <opening-closing.pdf> <out.jsonl> [--course MBBS|BDS] [--type GOVT|Private]
    python scripts/mp_extract.py allot <allotment-list.pdf>  <out.jsonl>

``oc``: one line per printed opening/closing row: institute code, type, name, course, opening/closing AIR, opening/closing
NEET score, allotted category/class, seats allotted, MP-domicile flag. ``--course``/``--type`` fill the columns that the
2018 round-1 lists leave out (one list per college type and course).

``allot``: one line per allotted seat: AIR, NEET score, MP-domicile flag, institute type, course, college, allotted
category/class. Candidate names and roll numbers are never written.
"""
from __future__ import annotations

import argparse
import json
import re
import sys

import pdfplumber

CAT = re.compile(r"^(?:(?:UR|OBC|SC|ST|EWS)/[A-Z]+/[A-Z]+|NRI)$")
NUM = re.compile(r"^\d+(?:\.\d+)?$")
TYPES = {"GOVT": "GOVT", "GOVERNMENT": "GOVT", "PRIVATE": "Private", "AUTONOMOUS": "GOVT"}
LINE = re.compile(r"^(\d{3})\s+(?:(GOVT|Private)\s+)?(.*?)\s+((?:\d+(?:\.\d+)?\s+){4,8})"
                  r"((?:UR|OBC|SC|ST|EWS)/[A-Z]+/[A-Z]+|NRI)\s+(\d+)(?:\s+(YES|NO|Y|N)\b)?")
# 2019 round 1: the name, course and opening rank overprint each other ('COLLEMGEB IBNSDO3R0E6470' = '... COLLEGE INDORE',
# 'MBBS', '306470'). The digits of that token, in order, are the opening rank; the other three numbers are intact.
LINE_OVERPRINT = re.compile(r"^(\d{3})\s+(?:(GOVT|Private)\s+)?(.*?)\s(\S*[A-Z]\S*\d\S*)\s+(\d+)\s+(\d+)\s+(\d+)\s+"
                            r"((?:UR|OBC|SC|ST|EWS)/[A-Z]+/[A-Z]+|NRI)\s+(\d+)(?:\s+(YES|NO|Y|N)\b)?")


def _cells(r):
    return [re.sub(r"\s+", " ", c or "").strip() for c in r]


def _numbers(nums: list[str]) -> tuple | None:
    """(open_rank, close_rank, open_score, close_score) from the 4-number layout, or the 2019 8-number layout
    (AIR, state merit rank, percentile and score, each opening/closing)."""
    if len(nums) == 4:
        o, c, os_, cs = nums
    elif len(nums) == 8:
        o, c, os_, cs = nums[0], nums[1], nums[6], nums[7]
    else:
        return None
    try:
        o, c, os_, cs = int(o), int(c), float(os_), float(cs)
    except ValueError:
        return None
    if o > c or os_ < cs or not (0 < cs <= 720):
        return None  # not ranks/scores in the printed order
    return o, c, os_, cs


def extract_oc(path: str, course: str = "", itype: str = "") -> tuple[list[dict], dict]:
    rows, failed = [], []
    with pdfplumber.open(path) as pdf:
        text_lines = []
        for page in pdf.pages:
            text_lines += (page.extract_text() or "").splitlines()
            for tb in page.extract_tables():
                for r in tb:
                    cells = _cells(r)
                    ci = next((i for i, c in enumerate(cells) if CAT.match(c.replace(" ", ""))), None)
                    if ci is None:
                        continue
                    before = cells[:ci]
                    nums = [c for c in before[1:] if NUM.match(c)]
                    texts = [c for c in before[1:] if c and not NUM.match(c)]
                    code = before[0] if before and re.fullmatch(r"\d{3}", before[0]) else ""
                    crs = next((c.upper() for c in texts if c.upper() in ("MBBS", "BDS")), course)
                    typ = next((TYPES[c.upper()] for c in texts if c.upper() in TYPES), itype)
                    name = max((c for c in texts if c.upper() not in ("MBBS", "BDS") and c.upper() not in TYPES), key=len, default="")
                    after = cells[ci + 1:]
                    seats = next((int(c) for c in after if re.fullmatch(r"\d+", c)), None)
                    dom = next((c.upper()[:1] for c in after if c.upper() in ("Y", "N", "YES", "NO")), "")
                    v = _numbers(nums)
                    rec = {"code": code, "type": typ, "name": name, "course": crs, "cat": cells[ci].replace(" ", ""), "seats": seats,
                           "domicile": dom}
                    if v and code:
                        rec.update(zip(("open_rank", "close_rank", "open_score", "close_score"), v))
                        rows.append(rec)
                    else:
                        failed.append(rec)
    # rows whose cells ran together in the table: read them from the text line instead (name/course from the code)
    recovered = 0
    if failed:
        by_code = {}
        for r in rows:
            by_code.setdefault(r["code"], r)
        for ln in text_lines:
            m = LINE.match(ln.strip())
            if m:
                code, typ, _name, nums, cat, seats, dom = m.groups()
            else:
                m = LINE_OVERPRINT.match(ln.strip())
                if not m:
                    continue
                code, typ, _name, token, close, oscore, cscore, cat, seats, dom = m.groups()
                nums = " ".join(["".join(re.findall(r"\d", token)), close, oscore, cscore])
            v = _numbers(nums.split())
            known = by_code.get(code)
            if not v:
                continue
            if not known:  # every row of this institute ran together: the converter names it from other lists by code
                known = {"type": "", "name": "", "course": "BDS" if re.search(r"DENT", _name.upper()) else "MBBS"}
            rec = {"code": code, "type": TYPES.get((typ or "").upper(), known["type"]), "name": known["name"], "course": known["course"],
                   "cat": cat, "seats": int(seats), "domicile": (dom or "")[:1],
                   **dict(zip(("open_rank", "close_rank", "open_score", "close_score"), v))}
            key = (code, cat, rec["domicile"], v)
            if any((r["code"], r["cat"], r["domicile"], (r["open_rank"], r["close_rank"], r["open_score"], r["close_score"])) == key
                   for r in rows):
                continue
            rows.append(rec)
            recovered += 1
    return rows, {"table_rows": len(rows) - recovered, "recovered_from_text": recovered, "unreadable": max(0, len(failed) - recovered)}


def extract_allot(path: str) -> tuple[list[dict], dict]:
    rows, skipped = [], 0
    cols = None
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            for tb in page.extract_tables():
                for r in tb:
                    cells = _cells(r)
                    low = [re.sub(r"[^a-z]", "", c.lower()) for c in cells]
                    if any("candidatename" in c for c in low):
                        def find(pred, low=low):
                            return next((i for i, c in enumerate(low) if pred(c)), None)
                        cols = {"rank": find(lambda c: c.endswith("airank") or c.endswith("rank") and "ai" in c),
                                "score": find(lambda c: "score" in c), "dom": find(lambda c: "domicile" in c),
                                "type": find(lambda c: "institutetype" in c), "course": find(lambda c: c.endswith("course")),
                                "college": find(lambda c: c.endswith("college")), "cat": find(lambda c: "allottedcategory" in c)}
                        continue
                    if not cols or not cells or not re.fullmatch(r"\d+", cells[0]):
                        continue
                    try:
                        rec = {"rank": int(cells[cols["rank"]]), "score": float(cells[cols["score"]]),
                               "domicile": cells[cols["dom"]].upper()[:1], "type": TYPES.get(cells[cols["type"]].upper(), ""),
                               "course": cells[cols["course"]].upper(), "college": cells[cols["college"]],
                               "cat": cells[cols["cat"]].replace(" ", "")}
                    except (TypeError, ValueError, IndexError):
                        skipped += 1
                        continue
                    if not CAT.match(rec["cat"]) or rec["course"] not in ("MBBS", "BDS"):
                        skipped += 1
                        continue
                    rows.append(rec)
    return rows, {"seats": len(rows), "skipped": skipped}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("kind", choices=("oc", "allot"))
    ap.add_argument("pdf")
    ap.add_argument("out")
    ap.add_argument("--course", default="")
    ap.add_argument("--type", default="")
    a = ap.parse_args(argv)
    rows, stats = extract_oc(a.pdf, a.course, a.type) if a.kind == "oc" else extract_allot(a.pdf)
    with open(a.out, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(json.dumps({"file": a.pdf, **stats}), file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
