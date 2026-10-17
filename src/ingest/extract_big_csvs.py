#!/usr/bin/env python
"""One-shot stream-extractors for the two huge partial downloads.

Streams `subway_od.csv` (1.3 GB, Jan 2026) and `mta_schedules_2026.csv`
(8.4 GB, 2026 service dates, file is sorted by date) WITHOUT loading them
whole into memory. Tolerates a Socrata JSON error blob appended at EOF.

Outputs (data/processed/):
  od_targets_jan2026.csv        all OD rows where origin OR destination is one
                                of the 3 target complexes (8 St-NYU,
                                W 4 St, 14 St-Union Sq)
  od_meta_jan2026.json          year/month histogram + complex id/name map +
                                row counts for the OD file
  sched_targets_2026.csv        schedule rows calling the 3 target stations
                                (all lines, all dates in the partial file)
  sched_N_2026.csv              EVERY stop of every N-line trip (full stop
                                sequences pre- and post the May 17 change)
  sched_meta_2026.json          date span, line counts, row counts

Usage:
  ./.venv/bin/python src/ingest/extract_big_csvs.py
"""
from __future__ import annotations

import csv
import json
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "processed"
OUT.mkdir(parents=True, exist_ok=True)

TARGET_STOP_IDS = {"R20", "R21", "A32", "D20", "635", "L03"}
TARGET_NAME_PREFIXES = ("8 St-NYU", "W 4 St", "14 St-Union Sq")

OD_COLS = 16  # Year..Estimated Average Ridership + Origin Point + Destination Point
SCHED_COLS = 23


def _open(path: Path):
    return open(path, newline="", encoding="utf-8", errors="replace")


def scan_od() -> None:
    src = RAW / "subway_od.csv"
    t0 = time.time()
    ym = Counter()
    first_stamp = last_stamp = None
    complex_map: dict[str, str] = {}
    target_rows: list[list[str]] = []
    n = skipped = 0

    with _open(src) as f:
        r = csv.reader(f)
        header = next(r)
        assert len(header) == OD_COLS, f"OD header changed: {header}"
        for row in r:
            n += 1
            if len(row) != OD_COLS:
                skipped += 1
                continue
            if first_stamp is None:
                first_stamp = row[4]
            last_stamp = row[4]
            ym[(row[0], row[1])] += 1
            on_id, on_name, dn_id, dn_name = row[5], row[6], row[9], row[10]
            if on_id not in complex_map:
                complex_map[on_id] = on_name
            if dn_id not in complex_map:
                complex_map[dn_id] = dn_name
            if (on_name.startswith(TARGET_NAME_PREFIXES)
                    or dn_name.startswith(TARGET_NAME_PREFIXES)):
                target_rows.append(row)
            if n % 1_000_000 == 0:
                print(f"  OD: {n/1e6:.0f}M rows, {skipped} skipped, "
                      f"{time.time()-t0:.0f}s", flush=True)

    # which complex IDs correspond to our 3 targets
    for cid, cname in complex_map.items():
        if cname.startswith(TARGET_NAME_PREFIXES):
            print(f"  OD complex: {cid} = {cname!r}", flush=True)

    with open(OUT / "od_targets_jan2026.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(target_rows)

    meta = {
        "file": str(src),
        "rows": n,
        "skipped_malformed": skipped,
        "year_month": {f"{y}/{m}": c for (y, m), c in sorted(ym.items())},
        "stamp_min": first_stamp,
        "stamp_max": last_stamp,
        "target_rows": len(target_rows),
        "target_complexes": {cid: name for cid, name in complex_map.items()
                             if name.startswith(TARGET_NAME_PREFIXES)},
    }
    (OUT / "od_meta_jan2026.json").write_text(json.dumps(meta, indent=2))
    print(f"OD done: {n} rows in {time.time()-t0:.0f}s -> "
          f"{len(target_rows)} target rows", flush=True)


def scan_sched() -> None:
    src = RAW / "mta_schedules_2026.csv"
    t0 = time.time()
    dates: dict[str, int] = Counter()
    lines: Counter = Counter()
    n = skipped = 0
    ntarget = nn = 0

    with _open(src) as f, \
         open(OUT / "sched_targets_2026.csv", "w", newline="") as ft, \
         open(OUT / "sched_N_2026.csv", "w", newline="") as fn:
        r = csv.reader(f)
        header = next(r)
        assert len(header) == SCHED_COLS, f"SCHED header changed: {header}"
        wt = csv.writer(ft)
        wn = csv.writer(fn)
        wt.writerow(header)
        wn.writerow(header)
        for row in r:
            n += 1
            if len(row) != SCHED_COLS:
                skipped += 1
                continue
            dates[row[0]] += 1
            lines[row[4]] += 1
            if row[7] in TARGET_STOP_IDS:
                wt.writerow(row)
                ntarget += 1
            if row[4] == "N":
                wn.writerow(row)
                nn += 1
            if n % 1_000_000 == 0:
                print(f"  SCHED: {n/1e6:.0f}M rows, {skipped} skipped, "
                      f"{time.time()-t0:.0f}s", flush=True)

    dl = sorted(dates)
    meta = {
        "file": str(src),
        "rows": n,
        "skipped_malformed": skipped,
        "date_min": dl[0] if dl else None,
        "date_max": dl[-1] if dl else None,
        "n_dates": len(dl),
        "rows_by_line": dict(lines.most_common()),
        "target_station_rows": ntarget,
        "N_trip_rows": nn,
    }
    (OUT / "sched_meta_2026.json").write_text(json.dumps(meta, indent=2))
    print(f"SCHED done: {n} rows in {time.time()-t0:.0f}s -> "
          f"{ntarget} target rows, {nn} N-trip rows", flush=True)
    print(json.dumps(meta, indent=2), flush=True)


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "both"
    if which in ("od", "both"):
        scan_od()
    if which in ("sched", "both"):
        scan_sched()
