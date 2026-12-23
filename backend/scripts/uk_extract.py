"""Extract anonymous (allotted college, quota, category, NEET all-India rank) rows from an HNB Uttarakhand Medical
Education University NEET-UG state counselling allotment list PDF.

The lists are tables with one block per candidate: the first row carries the candidate's details (name, roll
number, NEET AIR, categories) and the quota / category / college allotted in the round; the following rows only
list the candidate's other choices. A round list prints only the candidates who took part in it, so the lists
are read in round order and every candidate's latest allotment is followed by roll number in memory; after each
round the holdings are written as anonymous rows (round, college, quota, category, rank). Names and roll numbers
are never written.

Usage: python -I uk_extract.py <out.jsonl> R1=<list.pdf> R2=<list.pdf> R3=<list.pdf> STRAY=<list.pdf>...
"""
import json
import re
import sys
from collections import Counter

import pdfplumber


def _cell(c) -> str:
    return re.sub(r"\s+", " ", c or "").strip()


def _columns(row, partial: dict | None) -> dict | None:
    """Column indices from a header row; a header may take two rows (2024: the allotted quota / category /
    college sit under a "Round Allotment details" heading), so the first row's part is carried in ``partial``.
    The round's allotment is the last allotted-quota / -category / -college column (earlier ones are the
    previous round's)."""
    cells = [re.sub(r"\s+", "", c or "").lower() for c in row]
    col = {}
    for i, c in enumerate(cells):
        if (c.endswith("air") or c == "neetrank") and "air" not in col:
            col["air"] = i
        elif c.endswith("rollno") or c.endswith("rollnumber"):
            col.setdefault("roll", i)
        elif c.startswith("allotted") or c.startswith("alloted"):
            for key in ("quota", "category", "college"):
                if key in c:
                    col[key] = i
    if "air" in col and "roll" in col:
        partial = col
    elif partial is not None and {"quota", "category", "college"} <= set(col):
        partial = {**col, **partial}  # a complete first header row wins over the sub-header
    else:
        return None
    return partial


def _runs(rows: list) -> list:
    """Split a table's candidate rows (air, roll, [quota, category, college]) into runs of consecutive rows with
    text in the allotted columns. A wrapped allotted cell is printed vertically centred on its candidate's block,
    so its text can start in the rows above the candidate's own row (2024): a run with one rank row is that
    candidate's cell."""
    runs, cur = [], []
    for row in rows:
        if any(row[2]):
            cur.append(row)
        else:
            if cur:
                runs.append(cur)
            cur = []
            if row[0] is not None:
                runs.append([row])  # a candidate row with nothing allotted
    if cur:
        runs.append(cur)
    return runs


def allotments(src: str, stats: Counter):
    """(roll number, row) for every candidate of the list with an all-India rank and an allotted college."""
    col = None
    with pdfplumber.open(src) as pdf:
        for page in pdf.pages:
            for t in page.extract_tables():
                rows = []
                for r in t:
                    new = _columns(r, col)
                    if new:
                        col = new
                        continue
                    if col is None or not {"quota", "category", "college"} <= set(col) \
                            or len(r) <= max(col.values()):
                        continue
                    air = _cell(r[col["air"]])
                    air = int(air) if re.fullmatch(r"\d+", air) else None
                    if air is None and _cell(r[col["roll"]]):
                        continue
                    rows.append((air, _cell(r[col["roll"]]), [_cell(r[col[k]]) for k in ("quota", "category",
                                                                                         "college")]))
                for run in _runs(rows):
                    ranked = [x for x in run if x[0] is not None]
                    if not ranked:
                        continue
                    if len(ranked) == 1:
                        parts = [[x[2][k] for x in run if x[2][k]] for k in range(3)]
                    elif len(ranked) == len(run):  # neighbouring candidates, each cell on its own row
                        parts = None
                    else:
                        stats["ambiguous_wrap"] += len(ranked)
                        continue
                    for x in ranked:
                        quota, category, college = parts or [[v] if v else [] for v in x[2]]
                        college = " ".join(college)
                        if not college or college.upper() in ("NA", "-", "NOT ALLOTTED"):
                            stats["not_allotted"] += 1
                            continue
                        stats["allotted"] += 1
                        yield x[1], {"college": college, "quota": " ".join(quota), "category": "".join(category),
                                     "rank": x[0]}
            page.close()


def main(out: str, *rounds: str) -> int:
    stats, holding = Counter(), {}
    with open(out, "w", encoding="utf-8") as fh:
        for k, arg in enumerate(rounds):
            name, src = arg.split("=", 1)
            for roll, row in allotments(src, stats):
                holding[roll] = row
            if k + 1 == len(rounds) or rounds[k + 1].split("=", 1)[0] != name:
                for row in holding.values():  # holdings after the round, without roll numbers
                    fh.write(json.dumps({"round": name, **row}, ensure_ascii=False) + "\n")
                stats[f"{name}_holdings"] = len(holding)
    print(out.rsplit("/", 1)[-1], dict(stats))
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:]))
