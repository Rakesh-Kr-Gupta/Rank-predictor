"""Extract anonymous (college, course, NEET rank, allotted seat) rows from a Dr NTR University of Health Sciences
(Andhra Pradesh) college-wise allotment list PDF, competent-authority (CQ) or management (MQ) quota.

Each row prints S.No, NEET rank (all-India), roll number, NEET score, name, gender, category, local area,
"Allotment Details" (e.g. "ACSR - MBBS - UR - OC - F --- 3") and the phase. Names wrap over several lines, and
so do long allotment details, so the row is rebuilt from word positions: every row is the band between the
midpoints to its neighbours, and the allotment text is the words in the allotment column of that band. Only the
college code, course, NEET rank, NEET score, allotted seat and phase are written; roll numbers and names never.

Usage: python -I ap_extract.py <list.pdf> <out.jsonl>
"""
import json
import re
import sys
from collections import Counter

import pdfplumber

ALLOT = re.compile(r"\b([A-Z0-9&]+) - (MBBS|BDS) - ([A-Z0-9]+(?: - [A-Z0-9]+)*?) ?-{2,3}\s*(\d+)?")
# 2024 phase I/II layout: CODE - MBBS - <seat no> - AREA_CAT_G
ALLOT_2024 = re.compile(r"\b([A-Z0-9&]+) - (MBBS|BDS) - (\d+) - ([A-Z0-9]+(?:_[A-Z0-9]+)+)\b")
# 2023 layout: CODE - [MBBS - ][AREA - ]L|UR - CAT_G[ - PH][ - MRC]; L is a local-area seat of the candidate's own local area
# (the Local Area column), UR / APUR an unreserved seat
ALLOT_2023 = re.compile(r"\b(?!(?:AU|SVU|OU|NL|UR|APUR|L)\b)([A-Z][A-Z0-9&]{1,7}) - (?:(MBBS|BDS) - )?(?:(AU|SVU|OU) - )?"
                        r"(L|UR|APUR) - ([A-Z]+(?:_[A-Z0-9]+)*)((?: - (?:PH|MRC))*)\b")
# 2023 management quota: CODE - Cat_B1 | Cat_B2 | Cat_C | CA_SF
ALLOT_MQ_2023 = re.compile(r"\b([A-Z][A-Z0-9&]{1,7}) - (?:(?:Cat|CAT)_(B1|B2|C)|(CA_[A-Z]+))\b")
SNO = ("S.No.", "S.No")
PHASE = re.compile(r"^(?:Phase-?(\d+)|(Stray)|(MopUp))$", re.I)


def _cols(words):
    """x-range of the Allotment Details column from the header row, or None."""
    for w in words:
        same = [v for v in words if abs(v["top"] - w["top"]) < 8]
        if w["text"] == "Allotment" and any(v["text"] == "Details" for v in same) \
                and (any(v["text"] in SNO for v in same) or {"NEET", "RANK"} <= {v["text"] for v in same}):
            nxt = [v for v in same if v["x0"] > w["x1"] + 40]
            right = min((v["x0"] for v in nxt), default=w["x1"] + 150)
            # the codes start left of the "Allotment" heading: the column begins after the Local Area column
            area = [v for v in words if v["text"] == "Area" and abs(v["top"] - w["top"]) < 12 and v["x1"] < w["x0"]]
            left = max(v["x1"] for v in area) + 2 if area else w["x0"] - 45
            # a wider second window for lists whose codes start further left (a local-area value caught by it
            # is skipped by the code pattern's search)
            return (left, min(left, w["x0"] - 90), 0), right - 5  # 0: whole band, for shifted pages
    return None


