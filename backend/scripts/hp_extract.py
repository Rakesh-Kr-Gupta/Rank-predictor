"""Extract anonymous seat holdings (round, institute, course, NEET all-India rank, quota, category) from the Atal
Medical & Research University (Himachal Pradesh) MBBS/BDS seat-allocation lists of one counselling year.

Each allocation list prints only the allotments of its round, keyed by the candidate's application number; most
lists print no all-India rank, which the year's merit lists give for every application number. So the lists are
read in round order and the holding of every candidate is followed in memory (a later allotment replaces an
earlier one): after each round the holdings are written as one anonymous row each. Application numbers, merit
numbers and names are used only in memory and never written.

Usage: python -I hp_extract.py <out.jsonl> --merit <merit.pdf>... --round <R1|R2|R3|STRAY>=<allotment.pdf>...
(rounds in counselling order; a round may be given more than once, e.g. several stray lists)
"""
import json
import re
import sys
from collections import Counter

import pdfplumber

APP = re.compile(r"\d{8,12}")
ROUND_ORDER = ["R1", "R2", "R3", "STRAY"]


def _cell(c) -> str:
    return re.sub(r"\s+", " ", c or "").strip()


def _columns(rows) -> dict | None:
    """Column indices by role from a header row of a table."""
    for r in rows[:8]:
        cells = [re.sub(r"\s+", "", c or "").lower() for c in r]  # headers wrap inside words ("Admissio n")
        app = [i for i, c in enumerate(cells) if c.startswith("application")]
        if not app:
            continue
        col = {"app": app[0]}
        for i, c in enumerate(cells):
            if "institute" in c or c == "seatallocation" or "college" in c and "name" in c:
                col.setdefault("inst", i)
            elif c in ("degree", "course"):
                col.setdefault("course", i)
            elif "allindia" in c or c in ("air", "neetrank", "rank"):
                col.setdefault("air", i)
        # the allotted seat's quota and category; some lists also print the applied quota / category
        quota = [i for i, c in enumerate(cells) if "quota" in c or "admissiontype" in c]
        cat = [i for i, c in enumerate(cells) if "category" in c or "reservation" in c or c == "allottedseat"]
        for key, idx in (("quota", quota), ("cat", cat)):
            best = [i for i in idx if "allot" in cells[i] or "admission" in cells[i]] or \
                [i for i in idx if "appl" not in cells[i]]
            if best:
                col[key] = best[0]
        return col
    return None


def tables(path):
    """(columns, data row) for every table row of the PDF that carries an application number."""
    col = None
    with pdfplumber.open(path) as pdf:
        for page in pdf.pages:
            for t in page.extract_tables():
                col = _columns(t) or col
                if col is None:
                    continue
                for r in t:
                    if len(r) > col["app"] and APP.fullmatch(_cell(r[col["app"]])):
                        yield col, r
            page.close()


def main(argv) -> int:
    out, args = argv[0], argv[1:]
    merit, rounds, mode = {}, [], None
    for a in args:
        if a in ("--merit", "--round"):
            mode = a
        elif mode == "--merit":
            for col, r in tables(a):
                if "air" in col and re.fullmatch(r"\d+", _cell(r[col["air"]])):
                    merit[_cell(r[col["app"]])] = int(_cell(r[col["air"]]))
        else:
            name, path = a.split("=", 1)
            rounds.append((name, path))
    stats, holding = Counter(), {}
    with open(out, "w", encoding="utf-8") as fh:
        for k, (name, path) in enumerate(rounds):
            for col, r in tables(path):
                app = _cell(r[col["app"]])
                air = _cell(r[col["air"]]) if "air" in col else ""
                rank = int(air) if re.fullmatch(r"\d+", air) else merit.get(app)
                if rank is None:
                    stats["no_rank"] += 1
                    continue
                inst = _cell(r[col["inst"]]) if "inst" in col else ""
                if not inst:
                    stats["no_institute"] += 1
                    continue
                course = _cell(r[col["course"]]) if "course" in col else ""
                holding[app] = {"college": inst, "course": course, "rank": rank,
                                "quota": _cell(r[col["quota"]]) if "quota" in col else "",
                                "category": _cell(r[col["cat"]]) if "cat" in col else ""}
                stats[f"{name}_rows"] += 1
            last = k + 1 == len(rounds) or rounds[k + 1][0] != name
            if last:  # holdings after the round, without application numbers
                for h in holding.values():
                    fh.write(json.dumps({"round": name, **h}, ensure_ascii=False) + "\n")
                stats[f"{name}_holdings"] = len(holding)
    print(out.rsplit("/", 1)[-1], "merit", len(merit), dict(stats))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
