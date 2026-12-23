"""Extract seat rows from Gujarat ACPUGMEC NEET-UG merit-wise allotment lists.

Each data line reads: SR, [F], name, merit no, category, [category merit], NEET score, admitted category, college
code-quota (e.g. "AMED-GQ"), All India Rank, user id (NRI seats print an NRI merit number there), admission round.
The admitted category and the college code are sometimes printed without a space between them ("EWPHSMED-GQ"). Long names wrap onto a second line that has no
serial number; such lines are skipped. The line is matched from the right, so the name never has to be split out.
Only these columns are kept: serial number, All India Rank, admitted (seat) category, college code, seat quota
(GQ / MQ / NQ / AQ) and the round the seat was first allotted in. Names, merit numbers and user ids are never written.

Usage: python -I scripts/gj_extract.py <list.pdf> <out.jsonl>
Prints the count of numbered lines that did not match, so a layout change is noticed.
"""

from __future__ import annotations

import json
import re
import sys

import pdfplumber

CATS = "OPPH|SCPH|STPH|SEPH|EWPH|NRI|OP|SC|ST|SE|EW|MQ"
ROW = re.compile(
    rf"^(?P<sr>\d+) .* (?P<score>-?\d{{1,3}}) (?P<cat>{CATS}) ?(?P<code>[A-Z0-9]+)-(?P<quota>[A-Z]{{2}}) "
    r"(?P<air>\d+) (?:NRI-[\d.]+ )?(?:\d+ )?(?P<rnd>\d{1,2})$"
)
NUMBERED = re.compile(r"^\d+ ")
SEAT = re.compile(r"\b[A-Z0-9]+-[A-Z]{2}\b")


def extract(path: str, out: str) -> dict:
    n = bad = 0
    samples = []
    with pdfplumber.open(path) as pdf, open(out, "w", encoding="utf-8") as fh:
        for page in pdf.pages:
            for ln in (page.extract_text() or "").split("\n"):
                ln = ln.strip()
                m = ROW.match(ln)
                if m:
                    fh.write(json.dumps({"sr": int(m["sr"]), "air": int(m["air"]), "cat": m["cat"],
                                         "code": m["code"], "quota": m["quota"], "adm_round": int(m["rnd"])}) + "\n")
                    n += 1
                elif NUMBERED.match(ln) and SEAT.search(ln):
                    bad += 1
                    if len(samples) < 5:
                        # keep only the right-hand fields, never the name
                        samples.append(" ".join(ln.split()[-6:]))
            page.close()
    return {"rows": n, "unmatched": bad, "unmatched_tail": samples}


if __name__ == "__main__":
    print(json.dumps(extract(sys.argv[1], sys.argv[2])))