def parse(pdf) -> tuple[list[dict], Counter, dict]:
    rows, stats, headings = [], Counter(), {}
    cols = head = None
    sno_x = 45
    for page in pdf.pages:
        words = page.extract_words(keep_blank_chars=False)
        cols = _cols(words) or cols
        if cols is None:
            page.close()
            continue
        lo_x, hi_x = cols
        sno = [w["x0"] for w in words if w["text"] in SNO]
        neet = [w["x0"] for w in words if w["text"] == "RANK"]  # 2023 MQ phase I/II headers print no S.No
        sno_x = min(sno) + 25 if sno else min(neet) - 20 if neet else sno_x
        lines: dict[float, list] = {}
        cur = None
        for w in sorted(words, key=lambda w: w["top"]):  # words within 2pt of each other share a line
            if cur is None or w["top"] - cur > 2:
                cur = w["top"]
            lines.setdefault(cur, []).append(w)
        # anchors: S.No (under the S.No. heading) followed on the same line by the NEET rank, roll number and score
        anchors = []
        for _top, ws in sorted(lines.items()):
            ws.sort(key=lambda w: w["x0"])
            if len(ws) >= 4 and ws[0]["x0"] < sno_x and ws[0]["text"].isdigit() \
                    and all(re.fullmatch(r"-?\d+", w["text"]) for w in ws[1:4]):
                nums = [w["text"] for w in ws[1:4]]
                roll = [n for n in nums if len(n) >= 8]
                if len(roll) != 1:
                    continue
                rest = [n for n in nums if n is not roll[0]]  # rank first, then score, in both layouts
                anchors.append((ws[0]["top"], int(rest[0]), rest[1]))
        # college headings: the line of words just above a "S.No." header line
        heads = []
        for top, ws in sorted(lines.items()):
            if any(w["text"] in SNO for w in ws):
                above = [t for t in lines if top - 30 < t < top - 4]
                if above:
                    text = " ".join(w["text"] for w in sorted(lines[max(above)], key=lambda w: w["x0"]))
                    if not text.startswith(("Note", "NOTE", "Classes", "the provisional")):
                        heads.append((top, text))
        for i, (top, rank, score) in enumerate(anchors):
            head = next((h for t, h in reversed(heads) if t < top), head)
            lo = (anchors[i - 1][0] + top) / 2 if i else top - 24
            hi = (anchors[i + 1][0] + top) / 2 if i + 1 < len(anchors) else top + 24
            band = sorted((w for w in words if lo <= w["top"] < hi), key=lambda w: (round(w["top"]), w["x0"]))
            m = None
            for x in lo_x:
                cand = [w for w in band if x <= w["x0"] < hi_x]
                # the column starts at the college code (the word before "- MBBS|BDS"); words left of it on
                # wrapped lines belong to the local-area column
                for k, w in enumerate(cand[:-2]):
                    if re.fullmatch(r"[A-Z0-9&]{2,8}", w["text"]) and cand[k + 1]["text"] == "-" \
                            and cand[k + 2]["text"] in ("MBBS", "BDS"):
                        cand = [v for v in cand if v["x0"] >= w["x0"] - 2]
                        break
                allot = " ".join(w["text"] for w in cand)
                allot = re.sub(r"\s*-\s*-\s*-\s*", " --- ", allot)
                allot = re.sub(r"(?<=\w)-{2}(?=\d)", " --- ", allot)
                allot = re.sub(r"(?<!-)\s*-\s*(?!-)", " - ", allot)
                allot = re.sub(r" - ([A-Z]+(?: [A-Z]+)?) --- ", lambda g: " - " + g.group(1).replace(" ", " - ") + " --- ",
                               allot)
                allot = re.sub(r" - Phase - [IVX\d]+(?= - )", "", allot.replace("Allotment Details", ""))  # wrapped tag
                m = ALLOT.search(allot)
                if m:
                    m = m.group(1), m.group(2), m.group(3).replace(" ", "")
                    break
                m = ALLOT_2024.search(allot)
                if m:
                    m = m.group(1), m.group(2), m.group(4).replace("_", "-")
                    break
                m = ALLOT_MQ_2023.search(allot)
                if m:
                    m = m.group(1), "MBBS", m.group(2) or m.group(3).replace("_", "-")
                    break
                m = ALLOT_2023.search(re.sub(r"\b(BC|SC) - (?=[A-E1-3]_)", r"\1_", allot))  # BC-B_G
                if m:
                    if m.group(4) != "L":
                        area = m.group(4)
                    else:  # the seat's local area if printed in the allotment, else the candidate's own
                        area = m.group(3) or next((w["text"] for w in band if x - 60 <= w["x0"] < x
                                                   and re.fullmatch(r"AU|SVU|OU|NL", w["text"])), "NOAREA")
                    m = m.group(1), m.group(2) or "MBBS", "-".join(
                        [area, m.group(5).replace("_", "-")] + re.findall(r"PH|MRC", m.group(6)))
                    break
            ph = next((PHASE.match(w["text"]) for w in band if w["x0"] >= hi_x and PHASE.match(w["text"])), None)
            phase = (ph.group(1) or "99") if ph else None  # 99: a stray-round tag
            if not m:
                stats["unparsed_allotment"] += 1
                continue
            headings.setdefault(m[0], Counter())[head] += 1
            rows.append({"college": m[0], "course": m[1], "rank": rank,
                         "score": int(score) if re.fullmatch(r"-?\d+", score) else None,
                         "seat": m[2], "phase": int(phase) if phase else None})
            stats["rows"] += 1
        page.close()
    return rows, stats, headings


def main() -> None:
    src, out = sys.argv[1], sys.argv[2]
    with pdfplumber.open(src) as pdf:
        rows, stats, headings = parse(pdf)
    with open(out, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")
    with open(out[:-6] + ".colleges.json", "w", encoding="utf-8") as fh:  # code -> {printed heading: rows}
        json.dump(headings, fh, indent=1, sort_keys=True)
    print(src.rsplit("/", 1)[-1], dict(stats), "codes", len(headings))


if __name__ == "__main__":
    main()
