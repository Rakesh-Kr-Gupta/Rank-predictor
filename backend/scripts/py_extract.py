"""Extract anonymous seat holdings (round, quota, college, course, allotted category, NEET all-India rank) from
CENTAC Puducherry UG NEET provisional allotment list PDFs.

Each list has one table per college / course / quota, under a heading line "<QUOTA> - <college> - [<course>]",
with the columns SL NO, APP NO, NAME, NEET ALL INDIA RANK, NEET SCORE, RESIDENCE, APPLIED CATEGORY, ALLOTTED
CATEGORY, STATUS. A round's list prints only that round's allotments (fresh allotments and upgrades), so the
lists are read in round order and each candidate's latest allotment is followed by application number in
memory; after each round the holdings are written as anonymous rows. Names and application numbers are never
written.

Usage: python -I py_extract.py <out.jsonl> R1=<list.pdf> R2=<list.pdf> ... STRAY=<list.pdf> STRAY=<list.pdf>
(rounds in counselling order; a round may be given more than once)
"""
import json
import re
import sys
from collections import Counter

import pdfplumber

HEAD = re.compile(r"^(GOVERNMENT QUOTA(?: - U\.T\.)?|MANAGEMENT QUOTA|NRI / NRI SPONSORED / OCI / PIO / FN) - (.+?)"
                  r"(?: - Self-financing-[^\[]*)? - \[([^\]]+)\]")


def _cell(c) -> str:
    return re.sub(r"\s+", " ", c or "").strip()


def _headings(lines) -> list:
    """(bottom, match) for the quota / college / course headings of a page; a heading may wrap onto the next
    line."""
    out = []
    for k, x in enumerate(lines):
        if not x["text"].strip().startswith(("GOVERNMENT QUOTA", "MANAGEMENT QUOTA", "NRI / NRI")):
            continue
        text, bottom = x["text"].strip(), x["bottom"]
        for y in lines[k + 1:k + 3]:
            if "[" in text and "]" in text:
                break
            text, bottom = text + " " + y["text"].strip(), y["bottom"]
        if m := HEAD.match(text):
            out.append((bottom, m))
    return out


def allotments(src: str, stats: Counter):
    """(application number, row) for every allotment printed in the list. A college's table can run over pages
    (a continued table repeats neither heading nor header row)."""
    head = cols = None
    with pdfplumber.open(src) as pdf:
        for page in pdf.pages:
            heads = _headings(page.extract_text_lines())
            for t in page.find_tables():
                above = [m for bottom, m in heads if bottom <= t.bbox[1] + 1]
                if above:
                    head = above[-1]
                for r in t.extract():
                    cells = [re.sub(r"\s+", "", c or "").upper() for c in r]
                    if "APPNO" in cells:
                        cols = {k: cells.index(v) for k, v in (("app", "APPNO"), ("rank", "NEETALLINDIARANK"),
                                                               ("cat", "ALLOTTEDCATEGORY"), ("status", "STATUS"),
                                                               ("status", "ROUNDSTATUS")) if v in cells}
                        continue
                    if cols is None or len(cols) < 4 or head is None or not _cell(r[0]).isdigit() \
                            or len(r) <= max(cols.values()):
                        continue
                    rank = _cell(r[cols["rank"]])
                    if not rank.isdigit():
                        stats["no_rank"] += 1
                        continue
                    stats[f"status_{_cell(r[cols['status']]).lower()}"] += 1
                    yield _cell(r[cols["app"]]), {"quota": head.group(1), "college": head.group(2).strip(),
                                                  "course": head.group(3).strip(), "rank": int(rank),
                                                  "category": _cell(r[cols["cat"]])}
            page.close()


def main(out: str, *rounds: str) -> int:
    stats, holding = Counter(), {}
    with open(out, "w", encoding="utf-8") as fh:
        for k, arg in enumerate(rounds):
            name, src = arg.split("=", 1)
            for app, row in allotments(src, stats):
                holding[app] = row
            if k + 1 == len(rounds) or rounds[k + 1].split("=", 1)[0] != name:
                for row in holding.values():  # holdings after the round, without application numbers
                    fh.write(json.dumps({"round": name, **row}, ensure_ascii=False) + "\n")
                stats[f"{name}_holdings"] = len(holding)
    print(out.rsplit("/", 1)[-1], dict(stats))
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
