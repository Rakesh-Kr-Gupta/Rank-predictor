"""Extract per-allotment rows from MCC UG allotment result PDFs (all years 2019-2026 layouts).

    python scripts/mcc_extract.py <result.pdf> <out.jsonl>    # then: official_data.py mcc --src <dir>

Output JSONL per PDF: {"rank": "...", "quota": "...", "institute": "...", "course": "...", "alloted_cat": "...",
"cand_cat": "...", "remarks": "...", "page": n}. Roll numbers are never written.
Layouts handled (located by header text, never by position):
  single-round: SNo [RollNo] Rank Quota Institute Course AllotedCategory CandidateCategory Remarks
  multi-round : Rank + one block per earlier round + the current-round block (last 'Allotted Quota' ... 'Remarks').
                Only the current-round block carries the allotted category, so only rows allotted in this round are kept.
"""
import json
import re
import sys
from multiprocessing import Pool

import pdfplumber


def norm(c):
    return re.sub(r"[^a-z]", "", (c or "").lower())


def cell(c):
    return re.sub(r"\s+", " ", (c or "").replace("\n", " ")).strip()


def find_layout(hdr):
    h = [norm(c) for c in hdr]
    if "rank" not in h or "allottedquota" not in h:
        return None
    q_last = max(i for i, x in enumerate(h) if x == "allottedquota")
    def after(name, start):
        for i in range(start, len(h)):
            if h[i] == name or h[i].startswith(name):
                return i
        return None
    lay = {"rank": h.index("rank"), "quota": q_last,
           "institute": after("allottedinstitut", q_last), "course": after("course", q_last),
           "alloted_cat": after("allotedcategory", q_last) or after("allottedcategory", q_last),
           "cand_cat": after("candidat", q_last), "ncol": len(h)}
    rem = [i for i, x in enumerate(h) if x == "remarks" and i > q_last]
    lay["remarks"] = rem[-1] if rem else None
    if None in (lay["institute"], lay["course"], lay["alloted_cat"]):
        return None
    # A header cell that spans two columns leaves an empty header column; on later pages pdfplumber often drops that
    # column from the data rows. Build the same layout with the empty header columns removed for those rows.
    empty = [i for i, x in enumerate(h) if x == ""]
    if empty:
        keys = ("rank", "quota", "institute", "course", "alloted_cat", "cand_cat", "remarks")
        alt = {k: (None if lay[k] is None else lay[k] - sum(1 for e in empty if e < lay[k])) for k in keys}
        alt["ncol"] = len(h) - len(empty)
        lay["alt"] = alt
    return lay


def work(args):
    path, start, end, lay = args
    out, skipped = [], 0
    with pdfplumber.open(path) as pdf:
        for pno in range(start, end):
            for t in pdf.pages[pno].extract_tables():
                for r in t:
                    found = find_layout(r)
                    if found:
                        lay = found
                        continue
                    use = lay
                    if lay is not None and len(r) != lay["ncol"] and lay.get("alt") and len(r) == lay["alt"]["ncol"]:
                        use = lay["alt"]
                    if use is None or len(r) != use["ncol"]:
                        if lay is not None and r and any(r):
                            skipped += 1
                        continue
                    rank = cell(r[use["rank"]])
                    if not re.match(r"^\d", rank):
                        continue
                    q = cell(r[use["quota"]])
                    if q in ("", "-"):
                        continue
                    out.append({"rank": rank, "quota": q, "institute": cell(r[use["institute"]]), "course": cell(r[use["course"]]),
                                "alloted_cat": cell(r[use["alloted_cat"]]),
                                "cand_cat": cell(r[use["cand_cat"]]) if use["cand_cat"] is not None else "",
                                "remarks": cell(r[use["remarks"]]) if use["remarks"] is not None else "", "page": pno + 1})
    return start, out, skipped, lay


def header_for(path):
    with pdfplumber.open(path) as pdf:
        for pno in range(min(len(pdf.pages), 8)):
            for t in pdf.pages[pno].extract_tables():
                for r in t:
                    found = find_layout(r)
                    if found:
                        return found, len(pdf.pages)
        return None, len(pdf.pages)


def main(path, outp, procs=4, chunk=40):
    lay0, n = header_for(path)
    if lay0 is None:
        sys.exit(f"no header found in {path}")
    jobs = [(path, s, min(s + chunk, n), lay0) for s in range(0, n, chunk)]
    rows, skipped = [], 0
    with Pool(procs) as pool:
        for _start, out, sk, _lay in sorted(pool.map(work, jobs), key=lambda x: x[0]):
            rows.extend(out)
            skipped += sk
    with open(outp, "w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(json.dumps({"file": path, "pages": n, "rows": len(rows), "skipped_shape": skipped, "ncol": lay0["ncol"]}))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
