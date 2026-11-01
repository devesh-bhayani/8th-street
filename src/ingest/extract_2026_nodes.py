#!/usr/bin/env python
"""
One-shot stream-extractor: the 10-corridor-node stop set, all lines, from the
8.4 GB official MTA 2026 planning file (data/raw/mta_schedules_2026.csv,
service dates 2026-01-01..07/16, i.e. PRE re-plan).

Why (Phase 4 time layer, session 17)
-------------------------------------
The Oct-2026 GTFS feeds' RUNNING TIMES are machine-generated and padded
~1.6-2.5x on BMT local segments (verified vs this planning file:
14st->8st plan 1.5 min vs GTFS 3.0-3.5). The planning file is the MTA's
official published timetable — the world riders experience. We therefore
build the simulation's time layer from planning files, NOT from GTFS:
  * BMT Broadway segment (N/Q/R/W)  -> data/raw/sched_2025_broadway_seg.csv
    (full 2025, baseline year; already on disk)
  * every other modeled line (1..7X, A..M, L, FX) -> THIS extraction
    (2026 H1, pre-re-plan; the only planning file covering all lines;
    3-yr steady state => 2026 H1 == 2025 service for these lines)

Stop set = every platform (base + N + S) of every stop in the corridor's
10 logical nodes (see src/simulation/corridor.py NODE_BASE_STOPS), plus
R14 (57 St) / R15 (49 St) / R28 (Court) / R29 (Jay St) — the BMT trip-range
stops, used for pattern twins, not modeled as nodes.

Output: data/raw/sched_2026_nodes.csv
  columns (unquoted): service_date, service_code, train_id, line, trip_line,
  direction, stop_order, gtfs_stop_id, arrival_time, departure_time,
  date_difference, revenue_service, path_id, schedule_file_number,
  origin_gtfs_stop_id, destination_gtfs_stop_id
  (GTFS Stop ID returns BASE ids only, per Socrata convention — same as the
   2024/2025 segment pulls.)

Usage: ./.venv/bin/python src/ingest/extract_2026_nodes.py
Runtime: ~2-6 min for the full 8.4 GB pass (streaming, csv module).
"""
from __future__ import annotations

import csv
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "data" / "raw" / "mta_schedules_2026.csv"
OUT = ROOT / "data" / "raw" / "sched_2026_nodes.csv"

# 10 logical corridor nodes (corridor.py NODE_BASE_STOPS) + 4 BMT range stops
BASE_IDS = [
    # times / 34st / 28st / 23st
    "R16", "127", "725", "A27",
    "R17", "D17", "128",
    "R18", "129", "633",
    "R19", "130", "634", "D18",
    # 14st / 8st / prince / canal / hall / whitehall
    "R20", "635", "132", "A31", "D19", "L03",
    "R21",
    "R22",
    "R23", "Q01",
    "R24",
    "R27",
    # BMT trip-range stops (57 St / 49 St / Court / Jay St) — pattern twins
    "R14", "R15", "R28", "R29",
]
STOP_IDS = sorted({f"{b}{sfx}" for b in BASE_IDS for sfx in ("", "N", "S")})
STOP_SET = set(STOP_IDS)
KEEP = (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 13, 16, 20, 21, 22)  # -> 16 cols
KEEP_NAMES = ["service_date", "service_code", "train_id", "line", "trip_line",
              "direction", "stop_order", "gtfs_stop_id", "arrival_time",
              "departure_time", "date_difference", "revenue_service",
              "path_id", "schedule_file_number", "origin_gtfs_stop_id",
              "destination_gtfs_stop_id"]


def main() -> None:
    t0 = time.time()
    n = kept = skipped = 0
    with open(SRC, newline="", encoding="utf-8", errors="replace") as fin, \
            open(OUT, "w", newline="", encoding="utf-8") as fout:
        r = csv.reader(fin)
        w = csv.writer(fout)
        header = next(r)
        assert len(header) == 23, f"schedule file header changed: {header}"
        w.writerow(KEEP_NAMES)  # normalized names (match the 2024/2025 pulls)
        for row in r:
            n += 1
            if len(row) != 23:
                skipped += 1
                continue
            if row[7] in STOP_SET:
                w.writerow([row[i] for i in KEEP])
                kept += 1
            if n % 5_000_000 == 0:
                print(f"  {n/1e6:.0f}M rows, kept {kept:,}, {time.time()-t0:.0f}s",
                      flush=True)
    print(f"done: {n:,} rows -> {kept:,} kept ({skipped} skipped) "
          f"in {time.time()-t0:.0f}s -> {OUT}")
    # integrity: the file must end cleanly (Socrata sometimes appends a JSON
    # error blob; the csv reader would surface it as a short row -> skipped)
    if skipped:
        print(f"WARNING: {skipped} malformed rows skipped", file=sys.stderr)


if __name__ == "__main__":
    main()
