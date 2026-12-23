"""Extract anonymous seat-allotment rows from Chhattisgarh (DME CG) NEET-UG MBBS/BDS allotment lists.

Usage: python -I cg_extract.py <allotment.pdf> <out.jsonl>

Writes one JSON line per allotted seat with only: institute code (official_data.CG_INSTITUTES), course,
quota, allotted category, allotted seat gender (when printed), NEET AIR, state rank and the remark. Roll
numbers, names and the candidate's own category/flags are never written.

The 2023-2026 lists use several layouts, so columns are not taken from fixed positions:
  * the allotted course, choice number and quota appear together ("MBBS 1 GQ");
  * the allotted category is the first "XX-YY" code after the quota (UR-NC, OBC-PH, ST-F ...);
  * NEET AIR, NEET score and state rank are the first three consecutive integers after it whose middle
    value is a possible NEET score (-180..720);
  * the institute is recognised from a distinctive part of its name in the row's band (the name wraps
    above and below the row line); first the lines touching the row, then the whole band.
"""

from __future__ import annotations

import collections
import json
import re
import sys

import pdfplumber

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
from official_data import cg_institute  # noqa: E402

ROLL = re.compile(r"^\d{8,}$")
INT = re.compile(r"^-?\d+$")
CAT = re.compile(r"^(UR|OBC|SC|ST|EWS|EW|SST)-([A-Z]{1,3}|Female)$")
CAT_CUT = re.compile(r"^(UR|OBC|SC|ST|EWS)-$")  # category wrapped onto two lines: "UR-" / "Female"
QUOTAS = {"GQ", "Mgmt", "Minority", "NR", "NRI", "CP"}
ROW = re.compile(r"\b(MBBS|BDS) (\d{1,3}) (GQ|Mgmt|Minority|NRI|NR|CP)\b(.*)$")
# Management seats converted from another quota print "Mgmt" above the row and "(Converted UR)" in its place.
ROW_CONVERTED = re.compile(r"\b(MBBS|BDS) (\d{1,3}) (\(Converte\w*)?(.*)$")


def _triple(tokens):
    """(AIR, score, state rank, remark) from the first three consecutive integers with a NEET-score middle."""
    for i in range(len(tokens) - 2):
        a, s, r = tokens[i:i + 3]
        if INT.match(a) and INT.match(s) and INT.match(r) and -180 <= int(s) <= 720 and int(a) > 0:
            return int(a), int(s), int(r), " ".join(tokens[i + 3:])
    return None


def parse(pdf):
    rows, stats = [], collections.Counter()
    for page in pdf.pages:
        words = page.extract_words()
        anchors = []
        for w in words:
            if w["x0"] < 70 and INT.match(w["text"]):
                roll = next((r for r in words if ROLL.match(r["text"]) and abs(r["top"] - w["top"]) < 3
                             and r["x0"] > w["x0"]), None)
                if roll:
                    anchors.append((w, roll))
        anchors.sort(key=lambda a: a[0]["top"])
        # Table rules: every row sits in a ruled cell, so the cell (not a midpoint guess) holds the whole name.
        rules = sorted({round(e["top"], 1) for e in page.edges if e["orientation"] == "h" and e["width"] > 100})
        for k, (an, roll) in enumerate(anchors):
            top = an["top"]
            lo = (anchors[k - 1][0]["top"] + top) / 2 if k else top - 14
            hi = (top + anchors[k + 1][0]["top"]) / 2 if k + 1 < len(anchors) else top + 14
            line = sorted((w for w in words if abs(w["top"] - top) < 3 and w["x0"] > roll["x1"]),
                          key=lambda w: w["x0"])
            text = re.sub(r"\s+-(?=[A-Z])", "-", " ".join(w["text"] for w in line))
            band = sorted((w for w in words if lo <= w["top"] < hi), key=lambda w: (round(w["top"]), w["x0"]))
            band_text = " ".join(w["text"] for w in band)
            m = ROW.search(text)
            mc = ROW_CONVERTED.search(text) if not m else None
            if mc and "Mgmt" in band_text.split() and "(Converte" in band_text:
                m, stats["converted_to_mgmt"] = mc, stats["converted_to_mgmt"] + 1
            if not m:
                # Rows that only confirm a seat kept from an earlier round print no seat columns.
                trip = _triple(text.split())
                if re.search(r"\b(MBBS|BDS) \d{1,3} \(Conver", text) or "(Converted" in band_text:
                    stats["converted_seat"] += 1  # seat moved between quotas; quota printed only as "(Converted ..)"
                elif trip and "Retained" in band_text:
                    rows.append({"institute": None, "course": None, "quota": None, "seat": None,
                                 "seat_gender": None, "air": trip[0], "state_rank": trip[2], "remark": "retained"})
                    stats["retained"] += 1
                else:
                    stats["no_course_quota"] += 1
                continue
            course, quota, rest = m.group(1), ("Mgmt" if m is mc else m.group(3)), m.group(4).split()
            ci = next((i for i, t in enumerate(rest) if CAT.match(t)), None)
            if ci is None:
                cut = next((w["text"] for w in band if CAT_CUT.match(w["text"])), None)
                if cut and "Female" in band_text.split():
                    seat, gender, trip = cut + "F", "F", _triple(rest)
                else:
                    stats["no_category"] += 1
                    continue
            else:
                seat = rest[ci].replace("Female", "F")
                gender = rest[ci + 1] if ci + 1 < len(rest) and rest[ci + 1] in ("B", "F") else None
                trip = _triple(rest[ci + 1:])
            if trip is None:
                stats["no_rank_triple"] += 1
                continue
            windows = []
            above = [r for r in rules if r < top - 1]
            below = [r for r in rules if r > top + 1]
            if above and below:
                cell = [w for w in words if above[-1] <= w["top"] < below[0]]
                windows.append(" ".join(w["text"] for w in sorted(cell, key=lambda w: (round(w["top"]), w["x0"]))))
            for reach in (9, None, 18):
                if reach == 18:  # band widened beyond the midpoints, for names wrapped over three or more lines
                    ws = [w for w in words if lo - reach <= w["top"] < hi + reach]
                else:
                    ws = [w for w in band if reach is None or abs(w["top"] - top) < reach]
                windows.append(" ".join(w["text"] for w in sorted(ws, key=lambda w: (round(w["top"]), w["x0"]))))
            inst = cg_institute(windows, course)
            if inst is None:
                stats["unknown_institute"] += 1
                continue
            rows.append({"institute": inst, "course": course, "quota": quota, "seat": seat,
                         "seat_gender": gender, "air": trip[0], "state_rank": trip[2], "remark": trip[3]})
            stats["rows"] += 1
        page.close()
    return rows, stats


def main() -> None:
    src, out = sys.argv[1:3]
    with pdfplumber.open(src) as pdf:
        rows, stats = parse(pdf)
    with open(out, "w") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")
    print(src.rsplit("/", 1)[-1], dict(stats))


if __name__ == "__main__":
    main()
