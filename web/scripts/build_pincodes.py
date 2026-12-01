"""Rebuild app/pincodes.csv.gz from the All India Pincode Directory CSV pages (data.gov.in).

Usage: python3 scripts/build_pincodes.py page_*.csv app/pincodes.csv.gz
"""
import csv, gzip, sys, re
from collections import Counter, defaultdict
src, out = sys.argv[1:-1], sys.argv[-1]
seen = defaultdict(Counter); rows = 0
for p in src:
    with open(p, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            rows += 1
            pin = (r.get("pincode") or "").strip()
            if not re.fullmatch(r"[1-9]\d{5}", pin):
                continue
            dist = (r.get("district") or "").strip().title()
            state = (r.get("statename") or "").strip().title().replace(" And ", " & ")
            seen[pin][(dist, state)] += 1
with gzip.open(out, "wt", encoding="utf-8", newline="") as f:
    w = csv.writer(f)
    w.writerow(["pincode", "district", "state"])
    for pin in sorted(seen):
        d, s = seen[pin].most_common(1)[0][0]
        w.writerow([pin, d, s])
print(f"{rows} rows -> {len(seen)} pincodes -> {out}")
