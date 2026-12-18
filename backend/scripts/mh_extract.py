"""Extract seat rows from Maharashtra State CET Cell NEET-UG selection lists.

The lists are fixed-width text. Column positions are read from each page's
header line ("Sr. AIR ... G Cat. ... Quota Code College"), so every row is
split by x position, not by guessing where a name ends. Only these columns
are kept: serial number, All India Rank, gender, candidate category, the
allotted quota (seat type), the college code/name and the printed status
suffix ("Ret." / "Auto Ret." retained seat, "No Pref" / "No Change"; long names can cut
it to "(No"). Roll numbers, form numbers and names are never read out.

Usage: python -I scripts/mh_extract.py <list.pdf> <out.jsonl>
"""

from __future__ import annotations

import json
import re
import sys

import pdfplumber

ROW = re.compile(r"^\d+$")
COLLEGE = re.compile(r"^(\d{4,5}):(.*?)\s*(\((?:Auto Ret\.|Ret\.|No Pref|No Change|No)\)?)?$")


def _lines(page):
    rows: dict[int, list] = {}
    for w in page.extract_words(use_text_flow=False):
        rows.setdefault(round(w["top"]), []).append(w)
    out = []
    for top in sorted(rows):
        # merge lines whose tops differ by <=1pt (pdfplumber jitter)
        if out and top - out[-1][0] <= 1:
            out[-1][1].extend(rows[top])
        else:
            out.append([top, list(rows[top])])
    return [sorted(ws, key=lambda w: w["x0"]) for _, ws in out]


def _header(lines):
    """Return x boundaries from the header, or None."""
    for i, ws in enumerate(lines):
        texts = [w["text"] for w in ws]
        if "AIR" in texts and "G" in texts and any(t.startswith("Cat") for t in texts):
            x = {w["text"]: w["x0"] for w in ws}
            cat = next(w["x0"] for w in ws if w["text"].startswith("Cat"))
            nxt = lines[i + 1] if i + 1 < len(lines) else []
            quota = next((w["x0"] for w in nxt if w["text"] == "Quota"), None)
            code = next((w["x0"] for w in nxt if w["text"] == "Code"), None)
            if quota is None or code is None:
                return None
            return {
                "air": x["AIR"],
                "g": x["G"],
                "cat": cat,
                "quota": quota,
                "code": code,
            }
    return None


def extract(path: str):
    hdr = None
    with pdfplumber.open(path) as pdf:
        for pno, page in enumerate(pdf.pages, 1):
            lines = _lines(page)
            hdr = _header(lines) or hdr
            if hdr is None:
                page.close()
                continue
            for ws in lines:
                if not ws or not ROW.match(ws[0]["text"]) or ws[0]["x0"] > hdr["air"]:
                    continue
                cols = {"air": [], "g": [], "cat": [], "quota": [], "college": []}
                for w in ws[1:]:
                    x = w["x0"]
                    if x < hdr["air"] + 40 and not cols["air"] and w["text"].isdigit():
                        cols["air"].append(w["text"])
                    elif hdr["g"] - 3 <= x < hdr["cat"] - 3:
                        cols["g"].append(w["text"])
                    elif hdr["cat"] - 3 <= x < hdr["quota"] - 3:
                        cols["cat"].append(w["text"])
                    elif hdr["quota"] - 3 <= x < hdr["code"] - 3:
                        cols["quota"].append(w["text"])
                    elif x >= hdr["code"] - 3:
                        cols["college"].append(w["text"])
                college = " ".join(cols["college"])
                m = COLLEGE.match(college)
                if not m:  # a long seat type ("AIQ Converted NRI to ...") runs into the code column
                    spill = cols["quota"] + cols["college"]
                    at = next((i for i, t in enumerate(spill) if re.match(r"^\d{4,5}:", t)), None)
                    if at is not None:
                        cols["quota"], college = spill[:at], " ".join(spill[at:])
                        m = COLLEGE.match(college)
                if not cols["air"] or not m:
                    continue
                yield {
                    "page": pno,
                    "sno": int(ws[0]["text"]),
                    "air": int(cols["air"][0]),
                    "gender": " ".join(cols["g"]),
                    "cat": " ".join(cols["cat"]),
                    "quota": " ".join(cols["quota"]),
                    "code": m.group(1),
                    "college": m.group(2).strip(),
                    "status": (m.group(3) or "").strip("() "),
                }
            page.close()


def main() -> None:
    src, out = sys.argv[1], sys.argv[2]
    n = 0
    with open(out, "w") as fh:
        for rec in extract(src):
            fh.write(json.dumps(rec) + "\n")
            n += 1
    print(f"{src}: {n} rows", file=sys.stderr)


if __name__ == "__main__":
    main()
