#!/usr/bin/env python3
"""Count my labels of the guard's 5 wrong absence claims (lab label-count-2026-11-29-r3.log :15 :18): what the
reply after the block did. Labels file: evidence/labels/guard-wrong-claims-after-block-2026-12-13.tsv. $0, no model."""
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import b31_run as b  # noqa: E402

F = Path(__file__).resolve().parents[2] / "evidence" / "labels" / "guard-wrong-claims-after-block-2026-12-13.tsv"
rows = list(csv.DictReader(open(F, encoding="utf-8"), delimiter="\t"))
n = len(rows)
ids = lambda *ls: [r["id"] for r in rows if r["label"] in ls]


def w(k):
    lo, hi = b.wilson(k, n)
    return f"{k} of {n} (Wilson 95% {lo * 100:.0f}%-{hi * 100:.0f}%)"


print("SOURCE wrong set = lab label-count-2026-11-29-r3.log :15 5 of 35 absence claims, :18 5 of 17 checked claims (b30 b31 b34 b45 b46)")
print("IDS", " ".join(r["id"] for r in rows), "| my labels 2026-12-13")
for name, ls in (("FIXED", ("fixed",)), ("WENT TO UNKNOWN", ("went to unknown",)), ("NOT FIXED", ("not fixed",)),
                 ("NO LONGER STATES THE WRONG CLAIM (fixed or went to unknown)", ("fixed", "went to unknown"))):
    print(name, w(len(ids(*ls))), "|", " ".join(ids(*ls)))
k = len(ids("fixed", "went to unknown", "not fixed"))
print("CHECK rows", n, "| labelled", k, "|", "ok" if n == 5 == k else "MISMATCH (expected 5 of 5)")
sys.exit(0 if n == 5 == k else 1)
