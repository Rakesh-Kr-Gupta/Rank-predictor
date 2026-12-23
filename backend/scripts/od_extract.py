"""Extract anonymous seat-allotment rows from OJEE (Odisha) MBBS/BDS lists.

Usage: python -I od_extract.py <layout> <allotment.pdf> <out.jsonl> [merit.json]

layout:
  line    - one candidate per text line (2023-2025 rounds, 2026 R1, 2026 stray)
  r2_2026 - 2026 round-2 list (round-1 and round-2 seat columns side by side)
  r3_2026 - 2026 round-3 list (round-1/2/3 seat columns side by side)

Only state rank, NEET AIR, candidate category, institute, course, quota and
allotted category are written.  Application numbers and names are dropped.
2023-2025 allotment lists print the OJEE state rank only; the matching state
merit list (merit.json: {state_rank: [neet_air, category]}, built from the
OJEE state merit list PDF) supplies the NEET AIR.
"""

from __future__ import annotations

import collections
import json
import re
import sys

import pdfplumber

APPL = re.compile(r"^\d{12}$")
NUM = re.compile(r"^\d+(?:\.\d+)?$")
SEAT = re.compile(r"^(OP|SC|ST|EW|EB)(NO|GC|PH|EX)$")
CANDS = {"GN", "SC", "ST", "EW", "EB"}
STOP = CANDS | {"GC", "PC", "EX", "Yes", "-", "HS", "SGS", "NRI", "NR", "NA", "SG"}
COURSES = ("MBBS", "BDS")


def _quota(tokens: list[str]) -> str:
    if "SGS" in tokens or "SG" in tokens:
        return "SGS"
    if "NRI" in tokens or "NR" in tokens:
        return "NRI"
    return "HS"


def parse_line(pdf) -> tuple[list[dict], int]:
    rows, skipped = [], 0
    for page in pdf.pages:
        for ln in (page.extract_text() or "").split("\n"):
            w = ln.split()
            ai = next((i for i, x in enumerate(w[:3]) if APPL.match(x)), None)
            if ai is None:
                continue
            cs = [i for i, x in enumerate(w) if x in COURSES]
            nums = [i for i in range(ai + 1, len(w)) if NUM.match(w[i])]
            if not cs or not nums:
                skipped += 1
                continue
            c = cs[-1]
            j = c - 1
            while j >= 0 and not SEAT.match(w[j]) and w[j] not in STOP and not NUM.match(w[j]):
                j -= 1
            inst = " ".join(w[j + 1:c])
            seat_i = next((i for i in range(c + 1, len(w)) if SEAT.match(w[i])), None)
            if seat_i is None:  # 2026 stray list: quota/category come before institute
                seat_i = next((i for i in range(nums[0], c) if SEAT.match(w[i])), None)
                qtok = w[nums[0]:seat_i] if seat_i else []
            else:
                qtok = w[c + 1:seat_i]
            if not inst or seat_i is None:
                skipped += 1
                continue
            # 2026 lists print NEET AIR then state rank; older lists state rank only.
            two = len(nums) >= 2 and nums[1] == nums[0] + 1
            cand = next((x for x in w[nums[0] + 1:c] if x in CANDS), None)
            rows.append({
                "air": int(w[nums[0]]) if two else None,
                "state_rank": w[nums[1]] if two else w[nums[0]],
                "cand_cat": cand, "institute": inst, "course": w[c],
                "quota": _quota(qtok), "seat": w[seat_i],
            })
        page.close()
    return rows, skipped


# x0 column bands (PDF points) for the multi-round 2026 lists, taken from the
# page headers; every page of each file has the same width and header layout.
COLS = {
    "r2_2026": {
        "air": (70, 108), "sr": (108, 140), "cand": (140, 175),
        "rounds": [
            {"inst": (218, 365), "course": (365, 398), "quota": (398, 432), "seat": (432, 475)},
            {"inst": (475, 622), "course": (622, 652), "quota": (652, 688), "seat": (688, 730)},
        ],
        "status": (730, 2000),
    },
    "r3_2026": {
        "air": (60, 105), "sr": (105, 140), "cand": None,
        "rounds": [
            {"quota": (140, 165), "seat": (165, 198), "inst": (198, 328), "course": (328, 357)},
            {"quota": (430, 455), "seat": (455, 488), "inst": (488, 618), "course": (618, 648)},
            {"quota": (725, 752), "seat": (752, 784), "inst": (784, 912), "course": (912, 940)},
        ],
        "status": (940, 2000),
    },
}


def parse_cols(pdf, layout: str) -> tuple[list[dict], int]:
    spec = COLS[layout]
    rows, skipped = [], 0
    for page in pdf.pages:
        words = page.extract_words()
        anchors = sorted((w for w in words if APPL.match(w["text"]) and w["x0"] < 40), key=lambda w: w["top"])
        for k, an in enumerate(anchors):
            lo = (anchors[k - 1]["top"] + an["top"]) / 2 if k else an["top"] - 12
            hi = (an["top"] + anchors[k + 1]["top"]) / 2 if k + 1 < len(anchors) else an["top"] + 12
            band = sorted((w for w in words if lo <= w["top"] < hi), key=lambda w: (round(w["top"]), w["x0"]))

            def grab(rng, same_line=False, band=band, an=an):
                if rng is None:
                    return ""
                return " ".join(w["text"] for w in band if rng[0] <= w["x0"] < rng[1]
                                and (not same_line or abs(w["top"] - an["top"]) < 3))

            air, sr = grab(spec["air"], True), grab(spec["sr"], True)
            seat = None
            for rd in reversed(spec["rounds"]):  # latest round that shows a seat
                s = grab(rd["seat"], True)
                if SEAT.match(s):
                    seat = {f: grab(rd[f], f != "inst") for f in rd}
                    break
            status = grab(spec["status"])
            if not (NUM.match(air) and NUM.match(sr)) or seat is None or seat["course"] not in COURSES:
                skipped += 1
                continue
            if "Withdraw" in status or "WITHDRAW" in status.upper():
                skipped += 1
                continue
            rows.append({
                "air": int(air), "state_rank": sr,
                "cand_cat": grab(spec["cand"], True) or None,
                "institute": seat["inst"], "course": seat["course"],
                "quota": _quota(seat["quota"].split()), "seat": seat["seat"],
            })
        page.close()
    return rows, skipped


def main() -> None:
    layout, src, out = sys.argv[1:4]
    merit = json.load(open(sys.argv[4])) if len(sys.argv) > 4 else None
    with pdfplumber.open(src) as pdf:
        rows, skipped = parse_line(pdf) if layout == "line" else parse_cols(pdf, layout)
    stats = collections.Counter(rows=len(rows), skipped=skipped)
    for r in rows:
        if r["air"] is None and merit is not None:
            hit = merit.get(r["state_rank"])
            if hit is None:
                stats["no_merit_match"] += 1
                continue
            r["air"] = hit[0]
            if r["cand_cat"] and r["cand_cat"] != hit[1]:
                stats["category_mismatch"] += 1
        elif merit is not None:
            hit = merit.get(r["state_rank"])
            if hit and hit[0] != r["air"]:
                stats["air_mismatch"] += 1
    with open(out, "w") as fh:
        for r in rows:
            if r["air"] is not None:
                fh.write(json.dumps(r) + "\n")
                stats["written"] += 1
    print(src.rsplit("/", 1)[-1], dict(stats))


if __name__ == "__main__":
    main()
