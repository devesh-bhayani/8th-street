#!/usr/bin/env python
"""
One-shot stream-extractor: FULL-ROUTE stop universe, the 18 non-Broadway
modeled lines, from the 8.4 GB official MTA 2026 planning file
(data/raw/mta_schedules_2026.csv).

Why (Phase 4 time layer, session 19)
-------------------------------------
corridor v2 builds the simulation's time layer from planning files
(locked session 17): BMT Broadway/Astoria (N/Q/R/W) from the 2025 file
(baseline year; the 2026 file's BMT rows are post re-plan — excluded),
every other modeled line from THIS extraction.

The stop universe is USE_STOPS (data/processed/use_stops.json, 470 base
ids = 32 node/range stops ∪ every stop of the 424 demand-referenced
complexes ∪ Q01) — NOT the 32-stop node slice, which would leave 95.8%
of sim_demand's 982,968 cells un-servable (measured session 18).

Lines kept: the 22 modeled lines minus N/Q/R/W (1..7X, A..M, FX, L).
Planning files return BASE stop ids; N/S variants are added defensively
(no verified pull has ever returned suffixed ids).

Output: data/raw/sched_2026_full.csv
  16 unquoted columns, same names/order as extract_2026_nodes.py:
  service_date, service_code, train_id, line, trip_line, direction,
  stop_order, gtfs_stop_id, arrival_time, departure_time,
  date_difference, revenue_service, path_id, schedule_file_number,
  origin_gtfs_stop_id, destination_gtfs_stop_id
  so corridor v2 uses ONE loader for the 2025 and 2026 pulls.

Usage: ./.venv/bin/python src/ingest/extract_2026_full.py
Runtime: ~3-8 min (single streaming pass over the 8.4 GB file).
"""
from __future__ import annotations

import csv
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "data" / "raw" / "mta_schedules_2026.csv"
OUT = ROOT / "data" / "raw" / "sched_2026_full.csv"
USE_STOPS = ROOT / "data" / "processed" / "use_stops.json"

RAW_HEADER = ["Service Date", "Service Code", "Train ID", "Line", "Trip Line",
              "Direction", "Stop Order", "GTFS Stop ID", "Arrival Time",
              "Departure Time", "Date Difference", "Track", "Division",
              "Revenue Service", "Timepoint", "Trip Type", "Path ID",
              "Next Trip Type", "Next Trip Time", "Supplement Schedule Number",
              "Schedule File Number", "Origin GTFS Stop ID",
              "Destination GTFS Stop ID"]
KEEP_NAMES = ["service_date", "service_code", "train_id", "line", "trip_line",
              "direction", "stop_order", "gtfs_stop_id", "arrival_time",
              "departure_time", "date_difference", "revenue_service",
              "path_id", "schedule_file_number", "origin_gtfs_stop_id",
              "destination_gtfs_stop_id"]

# 22 modeled lines minus N/Q/R/W (Broadway/Astoria = the 2025-file world)
LINES = {"1", "2", "3", "4", "5", "6", "6X", "7", "7X", "A", "C", "E",
         "B", "D", "F", "M", "FX", "L"}


def main() -> None:
    base = set(json.loads(USE_STOPS.read_text())["stops"])
    stop_set = {f"{b}{sfx}" for b in base for sfx in ("", "N", "S")}

    t0 = time.time()
    n = kept = skipped = badhdr = 0
    with open(SRC, newline="", encoding="utf-8", errors="replace") as fin, \
            open(OUT, "w", newline="", encoding="utf-8") as fout:
        r = csv.reader(fin)
        header = next(r)
        if header != RAW_HEADER:
            badhdr = 1
            print(f"WARNING: header drifted: {header}", file=sys.stderr)
        idx = {name.lower(): i for i, name in enumerate(header)}
        keep_idx = [idx[c.replace("_", " ").lower()] for c in KEEP_NAMES]
        if None in keep_idx or len(header) != 23:
            raise RuntimeError(f"cannot map expected columns: {header}")
        w = csv.writer(fout)
        w.writerow(KEEP_NAMES)
        gi, tl = idx["gtfs stop id"], idx["trip line"]
        for row in r:
            n += 1
            if len(row) != 23:
                skipped += 1
                continue
            if row[tl] in LINES and row[gi] in stop_set:
                w.writerow([row[i] for i in keep_idx])
                kept += 1
            if n % 5_000_000 == 0:
                print(f"  {n/1e6:.0f}M rows, kept {kept:,}, "
                      f"{time.time()-t0:.0f}s", flush=True)
    dt = time.time() - t0
    print(f"done: {n:,} rows -> {kept:,} kept ({skipped} skipped, "
          f"hdr_drift={badhdr}) in {dt:.0f}s -> {OUT} "
          f"({OUT.stat().st_size/1e9:.2f} GB)")
    if skipped:
        print(f"note: {skipped} malformed rows skipped "
              f"(the file ends in an HTTP-500 JSON blob)", file=sys.stderr)


if __name__ == "__main__":
    main()
