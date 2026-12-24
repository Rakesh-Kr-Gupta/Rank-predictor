"""Pre-extract Tamil Nadu (DME Selection Committee) MBBS/BDS allotment lists into anonymous JSONL rows.

Usage: python -I tn_extract.py <out.jsonl> <ROUND>=<list.pdf> [<ROUND>=<list.pdf> ...]

Each row keeps only: round, list kind (GQ / MQ / GQ7.5), state merit rank (GRANK), the candidate's community, the
NEET total mark, the allotted quota prefix + course, the college type printed with it, the college name, the
CATEGORY cell (special seats such as minority / ESIC wards) and the status cell. Names and application numbers are
read only to find row boundaries and are never written.
"""
from __future__ import annotations

import json
import re
import sys

import pdfplumber

SEAT = re.compile(r"([A-Z0-9.]+)_(MBBS|BDS) \(([^)]+)\)")
ROW = re.compile(r"^(\d+) (\d+) \d\dUG\d+ ")
TAIL = re.compile(r" (OC|BC|BCM|MBC&DNC|MBC&|MBC|SC|SCA|ST)? ?(-?\d{1,3}) *$")
# words of the CATEGORY cell that wrap onto the next line, left of the column's start (the cell is centred)
CAT_WORDS = {"Quota", "Minority", "Network", "Retained", "Ward", "Staff", "General", "OPEN", "20%", "NRI", "ment"}
HEADER = re.compile(r"allotted on|Course Session|SELECTION COMMITTEE|^Page", re.I)


def _lines(page):
    words = page.extract_words(x_tolerance=1.5)
    rows: list[list] = []
    for w in sorted(words, key=lambda w: (round(w["top"]), w["x0"])):
        if rows and abs(rows[-1][0]["top"] - w["top"]) < 3:
            rows[-1].append(w)
        else:
            rows.append([w])
    return [sorted(r, key=lambda w: w["x0"]) for r in rows]


def parse(pdf: str, rnd: str):
    kind = None
    cur = None
    rows: list[dict] = []
    with pdfplumber.open(pdf) as doc:
        for page in doc.pages:
            cat_x = status_x = None  # set again by this page's header
            page_rows: list[dict] = []
            cat_words: list[tuple] = []  # (top, text): the CATEGORY cell is centred on its row block
            for ws in _lines(page):
                text = " ".join(w["text"] for w in ws)
                top = ws[0]["top"]
                if "Course Session" in text:
                    kind = "MQ" if "Management" in text else ("GQ7.5" if "7.5" in text else "GQ")
                    continue
                if text.startswith("SNO ") or re.fullmatch(r"(ALLOTTED (FROM|TO) ?)+(CATEGORY|QUOTA)?( (Status|STATUS))?", text):
                    cat_x = next((w["x0"] for w in ws if w["text"] in ("CATEGORY", "QUOTA")), cat_x)
                    status_x = next((w["x0"] for w in ws if w["text"] in ("Status", "STATUS")), status_x)
                    continue
                if HEADER.search(text):
                    continue

                def is_cat(w, row_line=False, cat_x=cat_x, status_x=status_x):
                    if not cat_x or (status_x and w["x0"] >= status_x - 6):
                        return False
                    return w["x0"] >= cat_x - (6 if row_line else 20) or (w["x0"] >= cat_x - 120 and w["text"] in CAT_WORDS)
                m = ROW.match(text)
                if m:
                    seats = list(SEAT.finditer(text))
                    tail = TAIL.search(text[: seats[0].start()] if seats else text)
                    to = seats[-1] if seats else None
                    to_x = ws[len(text[: to.start()].split())]["x0"] if to else None
                    cur = {"round": rnd, "list": kind, "grank": int(m.group(2)),
                           "community": ("MBC&DNC" if tail.group(1) in ("MBC&", "MBC") else tail.group(1)) if tail else None,
                           "mark": int(tail.group(2)) if tail else None,
                           "quota": to.group(1) if to else None, "course": to.group(2) if to else None,
                           "ctype": to.group(3) if to else None, "_x": to_x, "_top": top, "_bottom": top,
                           "_from": len(seats) == 2, "college": [], "category": [], "status": []}
                    rows.append(cur)
                    page_rows.append(cur)
                    for w in ws:
                        if status_x and w["x0"] >= status_x - 6:
                            cur["status"].append(w["text"])
                        elif is_cat(w, True):
                            cat_words.append((top, w["text"]))
                    continue
                for w in ws:
                    if is_cat(w):
                        cat_words.append((top, w["text"]))
                if cur is None or cur["_x"] is None or not page_rows or SEAT.search(text):
                    continue  # SEAT: a row the row pattern missed; never glue it onto this row
                cur["_bottom"] = top
                lo = cur["_x"] - 6 if cur["_from"] else cur["_x"] - 40
                for w in ws:
                    if status_x and w["x0"] >= status_x - 6:
                        cur["status"].append(w["text"])
                    elif not is_cat(w) and w["x0"] >= lo and len(cur["college"]) < 30:
                        cur["college"].append(w["text"])
            for top, word in cat_words:
                if page_rows:
                    min(page_rows, key=lambda r: abs((r["_top"] + r["_bottom"]) / 2 - top))["category"].append(word)
    yield from rows


def main(argv: list[str]) -> None:
    n = 0
    with open(argv[0], "w", encoding="utf-8") as out:
        for arg in argv[1:]:
            rnd, pdf = arg.split("=", 1)
            for r in parse(pdf, rnd):
                r.pop("_x"), r.pop("_from"), r.pop("_top"), r.pop("_bottom")
                # title-case CATEGORY words that drifted into the (upper-case) college cell
                words = [w for w in r["college"] if w not in CAT_WORDS - {"OPEN", "NRI"}]
                r["college"] = re.sub(r"\s+", " ", " ".join(words)).strip(" ,")
                r["category"] = " ".join(r["category"]).strip()
                r["status"] = " ".join(r["status"]).strip()
                out.write(json.dumps(r) + "\n")
                n += 1
    print(n, "rows")


if __name__ == "__main__":
    main(sys.argv[1:])
