"""Extract anonymous (college, course, NEET rank, allotted seat) rows from a KNRUHS (Telangana) college-wise
allotment list PDF, competent-authority (CQ) or management (MQ) quota.

The lists print, per college and course, every candidate holding a seat after the phase: RANK (NEET all-India
rank), the roll / hall-ticket number, the name, flag columns, and "Adm Details" (the allotted seat, e.g.
OPEN-GEN-P1, BCB-FEM-MRC-P2, CTB-LOC-OPEN-GEN-P1). Only the rank, college, course and Adm Details are kept;
roll numbers and names are never written.

Usage: python -I tg_extract.py <list.pdf> <out.jsonl>
"""
import json
import re
import sys
from collections import Counter

import pdfplumber

COLL = re.compile(r"^COLL :: ([A-Z0-9]+)(?:\(\d+\))? - (.+)$")
CRS = re.compile(r"^CRS :: (MBBS|BDS)\b")
ROW = re.compile(r"^(\d{1,7}) \d{6,}\b.* ((?:[A-Z0-9]+-)+P\d{1,2})$")
ROW_START = re.compile(r"^\d{1,7} \d{6,}\b")
# Candidate flag columns printed between the sex column and Adm Details (MIN PH NCC CAP PMC ANG SCL EWS in CQ
# lists, MIN NRI ACDS in management lists). NCC / PMC candidates sit on seats printed as plain OPEN-GEN etc.
SEX = {"M", "F"}


def parse(pdf) -> tuple[list[dict], Counter, dict]:
    rows, stats, colleges = [], Counter(), {}
    coll = course = None
    for page in pdf.pages:
        for line in (page.extract_text() or "").split("\n"):
            line = line.strip()
            m = COLL.match(line)
            if m:
                coll, course = m.group(1), None
                colleges[coll] = m.group(2).strip()
                continue
            m = CRS.match(line)
            if m:
                course = m.group(1)
                continue
            m = ROW.match(line)
            if m:
                if not (coll and course):
                    stats["row_without_college"] += 1
                    continue
                adm = m.group(2)
                toks = line.split()[:-1]
                flags = []
                while toks and toks[-1] not in SEX and len(flags) < 9:
                    flags.append(toks.pop())
                if not toks or len(flags) >= 9:
                    stats["no_sex_column"] += 1
                    flags = []
                rows.append({"college": coll, "course": course, "rank": int(m.group(1)),
                             "seat": re.sub(r"-P\d{1,2}$", "", adm), "phase": adm.rsplit("-", 1)[1],
                             "flags": sorted(flags)})
                stats["rows"] += 1
            elif ROW_START.match(line):
                stats["no_adm_details"] += 1
        page.close()
    return rows, stats, colleges


def main() -> None:
    src, out = sys.argv[1], sys.argv[2]
    with pdfplumber.open(src) as pdf:
        rows, stats, colleges = parse(pdf)
    with open(out, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")
    with open(out[:-6] + ".colleges.json", "w", encoding="utf-8") as fh:
        json.dump(colleges, fh, indent=1, sort_keys=True)
    print(src.rsplit("/", 1)[-1], dict(stats), "colleges", len(colleges))


if __name__ == "__main__":
    main()
